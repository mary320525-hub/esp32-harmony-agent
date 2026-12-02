import time
import usb.device
from usb.device.mouse import MouseInterface

m = MouseInterface()
dev = usb.device.get()

# Force a REAL unplug/replug: hold the USB device inactive long enough for the
# phone to notice the device removal and enumerate it fresh as a mouse.
try:
    dev.active(False)
    print("USB detached")
except Exception as e:
    print("active(False):", e)
time.sleep_ms(1500)

dev.init(
    m,
    builtin_driver=False,
    manufacturer_str="WorkBuddy",
    product_str="WB Mouse",
    serial_str="s3-mouse-03",
)
print("USB re-attached as mouse")

t0 = time.ticks_ms()
while not m.is_open() and time.ticks_diff(time.ticks_ms(), t0) < 15000:
    time.sleep_ms(100)
print("is_open =", m.is_open())

if not m.is_open():
    print("ERROR: host did not configure mouse")
else:
    # settle after enumeration
    time.sleep_ms(800)

    # slam pointer to top-left corner
    for i in range(20):
        m.move_by(-127, -127)
        time.sleep_ms(20)
    time.sleep_ms(300)
    print("zeroed")

    # quitEditor button bounds [48,150][168,270] -> centre (108,210)
    m.move_by(108, 127)
    time.sleep_ms(150)
    m.move_by(0, 83)
    time.sleep_ms(400)
    print("at (108,210)")

    m.click_left(True)
    time.sleep_ms(150)
    m.click_left(False)
    print("left click sent")

    for i in range(20):
        m.send_report(0, 0)
        time.sleep_ms(500)
    print("done")
