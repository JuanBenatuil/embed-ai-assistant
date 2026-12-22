<div align="center">

# Embed AI Assistant

**A Claude skill that puts an AI assistant inside your app.**<br>
It runs on the user's own AI account and acts through your app's own tools.

[![tests](https://github.com/JuanBenatuil/embed-ai-assistant/actions/workflows/tests.yml/badge.svg)](https://github.com/JuanBenatuil/embed-ai-assistant/actions/workflows/tests.yml)
[![license](https://img.shields.io/badge/license-MIT-2f5d50)](LICENSE)
![python](https://img.shields.io/badge/python-3.11%2B-2f5d50)

[Install](#install) · [Try the example](#try-the-example) · [Which AIs](#which-ais) · [Limits](#limits) · [Español](README.es.md)

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/dark.png">
  <img src="assets/light.png" width="820" alt="A to-do app. In its chat, the assistant added two tasks and asks for permission before deleting another.">
</picture>

</div>

You ask Claude to add an assistant to your app. The skill guides it through choosing the tools, and gives it a tested kit for everything else. Your users connect the AI they already have and ask for things in their own words. The assistant does them in the app.

## What you get

- **Real actions.** A tool is a Python function with type hints. The assistant calls the same code as your buttons.
- **The user's own AI.** ChatGPT, GitHub Copilot, Claude, Gemini, a local model, or any API compatible with OpenAI. Users can switch in the middle of a conversation.
- **Permission where it matters.** Mark a tool with `confirm` and your app asks first. The model cannot skip it.
- **A chat that holds up.** Reload the page in the middle of an answer and it goes on. Stop works. Conversations survive a restart.
- **A panel for any page.** One web component, no dependencies and no build step, with your colours, your language and dark mode.

## Install

In Claude Code:

```
/plugin marketplace add JuanBenatuil/embed-ai-assistant
/plugin install embed-ai-assistant@embed-ai-assistant
```

Or copy the skill by hand:

```bash
git clone https://github.com/JuanBenatuil/embed-ai-assistant
mkdir -p ~/.claude/skills
cp -r embed-ai-assistant/skills/embed-ai-assistant ~/.claude/skills/
```

Then open your project and ask:

> Add an AI assistant to this app. It should create, edit and search invoices, and ask me before it sends one.

## Try the example

A small to-do app with five tools, all in [one file](examples/todo-app/app.py).

```bash
git clone https://github.com/JuanBenatuil/embed-ai-assistant
cd embed-ai-assistant/examples/todo-app
pip install -r requirements.txt
python app.py
```

Open http://127.0.0.1:8000, connect an AI and ask for something. The AI programs are large, so the install takes a while.

## How it works

```mermaid
flowchart LR
    U([User]) -->|asks| P["Chat panel<br/>assistant.js"]
    P <-->|live events| K["assistant_kit"]
    K <-->|conversation| AI["The user's own AI"]
    K -->|calls| T["Your tools"]
    T --> A[("Your app")]
    T -.->|ui_event| P
```

This is a whole tool:

```python
@tools.tool(label="Deleting tasks", confirm=lambda task_ids: f"Delete {len(task_ids)} tasks?")
def delete_tasks(task_ids: list[int]) -> str:
    """Deletes tasks for ever. The app asks the user to confirm, so do not ask them yourself."""
    ...
```

The type hints check what the model sends, the docstring tells it when to use the tool, and the label is what the user reads meanwhile.

## Which AIs

| AI | How the user connects | Tested with the real program | Tested with a real account |
|---|---|:---:|:---:|
| Codex | ChatGPT account | ✅ | Not yet |
| GitHub Copilot | GitHub account, free plan included | ✅ | Not yet |
| Claude | API key | ✅ | Not yet |
| Gemini (beta) | Google account, in the Antigravity CLI | Not yet | Not yet |
| Any OpenAI-compatible API | API key, or none for a local model | Simulated server | Not yet |

"Real program" means the provider's own software against a simulated model. It uses a tool, answers, resumes after a restart and stops.

Each provider decides who may use its accounts. Two rules to know before you start:

- **Claude** goes with an API key. Anthropic does not let apps offer sign-in with a Pro or Max plan. For an app that only you use, the Agent SDK can run on your own Claude Code login. [How to turn it on, and what the rule says](skills/embed-ai-assistant/references/providers.md#with-a-pro-or-max-plan-for-your-own-app-only).
- **ChatGPT** plans work for local personal projects, open source and selected private apps. Paid or hosted apps have to ask OpenAI first.

The details and links, checked in December 2026, are in [providers.md](skills/embed-ai-assistant/references/providers.md).

## Limits

- It is made for **apps that run on the user's computer**, for one person or a small team. A public website with many users needs more work, described in [adapting.md](skills/embed-ai-assistant/references/adapting.md).
- The assistant only does what your tools do. Writing good ones is the real work, and [tools.md](skills/embed-ai-assistant/references/tools.md) explains how.
- The kit is for Python and FastAPI. Apps in other languages can run it as a small service beside them.
- Codex and Copilot use experimental APIs, so their versions are pinned.

## What is inside

```
skills/embed-ai-assistant/
├── SKILL.md            the steps Claude follows
├── references/         tools, providers, pitfalls, adapting
└── kit/
    ├── assistant_kit/  the backend: turns, tools, conversations and one engine per AI
    ├── web/            the chat panel
    └── tests/
examples/todo-app/      a complete app to try or copy from
```

After installing the example, run the tests with `pip install pytest` and `python -m pytest skills/embed-ai-assistant/kit/tests`. They need no account and cost nothing.

## License

[MIT](LICENSE). An independent project, not affiliated with OpenAI, GitHub, Anthropic or Google.
