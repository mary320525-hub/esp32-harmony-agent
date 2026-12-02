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
    serial_str="s3-mouse-07",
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

    # aim for the very bottom edge, clamped by the system
    m.move_by(110, 127)
    time.sleep_ms(150)
    m.move_by(0, 127)
    time.sleep_ms(150)
    m.move_by(0, 118)
    time.sleep_ms(300)
    print("at bottom edge")

    # hold, then emit a continuous stream of MOVE reports like a finger swipe
    m.click_left(True)
    time.sleep_ms(120)
    for i in range(5):
        m.move_by(0, -80)
        time.sleep_ms(30)
    m.click_left(False)
    print("swipe up done (5 move reports)")

    time.sleep_ms(1500)
    for i in range(10):
        m.send_report(0, 0)
        time.sleep_ms(500)
    print("done")
