"""An AI assistant inside your app: the user's own AI, acting through your app's tools."""

from .api import create_router
from .engine import Engine, EngineError
from .service import Assistant
from .tools import ToolError, Toolbox, ui_event

__all__ = ["Assistant", "Engine", "EngineError", "ToolError", "Toolbox", "create_router", "ui_event"]
