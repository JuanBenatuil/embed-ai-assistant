"""
Codex, signed in with the user's ChatGPT account (`pip install openai-codex-cli-bin`, OpenAI's own program).

`codex app-server` speaks JSON-RPC. One process serves every conversation; each one is a
Codex thread. Our tools go as *dynamic tools*, an experimental API: pin the version.

OpenAI lets local personal projects and open-source projects use the ChatGPT plan; a paid or
hosted app has to ask first. https://developers.openai.com/cookbook/articles/sign-in-with-chatgpt
"""

import asyncio
import json
import os
import webbrowser

from ..engine import Engine, EngineError, SessionLost
from ..rpc import RpcError, RpcProcess

# Codex's own tools and the text it adds to the prompt, all off: it is the app's assistant, not a coder.
CONFIG = {
    "web_search": "disabled",
    "include_environment_context": False,
    "include_permissions_instructions": False,
    "skills": {"include_instructions": False, "bundled": {"enabled": False}},
    "features": {name: False for name in ("shell_tool", "unified_exec", "view_image", "apply_patch_freeform", "apps",
                                          "plugins", "tool_suggest", "image_generation", "multi_agent",
                                          "goals", "sleep_tool", "browser_use", "computer_use")},
}


class CodexEngine(Engine):
    id, name, hint = "codex", "Codex", "Sign in with your ChatGPT account."

    def __init__(self, config: dict | None = None, provider: str | None = None, command: list[str] | None = None):
        """`config` and `provider` point Codex to another model provider (the tests use them)."""
        self._config, self._provider, self._command = {**CONFIG, **(config or {})}, provider, command
        self._process: RpcProcess | None = None
        self._starting = asyncio.Lock()
        self._threads: dict[str, str] = {}  # conversation -> thread
        self._running: dict[str, "_Running"] = {}  # thread -> its turn
        self._models: list[dict] = []
        self._login: str | None = None
        self._login_error = ""

    def _program(self) -> list[str] | None:
        if self._command:
            return self._command

        try:
            from codex_cli_bin import bundled_codex_path
        except ImportError:
            return None

        return [str(bundled_codex_path()), "app-server"]

    async def _server(self) -> RpcProcess:
        async with self._starting:
            if self._process is not None and self._process.alive:
                return self._process

            command = self._program()

            if command is None:
                raise EngineError("Install openai-codex-cli-bin to use Codex.")

            # A home of its own: it never touches the Codex the user may already have.
            env = {**os.environ, "CODEX_HOME": str(self.folder())}
            env.pop("OPENAI_API_KEY", None)  # it would be billed instead of the plan
            self._threads.clear()
            process = RpcProcess("Codex", command, env, self.folder() / "app-server.log",
                                 self._notified, self._requested, self._exited)
            await process.request("initialize", {
                "clientInfo": {"name": "app_assistant", "title": self.app.app_name, "version": "1.0"},
                "capabilities": {"experimentalApi": True}})
            process.notify("initialized", {})
            self._process = process
            return process

    async def status(self) -> dict:
        if self._program() is None:
            return {"state": "missing", "message": "Install openai-codex-cli-bin to use Codex."}

        if self._provider is None:
            account = (await (await self._server()).request("account/read", {"refreshToken": False})).get("account")

            if account is None:
                return {"state": "signed_out", "message": self._login_error or self.hint}

        return {"state": "ready", "message": ""}

    async def sign_in(self) -> None:
        try:
            server = await self._server()

            if self._login:  # one left open in the browser never ends by itself
                await server.request("account/login/cancel", {"loginId": self._login})

            self._login_error = ""
            started = await server.request("account/login/start", {"type": "chatgpt"})
        except RpcError as error:
            raise EngineError(f"The ChatGPT sign-in did not start: {error}") from error

        self._login = started.get("loginId")
        await asyncio.to_thread(webbrowser.open, started["authUrl"])

    async def sign_out(self) -> None:
        try:
            await (await self._server()).request("account/logout", {})
        except RpcError as error:
            raise EngineError(f"Codex did not sign out: {error}") from error

        self._models = []
        await self.close()

    async def models(self) -> list[dict]:
        if not self._models:
            try:
                listed = (await (await self._server()).request("model/list", {})).get("data") or []
            except RpcError:
                return []

            listed.sort(key=lambda m: not m.get("isDefault"))
            self._models = [{"id": m["id"], "label": m.get("displayName") or m["id"],
                             "efforts": [e["reasoningEffort"] for e in m.get("supportedReasoningEfforts") or []]}
                            for m in listed if not m.get("hidden")]

        return self._models

    async def forget(self, conversation_id: str) -> None:
        self._threads.pop(conversation_id, None)

    async def close(self) -> None:
        self._threads.clear()

        if self._process is not None:
            self._process.kill()
            self._process = None

    async def interrupt(self, turn) -> None:
        running = self._running.get(turn.session or "")

        if running is not None and running.id and self._process is not None:
            await self._process.request("turn/interrupt", {"threadId": turn.session, "turnId": running.id})

    # ----- what the program says ----------------------------------------------------------

    def _notified(self, method: str, params: dict) -> None:
        if method == "account/login/completed":
            self._login = None

            if not params.get("success"):
                self._login_error = f"The ChatGPT sign-in did not finish: {params.get('error') or 'cancelled'}."

            return

        running = self._running.get(params.get("threadId", ""))

        if running is None:
            return

        if method == "item/agentMessage/delta":
            running.turn.text(params.get("delta", ""))
        elif method == "error" and not params.get("willRetry"):
            running.error = params.get("error") or {}
        elif method == "turn/completed":
            running.error = (params.get("turn") or {}).get("error") or running.error
            running.end()

    async def _requested(self, method: str, params: dict):
        running = self._running.get(params.get("threadId") or params.get("conversationId") or "")

        if method == "item/tool/call" and running is not None:
            text, is_error = await running.turn.call(params.get("tool", ""), params.get("arguments"))
            return {"contentItems": [{"type": "inputText", "text": text}], "success": not is_error}

        if method in ("item/commandExecution/requestApproval", "item/fileChange/requestApproval"):
            return {"decision": "decline"}

        if method == "mcpServer/elicitation/request":
            return {"action": "decline", "content": None}

        raise RpcError(f"{method} is not available here.")

    def _exited(self) -> None:
        for running in self._running.values():
            running.error = {"message": "it closed in the middle of the answer"}
            running.end()

    # ----- the conversation ---------------------------------------------------------------

    async def _thread(self, server: RpcProcess, turn) -> str:
        if turn.conversation_id in self._threads:
            return self._threads[turn.conversation_id]

        common = {"cwd": str(self.work_dir(turn.conversation_id)), "approvalPolicy": "never", "sandbox": "read-only",
                  "baseInstructions": self.app.system_prompt("OpenAI's Codex"), "config": self._config,
                  "model": turn.model, "modelProvider": self._provider}
        tools = [{"type": "function", "name": t["name"], "description": t["description"], "inputSchema": t["schema"]}
                 for t in self.app.tools.specs()]

        if turn.session:
            try:
                started = await server.request("thread/resume",
                                               {"threadId": turn.session, "excludeTurns": True, **common})
            except RpcError as error:
                raise SessionLost from error
        else:
            started = await server.request("thread/start", {**common, "dynamicTools": tools})

        self._threads[turn.conversation_id] = started["thread"]["id"]
        return started["thread"]["id"]

    async def answer(self, turn) -> None:
        running = _Running(turn)

        try:
            server = await self._server()
            thread = await self._thread(server, turn)
            turn.set_session(thread)
            self._running[thread] = running

            if turn.stopped:
                return

            started = await server.request("turn/start", {
                "threadId": thread, "input": [{"type": "text", "text": turn.message}],
                "model": turn.model, "effort": turn.effort})
            running.id = started["turn"]["id"]

            if turn.stopped:  # stopped between asking and knowing its id
                await self.interrupt(turn)

            await running.over.wait()
        except RpcError as error:
            raise EngineError(f"Codex: {error}") from error
        finally:
            self._running.pop(turn.session or "", None)

        if running.error and not turn.stopped:
            unauthorized = "unauthorized" in json.dumps(running.error.get("codexErrorInfo") or "").lower()
            raise EngineError(f"Codex: {running.error.get('message') or 'it failed'}"[:500],
                              "auth" if unauthorized else "engine")


class _Running:
    def __init__(self, turn):
        self.turn, self.id, self.error, self.over = turn, "", None, asyncio.Event()

    def end(self) -> None:
        self.over.set()
