import time
import usb.device
from usb.device.mouse import MouseInterface

m = MouseInterface()
usb.device.get().init(m, builtin_driver=False, product_str="WB Mouse")

t0 = time.ticks_ms()
while not m.is_open() and time.ticks_diff(time.ticks_ms(), t0) < 12000:
    time.sleep_ms(100)
print("is_open =", m.is_open())

if not m.is_open():
    print("ERROR: host did not configure mouse")
else:
    print("HOST ACCEPTED MOUSE, sweeping...")
    for i in range(240):
        dx = 110 if (i // 12) % 2 == 0 else -110
        dy = 55 if (i // 24) % 2 == 0 else -55
        m.move_by(dx, dy)
        time.sleep_ms(60)
        if i % 40 == 0:
            print("move step", i)
    print("sweep done")
