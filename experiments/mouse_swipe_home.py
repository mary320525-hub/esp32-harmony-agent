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
    serial_str="s3-mouse-06",
)

t0 = time.ticks_ms()
while not m.is_open() and time.ticks_diff(time.ticks_ms(), t0) < 15000:
    time.sleep_ms(100)
print("is_open =", m.is_open())

if not m.is_open():
    print("ERROR: host did not configure mouse")
else:
    time.sleep_ms(800)

    # 1) zero to top-left
    for i in range(20):
        m.move_by(-127, -127)
        time.sleep_ms(20)
    time.sleep_ms(300)
    print("zeroed")

    # 2) walk to the very bottom centre: (660, 2202)px ~= (110, 367) units
    m.move_by(110, 127)
    time.sleep_ms(150)
    m.move_by(0, 127)
    time.sleep_ms(150)
    m.move_by(0, 113)
    time.sleep_ms(250)
    print("at bottom centre")

    # 3) hold left button and swipe UP fast (gesture-nav style)
    m.click_left(True)
    time.sleep_ms(50)
    m.move_by(0, -127)
    time.sleep_ms(35)
    m.move_by(0, -127)
    time.sleep_ms(35)
    m.move_by(0, -40)
    time.sleep_ms(35)
    m.click_left(False)
    print("swipe up done")

    time.sleep_ms(1500)
    for i in range(10):
        m.send_report(0, 0)
        time.sleep_ms(500)
    print("done")
