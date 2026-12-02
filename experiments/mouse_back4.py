import time
import usb.device
from usb.device.mouse import MouseInterface

m = MouseInterface()
dev = usb.device.get()

dev.active(False)
time.sleep_ms(1500)
dev.init(
    m,
    builtin_driver=False,
    manufacturer_str="WorkBuddy",
    product_str="WB Mouse",
    serial_str="s3-mouse-05",
)

t0 = time.ticks_ms()
while not m.is_open() and time.ticks_diff(time.ticks_ms(), t0) < 15000:
    time.sleep_ms(100)
print("is_open =", m.is_open())

if not m.is_open():
    print("ERROR: host did not configure mouse")
else:
    time.sleep_ms(800)

    for i in range(20):
        m.move_by(-127, -127)
        time.sleep_ms(20)
    time.sleep_ms(300)
    print("zeroed")

    # Keep every report LARGE so the phone's velocity-based pointer
    # acceleration stays the same (~6 px per unit) for all moves.
    # Forward swing to a known spot, then a big back-swing whose NET
    # displacement is (17,37) units ~= (102,222) px = quitEditor centre.
    m.move_by(108, 127)
    time.sleep_ms(150)
    m.move_by(0, 83)
    time.sleep_ms(400)

    m.move_by(-91, -127)
    time.sleep_ms(150)
    m.move_by(0, -46)
    time.sleep_ms(400)
    print("net (17,37) units, expect ~(102,222) px")

    m.click_left(True)
    time.sleep_ms(150)
    m.click_left(False)
    print("left click sent")

    for i in range(12):
        m.send_report(0, 0)
        time.sleep_ms(500)
    print("done")
