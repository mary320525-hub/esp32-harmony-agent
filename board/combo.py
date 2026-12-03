"""Composite HID device: absolute touch screen + boot keyboard.

One USB enumeration exposes two independent HID interfaces. Each has its own
interrupt endpoint, so no Report ID prefix is needed in any report.

Board-side module. Copy to :combo.py, then drive it with comboctl.py.
"""
import time
import usb.device
from usb.device.hid import HIDInterface
from usb.device.keyboard import KeyboardInterface, KeyCode

_DESC = bytes([
    0x05, 0x0D,              # Usage Page (Digitizer)
    0x09, 0x04,              # Usage (Touch Screen)
    0xA1, 0x01,              # Collection (Application)
    0x09, 0x22,              #   Usage (Finger)
    0xA1, 0x02,              #   Collection (Logical)
    0x09, 0x42,              #     Usage (Tip Switch)
    0x15, 0x00,
    0x25, 0x01,
    0x75, 0x01,
    0x95, 0x01,
    0x81, 0x02,
    0x95, 0x07,
    0x81, 0x01,              #     padding
    0x09, 0x51,              #     Usage (Contact ID)
    0x75, 0x08,
    0x95, 0x01,
    0x25, 0x7F,
    0x81, 0x02,
    0x05, 0x01,              #     Usage Page (Generic Desktop)
    0x15, 0x00,
    0x26, 0x28, 0x05,        #     Logical Maximum (1320)
    0x75, 0x10,
    0x95, 0x01,
    0x09, 0x30,              #     Usage (X)
    0x81, 0x02,
    0x26, 0xB8, 0x08,        #     Logical Maximum (2232)
    0x09, 0x31,              #     Usage (Y)
    0x81, 0x02,
    0xC0,
    0xC0,
])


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
        self.report(True, x, y)
        time.sleep_ms(45)
        for px, py in pts[1:]:
            self.report(True, px, py)
            time.sleep_ms(step_ms)
        time.sleep_ms(45)
        self.report(False, px, py)


_t = None
_k = None


def init(verbose=True, wait_ms=20000):
    global _t, _k
    t = TouchScreen()
    k = KeyboardInterface()
    d = usb.device.get()
    d.active(False)
    time.sleep_ms(1500)
    d.init(t, k, builtin_driver=False,
           manufacturer_str="WorkBuddy",
           product_str="WB Combo",
           serial_str="s3-combo-01")
    t0 = time.ticks_ms()
    while (not t.is_open() or not k.is_open()) and \
            time.ticks_diff(time.ticks_ms(), t0) < wait_ms:
        time.sleep_ms(100)
    ok = t.is_open() and k.is_open()
    if verbose:
        print("touch_open =", t.is_open(), "kbd_open =", k.is_open())
    if ok:
        time.sleep_ms(900)
        _t, _k = t, k
    return ok


def _need():
    if _t is None or _k is None:
        raise RuntimeError("combo.init() failed or not called")
    return _t, _k


def status():
    """True when both interfaces are still enumerated and open."""
    try:
        return bool(_t is not None and _k is not None
                    and _t.is_open() and _k.is_open())
    except Exception:
        return False


def ensure(verbose=False, wait_ms=20000):
    """Reuse the boot-time device when it is alive, otherwise initialise once.

    Called from boot.py so that host commands never pay for re-enumeration
    (~2.4s) and never clear the phone's IME composition buffer.
    """
    if status():
        return True
    return init(verbose=verbose, wait_ms=wait_ms)


def release():
    """Lift a possibly pressed finger so the phone is never left stuck."""
    if _t is not None:
        try:
            _t.report(False, 660, 1100)
        except Exception:
            pass


def tap(x, y, hold_ms=90):
    t, _ = _need()
    print("tap", x, y, "=", t.tap(x, y, hold_ms))


def swipe(pts, step_ms=28):
    t, _ = _need()
    t.swipe(pts, step_ms)
    print("swipe", pts[0], "->", pts[-1])


def home():
    swipe([(660, y) for y in (2210, 2050, 1850, 1600, 1350, 1100, 900, 750)])


def notify():
    swipe([(660, y) for y in (40, 200, 450, 750, 1050, 1350)])


_NAMED = {
    "ENTER": KeyCode.ENTER,
    "ESC": KeyCode.ESCAPE,
    "BACKSPACE": KeyCode.BACKSPACE,
    "TAB": KeyCode.TAB,
    "SPACE": KeyCode.SPACE,
    "LEFT": KeyCode.LEFT,
    "RIGHT": KeyCode.RIGHT,
    "UP": KeyCode.UP,
    "DOWN": KeyCode.DOWN,
    "HOME": KeyCode.HOME,
    "END": KeyCode.END,
    "DELETE": KeyCode.DELETE,
}

_MAP = {}
for _i in range(26):
    _MAP[chr(97 + _i)] = (4 + _i, False)
    _MAP[chr(65 + _i)] = (4 + _i, True)
for _c, _kc in (("1", 30), ("2", 31), ("3", 32), ("4", 33), ("5", 34),
                ("6", 35), ("7", 36), ("8", 37), ("9", 38), ("0", 39)):
    _MAP[_c] = (_kc, False)
for _c, _kc in ((" ", 44), ("-", 45), ("=", 46), ("[", 47), ("]", 48),
                ("\\", 49), (";", 51), ("'", 52), ("`", 53), (",", 54),
                (".", 55), ("/", 56)):
    _MAP[_c] = (_kc, False)
for _c, _kc in (("!", 30), ("@", 31), ("#", 32), ("$", 33), ("%", 34),
                ("^", 35), ("&", 36), ("*", 37), ("(", 38), (")", 39),
                ("_", 45), ("+", 46), ("{", 47), ("}", 48), ("|", 49),
                (":", 51), ('"', 52), ("~", 53), ("<", 54), (">", 55),
                ("?", 56)):
    _MAP[_c] = (_kc, True)
_MAP["\n"] = (KeyCode.ENTER, False)
_MAP["\t"] = (KeyCode.TAB, False)


def type_text(s, delay_ms=45):
    _, k = _need()
    done = []
    failed = []
    for ch in s:
        ent = _MAP.get(ch)
        if ent is None:
            done.append("?")
            continue
        code, shift = ent
        keys = [KeyCode.LEFT_SHIFT, code] if shift else [code]
        ok_down = k.send_keys(keys)
        time.sleep_ms(20)
        ok_up = k.send_keys(())
        if not (ok_down and ok_up):
            failed.append(ch)
        time.sleep_ms(delay_ms)
        done.append(ch)
    print("typed:", "".join(done), "| failed:", "".join(failed) if failed else "none")
    return not failed


def key(name, times=1):
    _, k = _need()
    code = _NAMED.get(name.upper())
    if code is None:
        raise ValueError("unknown key: " + name)
    for _ in range(times):
        k.send_keys([code])
        time.sleep_ms(35)
        k.send_keys(())
        time.sleep_ms(70)
    print("key", name, "x", times)


def paste():
    _, k = _need()
    k.send_keys([KeyCode.LEFT_CTRL, KeyCode.V])
    time.sleep_ms(45)
    k.send_keys(())
    print("paste: ctrl+v")


def unlock(digits):
    """Swipe up on the lock screen, type the PIN, then press Enter.

    Kept in a single call so the composite device is enumerated only once
    and the PIN field never loses focus mid-sequence.
    """
    swipe([(660, y) for y in (2210, 1950, 1600, 1300, 1000, 780)], 32)
    time.sleep_ms(1000)
    type_text(digits)
    time.sleep_ms(350)
    key("ENTER")


def tap_type(x, y, text, settle_ms=1500):
    """Tap a field with the touch interface, then type with the keyboard.

    Both go through the SAME enumeration, proving both interfaces are live
    at the same time.
    """
    t, _ = _need()
    a, b = t.tap(x, y)
    print("tap", x, y, "=", a, b)
    time.sleep_ms(settle_ms)
    type_text(text)


def double_tap(x=660, y=1000, gap_ms=130, hold_ms=60):
    """Two taps close together - used to wake the AOD / lock screen."""
    t, _ = _need()
    a = t.tap(x, y, hold_ms)
    time.sleep_ms(gap_ms)
    b = t.tap(x, y, hold_ms)
    print("double_tap", x, y, "=", a, b)


def pin_only(digits):
    """Type PIN and press Enter, assuming the PIN pad is already visible."""
    type_text(digits)
    time.sleep_ms(350)
    key("ENTER")


def wake_unlock(digits):
    """Double-tap to light screen, swipe up to reveal PIN pad, then type PIN."""
    double_tap(660, 1000)
    time.sleep_ms(800)
    swipe([(660, y) for y in (2210, 1950, 1600, 1300, 1000, 780)], 32)
    time.sleep_ms(1000)
    type_text(digits)
    time.sleep_ms(350)
    key("ENTER")


def probe(timeout_ms=300):
    """True only when the host is really draining both IN endpoints.

    ``is_open()`` keeps returning True after the cable is pulled: the device
    stays "configured" until something resets it, so it cannot answer
    "is the phone still attached?". A short-timeout report can: ``send_report``
    returns False when nobody polls the endpoint (measured 2026-12-03:
    attached -> True/0ms, unplugged -> False and busy stays True).
    """
    t, k = _need()
    tb = bytearray(6)
    tb[0] = 0
    tb[1] = 1
    tb[2] = 660 & 0xFF
    tb[3] = (660 >> 8) & 0xFF
    tb[4] = 1000 & 0xFF
    tb[5] = (1000 >> 8) & 0xFF
    ok_touch = t.send_report(tb, timeout_ms)
    ok_kbd = k.send_report(bytearray(8), timeout_ms)
    return (ok_touch, ok_kbd)


def diag(n=3):
    """Probe whether BOTH IN endpoints are being drained by the host."""
    t, k = _need()
    print("open t/k:", t.is_open(), k.is_open())
    tb = bytearray(6)
    tb[0] = 0
    tb[1] = 1
    tb[2] = 660 & 0xFF
    tb[3] = (660 >> 8) & 0xFF
    tb[4] = 1000 & 0xFF
    tb[5] = (1000 >> 8) & 0xFF
    kb = bytearray(8)
    for i in range(n):
        t0 = time.ticks_ms()
        rt = t.send_report(tb, 1500)
        dtt = time.ticks_diff(time.ticks_ms(), t0)
        t1 = time.ticks_ms()
        rk = k.send_report(kb, 1500)
        dtk = time.ticks_diff(time.ticks_ms(), t1)
        print(i, "TOUCH:", rt, dtt, "busy", t.busy(),
              "| KBD:", rk, dtk, "busy", k.busy(),
              "| open t/k", t.is_open(), k.is_open())
        time.sleep_ms(250)


def keepalive(seconds=1):
    t, _ = _need()
    for _ in range(int(seconds * 5)):
        t.report(False, 660, 1100)
        time.sleep_ms(200)
