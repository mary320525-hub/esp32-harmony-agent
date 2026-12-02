# 让 ESP32 通过原生 USB 向手机敲入一段文字（可复用）
# 用法: powershell -File send_text.ps1 -Text "hello 1530"
param([Parameter(Mandatory=$true)][string]$Text)

$env:HTTP_PROXY = ''
$env:HTTPS_PROXY = ''
$env:PYTHONIOENCODING = 'utf-8'
$py  = 'E:\Projects\esptool-env\Scripts\python.exe'
$tmp = 'E:\Projects\esp32s3-boards\mouse\_type_tmp.py'

$safe = ($Text -replace '[^A-Za-z0-9 ]', '')
$code = @"
import time, usb.device
from usb.device.keyboard import KeyboardInterface

TEXT = "$safe"
k = KeyboardInterface()
usb.device.get().init(k, builtin_driver=False, product_str="WB Keyboard")
t0 = time.ticks_ms()
while not k.is_open() and time.ticks_diff(time.ticks_ms(), t0) < 12000:
    time.sleep_ms(100)
print("is_open =", k.is_open())
if not k.is_open():
    print("ERROR: host did not configure keyboard")
else:
    def kc(ch):
        if ch == ' ': return 44
        if ch.isdigit(): return 39 if ch == '0' else 30 + int(ch) - 1
        if ch.isalpha(): return 4 + ord(ch.upper()) - ord('A')
        return None
    for ch in TEXT:
        v = kc(ch)
        if v is None:
            continue
        k.send_keys([v])
        time.sleep_ms(40)
        k.send_keys([])
        time.sleep_ms(40)
    print("TYPED:", TEXT)
"@

[System.IO.File]::WriteAllText($tmp, $code, [System.Text.UTF8Encoding]::new($false))
& $py -m mpremote connect COM9 run $tmp
"exit=$LASTEXITCODE"
