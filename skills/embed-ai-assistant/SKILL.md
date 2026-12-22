---
name: embed-ai-assistant
description: Use when someone wants an AI assistant, copilot, agent or chat inside their own app that acts on the app's data, or wants users to connect their own AI account (ChatGPT/Codex, GitHub Copilot, Claude, Gemini, OpenRouter, Ollama) to an app. Also for giving an existing app tools an AI can call, supporting several AI providers in one chat, or fixing an embedded agent that loses its session, ignores Stop, leaks built-in tools or fails to sign in.
---

# Embed an AI assistant in an app

The user's own AI account provides the intelligence. The app provides the actions. This skill joins them with a tested kit in `kit/`, so the work left is the part nobody can do in advance: choosing and writing the app's tools.

**Core rule:** the assistant can do exactly what its tools do. It is as capable as the tools you write, and no more.

## 1. Settle two things first

Work these out from the repository and the conversation. Ask only what you cannot find.

**Who will use the app?** It decides which accounts are allowed.

| The app | What to do |
|---|---|
| Runs on the user's computer, for them or a small team | Use the kit as it is. |
| Web server with several users, or a public or paid product | Do not mount the kit as it is: it has one active AI and one list of conversations for everybody. Read `references/adapting.md`. |

**Which AIs?** Read `references/providers.md` before promising any of them. It has each provider's rules, setup and what was tested. The rules change, so open the linked page again if the date in that file is more than a month old. One rule catches almost everybody: an app may not offer "Sign in with Claude" with a Pro or Max plan. Claude goes with an API key.

## 2. List what the app can do

Go through the routes, services, forms and menus. Write down each action a user can take, what it reads, what it changes and whether it can be undone. Show the user the list of tools you will build in a few lines, with the ones that will ask for confirmation. Go on unless they object.

## 3. Copy the kit

Copy `kit/assistant_kit/` next to the backend's code and `kit/web/assistant.js` to the static files. Copy `kit/tests/` too if the project has Python tests (they need `pytest` and `uvicorn`). Add `kit/requirements.txt` to the dependencies, and only the AI packages you will offer.

The kit needs Python 3.11 or later and FastAPI. For any other backend, see `references/adapting.md`.

## 4. Write the tools

Read `references/tools.md` first. A tool is a function that calls the same code as the button in the page:

```python
from assistant_kit import Assistant, Toolbox, ToolError, create_router, ui_event
from assistant_kit.engines.codex import CodexEngine
from assistant_kit.engines.copilot import CopilotEngine

tools = Toolbox()

@tools.tool(label="Adding tasks")                  # what the user reads while it runs
def add_tasks(titles: list[str], priority: Literal["low", "normal", "high"] = "normal") -> list:
    """Adds one or more tasks with the same priority. Returns them with their new ids."""
    return [task_service.create(title, priority) for title in titles]

@tools.tool(label="Deleting a task", confirm=lambda task_id: f"Delete task {task_id}? This cannot be undone.")
def delete_task(task_id: int) -> str:
    """Deletes a task. The app asks the user to confirm, so do not ask them yourself."""
    if not task_service.exists(task_id):
        raise ToolError(f"There is no task {task_id}. Call list_tasks to see the ids.")
    task_service.delete(task_id)
    return "Deleted."
```

Type hints become the schema and check the arguments. The docstring is what the model reads. `ToolError` is a message the model can act on. `confirm` is enforced by the app, whatever the model decides. `ask_user` is included.

## 5. Connect it

```python
assistant = Assistant(
    app_name="Tasks",
    tools=tools,
    data_dir="~/.tasks",                           # not in the repo, not in a synced folder
    instructions="What the app is for, its vocabulary and its rules. Not how to call the tools.",
    engines=[CodexEngine(), CopilotEngine()],
)
app.include_router(create_router(assistant))       # and `await assistant.close()` on shutdown
```

```html
<script type="module" src="/assistant.js"></script>
<ai-assistant></ai-assistant>
<script type="module">
  const assistant = document.querySelector("ai-assistant");
  assistant.uiState = () => ({ page: "tasks", selected: currentId });   // so "delete this one" works
  assistant.addEventListener("tool", reload);                           // the page follows what the AI does
  assistant.addEventListener("ui", ({ detail }) => { /* ui_event(...) from a tool */ });
</script>
```

Set `--ai-accent`, `--ai-bg`, `--ai-text`, `--ai-muted` and `--ai-line` to the app's own colours, and `assistant.texts` to its language. Add `assistant.ask("Fix this: ...")` to buttons where the user would otherwise copy an error into the chat.

If the frontend runs on another port in development, proxy `/api` to the backend. The API refuses hosts that are not this computer.

## 6. Test, in this order

1. **Tools.** Call each one through `Toolbox.parse` and `Toolbox.run`, with a wrong id and a wrong type too.
2. **The chat without any AI.** Make an `Engine` subclass whose `answer` calls `turn.text(...)` and `turn.call(...)` (see `Scripted` in `kit/tests/test_core.py`). In a browser, check streaming, a confirmation, a reload in the middle of an answer, Stop and an error.
3. **The providers' programs.** `pytest kit/tests/test_programs.py` runs the installed ones against a fake model, with no account.
4. **A real account.** Only the user can sign in. Give them one realistic request that uses several tools, and say plainly that this part is untested until they do.

## 7. Before you call it done

- [ ] The page and the tools change data through the same code.
- [ ] Every action that destroys something, costs money or leaves the app has `confirm`.
- [ ] The page refreshes after a tool, and unsaved edits are not overwritten.
- [ ] `data_dir` is out of the repository. No key is in a file, a log or the page.
- [ ] The server runs with one worker and, on Windows, without `--reload`.
- [ ] The user knows which providers were tried with a real account and which were not.

## References

- `references/tools.md`: how to design tools a model uses well.
- `references/providers.md`: rules, setup and status of each AI.
- `references/pitfalls.md`: symptoms and causes. Open it when something fails, and before you package the app.
- `references/adapting.md`: other backends, several users, public apps, another provider.
