import time
import usb.device
from usb.device.mouse import MouseInterface

m = MouseInterface()
usb.device.get().init(m, builtin_driver=False, product_str="WB Mouse")

t0 = time.ticks_ms()
while not m.is_open() and time.ticks_diff(time.ticks_ms(), t0) < 12000:
    time.sleep_ms(100)
print("is_open =", m.is_open())

if m.is_open():
    print("holding mouse identity for 60s (zero-motion keepalive)")
    for i in range(120):
        m.send_report(0, 0)
        time.sleep_ms(500)
    print("hold done")
else:
    print("ERROR: host did not configure mouse")
