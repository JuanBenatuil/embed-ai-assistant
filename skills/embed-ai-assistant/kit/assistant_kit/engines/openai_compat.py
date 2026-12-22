"""
Any API that speaks OpenAI's chat completions with tools: OpenRouter, Groq, DeepSeek,
the Gemini API, OpenAI itself, a local Ollama or LM Studio. Here the agent loop is
ours: ask, run the tools it wants, give back the results, until it answers in words.
"""

import json
from typing import Any

import httpx

from ..engine import Engine, EngineError

MAX_STEPS = 60
TIMEOUT = httpx.Timeout(300, connect=10)  # a local model may take a minute to load


def _client(base_url: str, key: str | None, timeout=TIMEOUT, transport=None) -> httpx.AsyncClient:
    headers = {"Authorization": f"Bearer {key}"} if key else {}
    return httpx.AsyncClient(base_url=base_url.rstrip("/") + "/", headers=headers, timeout=timeout, transport=transport)


def _refusal(response: httpx.Response) -> EngineError:
    try:
        body = response.json()
        body = body[0] if isinstance(body, list) and body else body
        detail = body.get("error", body) if isinstance(body, dict) else body
        detail = detail.get("message", detail) if isinstance(detail, dict) else detail
    except ValueError:
        detail = response.text

    detail, code = str(detail)[:300], response.status_code

    if code in (401, 403):
        return EngineError(f"The API key was refused. {detail}", "auth")
    if code == 404:
        return EngineError(f"Not found: check the address and the model's name. {detail}")
    if code == 429:
        return EngineError(f"The limit of this account was reached. {detail}")

    return EngineError(f"The AI answered {code}. {detail}")


async def probe(base_url: str, model: str, key: str, transport=None) -> None:
    """One tiny request WITH a tool: the address, the key, the model and that it takes tools."""
    tool = {"type": "function", "function": {"name": "ping", "description": "Answers pong.",
                                             "parameters": {"type": "object", "properties": {}}}}
    try:
        async with _client(base_url, key, httpx.Timeout(90, connect=10), transport) as client:
            response = await client.post("chat/completions", json={
                "model": model, "tools": [tool], "messages": [{"role": "user", "content": "Reply with OK."}]})
    except httpx.HTTPError as error:
        raise EngineError(f"Could not reach {base_url} ({type(error).__name__}).") from error

    if response.status_code >= 400:
        raise _refusal(response)


class OpenAICompatEngine(Engine):
    connect_with = "key"

    def __init__(self, id: str, name: str, base_url: str, model: str, hint: str = "", needs_key: bool = False,
                 transport=None):
        self.id, self.name, self.base_url, self.model, self.hint = id, name, base_url, model, hint
        self._needs_key, self._transport = needs_key, transport
        self._history: dict[str, list[dict]] = {}
        self._open: dict[str, httpx.Response] = {}

    def _key(self) -> str | None:
        return self.app.keychain.get(self.id)

    async def status(self) -> dict:
        if self._needs_key and not self._key():
            return {"state": "signed_out", "message": f"Add your {self.name} API key."}

        try:
            async with _client(self.base_url, self._key(), httpx.Timeout(10), self._transport) as client:
                response = await client.get("models")
        except httpx.HTTPError as error:
            return {"state": "unavailable", "message": f"{self.name} did not answer ({type(error).__name__})."}

        if response.status_code in (401, 403):
            return {"state": "signed_out", "message": f"{self.name} refused the API key."}

        return {"state": "ready", "message": ""}  # some APIs have no model list: any other answer will do

    async def models(self) -> list[dict]:
        return [{"id": self.model, "label": self.model, "efforts": []}]

    async def sign_out(self) -> None:
        await self.close()

        if self._needs_key:
            self.app.keychain.set(self.id, "")

    def remembers(self, conversation_id: str, session: str | None) -> bool:
        return conversation_id in self._history

    async def forget(self, conversation_id: str) -> None:
        self._history.pop(conversation_id, None)

    async def close(self) -> None:
        self._history.clear()

    async def interrupt(self, turn) -> None:
        response = self._open.get(turn.conversation_id)

        if response is not None:
            await response.aclose()

    async def answer(self, turn) -> None:
        history = self._history.setdefault(turn.conversation_id, [
            {"role": "system", "content": self.app.system_prompt(f"{self.name}, with the model {self.model}")}])
        history.append({"role": "user", "content": turn.message})

        for _ in range(MAX_STEPS):
            reply = await self._complete(turn, history)

            if reply["content"] or reply.get("tool_calls"):
                history.append(reply)

            calls = reply.get("tool_calls") or []

            for call in calls:
                try:
                    arguments = json.loads(call["function"]["arguments"] or "{}")
                except ValueError:
                    arguments = None

                # After a stop `call` answers "not run": every call needs its result or the next request is refused.
                text, _ = await turn.call(call["function"]["name"], arguments)
                history.append({"role": "tool", "tool_call_id": call["id"], "content": text})

            if turn.stopped or not calls:
                return

        raise EngineError(f"Stopped after {MAX_STEPS} steps without finishing.")

    async def _complete(self, turn, history: list[dict]) -> dict:
        tools = [{"type": "function", "function": {"name": t["name"], "description": t["description"],
                                                   "parameters": t["schema"]}} for t in self.app.tools.specs()]
        content, calls = "", {}

        try:
            async with _client(self.base_url, self._key(), transport=self._transport) as client:
                request = client.build_request("POST", "chat/completions", json={
                    "model": self.model, "messages": history, "tools": tools, "stream": True})
                response = await client.send(request, stream=True)
                self._open[turn.conversation_id] = response

                try:
                    if response.status_code >= 400:
                        await response.aread()
                        raise _refusal(response)

                    async for line in response.aiter_lines():
                        if turn.stopped:
                            break

                        if not line.startswith("data:") or line[5:].strip() == "[DONE]":
                            continue

                        chunk = json.loads(line[5:])

                        if chunk.get("error"):
                            raise EngineError(f"The AI failed: {str(chunk['error'])[:300]}")

                        for choice in chunk.get("choices") or []:
                            delta = choice.get("delta") or {}

                            if delta.get("content"):
                                content += delta["content"]
                                turn.text(delta["content"])

                            for part in delta.get("tool_calls") or []:
                                _merge(calls, part)
                finally:
                    self._open.pop(turn.conversation_id, None)
                    await response.aclose()
        except (httpx.HTTPError, httpx.StreamError) as error:
            if not turn.stopped:
                raise EngineError(f"The connection with {self.name} was lost ({type(error).__name__}).") from error

        reply: dict[str, Any] = {"role": "assistant", "content": content}

        if calls and not turn.stopped:  # half-received calls cannot be run
            reply["tool_calls"] = list(calls.values())

        return reply


def _merge(calls: dict, part: dict) -> None:
    """Adds a streamed piece of a tool call. Unknown fields are kept: Gemini needs its thought signature back."""
    index = part.get("index")
    index = len(calls) if index is None else index
    call = calls.setdefault(index, {"id": f"call_{index}", "type": "function",
                                    "function": {"name": "", "arguments": ""}})
    function = part.get("function") or {}
    call["function"]["name"] += function.get("name") or ""
    call["function"]["arguments"] += function.get("arguments") or ""
    call.update({k: v for k, v in part.items() if k not in ("function", "index", "type") and v})
