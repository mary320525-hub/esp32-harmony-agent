"""Board-side control channel (ESP32-S3 running MicroPython + combo.py).

Two transports:

* **persistent raw REPL** (default) - one long-lived session over the CH343
  serial port. Board globals survive, so the composite HID device is enumerated
  once instead of once per command. This removes the ~2.4s re-enumeration that
  every ``mpremote exec`` used to cost, and it keeps the phone's IME composition
  buffer alive between calls (docs/FINDINGS.md #14).
* **mpremote subprocess** (fallback) - used when pyserial is missing or when a
  fresh interpreter is wanted (file transfer, hard reset, post-deploy check).

The caller should still batch logically related steps into one ``exec`` when the
result is not needed in between; the link is fast but not free.
"""
from __future__ import annotations

import re
import subprocess
from typing import Iterable

from .repl import RawRepl, ReplError

_ANSI_RE = re.compile(r"\x1b\[[0-9;]*m")
_PROBE_RE = re.compile(r"PROBE\s*\(?\s*(True|False)\s*,\s*(True|False)\s*\)?")


def parse_probe(text: str) -> tuple[bool, bool] | None:
    """Parse ``PROBE (True, False)`` printed by the board module."""
    match = _PROBE_RE.search(text or "")
    if not match:
        return None
    return match.group(1) == "True", match.group(2) == "True"


class BoardError(RuntimeError):
    pass


class Board:
    def __init__(self, python: str, com: str, module: str = "combo",
                 timeout: float = 30.0, persistent: bool = True, baud: int = 115200):
        self.python = python
        self.com = com
        self.module = module
        self.timeout = timeout
        self.persistent = persistent
        self.baud = baud
        self._link: RawRepl | None = None
        self.last_transport = "none"

    # ------------------------------------------------------------------ transport
    def link(self) -> RawRepl:
        if self._link is None:
            if not self.com:
                raise BoardError("no serial port configured (set WB_COM)")
            self._link = RawRepl(self.com, baud=self.baud,
                                 timeout=min(self.timeout, 10.0)).open()
        return self._link

    def close(self) -> None:
        if self._link is not None:
            self._link.close()
            self._link = None

    def exec(self, code: str, timeout: float | None = None) -> str:
        if not self.persistent:
            return self._mpremote(code, timeout)
        try:
            out = self.link().exec(code, timeout or self.timeout)
            self.last_transport = "repl"
            return out
        except (ReplError, OSError) as exc:
            self.close()
            raise BoardError(f"board repl failed: {exc}") from exc

    def _mpremote(self, code: str, timeout: float | None = None) -> str:
        if not self.python:
            raise BoardError("no python with mpremote configured (set WB_PYTHON)")
        try:
            proc = subprocess.run(
                [self.python, "-m", "mpremote", "connect", self.com, "exec", code],
                capture_output=True, text=True, encoding="utf-8", errors="replace",
                timeout=timeout or self.timeout,
            )
        except subprocess.TimeoutExpired as exc:
            raise BoardError(f"mpremote timeout after {timeout or self.timeout}s") from exc
        out = _ANSI_RE.sub("", (proc.stdout or "") + (proc.stderr or ""))
        self.last_transport = "mpremote"
        if proc.returncode != 0 and "Traceback" not in out:
            raise BoardError(f"mpremote failed ({proc.returncode}): {out.strip()[:400]}")
        if "Traceback (most recent call last)" in out:
            raise BoardError(f"board exception: {out.strip()[-600:]}")
        return out

    def reset(self) -> None:
        """Soft-reset the board through whichever transport is live."""
        if self._link is not None:
            self._link.soft_reset()
            return
        if self.python and self.com:
            subprocess.run([self.python, "-m", "mpremote", "connect", self.com, "reset"],
                           capture_output=True, timeout=30)

    # -------------------------------------------------------------------- state
    def ping(self) -> bool:
        """True when the board answers on its REPL at all."""
        try:
            out = self.exec("import sys; print('PING', sys.platform)", timeout=6)
        except BoardError:
            return False
        return "PING" in out

    def status(self) -> bool:
        """True when the composite device is enumerated and both interfaces are open."""
        try:
            out = self.exec(f"import {self.module} as m; print('ST', m.status())", timeout=6)
        except BoardError:
            return False
        return "ST True" in out

    def ensure(self) -> bool:
        """Reuse the live device, otherwise initialise it once."""
        try:
            out = self.exec(f"import {self.module} as m; print('ALIVE', m.ensure())",
                            timeout=max(self.timeout, 30))
        except BoardError:
            return False
        return "ALIVE True" in out

    def probe(self) -> dict[str, bool] | None:
        """Ask the board whether the host is actually draining both endpoints.

        ``status()`` alone cannot tell an attached phone from a pulled cable,
        because ``is_open()`` stays True after an unplug. This does a real
        round trip and costs ~0ms when the phone is there.
        """
        try:
            out = self.exec(f"import {self.module} as m; print('PROBE', m.probe())",
                            timeout=8)
        except BoardError:
            return None
        parsed = parse_probe(out)
        if parsed is None:
            return None
        return {"touch": parsed[0], "keyboard": parsed[1],
                "live": parsed[0] and parsed[1]}

    def release(self) -> None:
        try:
            self.exec(f"import {self.module} as m; m.release()", timeout=5)
        except BoardError:
            pass

    # ------------------------------------------------------------------ actions
    def tap(self, x: int, y: int, hold_ms: int = 90) -> str:
        return self.exec(
            f"import {self.module} as m; m.tap({int(x)}, {int(y)}, {int(hold_ms)})", timeout=8)

    def double_tap(self, x: int, y: int, gap_ms: int = 130) -> str:
        return self.exec(
            f"import {self.module} as m; m.double_tap({int(x)}, {int(y)}, {int(gap_ms)})",
            timeout=8)

    def swipe(self, points: Iterable[tuple[int, int]], step_ms: int = 28) -> str:
        pts = list(points)
        if len(pts) < 2:
            raise BoardError("swipe needs at least two points")
        return self.exec(f"import {self.module} as m; m.swipe({pts!r}, {int(step_ms)})",
                         timeout=10)

    def home(self) -> str:
        return self.exec(f"import {self.module} as m; m.home()", timeout=10)

    def notify(self) -> str:
        return self.exec(f"import {self.module} as m; m.notify()", timeout=10)

    def type_text(self, text: str, delay_ms: int = 45) -> str:
        if any(ord(ch) > 127 for ch in text):
            raise BoardError("HID keyboard sends ASCII keycodes only; "
                             "use the HDC text channel for Unicode")
        return self.exec(f"import {self.module} as m; m.type_text({text!r}, {int(delay_ms)})",
                         timeout=15 + len(text) * 0.1)

    def key(self, name: str, times: int = 1) -> str:
        return self.exec(f"import {self.module} as m; m.key({name!r}, {int(times)})",
                         timeout=8)

    # ------------------------------------------------------------------ batching
    def run_sequence(self, steps: list[str]) -> str:
        """Run several step expressions in one round trip (no inspectability in between)."""
        if not steps:
            return ""
        body = f"import {self.module} as m; " + "; ".join(steps) + "; print('SEQ_OK')"
        out = self.exec(body, timeout=self.timeout)
        if "SEQ_OK" not in out:
            raise BoardError(f"sequence did not complete: {out.strip()[:400]}")
        return out
