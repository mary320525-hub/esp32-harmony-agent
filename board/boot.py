# Runs on every boot, before main.py.
#
# Keeps the composite HID device (touch screen + keyboard) enumerated so that
# host commands never have to force a re-enumeration: that costs ~2.4s per
# command and clears the phone's IME composition buffer (docs/FINDINGS.md #14).
#
# The wait is deliberately short: when the phone is not attached yet the device
# simply stays uninitialised and the host's combo.ensure() initialises it on
# first use instead of blocking the boot.
try:
    import combo
    combo.ensure(wait_ms=5000)
except Exception as exc:
    print("harmony-agent boot: combo init skipped:", exc)
