"""
A to-do list with an assistant inside. Everything the assistant needs is in this file:
the tools, what it should know about the app, and the AIs offered.

    pip install -r requirements.txt
    python app.py            # then open http://127.0.0.1:8000
"""

import itertools
import sys
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Literal

import uvicorn
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

HERE = Path(__file__).parent
KIT = HERE.parents[1] / "skills" / "embed-ai-assistant" / "kit"
sys.path.insert(0, str(KIT))  # in your app, `assistant_kit/` sits next to your code

from assistant_kit import Assistant, Toolbox, ToolError, create_router, ui_event  # noqa: E402
from assistant_kit.engines.claude import ClaudeEngine  # noqa: E402
from assistant_kit.engines.codex import CodexEngine  # noqa: E402
from assistant_kit.engines.copilot import CopilotEngine  # noqa: E402
from assistant_kit.engines.gemini import GeminiEngine  # noqa: E402

# ----- the app: it would work the same without an assistant --------------------------------

Priority = Literal["low", "normal", "high"]
ids = itertools.count(1)
tasks: dict[int, dict] = {}


class NewTask(BaseModel):
    title: str
    priority: Priority = "normal"


def create(title: str, priority: Priority = "normal") -> dict:
    task = {"id": next(ids), "title": title.strip(), "priority": priority, "done": False}
    tasks[task["id"]] = task
    return task


for title, priority in [("Send the report to Ana", "high"), ("Buy coffee", "normal"), ("Water the plants", "low")]:
    create(title, priority)

# ----- the assistant's tools: the same actions the page has -----------------------------------

tools = Toolbox()


def existing(task_id: int) -> dict:
    if task_id not in tasks:
        raise ToolError(f"There is no task {task_id}. Call list_tasks to see the ids.")

    return tasks[task_id]


@tools.tool(label="Reading the list")
def list_tasks(only_pending: bool = False) -> list:
    """Every task with its id, title, priority and whether it is done."""
    return [t for t in tasks.values() if not (only_pending and t["done"])]


@tools.tool(label="Adding tasks")
def add_tasks(titles: list[str], priority: Priority = "normal") -> list:
    """Adds one or more tasks with the same priority. Returns them with their new ids."""
    return [create(title, priority) for title in titles]


@tools.tool(label="Updating a task")
def update_task(task_id: int, title: str | None = None, priority: Priority | None = None, done: bool | None = None) -> dict:
    """Changes a task. Send only what changes. Marking it done is `done: true`."""
    changes = {"title": title, "priority": priority, "done": done}
    existing(task_id).update({k: v for k, v in changes.items() if v is not None})
    return tasks[task_id]


def deletion(task_ids: list[int]) -> str:
    titles = [tasks[i]["title"] for i in task_ids if i in tasks]
    return f"Delete {', '.join(f'“{t}”' for t in titles)}? This cannot be undone." if titles else ""


@tools.tool(label="Deleting tasks", confirm=deletion)
def delete_tasks(task_ids: list[int]) -> str:
    """Deletes tasks for ever. The app asks the user to confirm, so do not ask them yourself."""
    for task_id in task_ids:
        existing(task_id)

    for task_id in task_ids:
        del tasks[task_id]

    return f"Deleted {len(task_ids)}."


@tools.tool(label="Showing it to you")
def show_task(task_id: int) -> str:
    """Highlights a task on the user's screen."""
    ui_event("highlight", task_id=existing(task_id)["id"])
    return "The user is looking at it."


assistant = Assistant(
    app_name="Tasks",
    tools=tools,
    data_dir="~/.tasks-example",
    instructions="Tasks is a to-do list. When the user mentions a task by its title, find its id with list_tasks.",
    engines=[CodexEngine(), CopilotEngine(), ClaudeEngine(), GeminiEngine()],
)


@asynccontextmanager
async def lifespan(_app):
    yield
    await assistant.close()


app = FastAPI(lifespan=lifespan)
app.include_router(create_router(assistant))


@app.get("/api/tasks")
def read_tasks():
    return list(tasks.values())


@app.post("/api/tasks", status_code=201)
def post_task(body: NewTask):
    return create(body.title, body.priority)


@app.patch("/api/tasks/{task_id}")
def toggle_task(task_id: int, done: bool):
    if task_id not in tasks:
        raise HTTPException(404)

    tasks[task_id]["done"] = done
    return tasks[task_id]


@app.get("/assistant.js")
def assistant_js():
    return FileResponse(KIT / "web" / "assistant.js", media_type="text/javascript")


app.mount("/", StaticFiles(directory=HERE / "static", html=True))

if __name__ == "__main__":
    uvicorn.run(app, host="127.0.0.1", port=8000)
