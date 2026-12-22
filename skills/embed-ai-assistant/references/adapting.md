# Adapting the kit

## The backend is not Python

**Default: run the kit as a small service beside the app.** One Python file with the `Toolbox`, whose tools call the app's own HTTP API, and a proxy from `/api/assistant` to it. The app keeps its language and the kit stays as tested. Bind it to `127.0.0.1`. If the app's API needs a login, give the service its own token, limited to what the tools do.

**Port it** only when shipping Python is impossible, such as in an existing Electron or Tauri app. The web component stays the same if you keep this contract:

- `GET /api/assistant` gives the AIs, the active one's status and its models.
- `POST /conversations/{id}/messages` answers with an event stream, and `GET .../stream` joins the running turn.
- `POST .../answer` and `POST .../stop`.
- The events are the ones `turn.py` emits.

Start with `turn.py` and its tests, which hold the difficult behaviour. Claude and Copilot have SDKs for TypeScript, and Codex speaks JSON-RPC with any language.

## The app already has a chat or a design system

Keep `assistant_kit` and replace only `assistant.js`. Read its event handling before you write the new one: reconnecting, questions and Stop are the parts that get lost.

## Several users on one server

The kit has one active AI, one keychain and one list of conversations, by design. For several users:

1. Require the app's login on every route of the assistant.
2. Create one `Assistant` per user, with its own `data_dir`, and close it when idle.
3. Pass the user to the tools and check their permissions inside each one. The model must never choose whose data it touches.
4. Replace `Keychain` with encrypted storage on the server.
5. Offer only AIs with an API key. Sign-in on the server opens the browser on the server, and consumer plans mostly forbid hosted use.
6. Pass the public host in `create_router(..., allowed_hosts=(...))`.
7. Limit usage per user, because each conversation may be a process.

None of this comes tested with the kit. Tell the user it is real work, and that for a public product with one company paying, a direct API integration without agent programs is usually simpler.

## One more provider

If it has an API compatible with OpenAI, use `OpenAICompatEngine`. If not, write a subclass of `Engine` (`engine.py` explains each method) and add it to `test_programs.py`, which runs the same story for all of them:

1. Its own tools are off, and only yours reach the model.
2. It calls a tool and answers with the result.
3. It goes on with the conversation after a restart.
4. Stop works, and the next message too.

Before that, read its terms and answer one question: may a third-party app use this account?
