"""Mouse and keyboard control through DeskDive: click what you can read on screen."""

import json
import re
import subprocess
import tempfile
from typing import Any, Dict, List, Optional

from ..core import events
from ..core.context import context_engine
from ..core.desk_agent import desk_agent
from ..core.deskdive import DeskDiveError, deskdive
from ..core.osa import AppleScriptError, escape
from .base import BaseTool, ToolResult, registry
from .screen import BIN_OCR

# Words that make a click worth a "yes" first. DeskDive's own gate reads labels, and we
# click by coordinates, so Speed-X has to ask.
RISKY = re.compile(
    r"\b(delete|remove|trash|erase|send|submit|buy|pay|purchase|checkout|publish|allow|"
    r"approve|grant|revoke|confirm|discard|reset|format|uninstall|futa|tuma|lipa|nunua)\b",
    re.IGNORECASE,
)
# Screen lines that are really the user's own command echoed in a transcript or terminal.
ECHO = re.compile(r"\b(click|tap|bofya|bonyeza)\b", re.IGNORECASE)

MODIFIERS = {"cmd": "command down", "shift": "shift down", "alt": "option down", "ctrl": "control down"}
# DeskDive holds these keys for a review on its HUD, which is off. Speed-X confirms them
# on its own card instead and sends them through System Events.
KEY_CODES = {"Enter": 36, "Return": 36, "Delete": 117, "BackSpace": 51}
KEYS_BY_NAME = {
    "enter": "Enter", "return": "Return", "escape": "Escape", "esc": "Escape", "tab": "Tab",
    "space": "space", "backspace": "BackSpace", "delete": "Delete", "up": "Up", "down": "Down",
    "left": "Left", "right": "Right", "home": "Home", "end": "End",
    "command": "cmd", "cmd": "cmd", "control": "ctrl", "ctrl": "ctrl", "option": "alt",
    "alt": "alt", "shift": "shift",
}


def needs_ok(chord: List[str]) -> bool:
    return chord[-1] in KEY_CODES or ("cmd" in chord or "ctrl" in chord) and chord[-1] in ("w", "q")


def find_on_screen(jpeg: bytes, phrase: str) -> List[Dict[str, Any]]:
    """Hits for `phrase`, lines that are exactly the phrase first, then reading order."""
    with tempfile.NamedTemporaryFile(suffix=".jpg") as shot:
        shot.write(jpeg)
        shot.flush()
        res = subprocess.run(
            [str(BIN_OCR), shot.name, "--find", phrase], capture_output=True, text=True, timeout=30
        )
    if res.returncode != 0:
        raise DeskDiveError(res.stderr.strip() or "Screen text recognition failed.")
    hits = [h for h in json.loads(res.stdout) if not ECHO.search(h["line"])]
    exact = [h for h in hits if h["line"].strip(" .…:>").lower() == phrase.lower()]
    return sorted(exact or hits, key=lambda h: (round(h["y"], 2), h["x"]))


class DesktopTool(BaseTool):
    name = "desktop"
    description = "Click on-screen text, type, press keys and scroll."
    supported_actions = ["click", "hover", "type", "key", "scroll", "task"]

    def execute(self, action: str, params: Optional[Dict[str, Any]] = None) -> ToolResult:
        p = params or {}
        try:
            if action == "task":
                problem = desk_agent.start(str(p.get("task", "")))
                if problem:
                    return ToolResult(False, problem)
                return ToolResult(True, "On it. Progress is below; move the mouse or press Stop to end it.")
            if action in ("click", "hover"):
                return self._point(action, p)
            if action in ("type", "key"):
                self._focus_front_app()
            if action == "type":
                deskdive.act({"text": p["text"]})
                return ToolResult(True, "Typed it.")
            if action == "key":
                chord = p["chord"]
                if needs_ok(chord):
                    self._press_confirmed(chord)
                else:
                    deskdive.act({"key": {"chord": chord}})
                return ToolResult(True, f"Pressed {'+'.join(chord)}.")
            if action == "scroll":
                move = {"target": {"point": {"x": 0.5, "y": 0.5}}, "delta": p["delta"]}
                deskdive.act({"scroll": move})
                return ToolResult(True, "Scrolled.")
            return ToolResult(False, f"Unknown desktop action '{action}'.")
        except (DeskDiveError, AppleScriptError, OSError, subprocess.TimeoutExpired) as error:
            return ToolResult(False, str(error))

    def _focus_front_app(self):
        """A typed command leaves Speed-X's text field focused; keys belong to the app behind."""
        app = context_engine.front_app_hint
        if app:
            self._run_applescript(f'tell application "{escape(app)}" to activate')

    def _press_confirmed(self, chord: List[str]):
        key = chord[-1]
        press = f"key code {KEY_CODES[key]}" if key in KEY_CODES else f'keystroke "{escape(key)}"'
        held = ", ".join(MODIFIERS[k] for k in chord[:-1])
        using = f" using {{{held}}}" if held else ""
        self._run_applescript(f'tell application "System Events" to {press}{using}')

    def _point(self, action: str, p: Dict[str, Any]) -> ToolResult:
        query = str(p.get("query", "")).strip()
        if not query:
            return ToolResult(False, "What should I click?")
        if not BIN_OCR.exists():
            return ToolResult(False, "The OCR helper is missing. Run scripts/build_deskdive.sh.")
        hits = find_on_screen(deskdive.screenshot(), query)
        if not hits:
            return ToolResult(False, f"I can't see “{query}” on screen.")
        nth = p.get("nth")
        if len(hits) > 1 and not nth:
            return ToolResult(
                False, f"I see “{query}” {len(hits)} times. Say “click the second {query}”, for example."
            )
        if nth and abs(nth) > len(hits):
            return ToolResult(False, f"I only see “{query}” {len(hits)} time(s).")
        hit = hits[0 if not nth else nth - 1 if nth > 0 else nth]
        if action == "click" and RISKY.search(hit["line"]) and not RISKY.search(query):
            return ToolResult(False, f"That would hit “{hit['line']}”. Say the full label to click it.")
        target = {"point": {"x": hit["x"], "y": hit["y"]}}
        events.emit("desktop_point", x=hit["x"], y=hit["y"], label=query)
        if action == "hover":
            deskdive.act({"move": {"target": target}})
            return ToolResult(True, f"Pointing at “{query}”.")
        click = {"target": target, "button": p.get("button", "left"), "count": p.get("count", 1)}
        deskdive.act({"click": click})
        return ToolResult(True, f"Clicked “{query}”.")


registry.register(DesktopTool())
