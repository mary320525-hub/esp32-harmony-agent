import sys
import time

if "/lib" not in sys.path:
    sys.path.insert(0, "/lib")

import usb.device
from usb.device.mouse import MouseInterface

print("sys.path:", sys.path)

m = MouseInterface()
dev = usb.device.get()
dev.init(
    m,
    builtin_driver=False,
    manufacturer_str="WorkBuddy",
    product_str="ESP32 Mouse",
    serial_str="s3-0001",
)
print("USB configured as a 3-button mouse")
print("waiting up to 25s for the host (phone) to open the interface...")

t0 = time.ticks_ms()
opened = False
while time.ticks_diff(time.ticks_ms(), t0) < 25000:
    if m.is_open():
        opened = True
        break
    time.sleep_ms(250)

print("is_open =", opened)

if opened:
    print("HOST ACCEPTED THE MOUSE - moving a small square now")
    steps = ((20, 0), (20, 0), (0, 20), (0, 20), (-20, 0), (-20, 0), (0, -20), (0, -20))
    for dx, dy in steps:
        ok = m.move_by(dx, dy)
        print("  move", dx, dy, "->", ok)
        time.sleep_ms(400)
    print("square done")
else:
    print("no host opened the mouse within 25s")
