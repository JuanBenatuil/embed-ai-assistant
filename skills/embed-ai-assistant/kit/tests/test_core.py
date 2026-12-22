"""The part every AI shares, with a scripted AI: no account and no network."""

import asyncio
import json
import os
import subprocess
import sys
import threading
import time

import httpx
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from assistant_kit import Engine, EngineError, create_router, mcp_bridge
from assistant_kit.engine import SessionLost
from assistant_kit.engines.openai_compat import OpenAICompatEngine, probe


class Scripted(Engine):
    id, name = "scripted", "Scripted"

    def __init__(self, script, id="scripted"):
        self.script, self.id, self.messages = script, id, []

    async def status(self):
        return {"state": "ready", "message": ""}

    async def answer(self, turn):
        self.messages.append(turn.message)
        turn.set_session(turn.session or f"{self.id}-1")
        await self.script(turn)


async def run(assistant, text, conversation=None, answers=(), **options):
    """Sends a message, answers its questions in order and returns (conversation id, events)."""
    conversation = conversation or assistant.store.create()["id"]
    turn, answers = await assistant.send(conversation, text, **options), list(answers)

    async for event in turn.follow():
        if event and event["type"] == "ask_user":
            assert turn.answer(event["id"], answers.pop(0))

    return conversation, turn.events


def kinds(events):
    return [e["type"] for e in events]


def go(work):
    return asyncio.run(asyncio.wait_for(work, 20))


def test_schema_comes_from_the_signature(toolbox):
    spec = next(s for s in toolbox.specs() if s["name"] == "add_note")
    assert spec["description"] == "Adds a note."
    assert spec["schema"]["required"] == ["text"]
    assert spec["schema"]["properties"]["pinned"] == {"default": False, "type": "boolean"}


def test_a_tool_without_docstring_or_hints_is_refused(toolbox):
    with pytest.raises(ValueError, match="docstring"):
        toolbox.tool()(lambda: None)

    def untyped(x):
        """Something."""

    with pytest.raises(ValueError, match="type hint"):
        toolbox.tool()(untyped)


def test_turn_uses_a_tool_tells_the_page_and_is_saved(make, notes):
    async def script(turn):
        turn.text("On ")
        turn.text("it.")
        assert await turn.call("add_note", {"text": "Call Ana"}) == ("Added.", False)

    async def main():
        assistant = make(Scripted(script))
        await assistant.activate("scripted")
        conversation, events = await run(assistant, "Remember to call Ana")
        assert kinds(events) == ["text", "text", "tool_started", "ui", "tool_finished", "done"]
        assert notes[2] == "Call Ana"
        saved = assistant.conversation(conversation)
        assert kinds(saved["events"]) == ["user", "text", "tool_started", "tool_finished", "done"]
        assert saved["events"][1]["text"] == "On it."
        assert (saved["title"], saved["session"], saved["busy"]) == ("Remember to call Ana", "scripted-1", False)

    go(main())


@pytest.mark.parametrize("answer, kept", [("Allow", False), ("Don't allow", True), ("allow the other one", True)])
def test_a_confirmed_tool_only_runs_if_allowed(make, notes, answer, kept):
    results = []

    async def script(turn):
        results.append(await turn.call("delete_note", {"note_id": 1}))

    async def main():
        assistant = make(Scripted(script))
        await assistant.activate("scripted")
        await run(assistant, "Delete it", answers=[answer])

    go(main())
    assert (1 in notes) == kept
    assert results[0][1] == kept


def test_mistakes_come_back_as_text_the_model_can_use(make):
    results = []

    async def script(turn):
        for name, arguments in [("nope", {}), ("add_note", {}), ("add_note", {"text": "x", "colour": "red"}),
                                ("add_note", None)]:
            results.append(await turn.call(name, arguments))

    async def main():
        assistant = make(Scripted(script))
        await assistant.activate("scripted")
        await run(assistant, "Go")

    go(main())
    assert all(is_error for _, is_error in results)
    assert "no tool called nope" in results[0][0]
    assert "text: Field required" in results[1][0]
    assert "colour" in results[2][0]


def test_stop_closes_an_open_question_and_runs_nothing_else(make, notes):
    results = []

    async def script(turn):
        results.append(await turn.call("delete_note", {"note_id": 1}))
        results.append(await turn.call("add_note", {"text": "no"}))

    async def main():
        assistant = make(Scripted(script))
        await assistant.activate("scripted")
        conversation = assistant.store.create()["id"]
        turn = await assistant.send(conversation, "Delete it")

        async for event in turn.follow():
            if event["type"] == "ask_user":
                await assistant.stop(conversation)

        assert kinds(turn.events)[-2:] == ["stopped", "done"]

    go(main())
    assert notes == {1: "Buy milk"}
    assert all("stopped" in text for text, _ in results)


def test_an_ai_that_ignores_stop_is_cancelled(make, monkeypatch):
    monkeypatch.setattr("assistant_kit.service.STOP_GRACE_SECONDS", 0.05)

    async def main():
        assistant = make(Scripted(lambda turn: asyncio.sleep(60)))
        await assistant.activate("scripted")
        conversation = assistant.store.create()["id"]
        turn = await assistant.send(conversation, "Hi")
        await asyncio.sleep(0.01)
        await assistant.stop(conversation)
        await asyncio.wait([turn.task])
        assert kinds(turn.events) == ["stopped", "done"]
        assert assistant.turn(conversation) is None

    go(main())


def test_a_failure_reaches_the_page(make):
    async def script(turn):
        raise EngineError("Sign in again.", "auth")

    async def main():
        assistant = make(Scripted(script))
        await assistant.activate("scripted")
        _, events = await run(assistant, "Hi")
        assert events == [{"type": "error", "code": "auth", "message": "Sign in again."}, {"type": "done"}]

    go(main())


def test_another_ai_gets_the_history_and_not_the_session(make):
    async def script(turn):
        turn.text("Noted.")

    async def main():
        one, two = Scripted(script, "one"), Scripted(script, "two")
        assistant = make(one, two)
        await assistant.activate("one")
        conversation, _ = await run(assistant, "My cat is Milo")
        await run(assistant, "And I like tea", conversation)
        assert "previous-conversation" not in one.messages[1]
        await assistant.activate("two")
        await run(assistant, "What is my cat called?", conversation, ui_state={"page": "home"})
        assert "User: My cat is Milo\n\nYou: Noted." in two.messages[0]
        assert '<ui-state>{"page": "home"}</ui-state>' in two.messages[0]
        assert assistant.store.get(conversation)["session"] == "two-1"

    go(main())


def test_a_lost_session_starts_again_with_the_history(make):
    async def script(turn):
        if turn.session == "scripted-1" and len(engine.messages) == 2:
            raise SessionLost

        turn.text("Ok")

    engine = Scripted(script)

    async def main():
        assistant = make(engine)
        await assistant.activate("scripted")
        conversation, _ = await run(assistant, "My cat is Milo")
        _, events = await run(assistant, "And?", conversation)
        assert kinds(events) == ["text", "done"]
        assert "previous-conversation" not in engine.messages[1]
        assert "My cat is Milo" in engine.messages[2]

    go(main())


def test_a_turn_cut_by_closing_the_app_is_reported(make):
    async def script(turn):
        turn.text("Ok")

    async def main():
        engine = Scripted(script)
        assistant = make(engine)
        await assistant.activate("scripted")
        conversation = assistant.store.create()["id"]
        assistant.store.add_event(conversation, {"type": "user", "text": "Do it"})
        assert assistant.conversation(conversation)["interrupted"]
        await run(assistant, "Go on", conversation)
        assert "<interrupted/>" in engine.messages[0]
        assert not assistant.conversation(conversation)["interrupted"]

    go(main())


# ----- the HTTP API ---------------------------------------------------------------------------


@pytest.fixture
def client(make):
    async def script(turn):
        turn.text("Hello")

    app = FastAPI()
    app.include_router(create_router(make(Scripted(script))))

    with TestClient(app, base_url="http://127.0.0.1:8000") as client:
        yield client


def test_api_from_connecting_to_answering(client):
    assert client.get("/api/assistant").json()["status"]["state"] == "no_ai"
    conversation = client.post("/api/assistant/conversations").json()["id"]
    url = f"/api/assistant/conversations/{conversation}"
    assert client.post(f"{url}/messages", json={"text": "Hi"}).status_code == 409
    assert client.post("/api/assistant/engines/scripted/activate").status_code == 204
    answer = client.post(f"{url}/messages", json={"text": "Hi"})
    assert [json.loads(line[6:])["type"] for line in answer.text.splitlines() if line] == ["text", "done"]
    assert client.get(f"{url}/stream").status_code == 204
    assert client.get(url).json()["title"] == "Hi"
    assert client.delete(url).status_code == 204
    assert client.get(url).status_code == 404


@pytest.mark.parametrize("headers", [{"Origin": "https://evil.example"}, {"Host": "evil.example"}, {"Origin": "null"}])
def test_other_websites_cannot_use_it(client, headers):
    assert client.post("/api/assistant/conversations", headers=headers).status_code == 403


def test_a_key_goes_in_and_never_comes_out(make):
    assistant = make(OpenAICompatEngine("x", "X", "http://127.0.0.1:9/v1", "m", needs_key=True))
    app = FastAPI()
    app.include_router(create_router(assistant))

    with TestClient(app, base_url="http://127.0.0.1:8000") as client:
        assert client.get("/api/assistant/engines/x").json()["state"] == "signed_out"
        assert client.put("/api/assistant/engines/x/key", json={"key": "sk-secret"}).status_code == 204
        assert assistant.keychain.get("x") == "sk-secret"
        assert "sk-secret" not in client.get("/api/assistant").text + client.get("/api/assistant/engines/x").text


# ----- the bridge -------------------------------------------------------------------------------


def test_the_mcp_bridge_reaches_the_running_turn(make, notes):
    import uvicorn

    seen = {}

    async def script(turn):
        url = assistant.bridge(turn.conversation_id)
        child = subprocess.Popen([sys.executable, "-I", mcp_bridge.__file__], stdin=subprocess.PIPE,
                                 stdout=subprocess.PIPE, text=True, env={**os.environ, "ASSISTANT_BRIDGE_URL": url})

        def ask(method, **params):
            child.stdin.write(json.dumps({"jsonrpc": "2.0", "id": 1, "method": method, "params": params}) + "\n")
            child.stdin.flush()
            return json.loads(child.stdout.readline())["result"]

        seen["tools"] = await asyncio.to_thread(ask, "tools/list")
        seen["call"] = await asyncio.to_thread(ask, "tools/call", name="add_note", arguments={"text": "From MCP"})
        child.kill()

    assistant = make(Scripted(script))
    app = FastAPI()
    app.include_router(create_router(assistant))
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=0, log_level="error"))
    threading.Thread(target=server.run, daemon=True).start()

    while not server.started:
        time.sleep(0.02)

    base = f"http://127.0.0.1:{server.servers[0].sockets[0].getsockname()[1]}/api/assistant"

    with httpx.Client(trust_env=False, timeout=15) as http:
        http.post(f"{base}/engines/scripted/activate").raise_for_status()
        conversation = http.post(f"{base}/conversations").json()["id"]
        text = http.post(f"{base}/conversations/{conversation}/messages", json={"text": "Go"}).text
        assert http.get(f"{base}/bridge/wrong").status_code == 404

    server.should_exit = True
    assert "tool_finished" in text
    assert {t["name"] for t in seen["tools"]["tools"]} == {"list_notes", "add_note", "delete_note", "ask_user"}
    assert seen["call"] == {"content": [{"type": "text", "text": "Added."}], "isError": False}
    assert notes[2] == "From MCP"


# ----- any OpenAI-compatible API -----------------------------------------------------------------


def chunks(*deltas):
    lines = [f"data: {json.dumps({'choices': [{'delta': d}]})}\n\n" for d in deltas]
    return httpx.Response(200, text="".join(lines) + "data: [DONE]\n\n")


def test_openai_compatible_runs_the_loop_and_returns_unknown_fields(make, notes):
    requests = []

    def api(request):
        requests.append(json.loads(request.content))

        if len(requests) == 1:
            return chunks({"content": "Adding. "}, {"tool_calls": [{
                "index": 0, "id": "c1", "extra_content": {"google": {"thought_signature": "abc"}},
                "function": {"name": "add_note", "arguments": '{"te'}}]},
                {"tool_calls": [{"index": 0, "function": {"arguments": 'xt": "Tea"}'}}]})

        return chunks({"content": "Done."})

    async def main():
        assistant = make(OpenAICompatEngine("x", "X", "http://ai/v1", "m", transport=httpx.MockTransport(
            lambda r: httpx.Response(200, json={"data": []}) if r.url.path.endswith("models") else api(r))))
        await assistant.activate("x")
        _, events = await run(assistant, "Add tea")
        assert "".join(e["text"] for e in events if e["type"] == "text") == "Adding. Done."

    go(main())
    assert notes[2] == "Tea"
    call, result = requests[1]["messages"][-2:]
    assert call["tool_calls"][0]["extra_content"]["google"]["thought_signature"] == "abc"
    assert result == {"role": "tool", "tool_call_id": "c1", "content": "Added."}


def test_probe_says_what_is_wrong():
    def answer(status, message):
        return httpx.MockTransport(lambda r: httpx.Response(status, json={"error": {"message": message}}))

    with pytest.raises(EngineError, match="key was refused"):
        go(probe("http://ai", "m", "k", answer(401, "bad key")))

    with pytest.raises(EngineError, match="does not support tools"):
        go(probe("http://ai", "m", "", answer(400, "m does not support tools")))
