"""Content-level assertion against the HarmonyOS UI tree.

Instead of judging "the screen changed", this pulls uitest dumpLayout and
checks that expected strings actually exist as text/description nodes.

Usage:
    python verify.py "备忘录" "全部备忘"
    python verify.py --dump

Exit code 0 = all expectations found, 1 = at least one missing.

Configuration via environment variables:
    WB_HDC          path to hdc.exe
    WB_TARGET       wireless debugging ip:port
    WB_VERIFY_JSON  local path for the pulled layout file
"""
import json
import os
import subprocess
import sys
import tempfile
import time

_HDC = os.environ.get("WB_HDC", r"E:\Tools\HapInstaller\Release\data\flutter_assets\assets\windows\hdc.exe")
_TARGET = os.environ.get("WB_TARGET", "192.168.1.103:36689")
_LOCAL = os.environ.get("WB_VERIFY_JSON", os.path.join(tempfile.gettempdir(), "verify.json"))


def run(args, timeout=40):
    try:
        p = subprocess.run([_HDC] + args, capture_output=True,
                           text=True, timeout=timeout,
                           encoding="utf-8", errors="replace")
        return p.stdout + p.stderr
    except subprocess.TimeoutExpired:
        return "[timeout]"


def pull_layout():
    remote = "/data/local/tmp/wbv_%d.json" % (time.time_ns() % 1000000000)
    run(["tconn", _TARGET])
    out = run(["-t", _TARGET, "shell",
               "uitest dumpLayout -p " + remote])
    if "DumpLayout saved" not in out and "saved" not in out.lower():
        # retry once, wireless debugging drops connections often
        run(["tconn", _TARGET])
        out = run(["-t", _TARGET, "shell",
                   "uitest dumpLayout -p " + remote])
    if os.path.exists(_LOCAL):
        os.remove(_LOCAL)
    run(["-t", _TARGET, "file", "recv", remote, _LOCAL], timeout=60)
    if not os.path.exists(_LOCAL):
        return None
    try:
        return json.load(open(_LOCAL, encoding="utf-8"))
    except Exception as exc:
        print("[layout parse failed]", exc)
        return None


def collect(d):
    nodes = []

    def walk(n):
        a = n.get("attributes", {}) or {}
        txt = (a.get("text", "") or "").strip()
        desc = (a.get("description", "") or "").strip()
        if txt or desc:
            nodes.append({
                "bounds": a.get("bounds", ""),
                "text": txt,
                "desc": desc,
                "type": a.get("type", ""),
                "checked": a.get("checked", ""),
                "focused": a.get("focused", ""),
            })
        for c in n.get("children", []) or []:
            walk(c)

    walk(d)
    return nodes


def main():
    args = sys.argv[1:]
    dump_all = "--dump" in args
    expects = [a for a in args if not a.startswith("--")]
    tree = pull_layout()
    if tree is None:
        print("FAIL: could not pull UI layout")
        return 1
    nodes = collect(tree)
    print("nodes with text: %d" % len(nodes))
    if dump_all:
        for n in nodes:
            print("  ", n["bounds"], repr(n["text"][:40]),
                  repr(n["desc"][:30]), n["type"], n["checked"], n["focused"])
    ok = True
    for want in expects:
        hits = [n for n in nodes
                if want in n["text"] or want in n["desc"]]
        if hits:
            print("PASS  %r  x%d" % (want, len(hits)))
            for h in hits[:3]:
                print("      ", h["bounds"], repr(h["text"][:50]),
                      "checked=" + str(h["checked"]))
        else:
            print("FAIL  %r  not found" % want)
            ok = False
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
