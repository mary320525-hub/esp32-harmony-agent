import time
import usb.device
from usb.device.mouse import MouseInterface

m = MouseInterface()
dev = usb.device.get()

# Force a real detach/reattach so the phone enumerates us as a mouse
dev.active(False)
time.sleep_ms(1500)
dev.init(
    m,
    builtin_driver=False,
    manufacturer_str="WorkBuddy",
    product_str="WB Mouse",
    serial_str="s3-mouse-04",
)

t0 = time.ticks_ms()
while not m.is_open() and time.ticks_diff(time.ticks_ms(), t0) < 15000:
    time.sleep_ms(100)
print("is_open =", m.is_open())

if not m.is_open():
    print("ERROR: host did not configure mouse")
else:
    time.sleep_ms(800)

    # slam to (0,0)
    for i in range(20):
        m.move_by(-127, -127)
        time.sleep_ms(20)
    time.sleep_ms(300)
    print("zeroed")

    # Calibrated on this phone: 1 HID relative unit ~= 6 physical pixels.
    # quitEditor centre (108,210)px -> (18,35) units
    m.move_by(18, 21)
    time.sleep_ms(150)
    m.move_by(0, 14)
    time.sleep_ms(400)
    print("at back arrow")

    # 1st click dismisses the popup menu, 2nd click hits the back button
    for n in range(2):
        m.click_left(True)
        time.sleep_ms(150)
        m.click_left(False)
        time.sleep_ms(900)
        print("click", n + 1)

    for i in range(12):
        m.send_report(0, 0)
        time.sleep_ms(500)
    print("done")
