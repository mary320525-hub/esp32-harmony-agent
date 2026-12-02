"""PC-side driver for the composite HID device on the ESP32-S3 board.

Usage:
    python comboctl.py init
    python comboctl.py tap 108 210
    python comboctl.py home
    python comboctl.py swipe 1100 1100 200 1100        # next desktop page
    python comboctl.py type COMBO-OK-2026
    python comboctl.py key LEFT 3
    python comboctl.py paste
    python comboctl.py notify
    python comboctl.py diag                            # endpoint health check
    python comboctl.py taptype 654 403 COMBO-OK        # tap + type in ONE enumeration
    python comboctl.py type fuhe3                      # pinyin + candidate digit = Chinese

Every invocation re-enumerates the same composite device (touch + keyboard),
so no separate init step is required. All commands are sent inline via
mpremote exec; nothing is written to disk on the PC side.

Chinese input: the HID keyboard only sends ASCII keycodes, but the pinyin
IME converts them. Send "pinyin + candidate digit" in ONE call (e.g. fuhe3
selects candidate 3), because re-enumeration clears the IME composition.

Configuration via environment variables:
    WB_PYTHON  python.exe that has mpremote installed
    WB_COM     serial port of the board (e.g. COM9)
"""
import os
import subprocess
import sys

_PY = os.environ.get("WB_PYTHON", r"E:\Projects\esptool-env\Scripts\python.exe")
_COM = os.environ.get("WB_COM", "COM9")

_PREFIX = "import combo; print('init_ok =', combo.init()); "
_SUFFIX = "; combo.keepalive(1)"


def _points(x0, y0, x1, y1, steps=8):
    return [(int(x0 + (x1 - x0) * i / (steps - 1)),
             int(y0 + (y1 - y0) * i / (steps - 1)))
            for i in range(steps)]


def build(cmd, args):
    if cmd == "init":
        return "pass"
    if cmd == "tap":
        return "combo.tap(%d, %d)" % (int(args[0]), int(args[1]))
    if cmd == "home":
        return "combo.home()"
    if cmd == "notify":
        return "combo.notify()"
    if cmd == "swipe":
        x0, y0, x1, y1 = map(int, args[:4])
        steps = int(args[4]) if len(args) > 4 else 8
        return "combo.swipe(%r, 30)" % (_points(x0, y0, x1, y1, steps),)
    if cmd == "type":
        text = " ".join(args)
        if any(ord(c) > 127 for c in text):
            raise SystemExit("HID keyboard can only send ASCII; use the HDC text channel for Chinese")
        return "combo.type_text(%r)" % (text,)
    if cmd == "key":
        name = args[0]
        times = int(args[1]) if len(args) > 1 else 1
        return "combo.key(%r, %d)" % (name, times)
    if cmd == "paste":
        return "combo.paste()"
    if cmd == "unlock":
        digits = args[0] if args else ""
        if not digits.isdigit():
            raise SystemExit("unlock needs a numeric PIN")
        return "combo.unlock(%r)" % (digits,)
    if cmd == "dtap":
        x = int(args[0]) if len(args) > 0 else 660
        y = int(args[1]) if len(args) > 1 else 1000
        return "combo.double_tap(%d, %d)" % (x, y)
    if cmd == "pin":
        digits = args[0] if args else ""
        if not digits.isdigit():
            raise SystemExit("pin needs a numeric PIN")
        return "combo.pin_only(%r)" % (digits,)
    if cmd == "wakepin":
        digits = args[0] if args else ""
        if not digits.isdigit():
            raise SystemExit("wakepin needs a numeric PIN")
        return "combo.wake_unlock(%r)" % (digits,)
    if cmd == "taptype":
        x, y = int(args[0]), int(args[1])
        text = " ".join(args[2:])
        if any(ord(c) > 127 for c in text):
            raise SystemExit("HID keyboard can only send ASCII")
        return "combo.tap_type(%d, %d, %r)" % (x, y, text)
    if cmd == "diag":
        return "combo.diag()"
    raise SystemExit("unknown command: " + cmd)


def main():
    if len(sys.argv) < 2:
        raise SystemExit(__doc__)
    cmd = sys.argv[1].lower()
    body = _PREFIX + build(cmd, sys.argv[2:]) + _SUFFIX
    proc = subprocess.run([_PY, "-m", "mpremote", "connect", _COM, "exec", body])
    return proc.returncode


if __name__ == "__main__":
    sys.exit(main())
