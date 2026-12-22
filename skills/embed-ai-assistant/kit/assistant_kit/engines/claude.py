"""
Claude, through the Claude Agent SDK (`pip install claude-agent-sdk`).

Two ways to pay, and the difference is a rule of Anthropic's, not a preference:
- `ClaudeEngine()`: the user's own API key from console.anthropic.com. For anything other people use.
- `ClaudeEngine(own_login=True)`: the Claude Code login already on this computer. Only for an app that
  you alone run. Anthropic does not let developers offer claude.ai login in their apps, so there is no
  sign-in button here. https://code.claude.com/docs/en/legal-and-compliance
"""

import asyncio
import json
import os
import subprocess
from collections import deque
from pathlib import Path

from ..engine import Engine, EngineError, SessionLost, explain

SERVER = "app"
EFFORTS = ["low", "medium", "high", "max"]
MODELS = [{"id": "sonnet", "label": "Sonnet", "efforts": EFFORTS}, {"id": "opus", "label": "Opus", "efforts": EFFORTS},
          {"id": "haiku", "label": "Haiku", "efforts": []}]
# Its own tools, refused by name on top of `tools=[]`.
BUILT_IN = ["Bash", "Read", "Write", "Edit", "Glob", "Grep", "WebFetch", "WebSearch", "Task", "NotebookEdit"]


class ClaudeEngine(Engine):
    id, name = "claude", "Claude"

    def __init__(self, own_login: bool = False, env: dict[str, str] | None = None):
        self.own_login = own_login
        self.connect_with = "external" if own_login else "key"
        self.hint = "Uses the Claude Code login of this computer." if own_login else "With your Claude API key."
        self._env = env or {}
        self._clients: dict = {}
        self._options: dict[str, tuple] = {}
        self._printed: dict[str, deque] = {}

    def _environment(self) -> dict[str, str]:
        # Without these, the memory and CLAUDE.md files of whoever runs the app leak into the assistant.
        env = {"CLAUDE_CODE_DISABLE_AUTO_MEMORY": "1", "CLAUDE_CODE_DISABLE_CLAUDE_MDS": "1"}

        if self.own_login:
            env["ANTHROPIC_API_KEY"] = ""  # a key left in the environment would be billed instead of the plan
        else:
            env["ANTHROPIC_API_KEY"] = self.app.keychain.get(self.id) or ""
            env["CLAUDE_CONFIG_DIR"] = str(self.folder())  # never falls back to a personal login

        return {**env, **self._env}

    async def status(self) -> dict:
        try:
            import claude_agent_sdk
        except ImportError:
            return {"state": "missing", "message": "Install claude-agent-sdk to use Claude."}

        if not self.own_login:
            ready = bool(self.app.keychain.get(self.id))
            return {"state": "ready", "message": ""} if ready else {
                "state": "signed_out", "message": "Add your API key from console.anthropic.com.",
                "url": "https://console.anthropic.com/settings/keys"}

        folder = Path(claude_agent_sdk.__file__).parent / "_bundled"
        cli = next((p for p in folder.glob("claude*") if p.suffix in ("", ".exe")), "claude")

        try:
            result = await asyncio.to_thread(
                subprocess.run, [str(cli), "auth", "status"], capture_output=True, text=True, timeout=30,
                env={**os.environ, **self._environment()}, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            logged_in = json.loads(result.stdout).get("loggedIn")
        except (OSError, ValueError, subprocess.SubprocessError) as error:
            return {"state": "unavailable", "message": f"Could not check the Claude login ({type(error).__name__})."}

        return {"state": "ready", "message": ""} if logged_in else {
            "state": "signed_out", "message": "Run `claude` in a terminal, sign in there, and come back."}

    async def models(self) -> list[dict]:
        return MODELS

    async def sign_out(self) -> None:
        await self.close()

        if not self.own_login:  # the login of the computer is not ours to end
            self.app.keychain.set(self.id, "")

    async def forget(self, conversation_id: str) -> None:
        client = self._clients.pop(conversation_id, None)
        self._options.pop(conversation_id, None)

        if client is not None:
            try:
                await client.disconnect()
            except Exception:
                pass  # it is being thrown away

    async def close(self) -> None:
        for conversation_id in list(self._clients):
            await self.forget(conversation_id)

    async def interrupt(self, turn) -> None:
        client = self._clients.get(turn.conversation_id)

        if client is not None:
            await client.interrupt()

    def _tools(self, holder: dict) -> list:
        from claude_agent_sdk import tool

        def make(spec: dict):
            async def handler(arguments: dict) -> dict:
                text, is_error = await holder["turn"].call(spec["name"], arguments)
                return {"content": [{"type": "text", "text": text}], "is_error": is_error}

            return tool(spec["name"], spec["description"], spec["schema"])(handler)

        return [make(spec) for spec in self.app.tools.specs()]

    async def _client(self, turn):
        from claude_agent_sdk import (
            ClaudeAgentOptions, ClaudeSDKClient, PermissionResultAllow, PermissionResultDeny, create_sdk_mcp_server,
        )

        model = turn.model if any(m["id"] == turn.model for m in MODELS) else MODELS[0]["id"]
        efforts = next(m["efforts"] for m in MODELS if m["id"] == model)
        wanted = (model, turn.effort if turn.effort in efforts else None)

        # Both are fixed when the program starts: another pick means another client on the same session.
        if self._options.get(turn.conversation_id) != wanted:
            await self.forget(turn.conversation_id)

        if turn.conversation_id not in self._clients:
            allowed = [f"mcp__{SERVER}__{t['name']}" for t in self.app.tools.specs()]
            holder = {"turn": turn}

            async def only_ours(name, _arguments, _context):
                return PermissionResultAllow() if name in allowed else PermissionResultDeny(
                    message="Only the app's tools are available.")

            printed = self._printed[turn.conversation_id] = deque(maxlen=12)
            client = ClaudeSDKClient(ClaudeAgentOptions(
                system_prompt=self.app.system_prompt(f"Claude ({model}), by Anthropic"),
                mcp_servers={SERVER: create_sdk_mcp_server(SERVER, tools=self._tools(holder))},
                tools=[], allowed_tools=allowed, disallowed_tools=BUILT_IN, can_use_tool=only_ours,
                setting_sources=[], strict_mcp_config=True, include_partial_messages=True,
                cwd=str(self.work_dir(turn.conversation_id)), resume=turn.session,
                model=wanted[0], effort=wanted[1], env=self._environment(), stderr=printed.append))
            client.holder = holder
            await client.connect()
            self._clients[turn.conversation_id], self._options[turn.conversation_id] = client, wanted

        client = self._clients[turn.conversation_id]
        client.holder["turn"] = turn  # the tools were made once; each message brings a new turn
        return client

    async def answer(self, turn) -> None:
        from claude_agent_sdk import AssistantMessage, ResultMessage, StreamEvent

        refused = False

        try:
            client = await self._client(turn)

            if turn.stopped:  # stopped while the program was starting
                return

            await client.query(turn.message)

            async for message in client.receive_response():
                if isinstance(message, StreamEvent):
                    turn.set_session(message.session_id)
                    delta = message.event.get("delta") or {}

                    if message.event.get("type") == "content_block_delta" and delta.get("type") == "text_delta":
                        turn.text(delta["text"])
                elif isinstance(message, AssistantMessage):
                    refused = refused or message.error == "authentication_failed"
                elif isinstance(message, ResultMessage):
                    turn.set_session(message.session_id)

                    if message.is_error and not turn.stopped:
                        # A revoked login still says "logged in" when asked: this failure is the only sign.
                        raise EngineError("Claude did not accept the sign-in. Connect it again.", "auth") if refused \
                            else EngineError(f"Claude: {message.result or 'it failed'}"[:500])
        except (EngineError, asyncio.CancelledError):
            if self._lost(turn):
                raise SessionLost from None

            raise
        except Exception as error:
            if self._lost(turn):
                raise SessionLost from error

            raise EngineError(explain(error, "\n".join(self._printed.get(turn.conversation_id, [])))) from error

    def _lost(self, turn) -> bool:
        return bool(turn.session) and any("No conversation found" in line
                                          for line in self._printed.get(turn.conversation_id, []))
