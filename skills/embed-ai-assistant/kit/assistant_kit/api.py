"""The assistant's HTTP API, for one user on their own computer. Mount it with `app.include_router(...)`."""

import json
from urllib.parse import urlsplit

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import Response, StreamingResponse
from pydantic import BaseModel, Field

from .engine import EngineError
from .service import Assistant
from .turn import Turn

LOCAL_HOSTS = ("127.0.0.1", "localhost", "::1")


class Message(BaseModel):
    text: str = Field(min_length=1, max_length=50_000)
    ui_state: dict | None = None


class Answer(BaseModel):
    id: str
    text: str = Field(min_length=1, max_length=5_000)


class Change(BaseModel):
    title: str | None = Field(None, min_length=1, max_length=120)
    model: str | None = None
    effort: str | None = None


class Key(BaseModel):
    key: str = Field(min_length=1, max_length=500)


class Custom(BaseModel):
    name: str = Field(min_length=1, max_length=60)
    base_url: str = Field(pattern=r"^https?://\S+$", max_length=300)
    model: str = Field(min_length=1, max_length=120)
    key: str = Field("", max_length=500)


class Call(BaseModel):
    name: str
    arguments: dict = {}


def create_router(assistant: Assistant, prefix: str = "/api/assistant",
                  allowed_hosts: tuple[str, ...] = LOCAL_HOSTS) -> APIRouter:
    def guard(request: Request) -> None:
        """
        Any website the user visits can send requests to 127.0.0.1, and this API can act
        on their data. So: only our own host names, and only pages served from them.
        """
        origin = request.headers.get("origin")

        if request.url.hostname not in allowed_hosts or (origin and urlsplit(origin).hostname not in allowed_hosts):
            raise HTTPException(403, "Only the app itself can use the assistant.")

        if not assistant.local_url:
            port = (request.scope.get("server") or ("", 80))[1]
            assistant.local_url = f"http://127.0.0.1:{port}{prefix}"

    router = APIRouter(prefix=prefix, tags=["assistant"], dependencies=[Depends(guard)])

    def found(conversation_id: str) -> dict:
        conversation = assistant.conversation(conversation_id)

        if conversation is None:
            raise HTTPException(404, "No such conversation.")

        return conversation

    def engine(engine_id: str):
        try:
            return assistant.engine(engine_id)
        except KeyError:
            raise HTTPException(404, "No such AI.") from None

    # ----- the AIs --------------------------------------------------------------------

    @router.get("")
    async def overview():
        """The AIs, and the active one's status and models."""
        active = assistant.active
        status = await assistant.status(active.id) if active else {"state": "no_ai", "message": "Connect an AI."}
        models = await active.models() if active and status["state"] == "ready" else []
        return {"app": assistant.app_name, "engines": assistant.engines(), "status": status, "models": models,
                "allow_custom": assistant.allow_custom}

    @router.get("/engines/{engine_id}")
    async def engine_status(engine_id: str):
        engine(engine_id)
        return await assistant.status(engine_id)

    @router.post("/engines/{engine_id}/sign-in", status_code=202)
    async def sign_in(engine_id: str):
        await _shown(engine(engine_id).sign_in())

    @router.put("/engines/{engine_id}/key", status_code=204)
    async def set_key(engine_id: str, body: Key):
        if engine(engine_id).connect_with != "key":
            raise HTTPException(422, "This AI does not use a key.")

        try:
            assistant.keychain.set(engine_id, body.key.strip())
        except EngineError as error:
            raise HTTPException(422, str(error)) from error

        await engine(engine_id).close()

    @router.post("/engines/{engine_id}/activate", status_code=204)
    async def activate(engine_id: str):
        engine(engine_id)
        await _shown(assistant.activate(engine_id))

    @router.post("/engines/{engine_id}/sign-out", status_code=204)
    async def sign_out(engine_id: str):
        engine(engine_id)
        await _shown(assistant.sign_out(engine_id))

    @router.post("/custom", status_code=201)
    async def add_custom(body: Custom):
        """Tries the API with one tool before saving it: a model that cannot use tools is no use here."""
        from .engines.openai_compat import probe

        if not assistant.allow_custom:
            raise HTTPException(404, "Other AIs are off.")

        await _shown(probe(body.base_url, body.model, body.key.strip()))

        try:
            return {"id": assistant.save_custom(body.name, body.base_url, body.model, body.key.strip())}
        except EngineError as error:
            raise HTTPException(422, str(error)) from error

    @router.delete("/custom/{engine_id}", status_code=204)
    async def remove_custom(engine_id: str):
        engine(engine_id)

        try:
            await _shown(assistant.remove_custom(engine_id))
        except KeyError:
            raise HTTPException(404, "No such AI.") from None

    # ----- the conversations ------------------------------------------------------------

    @router.get("/conversations")
    def conversations():
        return assistant.store.all()

    @router.post("/conversations", status_code=201)
    def new_conversation():
        return assistant.conversation(assistant.store.create()["id"])

    @router.get("/conversations/{conversation_id}")
    async def conversation(conversation_id: str):
        return found(conversation_id)

    @router.patch("/conversations/{conversation_id}", status_code=204)
    def change(conversation_id: str, body: Change):
        found(conversation_id)
        changes = body.model_dump(exclude_unset=True)

        if changes.get("title", "") is None:
            raise HTTPException(422, "The title cannot be empty.")

        if changes:
            assistant.store.update(conversation_id, **changes)

    @router.delete("/conversations/{conversation_id}", status_code=204)
    async def delete(conversation_id: str):
        found(conversation_id)
        await assistant.delete(conversation_id)

    @router.post("/conversations/{conversation_id}/messages")
    async def send(conversation_id: str, body: Message):
        found(conversation_id)
        return _stream(await _shown(assistant.send(conversation_id, body.text, body.ui_state)))

    @router.get("/conversations/{conversation_id}/stream")
    async def follow(conversation_id: str):
        """The running turn from its first event, for a page that reloaded. 204 if none is running."""
        turn = assistant.turn(conversation_id)
        return _stream(turn) if turn else Response(status_code=204)

    @router.post("/conversations/{conversation_id}/answer", status_code=204)
    async def answer(conversation_id: str, body: Answer):
        turn = assistant.turn(conversation_id)

        if turn is None or not turn.answer(body.id, body.text):
            raise HTTPException(404, "That question is no longer waiting for an answer.")

    @router.post("/conversations/{conversation_id}/stop", status_code=204)
    async def stop(conversation_id: str):
        await assistant.stop(conversation_id)

    # ----- the bridge (mcp_bridge.py) -----------------------------------------------------

    @router.get("/bridge/{token}")
    async def bridge_tools(token: str):
        if not assistant.bridged(token)[0]:
            raise HTTPException(404)

        return assistant.tools.specs()

    @router.post("/bridge/{token}")
    async def bridge_call(token: str, body: Call):
        known, turn = assistant.bridged(token)

        if not known:
            raise HTTPException(404)

        if turn is None:
            return {"text": "Not run: no answer is in progress.", "error": True}

        text, is_error = await turn.call(body.name, body.arguments)
        return {"text": text, "error": is_error}

    return router


async def _shown(work):
    """Runs it, turning an EngineError into an HTTP error the page can show."""
    try:
        return await work
    except EngineError as error:
        raise HTTPException(409 if error.code in ("busy", "no_ai") else 422, str(error)) from error


def _stream(turn: Turn) -> StreamingResponse:
    async def body():
        async for event in turn.follow():
            # A silent minute is normal; a comment now and then keeps proxies from closing the stream.
            yield f"data: {json.dumps(event, ensure_ascii=False, default=str)}\n\n" if event else ": keep-alive\n\n"

    # no-transform: a compressing proxy would hold the events back.
    return StreamingResponse(body(), media_type="text/event-stream", headers={"Cache-Control": "no-cache, no-transform"})
