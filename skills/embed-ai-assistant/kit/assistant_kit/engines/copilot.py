"""
GitHub Copilot, signed in with the user's GitHub account (`pip install microsoft-copilot-sdk`;
the old `github-copilot-sdk` is deprecated). The free Copilot plan works, with fewer requests.

The SDK downloads its own runtime (checked against the release's checksums) the first time.
Its sign-in calls are experimental and changed between 2.0.11 and 2.0.16: pin the version.
"""

import asyncio
import os
import webbrowser

from ..engine import Engine, EngineError, SessionLost, explain

EFFORTS = ["low", "medium", "high"]
# Some plans list no models, only automatic routing.
AUTO = {"id": "auto", "label": "Auto", "efforts": []}


async def _refuse(_request, _invocation):
    from copilot.session import PermissionDecisionUserNotAvailable

    return PermissionDecisionUserNotAvailable()


class CopilotEngine(Engine):
    id, name, hint = "github-copilot", "GitHub Copilot", "Sign in with GitHub. The free plan works."

    def __init__(self, session_options: dict | None = None):
        """`session_options` go to every session as they are (the tests bring their own model with them)."""
        self._extra = session_options or {}
        self._client = None
        self._starting = asyncio.Lock()
        self._sessions: dict[str, tuple] = {}  # conversation -> (session, model, effort, holder)
        self._models: list[dict] = []
        self._task: asyncio.Task | None = None
        self._pending: dict = {}  # what the user must do to finish signing in
        self._error = ""

    # ----- the runtime ------------------------------------------------------------------------

    def _installed(self) -> bool:
        from copilot._cli_download import get_cached_cli_path

        os.environ.setdefault("COPILOT_CLI_EXTRACT_DIR", str(self.folder() / "runtime"))
        return get_cached_cli_path() is not None

    async def _install(self) -> None:
        from copilot._cli_download import download_cli

        try:
            import certifi

            # It downloads with urllib, which on Windows can miss GitHub's certificate issuer.
            os.environ.setdefault("SSL_CERT_FILE", certifi.where())
        except ImportError:
            pass

        await asyncio.to_thread(download_cli)

    async def _runtime(self):
        async with self._starting:
            if self._client is None:
                from copilot import CopilotClient, RuntimeConnection

                # A token meant for git would be used instead of the user's sign-in.
                env = {k: v for k, v in os.environ.items() if k not in ("GITHUB_TOKEN", "GH_TOKEN", "COPILOT_GITHUB_TOKEN")}
                home = self.folder() / "home"
                home.mkdir(exist_ok=True)
                client = CopilotClient(mode="empty", runtime=RuntimeConnection.for_spawned_stdio(
                    env=env, base_directory=str(home)))
                await client.start()
                self._client = client

            return self._client

    async def status(self) -> dict:
        try:
            import copilot  # noqa: F401
        except ImportError:
            return {"state": "missing", "message": "Install microsoft-copilot-sdk to use GitHub Copilot."}

        if self._pending:
            return self._pending

        if not self._installed():
            return {"state": "signed_out", "message": self._error or self.hint}

        if self._extra.get("inference", {}).get("providers"):
            return {"state": "ready", "message": ""}

        auth = await (await self._runtime()).get_auth_status()
        return {"state": "ready", "message": ""} if auth.is_authenticated else {
            "state": "signed_out", "message": self._error or self.hint}

    async def sign_in(self) -> None:
        if self._task is not None:
            self._task.cancel()

        self._error = ""
        self._pending = {"state": "installing", "message": "Getting GitHub Copilot ready…"}
        self._task = asyncio.create_task(self._sign_in())

    async def _sign_in(self) -> None:
        try:
            if not self._installed():
                await self._install()

            from copilot._generated.rpc import (
                AccountAuthenticateAdvanceRequest, AccountAuthenticateBeginRequest, AccountAuthenticateBeginRequestKind,
            )

            flow_api = (await self._runtime()).rpc.account.authenticate
            flow = await flow_api.begin(AccountAuthenticateBeginRequest(
                kind=AccountAuthenticateBeginRequestKind.GIT_HUB))  # `method` omitted: the browser, no code to type

            while True:
                step = await flow_api.advance(AccountAuthenticateAdvanceRequest(flow_id=flow.flow_id))
                kind = step.kind.value

                if kind == "device-code":
                    self._pending = {"state": "signed_out", "message": "Type this code in the GitHub page that opened.",
                                     "code": step.user_code, "url": step.verification_uri}
                    await asyncio.to_thread(webbrowser.open, step.verification_uri)
                elif kind == "open-url":
                    self._pending = {"state": "signed_out", "message": "Finish in the GitHub page that opened.", "url": step.url}
                    await asyncio.to_thread(webbrowser.open, step.url)
                elif kind == "completed":
                    await self.close()  # the runtime picks the saved account up when it starts
                    break
                else:
                    # `plaintext-consent-required` ends here too: a token is not saved outside the keychain.
                    raise EngineError(step.message or f"it ended with “{kind}”")
        except asyncio.CancelledError:
            raise
        except Exception as error:
            self._error = f"The GitHub sign-in did not finish: {error}"[:300]

        self._pending = {}

    async def sign_out(self) -> None:
        if self._installed():
            await (await self._runtime()).rpc.account.logout_current()

        self._models = []
        await self.close()

    async def models(self) -> list[dict]:
        if not self._models:
            try:
                listed = await (await self._runtime()).list_models()
            except Exception:
                return [AUTO]

            self._models = [{"id": m.id, "label": m.name or m.id, "efforts": EFFORTS if (
                m.capabilities and m.capabilities.supports and m.capabilities.supports.reasoning_effort) else []}
                for m in listed if not (m.policy and getattr(m.policy.state, "value", m.policy.state) == "disabled")
            ] or [AUTO]

        return self._models

    async def forget(self, conversation_id: str) -> None:
        opened = self._sessions.pop(conversation_id, None)

        if opened is not None:
            try:
                await opened[0].disconnect()
            except Exception:
                pass

    async def close(self) -> None:
        for conversation_id in list(self._sessions):
            await self.forget(conversation_id)

        client, self._client = self._client, None

        if client is not None:
            await client.stop()

    async def interrupt(self, turn) -> None:
        opened = self._sessions.get(turn.conversation_id)

        if opened is not None:
            await opened[0].abort()

    # ----- the conversation ---------------------------------------------------------------------

    def _tools(self, holder: dict) -> list:
        from copilot.tools import Tool, ToolResult

        def make(spec: dict):
            async def handler(invocation):
                text, is_error = await holder["turn"].call(spec["name"], invocation.arguments)
                return ToolResult(text_result_for_llm=text, result_type="failure" if is_error else "success")

            # `overrides_built_in_tool`: the runtime has an ask_user of its own.
            return Tool(name=spec["name"], description=spec["description"], parameters=spec["schema"], handler=handler,
                        skip_permission=True, overrides_built_in_tool=True)

        return [make(spec) for spec in self.app.tools.specs()]

    async def _session(self, turn):
        opened = self._sessions.get(turn.conversation_id)

        # Model and effort are fixed when a session opens: another pick reopens it, with its history.
        if opened is not None and opened[1:3] != (turn.model, turn.effort):
            await self.forget(turn.conversation_id)
            opened = None

        if opened is None:
            holder = {"turn": turn}
            options = {
                "model": turn.model or (await self.models())[0]["id"],
                "working_directory": str(self.work_dir(turn.conversation_id)),
                "system_message": {"mode": "replace", "content": self.app.system_prompt("GitHub Copilot")},
                "tools": {"definitions": self._tools(holder), "available_tools": [t["name"] for t in self.app.tools.specs()]},
                "permissions": {"on_request": _refuse},
                "events": {"streaming": True},
                **({"inference": {"reasoning_effort": turn.effort}} if turn.effort else {}),
                **self._extra,
            }
            client = await self._runtime()

            if turn.session:
                try:
                    session = await client.resume_session(turn.session, **options)
                except Exception as error:
                    raise SessionLost from error
            else:
                session = await client.create_session(**options)

            opened = self._sessions[turn.conversation_id] = (session, turn.model, turn.effort, holder)

        opened[3]["turn"] = turn
        return opened[0]

    async def answer(self, turn) -> None:
        from copilot.session_events import AssistantMessageDeltaData, SessionErrorData, SessionIdleData

        over: asyncio.Future = asyncio.get_running_loop().create_future()

        def on_event(event) -> None:
            data = event.data

            if getattr(event, "agent_id", None) or over.done():
                return

            if isinstance(data, AssistantMessageDeltaData):
                turn.text(data.delta_content or "")
            elif isinstance(data, SessionErrorData):
                auth = "auth" in (data.error_type or "").lower()
                over.set_exception(EngineError(f"GitHub Copilot: {data.message}"[:500], "auth" if auth else "engine"))
            elif isinstance(data, SessionIdleData):
                over.set_result(None)

        try:
            session = await self._session(turn)
            turn.set_session(session.session_id)

            if turn.stopped:
                return

            unsubscribe = session.on(on_event)

            try:
                await session.send(turn.message)
                await over
            finally:
                unsubscribe()
        except (EngineError, SessionLost, asyncio.CancelledError):
            raise
        except Exception as error:
            raise EngineError(f"GitHub Copilot: {explain(error)}") from error
