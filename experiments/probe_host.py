"""Probe: does the USB host see the device at all?

Counts host-side USB events for 20s after enumeration starts:
  reset = host saw the device and started enumerating (earliest possible signal)
  ctrl  = control requests received (GET_DESCRIPTOR / SET_ADDRESS / ...)
  open  = host sent SET_CONFIGURATION (interface is live)
"""
import time
import usb.device
from usb.device.hid import HIDInterface

_DESC = bytes([
    0x05, 0x0D, 0x09, 0x04, 0xA1, 0x01, 0x09, 0x22, 0xA1, 0x02,
    0x09, 0x42, 0x15, 0x00, 0x25, 0x01, 0x75, 0x01, 0x95, 0x01,
    0x81, 0x02, 0x95, 0x07, 0x81, 0x01, 0x09, 0x51, 0x75, 0x08,
    0x95, 0x01, 0x25, 0x7F, 0x81, 0x02, 0x05, 0x01, 0x15, 0x00,
    0x26, 0x28, 0x05, 0x75, 0x10, 0x95, 0x01, 0x09, 0x30, 0x81,
    0x02, 0x26, 0xB8, 0x08, 0x09, 0x31, 0x81, 0x02, 0xC0, 0xC0,
])


class TouchScreen(HIDInterface):
    def __init__(self):
        super().__init__(_DESC, protocol=0)

    def on_open(self):
        cnt["open"] += 1
        super().on_open()


cnt = {"reset": 0, "ctrl": 0, "open": 0}
t = TouchScreen()
dev = usb.device.get()

_orig_reset = dev._reset_cb
_orig_ctrl = dev._control_xfer_cb


def _reset():
    cnt["reset"] += 1
    _orig_reset()


def _ctrl(stage, request):
    cnt["ctrl"] += 1
    return _orig_ctrl(stage, request)


dev._reset_cb = _reset
dev._control_xfer_cb = _ctrl

dev.active(False)
time.sleep_ms(1500)
dev.init(t, builtin_driver=False,
         manufacturer_str="WorkBuddy", product_str="WB Touch", serial_str="s3-touch")
print("enumeration started (single-interface touch)")

for i in range(60):
    time.sleep_ms(1000)
    if (i + 1) % 5 == 0 or cnt["reset"] or t.is_open():
        print("%2ds reset=%d ctrl=%d open=%d is_open=%s" % (
            i + 1, cnt["reset"], cnt["ctrl"], cnt["open"], t.is_open()))
    if t.is_open():
        time.sleep_ms(1500)
        print("CONFIGURED. touch reports can flow now.")
        break
