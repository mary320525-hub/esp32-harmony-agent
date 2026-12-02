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
    # relative mouse has no absolute position: slam to top-left corner
    for i in range(18):
        m.move_by(-127, -127)
        time.sleep_ms(25)
    time.sleep_ms(150)
    print("pointer zeroed to top-left")

    # move to approx (110, 220): back button of the note editor
    m.move_by(110, 127)
    time.sleep_ms(80)
    m.move_by(0, 93)
    time.sleep_ms(80)
    print("moved to approx (110, 220)")

    m.click_left(True)
    time.sleep_ms(120)
    m.click_left(False)
    print("left click sent")

    time.sleep_ms(2500)
    print("done")
