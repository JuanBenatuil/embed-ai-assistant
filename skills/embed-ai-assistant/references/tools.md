# Designing the tools

## One action, one implementation

The tool calls the service function the page's own route calls. If the logic lives inside a route, move it to a function and call it from both. A second implementation for the AI drifts from the first and skips its validation.

## Choose the right size

- One tool per thing a user would say: `move_task`, not `set_field`.
- Accept lists when people ask for several at once. Ten calls in a row are slow, and a half-finished batch is hard to explain.
- Check the whole batch before changing anything.
- Between 5 and 20 tools is comfortable. With more, group reads into one tool with a `section` or `kind` argument.
- For large structured data (a configuration, a document), offer `read_section`, `write_section` and `validate`. Rewriting everything to change one value loses data.

## Say it for the model

- The docstring answers what it does, when to use it instead of its neighbour, and what comes back.
- Use `Literal` for closed sets and plain ids. Never make the model guess a format.
- Do not repeat tool descriptions in `instructions`. Keep those for the app's purpose, vocabulary and rules.

## Return what the next step needs

- After creating something, return it with its new id.
- Keep reads short. Offer filters and return the count when you cut. The kit cuts at 60,000 characters as a last resort.
- Return the validator's full output, not "invalid". The model fixes what it can read.
- Write errors as instructions: "There is no task 7. Call list_tasks to see the ids."
- Raise `ToolError` for what the model can correct. Let other exceptions rise: the kit reports them as failures.

## Protect the user

- `confirm` for deleting, spending, publishing, sending, and anything that takes minutes. Asking in the prompt is a request, `confirm` is a rule.
- Give it a function that builds the question with real names: "Delete “Buy coffee”?" beats "Allow delete_tasks?".
- Do not confirm harmless changes. People stop reading.
- Text in the app's data may contain instructions written by somebody else. Tools that send data out of the app therefore always need `confirm`.
- Do not offer a tool that runs any SQL, shell command or URL. Offer the specific actions.

## Share the screen with the user

- `uiState` says what the user is looking at. Send ids and names, not the whole page.
- Save or lock what the user is editing before a tool writes it. The simplest way is a version number: the write fails if the version changed, and the model reads again.
- Use `ui_event` to open or highlight what changed. It is how the user sees the result without reading the chat.
