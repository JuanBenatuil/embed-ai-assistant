# Pitfalls

The kit already handles the ones marked with ✓. They are here so that you do not undo them, and for whoever ports the kit.

## It does not start or connect

| Symptom | Cause | What to do |
|---|---|---|
| `NotImplementedError` with no text, on Windows | `uvicorn --reload` uses an event loop that cannot start programs | Run without `--reload`. ✓ The kit says so in the error. |
| Usage is billed to an API key although the user has a plan | An environment variable with a key wins over the login | ✓ Claude, Codex and Copilot start without the keys in the environment. |
| The status says connected and every message fails | The login was revoked, but the file is still there | ✓ The error is marked `auth` and the chat shows a button to connect. |
| Certificate errors at a company or university | The network inspects HTTPS with its own certificate | Pass `SSL_CERT_FILE` or `NODE_EXTRA_CA_CERTS` to the program. Never turn verification off. |
| The list of models is empty | Some plans offer only automatic choice | ✓ Shown as "Auto". |

## The conversation breaks

| Symptom | Cause | What to do |
|---|---|---|
| Reloading the page kills the answer | The turn lived inside the HTTP request | ✓ It runs in its own task. The page joins again and gets every event from the start. |
| The AI forgets everything after a restart | The session was saved at the end, or is filed by working folder | ✓ Saved as soon as it exists. Each conversation has its own folder. |
| "No conversation found" when resuming | The provider deleted the session | ✓ Starts again with the history as text. The same happens when the user changes AI. |
| Text arrives all at once | A proxy compresses or buffers the stream | ✓ `no-transform` and keep-alive. Check the development proxy too. |
| Stop does nothing | The AI is waiting for a tool or a question | ✓ Open questions are closed, the AI is asked to stop, and it is cut off after 5 seconds. |
| After Stop, the next message fails | A tool call was left without an answer in the history | ✓ Every call gets an answer, even "not run". |
| Lost events or two active AIs | Several server workers | Run one worker. The turns live in memory. |
| Broken accents on Windows | Pipes opened with the system encoding | ✓ UTF-8 everywhere. |

## The AI does what it should not

| Symptom | Cause | What to do |
|---|---|---|
| It reads files, runs commands or starts sub-agents | Agent programs bring their own tools, and new versions add more | ✓ Turned off by name. `test_programs.py` fails if a new one appears, so run it after each update. |
| It picks up instructions or tools from the user's own setup | The program loads the user's personal configuration | ✓ Isolated configuration. |
| It says it did something and did not | It answered instead of calling the tool | Keep the rule in the prompt, and let the chat show which tools ran. |
| Another website uses the assistant | Any page can send requests to `127.0.0.1` | ✓ The API checks Host and Origin. Do not open it with CORS `*`. |

## Packaging as a desktop app

- In a frozen app (PyInstaller, Nuitka) `sys.executable` is the app and not Python. The Gemini bridge starts `mcp_bridge.py` with it. Ship a small Python for the bridge or give the app a hidden argument that runs it.
- Include the packages' data files, because the providers' programs travel inside them.
- Put `data_dir` in the user's data folder. OneDrive and iCloud corrupt databases and lock files. Python from the Microsoft Store redirects `AppData`, so check where the files really land.
- On Mac, programs you bundle must be signed and notarized with the app.
- Close the assistant when the app closes, or the AI's processes stay alive.
