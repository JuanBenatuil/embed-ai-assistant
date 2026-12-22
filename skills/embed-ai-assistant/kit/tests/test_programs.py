"""
The real programs of Claude, Codex and GitHub Copilot, talking to a fake model on this
computer: no account, no cost. Each test needs that AI's package and is skipped without it.

The fake model asks for `add_note` first and answers "All done." once it has the result.
Run these after updating a package: they are what tells you its protocol changed.
"""

import asyncio
import json
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

from test_core import kinds, run


class FakeModel(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    requests: list[dict] = []
    release = threading.Event()

    def log_message(self, *args):
        pass

    def do_GET(self):
        self._send("application/json", json.dumps({"data": [], "models": []}))

    do_HEAD = do_GET

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers.get("content-length") or 0)) or b"{}")

        if self.path.split("?")[0].endswith("count_tokens"):
            return self._send("application/json", '{"input_tokens": 10}')

        FakeModel.requests.append(body)
        text = json.dumps(body)

        if "Think for long" in text and "Never mind" not in text:
            FakeModel.release.wait(30)

        used = "Added." in text.replace("Adds a note.", "")
        tool = next((n for n in self._names(body) if n.endswith("add_note")), None)
        call = None if used or tool is None else tool

        if "messages" in self.path:
            events = self._anthropic(call)
        elif "responses" in self.path:
            events = self._responses(call)
        else:
            events = self._chat(call)

        self._send("text/event-stream", events)

    @staticmethod
    def _names(body):
        for tool in body.get("tools") or []:
            yield tool.get("name") or (tool.get("function") or {}).get("name") or ""

    def _send(self, kind, body):
        data = body.encode()
        self.send_response(200)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    @staticmethod
    def _anthropic(call):
        block = {"type": "tool_use", "id": "toolu_1", "name": call, "input": {}} if call else {"type": "text", "text": ""}
        delta = {"type": "input_json_delta", "partial_json": '{"text": "Tea"}'} if call else {
            "type": "text_delta", "text": "All done."}
        events = [
            {"type": "message_start", "message": {"id": "msg_1", "type": "message", "role": "assistant", "content": [],
             "model": "claude-test", "stop_reason": None, "stop_sequence": None,
             "usage": {"input_tokens": 1, "output_tokens": 1}}},
            {"type": "content_block_start", "index": 0, "content_block": block},
            {"type": "content_block_delta", "index": 0, "delta": delta},
            {"type": "content_block_stop", "index": 0},
            {"type": "message_delta", "delta": {"stop_reason": "tool_use" if call else "end_turn", "stop_sequence": None},
             "usage": {"output_tokens": 1}},
            {"type": "message_stop"}]
        return "".join(f"event: {e['type']}\ndata: {json.dumps(e)}\n\n" for e in events)

    @staticmethod
    def _responses(call):
        item = {"type": "function_call", "id": "fc_1", "call_id": "call_1", "name": call,
                "arguments": '{"text": "Tea"}'} if call else {
            "type": "message", "id": "m_1", "role": "assistant", "content": [{"type": "output_text", "text": "All done."}]}
        events = [{"type": "response.created", "response": {"id": "r_1"}},
                  {"type": "response.output_item.added", "output_index": 0, "item": {**item, **({} if call else {"content": []})}}]

        if not call:
            events.append({"type": "response.output_text.delta", "item_id": "m_1", "output_index": 0,
                           "content_index": 0, "delta": "All done."})

        events += [{"type": "response.output_item.done", "output_index": 0, "item": item},
                   {"type": "response.completed", "response": {"id": "r_1", "output": [item], "usage": {
                       "input_tokens": 1, "output_tokens": 1, "total_tokens": 2}}}]
        return "".join(f"event: {e['type']}\ndata: {json.dumps(e)}\n\n" for e in events)

    @staticmethod
    def _chat(call):
        delta = {"role": "assistant", "tool_calls": [{"index": 0, "id": "call_1", "type": "function", "function": {
            "name": call, "arguments": '{"text": "Tea"}'}}]} if call else {"role": "assistant", "content": "All done."}
        base = {"id": "c_1", "object": "chat.completion.chunk", "created": 1, "model": "test-model"}
        events = [{**base, "choices": [{"index": 0, "delta": delta, "finish_reason": None}]},
                  {**base, "choices": [{"index": 0, "delta": {}, "finish_reason": "tool_calls" if call else "stop"}],
                   "usage": {"prompt_tokens": 1, "completion_tokens": 1, "total_tokens": 2}}]
        return "".join(f"data: {json.dumps(e)}\n\n" for e in events) + "data: [DONE]\n\n"


@pytest.fixture
def model(monkeypatch):
    for name in ("HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY", "http_proxy", "https_proxy", "all_proxy"):
        monkeypatch.delenv(name, raising=False)

    FakeModel.requests = []
    FakeModel.release.clear()
    server = ThreadingHTTPServer(("127.0.0.1", 0), FakeModel)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_address[1]}"
    FakeModel.release.set()
    server.shutdown()


def converse(make, notes, engine, prepare=lambda assistant: None):
    """Uses a tool, answers, then resumes the same conversation with a fresh process, as after a restart."""

    async def main():
        assistant = make(engine)
        prepare(assistant)

        try:
            await assistant.activate(engine.id)
            conversation, events = await run(assistant, "Add tea")
            errors = [e for e in events if e["type"] == "error"]
            assert not errors
            assert kinds(events) == ["tool_started", "ui", "tool_finished", "text", "done"]
            assert events[3]["text"] == "All done."
            assert notes[2] == "Tea"
            session = assistant.store.get(conversation)["session"]
            assert session

            await engine.close()
            before = len(FakeModel.requests)
            _, events = await run(assistant, "Thanks", conversation)
            assert kinds(events)[-1] == "done" and "error" not in kinds(events)
            assert assistant.store.get(conversation)["session"] == session
            resumed = json.dumps(FakeModel.requests[before:])
            assert "Add tea" in resumed and "previous-conversation>\\n" not in resumed

            # Stop ends the turn by itself, without the cancellation of last resort.
            turn = await assistant.send(conversation, "Think for long")
            await asyncio.sleep(1.5)
            started = time.monotonic()
            await assistant.stop(conversation)
            assert turn.over and time.monotonic() - started < 4
            assert kinds(turn.events) == ["stopped", "done"]
            _, events = await run(assistant, "Never mind", conversation)
            assert kinds(events) == ["text", "done"]
        finally:
            await assistant.close()

    asyncio.run(asyncio.wait_for(main(), 100))


def offered():
    """The tools the model saw, over every request that had any."""
    return {name for body in FakeModel.requests for name in FakeModel._names(body)}


OURS = {"list_notes", "add_note", "delete_note", "ask_user"}


def test_claude(make, notes, model):
    pytest.importorskip("claude_agent_sdk")
    from assistant_kit.engines.claude import ClaudeEngine

    converse(make, notes, ClaudeEngine(env={"ANTHROPIC_BASE_URL": model, "CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC": "1"}),
             lambda assistant: assistant.keychain.set("claude", "sk-test"))
    # The placeholder is Claude Code's own and does nothing: "never call this tool".
    assert offered() - {"DeferredToolPlaceholder"} == {f"mcp__app__{name}" for name in OURS}


def test_codex(make, notes, model):
    pytest.importorskip("codex_cli_bin")
    from assistant_kit.engines.codex import CodexEngine

    converse(make, notes, CodexEngine(provider="fake", config={
        "model": "test-model", "model_providers": {"fake": {"name": "Fake", "base_url": f"{model}/v1", "wire_api": "responses"}}}))
    # `message_user` cannot be turned off; it only works in Codex's Plan mode, which is never used here.
    assert offered() - {"message_user"} == OURS


def test_github_copilot(make, notes, model):
    pytest.importorskip("copilot")
    from assistant_kit.engines.copilot import CopilotEngine

    engine = CopilotEngine(session_options={
        "model": "fake/test-model", "github": {"capi": {"enabled": False}},
        "inference": {"providers": [{"name": "fake", "type": "openai", "wire_api": "completions",
                                     "base_url": f"{model}/v1", "api_key": "x"}],
                      "models": [{"id": "test-model", "provider": "fake"}]}})

    if not engine_installed(engine, make):
        pytest.skip("the Copilot runtime is not downloaded")

    converse(make, notes, engine)
    assert offered() == OURS


def engine_installed(engine, make):
    make(engine)
    return engine._installed()


def test_gemini_over_acp(make, notes, tmp_path):
    """A small ACP agent stands in for `agy` (Google's sign-in is needed even to start it)."""
    import uvicorn
    from fastapi import FastAPI

    from assistant_kit import create_router
    from assistant_kit.engines.gemini import GeminiEngine

    engine = GeminiEngine(program=[sys.executable, str(Path(__file__).with_name("fake_acp_agent.py"))])

    async def main():
        assistant = make(engine)
        app = FastAPI()
        app.include_router(create_router(assistant))
        server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=0, log_level="error"))
        serving = asyncio.create_task(server.serve())

        while not server.started:
            await asyncio.sleep(0.01)

        assistant.local_url = f"http://127.0.0.1:{server.servers[0].sockets[0].getsockname()[1]}/api/assistant"

        try:
            await assistant.activate("gemini")
            assert [m["id"] for m in await engine.models()] == ["gemini-test"]
            conversation, events = await run(assistant, "Add tea")
            assert kinds(events) == ["text", "tool_started", "ui", "tool_finished", "text", "done"]
            assert events[0]["text"] == "terminal: no. "
            assert notes[2] == "Tea"
            assert assistant.store.get(conversation)["session"] == "s1"
            await engine.close()
            _, events = await run(assistant, "Hello again", conversation)  # the agent forgot s1: SessionLost
            assert "remembers through the history" in "".join(e.get("text", "") for e in events)
        finally:
            await assistant.close()
            server.should_exit = True
            await serving

    asyncio.run(asyncio.wait_for(main(), 30))
