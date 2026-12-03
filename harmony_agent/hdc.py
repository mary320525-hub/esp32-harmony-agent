"""HDC (HarmonyOS Device Connector) transport.

Wraps the one thing that reliably bites automation: the wireless-debug link
drops silently and ``hdc`` happily returns exit code 0 while producing nothing.
Two hard-won rules are encoded here:

1. ``tconn`` only takes effect for the process that issued it, so every call
   re-establishes the link in-process and retries once.
2. Never trust the exit code. Screenshots and layout dumps are only accepted
   when the local artefact exists and is plausible.

The class also exposes the official ``uitest`` fallbacks (``uiInput``), which
are useful both as a degraded control channel and as a control experiment when
a HID action "does nothing".
"""
from __future__ import annotations

import json
import os
import re
import shlex
import subprocess
import tempfile
import time
from pathlib import Path

_FAIL_MARKERS = (
    "[fail]",
    "not match target",
    "connect failed",
    "executecommand need connect-key",
    "error opening",
)

_BOUNDS_RE = re.compile(r"\[(-?\d+),(-?\d+)\]\[(-?\d+),(-?\d+)\]")


class HdcError(RuntimeError):
    pass


class Hdc:
    def __init__(self, exe: str, target: str, timeout: float = 30.0):
        self.exe = exe
        self.target = target
        self.timeout = timeout
        self._connected = False

    # ---------------------------------------------------------------- plumbing
    def _env(self) -> dict[str, str]:
        env = dict(os.environ)
        for key in ("HTTP_PROXY", "HTTPS_PROXY", "http_proxy", "https_proxy"):
            env.pop(key, None)
        return env

    def _exec(self, args: list[str], timeout: float | None = None) -> tuple[int, str]:
        try:
            proc = subprocess.run(
                [self.exe] + args,
                capture_output=True, text=True, encoding="utf-8", errors="replace",
                timeout=timeout or self.timeout, env=self._env(),
            )
            return proc.returncode, (proc.stdout or "") + (proc.stderr or "")
        except subprocess.TimeoutExpired:
            return 124, "[timeout]"
        except FileNotFoundError as exc:
            raise HdcError(f"hdc not found: {self.exe}") from exc

    def _targs(self, *args: str) -> list[str]:
        if self.target:
            return ["-t", self.target, *args]
        return list(args)

    @staticmethod
    def _looks_failed(text: str, code: int) -> bool:
        low = text.lower()
        if any(marker in low for marker in _FAIL_MARKERS):
            return True
        return False

    def connect(self, force_remove: bool = True) -> bool:
        """(Re)establish the wireless link inside this process."""
        if not self.target:
            return False
        if force_remove:
            self._exec(["tconn", self.target, "-remove"], timeout=10)
        _, out = self._exec(["tconn", self.target], timeout=15)
        self._connected = "connect ok" in out.lower() or "connected" in out.lower()
        return self._connected

    def call(self, *args: str, timeout: float | None = None, retries: int = 2,
             strict: bool = True) -> str:
        last = ""
        for attempt in range(retries + 1):
            if not self._connected:
                self.connect()
            code, out = self._exec(self._targs(*args), timeout=timeout)
            last = out
            if not self._looks_failed(out, code):
                return out
            self._connected = False
            if attempt < retries:
                time.sleep(0.4)
        if strict:
            raise HdcError(f"hdc {' '.join(args)} failed: {last.strip()[:400]}")
        return last

    # ------------------------------------------------------------------ basics
    def shell(self, command: str, timeout: float | None = None, strict: bool = True) -> str:
        return self.call("shell", command, timeout=timeout, strict=strict)

    def recv(self, remote: str, local: Path, timeout: float = 60.0) -> bool:
        local.parent.mkdir(parents=True, exist_ok=True)
        if local.exists():
            local.unlink()
        self.call("file", "recv", remote, str(local), timeout=timeout, strict=False)
        return local.exists()

    def rm(self, remote: str) -> None:
        self.call("shell", f"rm -f {remote}", strict=False)

    def alive(self) -> bool:
        try:
            out = self.shell("echo hg_alive", strict=False)
            return "hg_alive" in out
        except HdcError:
            return False

    def list_targets(self) -> list[str]:
        _, out = self._exec(["list", "targets"])
        return [line.strip() for line in out.splitlines() if line.strip()]

    # ------------------------------------------------------------------ assets
    def screenshot(self, path: Path, retries: int = 3, min_bytes: int = 10_000) -> Path:
        """Grab a JPEG. hdc returns 0 without writing a file when the link dropped."""
        path = Path(path)
        last = ""
        for attempt in range(retries):
            remote = f"/data/local/tmp/hg_{int(time.time() * 1000) % 100_000_000}.jpeg"
            try:
                last = self.call("shell", f"snapshot_display -f {remote}", strict=False)
                self.recv(remote, path)
                self.rm(remote)
            except HdcError as exc:
                last = str(exc)
            if path.exists() and path.stat().st_size >= min_bytes:
                return path
            self._connected = False
            time.sleep(0.4)
        raise HdcError(f"screenshot failed after {retries} tries: {last.strip()[:300]}")

    def dump_layout(self, retries: int = 3) -> dict:
        """Pull the uitest control tree used for element-level addressing."""
        local = Path(tempfile.gettempdir()) / "hg_layout.json"
        last = ""
        for attempt in range(retries):
            remote = f"/data/local/tmp/hg_{int(time.time() * 1000) % 100_000_000}.json"
            try:
                last = self.call("shell", f"uitest dumpLayout -p {remote}", strict=False)
                if "saved" not in last.lower():
                    raise HdcError(f"dumpLayout did not report success: {last.strip()[:200]}")
                if self.recv(remote, local, timeout=60) and local.stat().st_size > 100:
                    self.rm(remote)
                    return json.loads(local.read_text(encoding="utf-8", errors="replace"))
            except Exception as exc:  # noqa: BLE001 - retry on anything
                last = str(exc)
            self._connected = False
            time.sleep(0.4)
        raise HdcError(f"dumpLayout failed after {retries} tries: {last[:300]}")

    # ------------------------------------------------- uitest fallback channel
    def ui_text(self, text: str) -> str:
        escaped = text.replace('"', '\\"')
        return self.shell(f'uitest uiInput text "{escaped}"')

    def ui_click(self, x: int, y: int) -> str:
        return self.shell(f"uitest uiInput click {int(x)} {int(y)}")

    def ui_swipe(self, x0: int, y0: int, x1: int, y1: int, duration: int = 300) -> str:
        return self.shell(
            f"uitest uiInput swipe {int(x0)} {int(y0)} {int(x1)} {int(y1)} {int(duration)}")

    def key_event(self, name: str) -> str:
        """Only keyID/Back/Home/Power are legal; Enter must be sent as 66."""
        return self.shell(f"uitest uiInput keyEvent {name}")

    def foreground(self) -> str:
        try:
            return self.shell("aa dump -l", strict=False)
        except HdcError:
            return ""


def parse_bounds(value: str) -> tuple[int, int, int, int] | None:
    match = _BOUNDS_RE.search(value or "")
    if not match:
        return None
    x0, y0, x1, y1 = (int(g) for g in match.groups())
    if x1 <= x0 or y1 <= y0:
        return None
    return x0, y0, x1, y1


def jpeg_size(path: Path) -> tuple[int, int] | None:
    """Read dimensions from a JPEG SOF marker (no third-party deps)."""
    try:
        data = Path(path).read_bytes()
    except OSError:
        return None
    if len(data) < 4 or data[0:2] != b"\xff\xd8":
        return None
    idx = 2
    while idx + 9 < len(data):
        if data[idx] != 0xFF:
            idx += 1
            continue
        marker = data[idx + 1]
        if marker in (0xC0, 0xC1, 0xC2, 0xC3, 0xC5, 0xC6, 0xC7, 0xC9, 0xCA, 0xCB):
            height = int.from_bytes(data[idx + 5:idx + 7], "big")
            width = int.from_bytes(data[idx + 7:idx + 9], "big")
            return width, height
        if marker in (0xD8, 0xD9) or 0xD0 <= marker <= 0xD7:
            idx += 2
            continue
        length = int.from_bytes(data[idx + 2:idx + 4], "big")
        idx += 2 + max(length, 2)
    return None


def quote_event(text: str) -> str:
    """Shell-quote a string for `uitest uiInput text` when it contains spaces."""
    return shlex.quote(text)
