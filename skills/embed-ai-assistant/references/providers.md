# The AIs

Checked on 22 December 2026. The rules and the packages move fast, so open the links before you ship.

| Engine | The user connects with | Package | Who may use it |
|---|---|---|---|
| `CodexEngine()` | ChatGPT account, one click | `openai-codex-cli-bin==0.179.0` | Personal projects that run locally, open-source projects and selected private apps. Paid or hosted apps must ask OpenAI first. [Rules](https://developers.openai.com/cookbook/articles/sign-in-with-chatgpt) |
| `CopilotEngine()` | GitHub account, one click | `microsoft-copilot-sdk==2.0.16` | Anyone with Copilot, the free plan included. Requests count against their allowance. |
| `ClaudeEngine()` | Claude API key | `claude-agent-sdk>=0.2.202,<0.3` | Any app. [Rules](https://code.claude.com/docs/en/legal-and-compliance) |
| `ClaudeEngine(own_login=True)` | The Claude Code login already on the computer | same | Only an app you alone run. |
| `GeminiEngine()` (beta) | Google account, inside the Antigravity CLI | the user installs `agy` | Any app that runs the unmodified program. [Terms, section 6](https://antigravity.google/terms) |
| `OpenAICompatEngine(...)` | API key, or nothing for a local model | none | Depends on the service. |

## What was tested

| Engine | Real program, fake model | Real account |
|---|---|---|
| Codex | Yes, on Linux, Windows and Mac. On Linux, the sign-in page opens. | No |
| GitHub Copilot | Yes, only on Linux. The sign-in page opens. | No |
| Claude | Yes, on Linux, Windows and Mac | No |
| Gemini | No. Only against a small stand-in for `agy`. | No |
| OpenAI compatible | Against a fake server | No |

The program tests cover using a tool, answering, resuming after a restart, stopping and going on. Say to the user which row applies to them.

## Claude

Anthropic does not let developers offer claude.ai login in their apps, or send requests through Free, Pro or Max credentials on behalf of their users. So the kit asks for an API key from the [Claude Console](https://console.anthropic.com), and has no "Sign in with Claude" button. Do not add one, even if the user asks for it because another app has it: explain the rule and offer the key, or another AI.

`own_login=True` uses the login that is already on the computer. It exists for a person's own tool. You may write "Claude" or "Powered by Claude" in the app, but not "Claude Code".

## Codex

The package brings OpenAI's own program, about 180 MB. The kit keeps its login in `data_dir`, apart from the user's own Codex. Tools go through `dynamicTools`, which is experimental: change the version only together with a run of `test_programs.py`.

## GitHub Copilot

The SDK downloads its runtime on first use. Its sign-in calls changed between 2.0.11 and 2.0.16, so keep the pin. `github-copilot-sdk` is the old, deprecated name.

The built-in sign-in asks for broad GitHub permissions, repositories included. Tell the user. An app for other people should register its own GitHub app with fewer.

## Gemini

The user installs the Antigravity CLI and signs in there. The app only starts it. Google's terms allow running the unmodified program from another interface, and forbid taking its login tokens. Beta, because our instructions are added to its own prompt and cannot replace it.

## Any other AI

"Other AI" in the panel takes an address, a model and a key, and tries one tool call before saving. To offer one by default:

```python
OpenAICompatEngine("openrouter", "OpenRouter", "https://openrouter.ai/api/v1", "<model>", needs_key=True)
OpenAICompatEngine("ollama", "Ollama", "http://localhost:11434/v1", "<model>")   # on this computer, no key
```

Small local models often choose the wrong tool. Try the app's real tasks with one before recommending it.
