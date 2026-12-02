import time
import usb.device
from usb.device.mouse import MouseInterface

m = MouseInterface()
usb.device.get().init(
    m,
    builtin_driver=False,
    manufacturer_str="WorkBuddy",
    product_str="WB Mouse Diag",
    serial_str="s3-diag",
)

t0 = time.ticks_ms()
while not m.is_open() and time.ticks_diff(time.ticks_ms(), t0) < 12000:
    time.sleep_ms(100)
print("is_open =", m.is_open())
print("int_ep  =", m._int_ep)

ok = 0
for i in range(12):
    r = m.move_by(20, 0)
    print("move", i, "ret =", r, "busy =", m.busy())
    if r:
        ok += 1
    time.sleep_ms(300)

print("SUCCESS", ok, "/ 12")
