"""Warm client for the DeskDive desktop engine (https://github.com/lymvista/DeskDive).

Speed-X keeps one `deskdive mcp --headless` process alive and talks MCP (JSON-RPC, one
object per line) to it for screen capture and mouse/keyboard input. DeskDive's own HUD and
tray stay off: the Speed-X app shows what happens and asks for confirmation. Touching the
mouse or keyboard still stops an action. Build the binary with scripts/build_deskdive.sh.
"""

import atexit
import base64
import json
import os
import queue
import shutil
import subprocess
import threading
from pathlib import Path
from typing import Any, Dict, Optional

ROOT = Path(__file__).resolve().parent.parent.parent


class DeskDiveError(RuntimeError):
    pass


class DeskDiveStopped(DeskDiveError):
    """The user took over (mouse, keyboard or double Escape)."""


def binary() -> Optional[str]:
    override = os.environ.get("SPEEDX_DESKDIVE")
    if override:
        return override if os.access(override, os.X_OK) else None
    local = ROOT / "bin" / "deskdive"
    return str(local) if os.access(local, os.X_OK) else shutil.which("deskdive")


class DeskDive:
    def __init__(self):
        self._proc: Optional[subprocess.Popen] = None
        self._replies: "queue.Queue[Optional[dict]]" = queue.Queue()
        self._lock = threading.Lock()
        self._next_id = 0

    def _start(self):
        path = binary()
        if not path:
            raise DeskDiveError("DeskDive isn't built yet. Run scripts/build_deskdive.sh.")
        self._proc = subprocess.Popen(
            [path, "mcp", "--headless"],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
        )
        self._replies = queue.Queue()
        threading.Thread(
            target=self._read, args=(self._proc.stdout, self._replies), daemon=True
        ).start()
        self._request(
            "initialize",
            {
                "protocolVersion": "2025-06-18",
                "capabilities": {},
                "clientInfo": {"name": "speed-x", "version": "1.0.0"},
            },
            timeout=10,
        )

    @staticmethod
    def _read(stream, replies):
        for line in stream:
            try:
                replies.put(json.loads(line))
            except ValueError:
                continue
        replies.put(None)  # process ended

    def _request(self, method: str, params: Dict[str, Any], timeout: float) -> Dict[str, Any]:
        self._next_id += 1
        rid = self._next_id
        message = {"jsonrpc": "2.0", "id": rid, "method": method, "params": params}
        try:
            self._proc.stdin.write((json.dumps(message) + "\n").encode())
            self._proc.stdin.flush()
            while True:
                reply = self._replies.get(timeout=timeout)
                if reply is None:
                    raise DeskDiveError("DeskDive stopped unexpectedly.")
                if reply.get("id") == rid:
                    break
        except (OSError, queue.Empty) as error:
            self.close()
            raise DeskDiveError("DeskDive did not respond.") from error
        if "error" in reply:
            state = (reply["error"].get("data") or {}).get("state")
            if state in ("paused", "terminated"):
                # Only DeskDive's own HUD can resume a session, so the next spoken
                # command starts a fresh one.
                self.close()
                raise DeskDiveStopped("Stopped because you used the mouse or keyboard. Say it again.")
            raise DeskDiveError(reply["error"].get("message", "DeskDive refused the request."))
        return reply["result"]

    def call(self, tool: str, arguments: Optional[Dict[str, Any]] = None, timeout: float = 20):
        with self._lock:
            if not self._proc or self._proc.poll() is not None:
                self._start()
            return self._request(
                "tools/call", {"name": tool, "arguments": arguments or {}}, timeout
            )

    def observe(self, max_size=(2560, 1600)):
        """(JPEG, (width, height)) of the whole desktop."""
        result = self.call("desktop_observe", {"max_size": list(max_size)})
        jpeg, meta = None, {}
        for item in result.get("content", []):
            if item.get("type") == "image":
                jpeg = base64.b64decode(item["data"])
            elif item.get("type") == "text":
                meta = json.loads(item["text"])
        if not jpeg or "width" not in meta:
            raise DeskDiveError("DeskDive returned no screenshot.")
        return jpeg, (meta["width"], meta["height"])

    def screenshot(self, max_size=(2560, 1600)) -> bytes:
        return self.observe(max_size)[0]

    def act(self, action: Dict[str, Any]) -> str:
        """Run one action. Returns DeskDive's status ("executed", "reviewing", ...)."""
        result = self.call("desktop_act", {"action": action})
        data = result.get("structuredContent") or {}
        status = data.get("status", "executed")
        if status == "reviewing":
            # Nothing can answer DeskDive's review without its HUD; drop the held action.
            self.close()
            raise DeskDiveError("DeskDive held that as risky, so nothing was done.")
        if result.get("isError"):
            self.close()
            raise DeskDiveError(str(data.get("reason") or f"DeskDive {status}."))
        return status

    def close(self):
        proc, self._proc = self._proc, None
        if proc and proc.poll() is None:
            proc.terminate()


deskdive = DeskDive()
atexit.register(deskdive.close)
