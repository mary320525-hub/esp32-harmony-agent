import time
import usb.device
from usb.device.hid import HIDInterface

# Single-finger absolute HID touch screen.
# Logical max of X/Y is set to the real panel size (1320x2232), so the
# values in the report ARE physical pixels - no relative/acceleration math.
_DESC = bytes(
    [
        0x05, 0x0D,              # Usage Page (Digitizer)
        0x09, 0x04,              # Usage (Touch Screen)
        0xA1, 0x01,              # Collection (Application)
        0x09, 0x22,              #   Usage (Finger)
        0xA1, 0x02,              #   Collection (Logical)
        0x09, 0x42,              #     Usage (Tip Switch)
        0x15, 0x00,              #     Logical Minimum (0)
        0x25, 0x01,              #     Logical Maximum (1)
        0x75, 0x01,              #     Report Size (1)
        0x95, 0x01,              #     Report Count (1)
        0x81, 0x02,              #     Input (Data,Var,Abs)
        0x95, 0x07,              #     Report Count (7)
        0x81, 0x01,              #     Input (Cnst,Ary,Abs) padding
        0x09, 0x51,              #     Usage (Contact ID)
        0x75, 0x08,              #     Report Size (8)
        0x95, 0x01,              #     Report Count (1)
        0x25, 0x7F,              #     Logical Maximum (127)
        0x81, 0x02,              #     Input (Data,Var,Abs)
        0x05, 0x01,              #     Usage Page (Generic Desktop)
        0x15, 0x00,              #     Logical Minimum (0)
        0x26, 0x28, 0x05,        #     Logical Maximum (1320)
        0x75, 0x10,              #     Report Size (16)
        0x95, 0x01,              #     Report Count (1)
        0x09, 0x30,              #     Usage (X)
        0x81, 0x02,              #     Input (Data,Var,Abs)
        0x26, 0xB8, 0x08,        #     Logical Maximum (2232)
        0x09, 0x31,              #     Usage (Y)
        0x81, 0x02,              #     Input (Data,Var,Abs)
        0xC0,                    #   End Collection (Logical)
        0xC0,                    # End Collection (Application)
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
        down = self.report(True, x, y)
        time.sleep_ms(hold_ms)
        up = self.report(False, x, y)
        return down, up


t = TouchScreen()
dev = usb.device.get()

# Force a real detach/reattach so the phone enumerates a NEW device type
dev.active(False)
time.sleep_ms(1500)
dev.init(
    t,
    builtin_driver=False,
    manufacturer_str="WorkBuddy",
    product_str="WB Touch",
    serial_str="s3-touch-01",
)

t0 = time.ticks_ms()
while not t.is_open() and time.ticks_diff(time.ticks_ms(), t0) < 15000:
    time.sleep_ms(100)
print("is_open =", t.is_open())

if not t.is_open():
    print("ERROR: host did not configure touch screen")
else:
    time.sleep_ms(900)
    # tap the top-left back button: bounds [48,150][168,270] -> (108,210)
    a, b = t.tap(108, 210)
    print("tap down/up =", a, b)

    for i in range(12):
        t.report(False, 108, 210)
        time.sleep_ms(500)
    print("done")
