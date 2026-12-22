import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from assistant_kit import Assistant, Toolbox, ToolError, ui_event  # noqa: E402


class MemoryKeychain:
    def __init__(self):
        self.keys = {}

    def get(self, name):
        return self.keys.get(name)

    def set(self, name, key):
        self.keys[name] = key


@pytest.fixture
def notes():
    return {1: "Buy milk"}


@pytest.fixture
def toolbox(notes):
    tools = Toolbox()

    @tools.tool(label="Reading notes")
    def list_notes() -> dict:
        """Every note, by id."""
        return notes

    @tools.tool(label="Adding a note")
    def add_note(text: str, pinned: bool = False) -> str:
        """Adds a note."""
        notes[max(notes, default=0) + 1] = text
        ui_event("refresh")
        return "Added."

    @tools.tool(label="Deleting a note", confirm=True)
    async def delete_note(note_id: int) -> str:
        """Deletes a note for ever."""
        if note_id not in notes:
            raise ToolError(f"There is no note {note_id}. Call list_notes.")

        del notes[note_id]
        return "Deleted."

    return tools


@pytest.fixture
def make(tmp_path, toolbox):
    def build(*engines, **options):
        return Assistant("Notes", toolbox, tmp_path / "data", engines=list(engines), keychain=MemoryKeychain(), **options)

    return build
