import time
import usb.device
from usb.device.keyboard import KeyboardInterface

k = KeyboardInterface()
usb.device.get().init(
    k,
    builtin_driver=False,
    manufacturer_str="WorkBuddy",
    product_str="WB Keys",
    serial_str="s3-keys",
)

t0 = time.ticks_ms()
while not k.is_open() and time.ticks_diff(time.ticks_ms(), t0) < 15000:
    time.sleep_ms(100)
print("is_open =", k.is_open())

if not k.is_open():
    print("ERROR: host did not configure keyboard")
else:
    # HID usage 0x29 = Escape, mapped to KEYCODE_BACK on Android/HarmonyOS
    for n in range(4):
        ok1 = k.send_keys([0x29])
        time.sleep_ms(90)
        ok2 = k.send_keys(())
        time.sleep_ms(700)
        print("ESC", n + 1, "down/up =", ok1, ok2)
    time.sleep_ms(1500)
    print("done")
