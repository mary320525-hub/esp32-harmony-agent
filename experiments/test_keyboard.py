import sys
import time

if "/lib" not in sys.path:
    sys.path.insert(0, "/lib")

import usb.device
from usb.device.keyboard import KeyboardInterface, KeyCode


class Kbd(KeyboardInterface):
    def on_led_update(self, led_mask):
        # 只有主机的键盘驱动真正工作了，才会反向发 LED 状态
        print("  *** HOST sent keyboard LED report:", led_mask, "***")


k = Kbd()
dev = usb.device.get()
dev.init(
    k,
    builtin_driver=False,
    manufacturer_str="WorkBuddy",
    product_str="ESP32 Keyboard",
    serial_str="s3-0002",
)
print("USB configured as a boot keyboard")

t0 = time.ticks_ms()
opened = False
while time.ticks_diff(time.ticks_ms(), t0) < 25000:
    if k.is_open():
        opened = True
        break
    time.sleep_ms(250)
print("is_open =", opened)

if not opened:
    print("host never configured the keyboard")
else:
    print("host configured it. typing in 3 seconds...")
    for i in range(3, 0, -1):
        print("  typing in", i)
        time.sleep(1)

    text = "hello 123"
    print("typing:", text)
    for ch in text:
        if ch == " ":
            code = KeyCode.SPACE
        elif ch.isdigit():
            code = getattr(KeyCode, "N" + ch, None) or (KeyCode.N0 if ch == "0" else None)
        else:
            code = getattr(KeyCode, ch.upper())
        if code is None:
            print("  skip", ch)
            continue
        a = k.send_keys((code,))
        time.sleep_ms(60)
        b = k.send_keys(())
        print("  key", ch, "down", a, "up", b)
        time.sleep_ms(250)

    print("listening 5s for host LED reports...")
    time.sleep(5)
    print("done")
