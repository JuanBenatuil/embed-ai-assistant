"""
One answer of the assistant, from the user's message to `done`.

Every engine drives the same `Turn`: `text()` for what the AI writes and `call()`
for each tool it wants. So the events, the confirmations, `ask_user` and Stop
behave the same with any AI. A turn runs in its own task and keeps its events: a
page that reloads replays them and goes on.

Events: text, tool_started, tool_finished, ask_user, user_answer, ui, error, stopped, done.
"""

import asyncio
import logging
import uuid
from typing import Any, AsyncIterator, Callable

from .tools import ASK_USER, ToolError, Toolbox, current_turn

logger = logging.getLogger(__name__)
KEEP_ALIVE_SECONDS = 15
ALLOW, DENY = "Allow", "Don't allow"
STOPPED = "Not run: the user stopped the turn."


class Turn:
    def __init__(self, conversation_id: str, session: str | None, message: str, tools: Toolbox,
                 model: str | None = None, effort: str | None = None,
                 on_event: Callable[[dict], None] = lambda event: None,
                 on_session: Callable[[str], None] = lambda session: None):
        self.conversation_id = conversation_id
        self.session = session
        self.message = message
        self.tools = tools
        self.model, self.effort = model, effort
        self.events: list[dict] = []
        self.over = False
        self.stopped = False
        self.task: asyncio.Task | None = None
        self._on_event, self._on_session = on_event, on_session
        self._questions: dict[str, asyncio.Future] = {}
        self._news = asyncio.Event()
        self._loop = asyncio.get_running_loop()

    # ----- what an engine calls -------------------------------------------------

    def text(self, delta: str) -> None:
        if delta:
            self.emit({"type": "text", "text": delta})

    def set_session(self, session: str) -> None:
        """The AI's own id for this conversation. Saved at once, so a crash mid-turn can still resume it."""
        if session and session != self.session:
            self.session = session
            self._on_session(session)

    async def call(self, name: str, arguments: Any) -> tuple[str, bool]:
        """Runs a tool for the AI: `(text, is_error)`. Never raises, so the AI always gets an answer."""
        if self.stopped:
            return STOPPED, True

        if not isinstance(arguments, dict):
            return f"The arguments of {name} are not a JSON object; call it again.", True

        if name == ASK_USER:
            answer = await self.ask(str(arguments.get("question", "")), [str(o) for o in arguments.get("options") or []])
            return (STOPPED, True) if answer is None else (f"The user answered: {answer}", False)

        tool = self.tools.get(name)

        if tool is None:
            return f"There is no tool called {name}.", True

        call_id = uuid.uuid4().hex[:8]
        self.emit({"type": "tool_started", "id": call_id, "name": name, "label": tool.label})
        text, is_error = await self._run(tool, arguments)
        self.emit({"type": "tool_finished", "id": call_id, "name": name, "error": is_error})
        return text, is_error

    async def _run(self, tool, arguments: dict) -> tuple[str, bool]:
        token = current_turn.set(self)

        try:
            parsed = self.tools.parse(tool, arguments)
            question = tool.confirm(**parsed) if callable(tool.confirm) else (
                f"{tool.label}: {_preview(parsed)}" if tool.confirm else "")

            if question:
                answer = await self.ask(question, [ALLOW, DENY], confirm=True)

                if answer is None or self.stopped:
                    return STOPPED, True

                if answer != ALLOW:
                    note = "" if answer == DENY else f" They said: {answer}"
                    return f"The user did not allow this action. Do not try it again unless they ask.{note}", True

            return await self.tools.run(tool, parsed), False
        except ToolError as error:
            return str(error), True
        except asyncio.CancelledError:
            raise
        except Exception as error:
            logger.exception("Tool %s failed", tool.name)
            return f"{tool.name} failed unexpectedly ({type(error).__name__}).", True
        finally:
            current_turn.reset(token)

    async def ask(self, question: str, options: list[str], confirm: bool = False) -> str | None:
        """Shows a question and waits. None if the turn is stopped."""
        if self.stopped:
            return None

        ask_id = uuid.uuid4().hex[:8]
        # Waiting before the question is out: an answer can never arrive too early.
        future = self._questions[ask_id] = self._loop.create_future()
        self.emit({"type": "ask_user", "id": ask_id, "question": question, "options": options, "confirm": confirm})

        try:
            return await future
        finally:
            self._questions.pop(ask_id, None)

    # ----- what the page calls ----------------------------------------------------

    def answer(self, ask_id: str, text: str) -> bool:
        future = self._questions.get(ask_id)

        if future is None or future.done():
            return False

        self.emit({"type": "user_answer", "id": ask_id, "text": text})
        future.set_result(text)
        return True

    def stop(self) -> None:
        self.stopped = True

        for future in list(self._questions.values()):
            if not future.done():
                future.set_result(None)

    # ----- the events ---------------------------------------------------------------

    def emit(self, event: dict) -> None:
        self.events.append(event)
        self._on_event(event)
        self._wake()

    def emit_threadsafe(self, event: dict) -> None:
        self._loop.call_soon_threadsafe(self.emit, event)

    def finish(self) -> None:
        self.over = True
        self._wake()

    def _wake(self) -> None:
        self._news.set()
        self._news = asyncio.Event()

    async def follow(self) -> AsyncIterator[dict | None]:
        """Every event from the first, then live. None now and then, as a keep-alive."""
        sent = 0

        while True:
            while sent < len(self.events):
                yield self.events[sent]
                sent += 1

            if self.over:
                return

            try:
                await asyncio.wait_for(self._news.wait(), KEEP_ALIVE_SECONDS)
            except asyncio.TimeoutError:
                yield None


def _preview(arguments: dict) -> str:
    text = ", ".join(f"{name} = {value!r}" for name, value in arguments.items())
    return text if len(text) <= 300 else text[:300] + "…"
