"""Persistent MicroPython raw-REPL link.

Why this exists: every ``python -m mpremote connect ... exec`` performs a
soft reset. Board-side globals are therefore lost between commands, which means
``combo._t``/``combo._k`` are None on every call and the host ends up forcing a
full USB re-enumeration for every single action. That costs ~2.4s per command
and clears the phone's IME composition buffer (docs/FINDINGS.md #14).

Keeping one raw-REPL session open fixes both problems at once:

* the composite HID device is enumerated once and stays enumerated;
* a command round trip drops from seconds to tens of milliseconds;
* state (including an in-progress pinyin composition) survives between calls.

The protocol is the documented MicroPython raw REPL one:

    Ctrl-C Ctrl-C        interrupt anything running
    Ctrl-A               enter raw REPL, device answers "...raw REPL; CTRL-B..."
    <code>\\x04           execute, device answers "OK" <stdout> \\x04 <stderr> \\x04 ">"
    Ctrl-B               leave raw REPL

No mpremote internals are used, only pyserial.
"""
from __future__ import annotations

import time

_EOT = b"\x04"


class ReplError(RuntimeError):
    pass


class RawRepl:
    def __init__(self, port: str, baud: int = 115200, timeout: float = 4.0):
        self.port = port
        self.baud = baud
        self.timeout = timeout
        self.ser = None
        self.in_raw = False
        self._buf = b""

    # ------------------------------------------------------------------ plumbing
    def open(self) -> "RawRepl":
        if self.ser is not None:
            return self
        try:
            import serial  # noqa: PLC0415 - optional dependency at import time
        except ImportError as exc:  # pragma: no cover
            raise ReplError("pyserial is required for the persistent link "
                            "(pip install pyserial)") from exc
        try:
            self.ser = serial.Serial(self.port, self.baud, timeout=0.05,
                                     write_timeout=3.0)
        except Exception as exc:  # noqa: BLE001
            raise ReplError(f"cannot open {self.port}: {exc}") from exc
        self._drain(0.15)
        self.enter_raw()
        return self

    def close(self) -> None:
        if self.ser is None:
            return
        try:
            if self.in_raw:
                self.ser.write(b"\x02")  # Ctrl-B: back to friendly REPL
                time.sleep(0.05)
        except Exception:  # noqa: BLE001
            pass
        try:
            self.ser.close()
        except Exception:  # noqa: BLE001
            pass
        self.ser = None
        self.in_raw = False

    def _drain(self, seconds: float) -> None:
        end = time.time() + seconds
        while time.time() < end:
            pending = getattr(self.ser, "in_waiting", 0)
            if pending:
                self.ser.read(pending)
                end = max(end, time.time() + 0.05)
            else:
                time.sleep(0.01)
        self._buf = b""

    def _read_until(self, token: bytes, timeout: float | None = None) -> bytes:
        """Read until ``token`` inclusive, keeping any surplus in an internal buffer.

        The buffer matters: MicroPython often emits the "raw REPL" banner and the
        following prompt in one burst, so a naive read would consume both and
        then wait forever for the prompt.
        """
        deadline = time.time() + (timeout or self.timeout)
        while True:
            index = self._buf.find(token)
            if index >= 0:
                end = index + len(token)
                out, self._buf = self._buf[:end], self._buf[end:]
                return out
            if time.time() > deadline:
                seen = self._buf[:200]
                self._buf = b""
                raise ReplError(f"timeout waiting for {token!r}; got {seen!r}")
            pending = getattr(self.ser, "in_waiting", 0)
            chunk = self.ser.read(pending or 1)
            if chunk:
                self._buf += chunk
            else:
                time.sleep(0.005)

    # --------------------------------------------------------------------- modes
    def enter_raw(self) -> None:
        self.ser.write(b"\r\x03\x03")
        time.sleep(0.08)
        self._drain(0.05)
        self.ser.write(b"\x01")  # Ctrl-A
        self._read_until(b"raw REPL", self.timeout)
        self._read_until(b">", self.timeout)
        self.in_raw = True

    def leave_raw(self) -> None:
        if self.ser is None:
            return
        self.ser.write(b"\x02")  # Ctrl-B
        self._drain(0.1)
        self.in_raw = False

    def soft_reset(self) -> None:
        if self.in_raw:
            self.leave_raw()
        self.ser.write(b"\x04")  # Ctrl-D
        time.sleep(0.4)
        self._drain(0.6)
        self.enter_raw()

    # -------------------------------------------------------------------- execute
    def exec(self, code: str, timeout: float | None = None) -> str:
        """Execute one chunk; returns stdout, raises ReplError on stderr output."""
        if self.ser is None:
            self.open()
        if not self.in_raw:
            self.enter_raw()
        payload = code.encode("utf-8") + _EOT
        self.ser.write(payload)

        stdout_part = self._read_until(_EOT, timeout)
        stdout_text = stdout_part.split(_EOT)[0]
        stderr_part = self._read_until(_EOT, timeout)
        stderr_text = stderr_part.split(_EOT)[0]
        self._read_until(b">", timeout)

        if stdout_text.startswith(b"OK"):
            stdout_text = stdout_text[2:]
        out = stdout_text.decode("utf-8", "replace")
        err = stderr_text.decode("utf-8", "replace")
        if err.strip():
            raise ReplError(err.strip()[:800])
        return out


def probe(port: str, timeout: float = 3.0) -> str | None:
    """Return the board's implementation string, or None when it is not there."""
    link = RawRepl(port, timeout=timeout)
    try:
        link.open()
        out = link.exec("import sys; print(sys.implementation)", timeout=timeout)
        return out.strip()
    except Exception:  # noqa: BLE001
        return None
    finally:
        link.close()
