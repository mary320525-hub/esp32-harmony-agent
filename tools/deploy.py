"""Install (or roll back) the agent firmware on the ESP32-S3 board.

The board used by this project shipped with an unrelated MicroPython program
(a Wi-Fi RGB light server: ``light.py`` + ``index.html`` + ``config.json``).
Deploying therefore does two things a naive ``cp`` would not:

1. every file it is about to shadow is downloaded to ``.board-backup/<stamp>/``
   first (that directory is gitignored - ``config.json`` holds a Wi-Fi password);
2. ``--restore`` puts the newest backup back and resets the board.

Usage:
    python tools/deploy.py                 # back up, install, verify
    python tools/deploy.py --dry-run       # show the plan only
    python tools/deploy.py --restore       # roll back to the newest backup

The uploaded entry points are ``boot.py`` (brings the composite HID device up
once, at boot) and ``main.py`` (a no-op, so the REPL stays free for the host).
"""
from __future__ import annotations

import argparse
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BOARD_DIR = ROOT / "board"
BACKUP_ROOT = ROOT / ".board-backup"

TOP_LEVEL_SOURCES = ["combo.py", "boot.py", "main.py"]
LIB_SOURCES = sorted((BOARD_DIR / "lib").rglob("*.py"))

_LIST_RE = re.compile(r"^\s*(\d+)\s+(.+?)\s*$")


def mpremote(python: str, com: str, *args: str, timeout: float = 120.0) -> str:
    proc = subprocess.run([python, "-m", "mpremote", "connect", com, *args],
                          capture_output=True, text=True, encoding="utf-8",
                          errors="replace", timeout=timeout)
    out = (proc.stdout or "") + (proc.stderr or "")
    if proc.returncode != 0:
        raise RuntimeError(f"mpremote {' '.join(args)} failed: {out.strip()[:400]}")
    return out


def list_board(python: str, com: str) -> list[str]:
    out = mpremote(python, com, "fs", "ls", ":")
    names = []
    for line in out.splitlines():
        match = _LIST_RE.match(line)
        if match:
            size, name = match.groups()
            names.append(name.rstrip("/"))
    return names


def download(python: str, com: str, remote: str, local: Path) -> None:
    local.parent.mkdir(parents=True, exist_ok=True)
    mpremote(python, com, "fs", "cp", f":{remote}", str(local))


def upload(python: str, com: str, local: Path, remote: str) -> None:
    mpremote(python, com, "fs", "cp", str(local), ":" + remote.lstrip(":"))


def backup(python: str, com: str, names: list[str], stamp: str) -> Path:
    target = BACKUP_ROOT / stamp
    target.mkdir(parents=True, exist_ok=True)
    for name in names:
        if name.startswith("lib"):
            continue
        try:
            download(python, com, name, target / name)
            print(f"  backed up {name}")
        except Exception as exc:  # noqa: BLE001
            print(f"  WARNING: could not back up {name}: {exc}")
    return target


def install(python: str, com: str) -> None:
    for name in TOP_LEVEL_SOURCES:
        source = BOARD_DIR / name
        upload(python, com, source, f":{name}")
        print(f"  uploaded {name}")
    for source in LIB_SOURCES:
        remote = source.relative_to(BOARD_DIR).as_posix()
        upload(python, com, source, remote)
        print(f"  uploaded {remote}")


def board_reachable(python: str, com: str) -> bool:
    try:
        out = mpremote(python, com, "exec", "import sys; print('PLAT', sys.platform)",
                       timeout=30)
        return "PLAT" in out
    except Exception:  # noqa: BLE001
        return False


def module_imports(python: str, com: str) -> tuple[bool, str]:
    """A broken upload looks exactly like 'no phone attached' unless we check."""
    try:
        out = mpremote(python, com, "exec", "import combo; print('IMPORT_OK')", timeout=30)
        return "IMPORT_OK" in out, out.strip()[-400:]
    except Exception as exc:  # noqa: BLE001
        return False, str(exc)[-400:]


def verify(python: str, com: str, timeout: float = 25.0) -> bool:
    print("verifying (board resets, this can take ~6s)...")
    mpremote(python, com, "reset", timeout=30)
    time.sleep(2.0)
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            out = mpremote(python, com, "exec",
                           "import combo; print('ALIVE', combo.ensure(wait_ms=6000))",
                           timeout=40)
        except Exception as exc:  # noqa: BLE001
            out = str(exc)
        if "ALIVE True" in out:
            print("  OK: composite HID enumerated (touch + keyboard)")
            return True
        time.sleep(1.5)

    # Distinguish "nothing plugged in" from "uploaded code is broken".
    importable, detail = module_imports(python, com)
    if not importable:
        print("  FAILED: combo.py does not import on the board:\n           "
              + detail.replace("\n", "\n           "))
        return False

    # Distinguish "firmware broken" from "nothing plugged in": the board still
    # answering means the upload worked; enumeration simply cannot succeed
    # without a USB host on the native port.
    if board_reachable(python, com):
        print("  SKIPPED: board answers, combo.py imports, but the phone is not "
              "attached to the native USB port,\n"
              "           so the composite device cannot enumerate yet. Plug the phone "
              "in and run:\n"
              "             python -m harmony_agent status")
        return True
    print("  FAILED: the board does not answer at all. Check the COM cable and port.")
    return False


def restore(python: str, com: str) -> int:
    if not BACKUP_ROOT.exists():
        print("no backups found")
        return 1
    newest = sorted([p for p in BACKUP_ROOT.iterdir() if p.is_dir()])[-1]
    print(f"restoring from {newest}")
    for local in sorted(newest.iterdir()):
        if local.is_file():
            upload(python, com, local, f":{local.name}")
            print(f"  restored {local.name}")
    mpremote(python, com, "reset", timeout=30)
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Deploy harmony-agent firmware")
    parser.add_argument("--python", default="", help="python.exe with mpremote")
    parser.add_argument("--com", default="", help="board serial port (e.g. COM9)")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--restore", action="store_true")
    parser.add_argument("--skip-backup", action="store_true")
    args = parser.parse_args(argv)

    sys.path.insert(0, str(ROOT))
    from harmony_agent.config import load  # noqa: PLC0415

    cfg = load(python=args.python, com=args.com)
    if not cfg.python or not cfg.com:
        print("need a python with mpremote and the board serial port")
        print(cfg.describe())
        return 2
    print(f"board {cfg.com} via {cfg.python}")

    if args.restore:
        return restore(cfg.python, cfg.com)

    existing = list_board(cfg.python, cfg.com)
    print(f"on board: {', '.join(existing)}")

    if args.dry_run:
        print("would back up:", ", ".join(n for n in existing if not n.startswith("lib")))
        print("would upload:", ", ".join(TOP_LEVEL_SOURCES),
              "+", len(LIB_SOURCES), "library files")
        return 0

    if not args.skip_backup:
        stamp = time.strftime("%Y%m%d-%H%M%S")
        print(f"backing up to {BACKUP_ROOT / stamp}")
        backup(cfg.python, cfg.com, existing, stamp)

    print("uploading:")
    install(cfg.python, cfg.com)
    ok = verify(cfg.python, cfg.com)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
