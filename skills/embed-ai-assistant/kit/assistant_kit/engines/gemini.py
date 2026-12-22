"""
Gemini (beta), through Google's Antigravity CLI: `agy acp` speaks the Agent Client Protocol.

The user installs `agy` and signs in there with their Google account: nothing here touches
that login, and the program runs unmodified through its own interface, which is what
Google's terms allow (section 6, https://antigravity.google/terms).

Beta because our instructions are *added* to Antigravity's own prompt, they cannot replace it.
"""

import asyncio
import os
import shutil
import subprocess
import sys
from pathlib import Path

from .. import mcp_bridge
from ..engine import Engine, EngineError, SessionLost
from ..rpc import RpcError, RpcProcess

SERVER = "app-assistant"
FLAGS = ["acp", "--sandbox", "--include-default-customizations=false"]
ONLY_OURS = f"\n\nUse only the tools of the `{SERVER}` MCP server. Never use the terminal or edit files."


def find_agy() -> str | None:
    usual = Path(os.environ.get("LOCALAPPDATA", ""), "agy", "bin", "agy.exe") if os.name == "nt" else \
        Path.home() / ".local" / "bin" / "agy"
    return shutil.which("agy") or (str(usual) if usual.is_file() else None)


class GeminiEngine(Engine):
    id, name, hint = "gemini", "Gemini", "With the Antigravity CLI and your Google account."
    connect_with = "external"
    beta = True

    def __init__(self, program: list[str] | None = None):
        self._command = program
        self._process: RpcProcess | None = None
        self._starting = asyncio.Lock()
        self._sessions: dict[str, str] = {}  # conversation -> session
        self._running: dict[str, object] = {}  # session -> turn
        self._models: list[dict] = []

    def _program(self) -> list[str] | None:
        found = find_agy()
        return self._command or ([found] if found else None)

    async def status(self) -> dict:
        if self._program() is None:
            return {"state": "missing", "message": "Install the Antigravity CLI (agy) and sign in there.",
                    "url": "https://antigravity.google"}

        return {"state": "ready", "message": ""} if await self.models() else {
            "state": "signed_out", "message": "Run agy in a terminal, sign in with Google, and come back."}

    async def models(self) -> list[dict]:
        """`agy models`: a header, then `id<TAB>name` per line. Signed out, it lists none."""
        if not self._models:
            try:
                result = await asyncio.to_thread(
                    subprocess.run, [*self._program(), "models"], capture_output=True, text=True, encoding="utf-8",
                    errors="replace", timeout=60, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            except (OSError, subprocess.SubprocessError) as error:
                raise EngineError(f"Gemini did not start ({type(error).__name__}).") from error

            rows = [line.split("\t") for line in result.stdout.splitlines()] if result.returncode == 0 else []
            self._models = [{"id": r[0].strip(), "label": r[1].strip(), "efforts": []}
                            for r in rows if len(r) > 1 and r[0].strip() and r[1].strip()]

        return self._models

    async def _server(self) -> RpcProcess:
        async with self._starting:
            if self._process is None or not self._process.alive:
                self._sessions.clear()
                process = RpcProcess("Gemini", [*self._program(), *FLAGS], dict(os.environ), self.folder() / "acp.log",
                                     self._notified, self._requested, lambda: None, envelope={"jsonrpc": "2.0"})
                await process.request("initialize", {"protocolVersion": 1, "clientCapabilities": {}})
                self._process = process

            return self._process

    async def forget(self, conversation_id: str) -> None:
        self._sessions.pop(conversation_id, None)

    async def close(self) -> None:
        self._sessions.clear()
        self._models = []

        if self._process is not None:
            self._process.kill()
            self._process = None

    async def interrupt(self, turn) -> None:
        if turn.session and self._process is not None:
            self._process.notify("session/cancel", {"sessionId": turn.session})

    # ----- what the program says --------------------------------------------------------------

    def _notified(self, method: str, params: dict) -> None:
        turn, update = self._running.get(params.get("sessionId", "")), params.get("update") or {}

        if turn is not None and method == "session/update" and update.get("sessionUpdate") == "agent_message_chunk":
            turn.text((update.get("content") or {}).get("text", ""))

    async def _requested(self, method: str, params: dict) -> dict:
        if method != "session/request_permission":
            raise RpcError(f"{method} is not available here.")

        call = (params.get("toolCall") or {}).get("rawInput") or {}
        names = {t["name"] for t in self.app.tools.specs()}
        ours = call.get("ServerName") == SERVER and call.get("ToolName") in names
        option = next((o for o in params.get("options") or []
                       if o.get("kind") == ("allow_once" if ours else "reject_once")), None)

        if option is None:
            return {"outcome": {"outcome": "cancelled"}}

        return {"outcome": {"outcome": "selected", "optionId": option["optionId"]}}

    # ----- the conversation ---------------------------------------------------------------------

    async def _session(self, server: RpcProcess, turn) -> str:
        if turn.conversation_id in self._sessions:
            return self._sessions[turn.conversation_id]

        common = {"cwd": str(self.work_dir(turn.conversation_id)), "mcpServers": [{
            "name": SERVER, "command": sys.executable, "args": ["-I", mcp_bridge.__file__],
            "env": [{"name": "ASSISTANT_BRIDGE_URL", "value": self.app.bridge(turn.conversation_id)}]}]}

        if turn.session:
            try:
                await server.request("session/resume", {"sessionId": turn.session, **common}, timeout=120)
            except RpcError as error:
                raise SessionLost from error

            session = turn.session
        else:
            prompt = self.app.system_prompt("Gemini, by Google, through Antigravity") + ONLY_OURS
            # Antigravity takes 10 to 25 seconds to open a session.
            session = (await server.request("session/new", {
                **common, "_meta": {"antigravity": {"systemPrompt": {"append": prompt}}}}, timeout=120))["sessionId"]

        self._sessions[turn.conversation_id] = session
        return session

    async def answer(self, turn) -> None:
        try:
            server = await self._server()
            session = await self._session(server, turn)
            turn.set_session(session)
            self._running[session] = turn

            if turn.stopped:
                return

            if turn.model:
                await server.request("session/set_model", {"sessionId": session, "modelId": turn.model})

            result = await server.request("session/prompt", {
                "sessionId": session, "prompt": [{"type": "text", "text": turn.message}]}, timeout=None)
        except RpcError as error:
            raise EngineError(f"Gemini: {error}", "auth" if "auth" in str(error).lower() else "engine") from error
        finally:
            self._running.pop(turn.session or "", None)

        if result.get("stopReason") == "refusal":
            raise EngineError("Gemini refused to answer.")
