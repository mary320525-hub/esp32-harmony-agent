import time
import usb.device
from usb.device.mouse import MouseInterface

m = MouseInterface()
usb.device.get().init(
    m,
    builtin_driver=False,
    manufacturer_str="WorkBuddy",
    product_str="WB Mouse",
    serial_str="s3-mouse-01",
)

t0 = time.ticks_ms()
while not m.is_open() and time.ticks_diff(time.ticks_ms(), t0) < 15000:
    time.sleep_ms(100)
print("is_open =", m.is_open())

if not m.is_open():
    print("ERROR: host did not configure mouse")
else:
    # relative mouse has no absolute position: slam to top-left corner
    for i in range(20):
        m.move_by(-127, -127)
        time.sleep_ms(20)
    time.sleep_ms(200)
    print("pointer zeroed to top-left, start drawing")

    # slow, large, unmistakable squares (~30s total) so the pointer-location
    # overlay on the phone shows a clear trail and coordinate readout
    for loop in range(6):
        for i in range(8):
            m.move_by(100, 0)
            time.sleep_ms(150)
        for i in range(8):
            m.move_by(0, 100)
            time.sleep_ms(150)
        for i in range(8):
            m.move_by(-100, 0)
            time.sleep_ms(150)
        for i in range(8):
            m.move_by(0, -100)
            time.sleep_ms(150)
        print("square", loop + 1, "of 6 done")

    print("demo done")
