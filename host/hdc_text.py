# -*- coding: utf-8 -*-
"""
hdc_text.py - Inject ANY text (Chinese / English / mixed) through the HDC channel.

Unlike HID keyboard input (pinyin IME, slow and fragile), this uses
`uitest uiInput text` at the currently focused field. Verified 2026-12-03:
"复合设备V2 mixed-OK 2026" landed in a HarmonyOS note in one shot, with a
content-level UI-tree assertion passing.

Usage:
  python hdc_text.py "复合设备实验成功"              # focused field
  python hdc_text.py "hello 世界" --xy 654 403       # click at (x,y) then type
  python hdc_text.py "TEST" --verify "TEST"          # inject + UI-tree assert

Env: WB_HDC (hdc.exe path), WB_TARGET (ip:port) - see env.example.ps1.
The wireless debugging target drops silently, so every call reconnects first.
"""
import argparse
import os
import subprocess
import sys
import time

DEFAULT_HDC = r"E:\Tools\HapInstaller\Release\data\flutter_assets\assets\windows\hdc.exe"
DEFAULT_TARGET = "192.168.1.104:34013"
HERE = os.path.dirname(os.path.abspath(__file__))


def hdc_call(exe, target, shell_cmd, tries=3):
    env = os.environ.copy()
    env["HTTP_PROXY"] = ""
    env["HTTPS_PROXY"] = ""
    env["http_proxy"] = ""
    env["https_proxy"] = ""
    for i in range(tries):
        # wireless debugging silently drops -> reconnect every call
        subprocess.run([exe, "tconn", target], env=env,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                       timeout=20)
        r = subprocess.run([exe, "-t", target, "shell", shell_cmd], env=env,
                           capture_output=True, text=True, timeout=30)
        out = (r.stdout or "") + (r.stderr or "")
        if "No Error" in out:
            return True, out.strip()
        if i < tries - 1:
            time.sleep(1)
    return False, out.strip()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("text", help="text to inject (Chinese/English/mixed)")
    ap.add_argument("--xy", nargs=2, type=int, metavar=("X", "Y"),
                    help="click this point first, then type")
    ap.add_argument("--verify", nargs="*", default=[],
                    help="keywords to assert in the UI tree after injection")
    args = ap.parse_args()

    exe = os.environ.get("WB_HDC", DEFAULT_HDC)
    target = os.environ.get("WB_TARGET", DEFAULT_TARGET)
    if not os.path.isfile(exe):
        sys.exit("ERROR: hdc.exe not found: %s" % exe)

    if args.xy:
        x, y = args.xy
        ok, out = hdc_call(exe, target, "uitest uiInput click %d %d" % (x, y))
        if not ok:
            sys.exit("click failed: %s" % out)
        time.sleep(0.5)
        shell_cmd = 'uitest uiInput inputText %d %d "%s"' % (x, y, args.text)
    else:
        shell_cmd = 'uitest uiInput text "%s"' % args.text

    ok, out = hdc_call(exe, target, shell_cmd)
    print("inject %r: %s" % (args.text, "OK" if ok else "FAILED " + out))
    if not ok:
        sys.exit(1)

    if args.verify:
        time.sleep(0.8)
        r = subprocess.run([sys.executable, os.path.join(HERE, "verify.py")]
                           + args.verify)
        sys.exit(r.returncode)


if __name__ == "__main__":
    main()
