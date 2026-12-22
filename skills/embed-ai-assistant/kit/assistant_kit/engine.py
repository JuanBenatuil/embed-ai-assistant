"""
What an AI has to do to run the assistant. One subclass per provider, in `engines/`.
"""

import asyncio
import sys
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from .service import Assistant
    from .turn import Turn


class EngineError(Exception):
    """A failure to show the user. `code` is "auth" when signing in again fixes it."""

    def __init__(self, message: str, code: str = "engine"):
        super().__init__(message)
        self.code = code


class SessionLost(Exception):
    """The AI no longer has the session it was asked to resume. The turn starts again with the history as text."""


class Engine:
    id = ""
    name = ""
    hint = ""
    # How the user connects it: "browser" (its own sign-in), "key" (an API key) or "external" (signed in outside).
    connect_with = "browser"
    beta = False

    app: "Assistant"  # set when the assistant is built

    # ----- connecting ---------------------------------------------------------------

    async def status(self) -> dict:
        """
        `{"state", "message"}`; state is ready, signed_out, installing, missing or unavailable.
        Optional `url` and `code` when the user must type a code in the provider's page.
        """
        raise NotImplementedError

    async def sign_in(self) -> None:
        """Starts the provider's sign-in and returns; the page polls `status()`."""
        raise EngineError(f"{self.name} is not connected from here.")

    async def sign_out(self) -> None:
        await self.close()

    async def models(self) -> list[dict]:
        """`[{"id", "label", "efforts": [...]}]`; the first is the default. Empty: no picker."""
        return []

    # ----- the conversation -----------------------------------------------------------

    def remembers(self, conversation_id: str, session: str | None) -> bool:
        """Whether the AI still has this conversation. If not, the message carries the history as text."""
        return bool(session)

    async def answer(self, turn: "Turn") -> None:
        """
        Answers `turn.message` with `turn.text()` and `turn.call()`, then returns.

        Raises EngineError, or SessionLost before writing anything.
        """
        raise NotImplementedError

    async def interrupt(self, turn: "Turn") -> None:
        """Asks the AI to stop. `turn.stopped` is already True and its open questions are closed."""

    async def forget(self, conversation_id: str) -> None:
        """Drops the live session of a conversation."""

    async def close(self) -> None:
        """Ends every process and session."""

    # ----- shared -----------------------------------------------------------------------

    def folder(self) -> Path:
        path = self.app.data_dir / "engines" / self.id
        path.mkdir(parents=True, exist_ok=True)
        return path

    def work_dir(self, conversation_id: str) -> Path:
        """An empty folder of its own per conversation: some AIs file their sessions by working folder."""
        path = self.app.data_dir / "conversations" / conversation_id
        path.mkdir(parents=True, exist_ok=True)
        return path


def explain(error: BaseException, printed: str = "") -> str:
    """An exception with its causes and what the AI's program printed: SDK wrappers often say nothing."""
    chain: list[BaseException] = []
    current: BaseException | None = error

    while current is not None and len(chain) < 4 and current not in chain:
        chain.append(current)
        current = current.__cause__ or current.__context__

    if sys.platform == "win32" and any(isinstance(e, NotImplementedError) for e in chain):
        if isinstance(asyncio.get_event_loop(), asyncio.SelectorEventLoop):
            return ("The AI's program could not start: on Windows, `uvicorn --reload` uses an event loop that "
                    "cannot start programs. Run the server without --reload.")

    text = " / ".join(f"{type(e).__name__}: {e}".rstrip(": ") for e in chain)
    return "\n".join(filter(None, (text, printed.strip())))[:800]
