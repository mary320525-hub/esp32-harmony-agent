import time
import usb.device
from usb.device.keyboard import KeyboardInterface

k = KeyboardInterface()
dev = usb.device.get()

dev.active(False)
time.sleep_ms(1500)
dev.init(
    k,
    builtin_driver=False,
    manufacturer_str="WorkBuddy",
    product_str="WB Keys",
    serial_str="s3-keys-02",
)

t0 = time.ticks_ms()
while not k.is_open() and time.ticks_diff(time.ticks_ms(), t0) < 15000:
    time.sleep_ms(100)
print("is_open =", k.is_open())

if not k.is_open():
    print("ERROR: host did not configure keyboard")
else:
    time.sleep_ms(800)
    # HID usage 0x29 = Escape = KEYCODE_BACK on Android/HarmonyOS
    for n in range(3):
        a = k.send_keys([0x29])
        time.sleep_ms(90)
        b = k.send_keys(())
        time.sleep_ms(800)
        print("ESC", n + 1, a, b)
    time.sleep_ms(1200)
    print("done")
