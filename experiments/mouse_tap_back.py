import time
import usb.device
from usb.device.mouse import MouseInterface

m = MouseInterface()
usb.device.get().init(
    m,
    builtin_driver=False,
    manufacturer_str="WorkBuddy",
    product_str="WB Mouse",
    serial_str="s3-mouse-02",
)

t0 = time.ticks_ms()
while not m.is_open() and time.ticks_diff(time.ticks_ms(), t0) < 15000:
    time.sleep_ms(100)
print("is_open =", m.is_open())

if not m.is_open():
    print("ERROR: host did not configure mouse")
else:
    # 1) slam pointer to top-left corner
    for i in range(20):
        m.move_by(-127, -127)
        time.sleep_ms(20)
    time.sleep_ms(250)
    print("zeroed to (0,0)")

    # 2) walk to the back arrow of the note editor: about (95, 190) on 1320x2232
    m.move_by(95, 127)
    time.sleep_ms(120)
    m.move_by(0, 63)
    time.sleep_ms(300)
    print("at back arrow")

    # 3) left click
    m.click_left(True)
    time.sleep_ms(120)
    m.click_left(False)
    print("left click sent")

    # 4) keep the mouse identity alive so the cursor stays on screen
    for i in range(40):
        m.send_report(0, 0)
        time.sleep_ms(500)
    print("done")
