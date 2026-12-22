/**
 * <ai-assistant api="/api/assistant"></ai-assistant>
 *
 * The chat, with no build step and no dependencies. It works in any page or framework.
 *
 *   el.uiState = () => ({ page: "tasks", selected: 3 })   what the user is looking at, sent with each message
 *   el.addEventListener("ui", e => ...)                   a tool called ui_event(name, **data): e.detail = {name, data}
 *   el.addEventListener("tool", e => ...)                 a tool finished: reload what it may have changed
 *   el.ask("Fix this problem: ...")                       opens the chat and sends a message, for your own buttons
 *
 * Colours come from CSS variables on the element: --ai-accent, --ai-bg, --ai-text, --ai-muted, --ai-line, --ai-soft.
 * Texts: el.texts = { placeholder: "Escribe un mensaje", ... } (see TEXTS).
 */

const TEXTS = {
  title: "Assistant", open: "Open the assistant", close: "Close", send: "Send", stop: "Stop", placeholder: "Ask for anything",
  empty: "Ask a question, or say what you want done.", new: "New conversation", history: "Conversations", connect: "Connect an AI",
  settings: "Change AI", back: "Back", use: "Use", inUse: "In use", signIn: "Sign in", signOut: "Sign out", remove: "Remove",
  saveKey: "Save key", key: "API key", other: "Other AI", otherHint: "Any API compatible with OpenAI, or a model on this computer.",
  name: "Name", url: "Address, e.g. http://localhost:11434/v1", model: "Model", keyOptional: "API key (if it needs one)", test: "Test and add",
  checking: "Checking…", check: "Check again", page: "Open page", stopped: "Stopped.", resume: "The last answer was cut short.", resumeButton: "Continue",
  resumeMessage: "Continue where you left off.", typeAnswer: "Or type an answer", auto: "Default", effort: "Effort", delete: "Delete", none: "No conversations yet.",
};

const CSS = `
:host { --a: var(--ai-accent, #2f5d50); --b: var(--ai-bg, #fff); --t: var(--ai-text, #1d2321); --m: var(--ai-muted, #5d6864);
  --l: var(--ai-line, #dde3e0); --s: var(--ai-soft, #f1f4f2); --on: var(--ai-on-accent, #fff); --bad: var(--ai-danger, #a8322a);
  position: fixed; right: 20px; bottom: 20px; z-index: 1000; font: 14px/1.5 var(--ai-font, system-ui, sans-serif); color: var(--t); }
@media (prefers-color-scheme: dark) { :host(:not([theme=light])) { --a: var(--ai-accent, #8fc7b5); --b: var(--ai-bg, #1b201e);
  --t: var(--ai-text, #e7ecea); --m: var(--ai-muted, #9daaa5); --l: var(--ai-line, #343c39); --s: var(--ai-soft, #262d2a);
  --on: var(--ai-on-accent, #10201b); --bad: var(--ai-danger, #f0948c); } }
* { box-sizing: border-box; } [hidden] { display: none !important; }
button, input, textarea, select { font: inherit; color: inherit; }
button { cursor: pointer; border: 1px solid var(--l); background: var(--b); border-radius: 8px; padding: 6px 12px; min-height: 32px; }
button:hover { background: var(--s); } button:disabled { opacity: .5; cursor: default; }
button.main { background: var(--a); border-color: var(--a); color: var(--on); }
button.main:hover { filter: brightness(1.08); }
button.plain { border-color: transparent; background: none; padding: 6px; min-width: 32px; } button.plain:hover { background: var(--s); }
:focus-visible { outline: 2px solid var(--a); outline-offset: 2px; }
input, textarea, select { background: var(--b); border: 1px solid var(--l); border-radius: 8px; padding: 7px 10px; width: 100%; }
svg { width: 18px; height: 18px; fill: none; stroke: currentColor; stroke-width: 1.8; stroke-linecap: round; stroke-linejoin: round; display: block; }
.bubble { width: 52px; height: 52px; border-radius: 50%; padding: 0; display: grid; place-items: center; box-shadow: 0 4px 16px #0003; }
.bubble svg { width: 24px; height: 24px; }
.panel { width: min(400px, calc(100vw - 24px)); height: min(640px, calc(100dvh - 40px)); background: var(--b); border: 1px solid var(--l);
  border-radius: 14px; box-shadow: 0 12px 40px #0003; display: flex; flex-direction: column; overflow: hidden; }
header { display: flex; align-items: center; gap: 2px; padding: 8px 8px 8px 16px; border-bottom: 1px solid var(--l); }
header div { flex: 1; min-width: 0; } header strong { display: block; line-height: 1.3; }
header small { color: var(--m); display: block; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
main { flex: 1; overflow-y: auto; padding: 16px; display: flex; flex-direction: column; gap: 12px; overscroll-behavior: contain; }
main > * { flex-shrink: 0; }
.empty { margin: auto; text-align: center; color: var(--m); max-width: 26ch; }
.user { align-self: flex-end; max-width: 85%; background: var(--s); padding: 8px 12px; border-radius: 12px 12px 3px 12px; white-space: pre-wrap; overflow-wrap: anywhere; }
.text { overflow-wrap: anywhere; } .text > :first-child { margin-top: 0; } .text > :last-child { margin-bottom: 0; }
.text p, .text ul, .text ol, .text pre { margin: 0 0 8px; } .text ul, .text ol { padding-left: 20px; }
.text code { background: var(--s); padding: 1px 4px; border-radius: 4px; font-size: .92em; }
.text pre { background: var(--s); padding: 10px; border-radius: 8px; overflow-x: auto; } .text pre code { padding: 0; background: none; }
.tool { color: var(--m); display: flex; align-items: center; gap: 8px; font-size: 13px; }
.tool svg { width: 14px; height: 14px; } .tool.failed { color: var(--bad); }
.tool.running::before { content: ""; width: 12px; height: 12px; margin: 1px; border-radius: 50%; border: 2px solid var(--l); border-top-color: var(--a); animation: spin .8s linear infinite; }
@keyframes spin { to { transform: rotate(1turn); } }
.ask { border: 1px solid var(--a); border-radius: 12px; padding: 12px; display: grid; gap: 10px; } .ask p { margin: 0; overflow-wrap: anywhere; }
.row { display: flex; flex-wrap: wrap; gap: 8px; align-items: center; } .row > input { flex: 1; min-width: 0; }
.answered { color: var(--m); } .note { color: var(--m); font-size: 13px; }
.error { color: var(--bad); overflow-wrap: anywhere; } .error button { color: var(--t); margin-top: 6px; }
.typing { display: flex; gap: 4px; } .typing i { width: 6px; height: 6px; border-radius: 50%; background: var(--m); animation: blink 1.2s infinite; }
.typing i:nth-child(2) { animation-delay: .2s; } .typing i:nth-child(3) { animation-delay: .4s; }
@keyframes blink { 0%, 80%, 100% { opacity: .25; } 40% { opacity: 1; } }
footer { padding: 10px 12px 12px; border-top: 1px solid var(--l); display: grid; gap: 8px; }
textarea { resize: none; max-height: 140px; display: block; } .pick { display: flex; gap: 6px; align-items: center; } .pick select { width: auto; max-width: 45%; border: 0; padding: 4px; color: var(--m); }
.pick span { flex: 1; }
.card { border: 1px solid var(--l); border-radius: 12px; padding: 12px; display: grid; gap: 8px; } .card h3 { margin: 0; font-size: 14px; display: flex; gap: 8px; align-items: center; }
.card p { margin: 0; color: var(--m); font-size: 13px; overflow-wrap: anywhere; } .tag { font-size: 12px; font-weight: 500; color: var(--a); border: 1px solid; border-radius: 99px; padding: 0 8px; }
.card.on { border-color: var(--a); } .code { font: 600 20px/1.2 ui-monospace, monospace; letter-spacing: .08em; user-select: all; }
.item { display: flex; gap: 4px; } .item > :first-child { flex: 1; text-align: left; border-color: transparent; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
@media (prefers-reduced-motion: reduce) { * { animation-duration: 3s !important; } }
@media (max-width: 480px) { :host { right: 12px; bottom: 12px; } .panel { height: calc(100dvh - 24px); } }
`;

const ICONS = {
  chat: "M4 5h16v11H9l-5 4z", close: "M6 6l12 12M18 6L6 18", plus: "M12 5v14M5 12h14", list: "M5 7h14M5 12h14M5 17h9",
  gear: "M4 7h10M18 7h2M4 17h2M10 17h10M16 5v4M8 15v4", back: "M14 6l-6 6 6 6", up: "M12 19V5M6 11l6-6 6 6", square: "M7 7h10v10H7z", check: "M5 12l5 5 9-10", cross: "M7 7l10 10M17 7L7 17",
};

/** h("button.main", {onclick}, "text", node): text always goes in as text, never as HTML. */
function h(tag, props = {}, ...children) {
  const [name, ...classes] = tag.split(".");
  const node = document.createElement(name);
  if (classes.length) node.className = classes.join(" ");
  for (const [key, value] of Object.entries(props)) key in node ? (node[key] = value) : node.setAttribute(key, value);
  node.append(...children.filter((c) => c != null && c !== false));
  return node;
}

function icon(name) {
  const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  const path = document.createElementNS("http://www.w3.org/2000/svg", "path");
  svg.setAttribute("viewBox", "0 0 24 24");
  svg.setAttribute("aria-hidden", "true");
  path.setAttribute("d", ICONS[name]);
  svg.append(path);
  return svg;
}

/** The Markdown a chat needs, built as nodes: what the AI writes can never become HTML. */
function markdown(text) {
  const out = document.createDocumentFragment();
  const inline = (line, into) => {
    for (const part of line.split(/(`[^`]+`|\*\*[^*]+\*\*|\[[^\]]+\]\(https?:\/\/[^\s)]+\))/)) {
      const link = part.match(/^\[([^\]]+)\]\((https?:\/\/[^\s)]+)\)$/);
      if (link) into.append(h("a", { href: link[2], target: "_blank", rel: "noreferrer", style: "color:inherit" }, link[1]));
      else if (/^`[^`]+`$/.test(part)) into.append(h("code", {}, part.slice(1, -1)));
      else if (/^\*\*[^*]+\*\*$/.test(part)) into.append(h("strong", {}, part.slice(2, -2)));
      else into.append(part);
    }
    return into;
  };
  text.split(/(```[\s\S]*?(?:```|$))/).forEach((block) => {
    if (block.startsWith("```")) return out.append(h("pre", {}, h("code", {}, block.replace(/^```\w*\n?|```$/g, ""))));
    let list = null;
    let paragraph = null;
    for (const line of block.split("\n")) {
      const item = line.match(/^\s*(?:([-*])|\d+[.)])\s+(.*)/);
      if (item) {
        const kind = item[1] ? "UL" : "OL";
        if (list?.nodeName !== kind) out.append((list = h(kind.toLowerCase())));
        list.append(inline(item[2], h("li")));
        paragraph = null;
      } else if (!line.trim()) list = paragraph = null;
      else if (/^#{1,6}\s/.test(line)) out.append(h("p", {}, h("strong", {}, line.replace(/^#+\s*/, "")))), (list = paragraph = null);
      else {
        if (paragraph) paragraph.append(h("br"));
        else out.append((paragraph = h("p")));
        inline(line, paragraph);
        list = null;
      }
    }
  });
  return out;
}

class AiAssistant extends HTMLElement {
  uiState = () => null;
  #texts = TEXTS;
  #info = null;
  #conversation = null;
  #view = "chat";
  #reader = 0; // the stream that may draw: opening another conversation makes the old one stop drawing
  #busy = false;
  #polling = 0;

  set texts(value) {
    this.#texts = { ...TEXTS, ...value };
    if (this.shadowRoot) this.#build();
  }

  connectedCallback() {
    if (this.shadowRoot) return;
    this.attachShadow({ mode: "open" });
    this.#build();
    if (this.#stored("open")) this.open();
  }

  disconnectedCallback() {
    this.#polling++;
  }

  // ----- talking to the app -----------------------------------------------------------

  get #api() {
    return this.getAttribute("api") || "/api/assistant";
  }

  #stored(key, value) {
    const name = `ai-assistant:${this.#api}:${key}`;
    try {
      if (value === undefined) return localStorage.getItem(name);
      value ? localStorage.setItem(name, value) : localStorage.removeItem(name);
    } catch {
      return null; // private windows may refuse storage: the chat works without it
    }
  }

  async #call(method, path, body) {
    const response = await fetch(this.#api + path, {
      method, headers: body ? { "Content-Type": "application/json" } : {}, body: body && JSON.stringify(body),
    }).catch(() => { throw new Error("The app does not answer. Is it running?"); });
    if (!response.ok) {
      const detail = (await response.json().catch(() => ({}))).detail;
      throw new Error(typeof detail === "string" ? detail : detail?.[0]?.msg || `Error ${response.status}`);
    }
    return response;
  }

  async #get(path) {
    return (await this.#call("GET", path)).json();
  }

  // ----- the frame --------------------------------------------------------------------

  #build() {
    const t = this.#texts;
    const tool = (name, label, onclick) => h("button.plain", { title: label, "aria-label": label, onclick }, icon(name));
    this.bubble = h("button.main.bubble", { "aria-label": t.open, title: t.open, onclick: () => this.open() }, icon("chat"));
    this.sub = h("small");
    this.main = h("main", { "aria-live": "polite", tabIndex: 0 });
    this.input = h("textarea", { rows: 1, placeholder: t.placeholder, "aria-label": t.placeholder,
      oninput: () => this.#grow(), onkeydown: (e) => {
        if (e.key === "Enter" && !e.shiftKey && !e.isComposing) e.preventDefault(), this.#submit();
      } });
    this.model = h("select", { "aria-label": t.model, onchange: () => this.#pick({ model: this.model.value || null, effort: null }) });
    this.effort = h("select", { "aria-label": t.effort, onchange: () => this.#pick({ effort: this.effort.value || null }) });
    this.go = h("button.main", { onclick: () => (this.#busy ? this.#stop() : this.#submit()) });
    this.backButton = tool("back", t.back, () => this.#show("chat"));
    this.footer = h("footer", {}, this.input, h("div.pick", {}, this.model, this.effort, h("span"), this.go));
    this.panel = h("section.panel", { hidden: true, role: "dialog", "aria-label": t.title, onkeydown: (e) => e.key === "Escape" && this.close() },
      h("header", {}, this.backButton, h("div", {}, h("strong", {}, t.title), this.sub),
        tool("plus", t.new, () => this.#new()), tool("list", t.history, () => this.#show("history")),
        tool("gear", t.settings, () => this.#show("connect")), tool("close", t.close, () => this.close())),
      this.main, this.footer);
    this.shadowRoot.replaceChildren(h("style", {}, CSS), this.bubble, this.panel);
    this.#setBusy(false);
  }

  async open() {
    this.bubble.hidden = true;
    this.panel.hidden = false;
    this.#stored("open", "1");
    try {
      await this.#refresh();
      if (!this.#conversation) await this.#load(this.#stored("conversation"));
      this.#show(this.#info.status.state === "ready" ? "chat" : "connect");
    } catch (error) {
      this.main.replaceChildren(h("p.error", {}, error.message));
    }
    this.input.focus();
  }

  close() {
    this.panel.hidden = true;
    this.bubble.hidden = false;
    this.#polling++;
    this.#stored("open", "");
    this.bubble.focus();
  }

  async ask(text) {
    if (this.panel.hidden) await this.open();
    if (this.#view === "chat" && !this.#busy) await this.#send(text);
  }

  async #refresh() {
    this.#info = await this.#get("");
    const active = this.#info.engines.find((e) => e.active);
    this.sub.textContent = active ? active.name : this.#texts.connect;
  }

  #show(view) {
    this.#view = view;
    this.#polling++;
    this.backButton.hidden = view === "chat" || this.#info?.status.state !== "ready";
    this.footer.hidden = view !== "chat";
    if (view === "chat") this.#draw();
    if (view === "connect") this.#connect();
    if (view === "history") this.#history();
  }

  // ----- the conversation ---------------------------------------------------------------

  async #load(id) {
    let conversation = id && (await this.#get(`/conversations/${id}`).catch(() => null));
    if (!conversation) conversation = await (await this.#call("POST", "/conversations")).json();
    this.#conversation = conversation;
    this.#stored("conversation", conversation.id);
    this.#reader++;
    this.#setBusy(conversation.busy);
    if (conversation.busy) this.#read(await this.#call("GET", `/conversations/${conversation.id}/stream`));
  }

  async #new() {
    if (this.#conversation?.events.length) await this.#load();
    if (this.#info?.status.state === "ready") this.#show("chat");
    this.input.focus();
  }

  #draw() {
    const { events, interrupted, model, effort } = this.#conversation;
    this.main.replaceChildren();
    this.running = {};
    this.live = null;
    if (!events.length) this.main.append(h("p.empty", {}, this.#texts.empty));
    events.forEach((event) => this.#add(event));
    if (interrupted) this.main.append(h("div.note.row", {}, this.#texts.resume,
      h("button", { onclick: () => this.#send(this.#texts.resumeMessage) }, this.#texts.resumeButton)));
    const models = this.#info.models;
    const chosen = models.find((m) => m.id === model) || models[0];
    const option = (value, label, on) => h("option", { value, selected: on }, label);
    this.model.hidden = models.length < 2;
    this.model.replaceChildren(...models.map((m) => option(m.id, m.label, m === chosen)));
    this.effort.hidden = !chosen?.efforts.length;
    this.effort.replaceChildren(option("", `${this.#texts.effort}: ${this.#texts.auto}`, !effort),
      ...(chosen?.efforts || []).map((e) => option(e, `${this.#texts.effort}: ${e}`, e === effort)));
    this.#setBusy(this.#busy);
    this.main.scrollTop = this.main.scrollHeight;
  }

  async #pick(change) {
    await this.#call("PATCH", `/conversations/${this.#conversation.id}`, change).catch((e) => this.#problem(e));
    Object.assign(this.#conversation, change);
    this.#draw();
  }

  #submit() {
    const text = this.input.value.trim();
    if (!text || this.#busy) return;
    this.input.value = "";
    this.#grow();
    this.#send(text);
  }

  async #send(text) {
    const conversation = this.#conversation;
    conversation.interrupted = false;
    conversation.events.push({ type: "user", text });
    this.#setBusy(true);
    this.#draw();
    try {
      let state = null;
      try { state = await this.uiState(); } catch { /* the message matters more than its context */ }
      this.#read(await this.#call("POST", `/conversations/${conversation.id}/messages`, { text, ui_state: state }));
    } catch (error) {
      this.#setBusy(false);
      this.#problem(error);
    }
  }

  async #read(response) {
    const mine = ++this.#reader;
    const conversation = this.#conversation;
    let finished = response.status === 204;
    try {
      if (!finished) {
        const reader = response.body.pipeThrough(new TextDecoderStream()).getReader();
        let buffer = "";
        for (;;) {
          const { value, done } = await reader.read();
          if (done || mine !== this.#reader) break;
          const parts = (buffer + value).split("\n\n");
          buffer = parts.pop();
          for (const part of parts) {
            if (!part.startsWith("data: ")) continue;
            const event = JSON.parse(part.slice(6));
            finished ||= event.type === "done";
            this.#event(event, conversation);
          }
        }
      }
    } catch { /* the connection dropped: the answer goes on in the app, so load it again below */ }
    if (mine !== this.#reader) return;
    if (finished) return this.#setBusy(false);
    await new Promise((resolve) => setTimeout(resolve, 1000));
    if (mine === this.#reader) await this.#load(conversation.id).then(() => this.#view === "chat" && this.#draw()).catch(() => this.#setBusy(false));
  }

  #event(event, conversation) {
    if (event.type === "ui") return this.dispatchEvent(new CustomEvent("ui", { detail: { name: event.name, data: event.data } }));
    if (event.type === "tool_finished") this.dispatchEvent(new CustomEvent("tool", { detail: { name: event.name, error: event.error } }));
    const last = conversation.events.at(-1);
    if (event.type === "text" && last?.type === "text") last.text += event.text;
    else conversation.events.push({ ...event });
    if (this.#view !== "chat") return;
    const atEnd = this.main.scrollHeight - this.main.scrollTop - this.main.clientHeight < 60;
    if (event.type === "text" && last?.type === "text" && this.live) this.live.replaceChildren(markdown(last.text));
    else this.#add(event);
    if (atEnd) this.main.scrollTop = this.main.scrollHeight;
  }

  #add(event) {
    const t = this.#texts;
    const put = (node) => (this.typing?.isConnected ? this.typing.before(node) : this.main.append(node), node);
    if (event.type !== "text") this.live = null;
    if (event.type === "user") put(h("div.user", {}, event.text));
    if (event.type === "text") this.live = put(h("div.text", {}, markdown(event.text)));
    if (event.type === "tool_started") this.running[event.id] = put(h("div.tool.running", {}, event.label));
    if (event.type === "tool_finished" && this.running[event.id]) {
      const line = this.running[event.id];
      line.className = event.error ? "tool failed" : "tool";
      line.prepend(icon(event.error ? "cross" : "check"));
    }
    if (event.type === "ask_user") this.running[event.id] = put(this.#question(event));
    if (event.type === "user_answer") this.running[event.id]?.querySelector(".row, .answered")?.replaceWith(h("div.answered", {}, event.text));
    if (event.type === "stopped") put(h("div.note", {}, t.stopped));
    if (event.type === "error") put(h("div.error", { role: "alert" }, event.message,
      event.code === "auth" && h("div", {}, h("button", { onclick: () => this.#show("connect") }, t.connect))));
    if (event.type === "done" || event.type === "stopped") {
      this.main.querySelectorAll(".tool.running").forEach((line) => (line.className = "tool"));
      this.main.querySelectorAll(".ask .row").forEach((row) => row.remove());
    }
  }

  #question(event) {
    const answer = (text) => text.trim() && this.#call("POST", `/conversations/${this.#conversation.id}/answer`, { id: event.id, text: text.trim() })
      .catch((e) => this.#problem(e));
    const typed = h("input", { placeholder: this.#texts.typeAnswer, "aria-label": this.#texts.typeAnswer,
      onkeydown: (e) => e.key === "Enter" && !e.isComposing && answer(typed.value) });
    const buttons = event.options.map((o, i) => h(event.confirm && i === 0 ? "button.main" : "button", { onclick: () => answer(o) }, o));
    return h("div.ask", {}, h("p", {}, event.question), h("div.row", {}, ...buttons, !event.confirm && typed));
  }

  async #stop() {
    this.go.disabled = true;
    await this.#call("POST", `/conversations/${this.#conversation.id}/stop`).catch((e) => this.#problem(e));
    this.go.disabled = false;
  }

  #setBusy(busy) {
    this.#busy = busy;
    const label = busy ? this.#texts.stop : this.#texts.send;
    this.go.replaceChildren(icon(busy ? "square" : "up"));
    this.go.title = label;
    this.go.setAttribute("aria-label", label);
    this.typing?.remove();
    if (busy && this.#view === "chat") this.main.append((this.typing = h("div.typing", { "aria-hidden": "true" }, h("i"), h("i"), h("i"))));
  }

  #grow() {
    this.input.style.height = "auto";
    this.input.style.height = `${this.input.scrollHeight + 2}px`;
  }

  #problem(error) {
    this.main.append(h("p.error", { role: "alert" }, error.message));
    this.main.scrollTop = this.main.scrollHeight;
  }

  // ----- the other views --------------------------------------------------------------------

  async #history() {
    const t = this.#texts;
    const list = (await this.#get("/conversations").catch(() => [])).filter((c) => c.title);
    this.main.replaceChildren(...list.map((c) => h("div.item", {},
      h("button", { onclick: async () => { await this.#load(c.id); this.#show("chat"); } }, c.title),
      h("button.plain", { title: t.delete, "aria-label": `${t.delete}: ${c.title}`, onclick: async () => {
        await this.#call("DELETE", `/conversations/${c.id}`);
        if (c.id === this.#conversation.id) await this.#load();
        this.#history();
      } }, icon("cross")))));
    if (!list.length) this.main.append(h("p.empty", {}, t.none));
  }

  #connect() {
    const cards = this.#info.engines.map((engine) => this.#card(engine));
    this.main.replaceChildren(...cards, ...(this.#info.allow_custom ? [this.#otherCard()] : []));
  }

  #card(engine) {
    const t = this.#texts;
    const message = h("p", {}, engine.hint || t.checking);
    const actions = h("div.row");
    const card = h(engine.active ? "div.card.on" : "div.card", {},
      h("h3", {}, engine.name, engine.beta && h("span.tag", {}, "beta"), engine.active && h("span.tag", {}, t.inUse)), message, actions);
    const act = async (path, method = "POST", body) => {
      try {
        await this.#call(method, path, body);
        return true;
      } catch (error) {
        message.textContent = error.message;
        message.className = "error";
      }
    };
    const use = async () => {
      if (!(await act(`/engines/${engine.id}/activate`))) return;
      await this.#refresh();
      this.#show("chat");
      this.input.focus();
    };
    const leave = async () => {
      if (await act(engine.custom ? `/custom/${engine.id}` : `/engines/${engine.id}/sign-out`, engine.custom ? "DELETE" : "POST"))
        await this.#refresh(), this.#connect();
    };
    const check = async (waiting) => {
      const poll = this.#polling;
      const status = await this.#get(`/engines/${engine.id}`).catch((e) => ({ state: "unavailable", message: e.message }));
      if (poll !== this.#polling) return;
      if (status.state === "ready" && waiting) return use();
      draw(status);
      if (waiting) setTimeout(() => poll === this.#polling && check(true), 1500);
    };
    const signIn = async () => {
      if (await act(`/engines/${engine.id}/sign-in`)) message.className = "", check(true);
    };
    const draw = (status) => {
      if (this.shadowRoot.activeElement?.closest?.(".card") === card && this.shadowRoot.activeElement.nodeName === "INPUT") return;
      message.textContent = status.message || engine.hint;
      actions.replaceChildren();
      if (status.code) actions.append(h("span.code", {}, status.code));
      if (status.url) actions.append(h("a", { href: status.url, target: "_blank", rel: "noreferrer", style: "color:inherit" }, t.page));
      if (status.state === "ready") {
        if (!engine.active) actions.append(h("button.main", { onclick: use }, t.use));
        if (engine.custom || engine.connect_with !== "external") actions.append(h("button", { onclick: leave }, engine.custom ? t.remove : t.signOut));
      } else if (engine.custom) actions.append(h("button", { onclick: () => check() }, t.check), h("button", { onclick: leave }, t.remove));
      else if (status.state === "signed_out" && engine.connect_with === "key") {
        const key = h("input", { type: "password", autocomplete: "off", placeholder: t.key, "aria-label": `${engine.name}: ${t.key}` });
        actions.append(key, h("button.main", { onclick: async () => {
          if (key.value.trim() && (await act(`/engines/${engine.id}/key`, "PUT", { key: key.value }))) await use();
        } }, t.saveKey));
      } else if (status.state === "signed_out" && engine.connect_with === "browser") actions.append(h("button.main", { onclick: signIn }, t.signIn));
      else if (status.state !== "installing") actions.append(h("button", { onclick: () => check() }, t.check));
    };
    check();
    return card;
  }

  #otherCard() {
    const t = this.#texts;
    const field = (name, label, type = "text") => h("input", { name, type, placeholder: label, "aria-label": label, autocomplete: "off", required: name !== "key" });
    const message = h("p", {}, t.otherHint);
    const button = h("button.main", {}, t.test);
    const form = h("form.card", { onsubmit: async (e) => {
      e.preventDefault();
      button.disabled = true;
      message.textContent = t.checking;
      message.className = "";
      try {
        const { id } = await (await this.#call("POST", "/custom", Object.fromEntries(new FormData(form)))).json();
        await this.#call("POST", `/engines/${id}/activate`);
        await this.#refresh();
        this.#show("chat");
      } catch (error) {
        message.textContent = error.message;
        message.className = "error";
        button.disabled = false;
      }
    } }, h("h3", {}, t.other), message, field("name", t.name), field("base_url", t.url, "url"), field("model", t.model), field("key", t.keyOptional, "password"), h("div.row", {}, button));
    return form;
  }
}

customElements.define("ai-assistant", AiAssistant);
