"""Tool collection for Laya OS."""

from .apps import AppTool
from .base import BaseTool, ToolResult, registry
from .clipboard import ClipboardTool
from .desktop import DesktopTool
from .files import FileTool
from .mail import MailTool
from .messaging import MessagingTool
from .music import MusicTool
from .notes import NotesTool
from .productivity import (
    AgentTool,
    DictationTool,
    MeetingTool,
    RoutineTool,
    SkillsTool,
    UITool,
    UpdateTool,
)
from .screen import ScreenTool
from .system import SystemTool
from .timer import TimerTool
from .web import WebTool
from .workspaces import WorkspaceTool

__all__ = [
    "registry",
    "BaseTool",
    "ToolResult",
    "SystemTool",
    "AppTool",
    "MusicTool",
    "ClipboardTool",
    "DesktopTool",
    "FileTool",
    "WorkspaceTool",
    "ScreenTool",
    "NotesTool",
    "MailTool",
    "MessagingTool",
    "TimerTool",
    "WebTool",
    "SkillsTool",
    "RoutineTool",
    "DictationTool",
    "MeetingTool",
    "UpdateTool",
    "AgentTool",
    "UITool",
]
