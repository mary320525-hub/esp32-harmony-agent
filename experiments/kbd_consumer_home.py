import time
import usb.device
from usb.device.hid import HIDInterface

# Minimal HID Consumer Control descriptor: one 16-bit usage code per report.
# Android/HarmonyOS maps usage 0x0223 (AC Home) to KEYCODE_HOME.
_DESC = bytes(
    [
        0x05, 0x0C,  # Usage Page (Consumer)
        0x09, 0x01,  # Usage (Consumer Control)
        0xA1, 0x01,  # Collection (Application)
        0x15, 0x00,  # Logical Minimum (0)
        0x26, 0xFF, 0x03,  # Logical Maximum (1023)
        0x75, 0x10,  # Report Size (16)
        0x95, 0x01,  # Report Count (1)
        0x81, 0x00,  # Input (Data, Array, Absolute)
        0xC0,  # End Collection
    ]
)


class ConsumerControl(HIDInterface):
    def __init__(self):
        super().__init__(_DESC, protocol=0)

    def tap(self, usage, hold_ms=100):
        ok = self.send_report(bytes([usage & 0xFF, (usage >> 8) & 0xFF]))
        time.sleep_ms(hold_ms)
        self.send_report(bytes([0, 0]))
        return ok


c = ConsumerControl()
dev = usb.device.get()

dev.active(False)
time.sleep_ms(1500)
dev.init(
    c,
    builtin_driver=False,
    manufacturer_str="WorkBuddy",
    product_str="WB Consumer",
    serial_str="s3-consumer",
)

t0 = time.ticks_ms()
while not c.is_open() and time.ticks_diff(time.ticks_ms(), t0) < 15000:
    time.sleep_ms(100)
print("is_open =", c.is_open())

if not c.is_open():
    print("ERROR: host did not configure consumer control")
else:
    time.sleep_ms(900)
    print("AC_HOME tap =", c.tap(0x0223))
    time.sleep_ms(1500)
    for i in range(6):
        c.send_report(bytes([0, 0]))
        time.sleep_ms(500)
    print("done")
