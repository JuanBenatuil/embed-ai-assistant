"""
The app's actions, written once for every AI.

A tool is a plain function (sync or async). Its type hints become the JSON Schema
the model sees and validate what it sends; its docstring is the description. A
problem the model can fix is a `ToolError`: it reads the text and tries again.
"""

import asyncio
import contextvars
import inspect
import json
from dataclasses import dataclass
from typing import Any, Callable

from pydantic import BaseModel, ConfigDict, ValidationError, create_model

ASK_USER = "ask_user"
MAX_RESULT_CHARS = 60_000

# The turn a tool is running for. `asyncio.to_thread` carries it into sync tools.
current_turn: contextvars.ContextVar = contextvars.ContextVar("assistant_turn", default=None)


class ToolError(Exception):
    """A problem the model can understand and correct. Its text is the tool's answer."""


def ui_event(name: str, **data: Any) -> None:
    """Call it inside a tool to tell the page something, e.g. `ui_event("navigate", to="/tasks/3")`."""
    turn = current_turn.get()

    if turn is not None:
        turn.emit_threadsafe({"type": "ui", "name": name, "data": data})


@dataclass(frozen=True)
class Tool:
    name: str
    description: str
    label: str
    function: Callable
    arguments: type[BaseModel]
    # False, True, or a function that gets the arguments and returns the question to ask ("" for none).
    confirm: bool | Callable[..., str]

    @property
    def schema(self) -> dict:
        schema = self.arguments.model_json_schema()
        schema.pop("title", None)

        for prop in schema.get("properties", {}).values():
            prop.pop("title", None)

        schema.setdefault("properties", {})
        return schema

    def spec(self) -> dict:
        return {"name": self.name, "description": self.description, "schema": self.schema}


def _as_text(value: Any) -> str:
    text = value if isinstance(value, str) else json.dumps(value, ensure_ascii=False, default=str)

    if len(text) > MAX_RESULT_CHARS:
        text = text[:MAX_RESULT_CHARS] + "\n[Cut here: the result was too long. Ask for less.]"

    return text or "Done."


class Toolbox:
    def __init__(self) -> None:
        self._tools: dict[str, Tool] = {}

    def tool(self, label: str = "", confirm: bool | Callable[..., str] = False):
        """
        Registers a function as a tool. `label` is what the user reads while it runs.
        `confirm` makes the app ask the user before it runs: the model cannot skip it.
        """

        def register(function: Callable) -> Callable:
            name = function.__name__
            description = inspect.getdoc(function)

            if not description:
                raise ValueError(f"Tool {name} needs a docstring: it is what the model reads.")

            if name in self._tools or name == ASK_USER:
                raise ValueError(f"There is already a tool called {name}.")

            fields = {}

            for p in inspect.signature(function, eval_str=True).parameters.values():
                if p.annotation is p.empty:
                    raise ValueError(f"Tool {name}: give {p.name} a type hint.")

                fields[p.name] = (p.annotation, ... if p.default is p.empty else p.default)

            arguments = create_model(name, __config__=ConfigDict(extra="forbid"), **fields)
            self._tools[name] = Tool(name, description, label or name.replace("_", " ").capitalize(),
                                     function, arguments, confirm)
            return function

        return register

    def __contains__(self, name: str) -> bool:
        return name in self._tools

    def get(self, name: str) -> Tool | None:
        return self._tools.get(name)

    def specs(self) -> list[dict]:
        """Every tool as `{name, description, schema}`, `ask_user` included."""
        ask = {
            "name": ASK_USER,
            "description": "Ask the user ONE question and wait for the answer. Use it for a decision that is theirs "
                           "and that you cannot work out. `options` are short buttons; they can also type an answer.",
            "schema": {"type": "object", "required": ["question"], "properties": {
                "question": {"type": "string"}, "options": {"type": "array", "items": {"type": "string"}}}},
        }
        return [*(t.spec() for t in self._tools.values()), ask]

    def parse(self, tool: Tool, arguments: dict) -> dict:
        try:
            parsed = tool.arguments.model_validate(arguments)
        except ValidationError as error:
            problems = "; ".join(f"{'.'.join(map(str, e['loc'])) or 'arguments'}: {e['msg']}" for e in error.errors())
            raise ToolError(f"Bad arguments for {tool.name}. {problems}") from error

        return {name: getattr(parsed, name) for name in tool.arguments.model_fields}

    async def run(self, tool: Tool, arguments: dict) -> str:
        """Runs a tool with parsed arguments. Sync tools go to a thread so they never block the chat."""
        if inspect.iscoroutinefunction(tool.function):
            return _as_text(await tool.function(**arguments))

        result = await asyncio.to_thread(tool.function, **arguments)
        await asyncio.sleep(0)  # a tool that ends at once can beat its own `ui_event` to the page
        return _as_text(result)
