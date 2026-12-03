"""End-to-end acceptance: eyes -> hands -> assertion, against the real phone.

Deliberately harmless: it normalises to the launcher, swipes between desktop
pages, and proves the screen content actually changed and changed back. No app
is opened, nothing is typed, no message is sent.

    python tools/selftest.py

Exit code 0 means every step passed. Each step prints its timing so regressions
in the HDC round trip or the HID round trip are visible immediately.
"""
from __future__ import annotations

import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from harmony_agent import load  # noqa: E402
from harmony_agent.device import Device  # noqa: E402


class Checker:
    def __init__(self) -> None:
        self.failures = 0

    def check(self, name: str, ok: bool, detail: str = "") -> bool:
        mark = "PASS" if ok else "FAIL"
        suffix = f"  ({detail})" if detail else ""
        print(f"[{mark}] {name}{suffix}")
        if not ok:
            self.failures += 1
        return ok


def main() -> int:
    started = time.time()
    cfg = load()
    dev = Device(cfg)
    checker = Checker()

    print(f"target={cfg.target} com={cfg.com} input={dev.input_mode}\n")

    t0 = time.time()
    status = dev.status()
    checker.check("phone reachable over HDC", bool(status.get("phone_alive")),
                  f"{time.time() - t0:.1f}s")
    checker.check("HID board enumerated", bool(status.get("hid_open")),
                  "both interfaces open" if status.get("hid_open") else "degraded to HDC")

    probe = dev.observe(include_image=False)
    kind = probe.tree.screen_kind()
    checker.check("screen state identified", bool(kind), kind)
    if kind.startswith("lockscreen"):
        print("\nSKIP: the phone is on the lock screen, so gesture/app assertions "
              "would be meaningless.\n      Unlock the phone (or wake it and enter your "
              "PIN) and run this again.")
        dev.stop()
        return 2

    # normalise to the launcher so the swipe test is deterministic
    try:
        dev.action(probe.oid, {"type": "home"})
        time.sleep(1.0)
    except Exception as exc:  # noqa: BLE001
        checker.check("return to launcher", False, str(exc))

    t0 = time.time()
    first = dev.observe()
    checker.check("observe returns a control tree", len(first.tree) > 0,
                  f"{len(first.tree)} nodes in {time.time() - t0:.1f}s")

    labelled = [e for e in first.tree.labelled() if e.text and e.bounds]
    checker.check("tree exposes labelled elements", len(labelled) >= 5,
                  f"{len(labelled)} labelled")

    # --- hands: swipe to the next desktop page ---------------------------------
    t0 = time.time()
    swipe_ms = time.time() - t0
    try:
        dev.action(first.oid, {
            "type": "swipe",
            "from": {"x": 1100, "y": 1200, "space": "pixel"},
            "to": {"x": 200, "y": 1200, "space": "pixel"},
            "duration_ms": 320,
        })
        swipe_ms = time.time() - t0
        checker.check("swipe delivered", True, f"{swipe_ms:.1f}s")
    except Exception as exc:  # noqa: BLE001
        checker.check("swipe delivered", False, str(exc))
        dev.stop()
        return 1

    time.sleep(0.9)
    second = dev.observe()
    changed = second.tree.fingerprint() != first.tree.fingerprint()
    checker.check("screen content changed (assertion, not just pixels)", changed,
                  f"{len(first.tree)} -> {len(second.tree)} nodes")

    # --- hands: swipe back, assert we are where we started ---------------------
    try:
        dev.action(second.oid, {
            "type": "swipe",
            "from": {"x": 200, "y": 1200, "space": "pixel"},
            "to": {"x": 1100, "y": 1200, "space": "pixel"},
            "duration_ms": 320,
        })
    except Exception as exc:  # noqa: BLE001
        checker.check("swipe back delivered", False, str(exc))
    time.sleep(0.9)
    third = dev.observe()
    restored = third.tree.fingerprint() == first.tree.fingerprint()
    checker.check("screen restored to the starting page", restored,
                  "fingerprint match" if restored else "fingerprint differs")

    # --- element addressing: find something by text ----------------------------
    sample = next((e for e in labelled if e.clickable), labelled[0])
    hits = third.tree.find(text=sample.text, exact=True)
    checker.check("element addressing by text", bool(hits),
                  f"{sample.text!r} -> {len(hits)} hit(s)")

    # --- stale-observation guard ------------------------------------------------
    try:
        dev.action(second.oid, {"type": "tap", "element": 1})
        checker.check("stale observation rejected", False, "it was accepted!")
    except Exception as exc:  # noqa: BLE001
        checker.check("stale observation rejected", True, str(exc)[:60])

    # --- assertion helper -------------------------------------------------------
    if labelled:
        expectation = dev.expect(labelled[0].text, exact=True)
        checker.check("content assertion helper", bool(expectation["found"]),
                      f"{labelled[0].text!r}")

    dev.stop()
    elapsed = time.time() - started
    print(f"\n{checker.failures} failure(s) in {elapsed:.1f}s")
    return 0 if checker.failures == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
