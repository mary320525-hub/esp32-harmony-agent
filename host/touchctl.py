"""One-shot HID touch controller for the ESP32-S3 board.

Usage (from PC):
    python touchctl.py home                     # swipe up from bottom edge -> desktop
    python touchctl.py tap 108 210             # tap an absolute pixel coordinate
    python touchctl.py swipe 660 2210 660 750  # arbitrary swipe
    python touchctl.py notify                  # pull down notification shade
    python touchctl.py swipe 660 2210 660 750 12   # optional step count

The phone screen is 1320x2232; the HID report carries absolute pixel
coordinates, so no mouse acceleration / 6x scaling math is needed.

Configuration via environment variables:
    WB_PYTHON  python.exe that has mpremote installed
    WB_COM     serial port of the board (e.g. COM9)
    WB_TMP     path for the generated temporary MicroPython script
"""

import os
import subprocess
import sys
import tempfile

_PY = os.environ.get("WB_PYTHON", r"E:\Projects\esptool-env\Scripts\python.exe")
_COM = os.environ.get("WB_COM", "COM9")
_TMP = os.environ.get("WB_TMP", os.path.join(tempfile.gettempdir(), "_touch_action.py"))

_HEADER = r'''import time
import usb.device
from usb.device.hid import HIDInterface

_DESC = bytes(
    [
        0x05, 0x0D,
        0x09, 0x04,
        0xA1, 0x01,
        0x09, 0x22,
        0xA1, 0x02,
        0x09, 0x42,
        0x15, 0x00,
        0x25, 0x01,
        0x75, 0x01,
        0x95, 0x01,
        0x81, 0x02,
        0x95, 0x07,
        0x81, 0x01,
        0x09, 0x51,
        0x75, 0x08,
        0x95, 0x01,
        0x25, 0x7F,
        0x81, 0x02,
        0x05, 0x01,
        0x15, 0x00,
        0x26, 0x28, 0x05,
        0x75, 0x10,
        0x95, 0x01,
        0x09, 0x30,
        0x81, 0x02,
        0x26, 0xB8, 0x08,
        0x09, 0x31,
        0x81, 0x02,
        0xC0,
        0xC0,
    ]
)


class TouchScreen(HIDInterface):
    def __init__(self):
        super().__init__(_DESC, protocol=0)

    def report(self, tip, x, y, cid=1):
        b = bytearray(6)
        b[0] = 1 if tip else 0
        b[1] = cid
        b[2] = x & 0xFF
        b[3] = (x >> 8) & 0xFF
        b[4] = y & 0xFF
        b[5] = (y >> 8) & 0xFF
        return self.send_report(b)

    def tap(self, x, y, hold_ms=90):
        a = self.report(True, x, y)
        time.sleep_ms(hold_ms)
        b = self.report(False, x, y)
        return a, b

    def swipe(self, pts, step_ms=28):
        x, y = pts[0]
        print("down", x, y, "=", self.report(True, x, y))
        time.sleep_ms(45)
        for px, py in pts[1:]:
            print("move", px, py, "=", self.report(True, px, py))
            time.sleep_ms(step_ms)
        time.sleep_ms(45)
        print("up", px, py, "=", self.report(False, px, py))

    def idle(self, seconds=6, x=660, y=1100):
        for i in range(int(seconds * 2)):
            self.report(False, x, y)
            time.sleep_ms(500)


def connect():
    t = TouchScreen()
    dev = usb.device.get()
    dev.active(False)
    time.sleep_ms(1500)
    dev.init(t, builtin_driver=False,
             manufacturer_str="WorkBuddy",
             product_str="WB Touch",
             serial_str="s3-touch")
    t0 = time.ticks_ms()
    while not t.is_open() and time.ticks_diff(time.ticks_ms(), t0) < 15000:
        time.sleep_ms(100)
    print("is_open =", t.is_open())
    if not t.is_open():
        return None
    time.sleep_ms(900)
    return t
'''


def _points(x0, y0, x1, y1, steps=8):
    return [
        (int(x0 + (x1 - x0) * i / (steps - 1)),
         int(y0 + (y1 - y0) * i / (steps - 1)))
        for i in range(steps)
    ]


def build(cmd, args):
    if cmd == "tap":
        x, y = int(args[0]), int(args[1])
        return "print('tap', t.tap(%d, %d))" % (x, y)
    if cmd == "home":
        pts = [(660, y) for y in (2210, 2050, 1850, 1600, 1350, 1100, 900, 750)]
        return "t.swipe(%r)" % (pts,)
    if cmd == "notify":
        pts = [(660, y) for y in (40, 200, 450, 750, 1050, 1350)]
        return "t.swipe(%r)" % (pts,)
    if cmd == "swipe":
        x0, y0, x1, y1 = map(int, args[:4])
        steps = int(args[4]) if len(args) > 4 else 8
        return "t.swipe(%r)" % (_points(x0, y0, x1, y1, steps),)
    raise SystemExit("unknown command: %s" % cmd)


def main():
    cmd = (sys.argv[1] if len(sys.argv) > 1 else "home").lower()
    args = sys.argv[2:]
    body = build(cmd, args)
    code = (
        _HEADER
        + "\nt = connect()\n"
        + "if t:\n    "
        + body.replace("\n", "\n    ")
        + "\n    t.idle()\n    print('done')\n"
        + "else:\n    print('ERROR: no touch device')\n"
    )
    with open(_TMP, "w", encoding="ascii") as f:
        f.write(code)
    subprocess.run([_PY, "-m", "mpremote", "connect", _COM, "run", _TMP])


if __name__ == "__main__":
    main()
