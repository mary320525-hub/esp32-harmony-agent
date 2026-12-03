"""Configuration resolution for harmony_agent.

Priority (highest first):
    1. explicit overrides passed to load()
    2. environment variables (WB_*, HARMONY_*)
    3. a JSON config file (./agent.config.json, then ~/.harmony-agent.json)
    4. auto-detection (hdc on PATH, wireless-debug target from ``hdc list targets``,
       CH343 serial port from pyserial)
    5. documented author defaults (kept only as a last resort so a fresh clone
       still runs on the machine this project was built on)

Nothing here is allowed to hard-fail on a missing optional dependency: every
detector is best-effort and returns None instead of raising.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parent.parent
CONFIG_NAMES = ("agent.config.json",)
USER_CONFIG = Path.home() / ".harmony-agent.json"

_TARGET_RE = re.compile(r"^\d{1,3}(?:\.\d{1,3}){3}:\d{1,5}$")
_STATE_DIR: Path | None = None


def state_dir() -> Path:
    """Where runtime artefacts live: repo-local ``.agent/`` when writable.

    Falls back to the user profile and finally the temp directory, so the tool
    still works from a read-only checkout or inside a sandbox.
    """
    global _STATE_DIR
    if _STATE_DIR is not None:
        return _STATE_DIR
    for candidate in (REPO_ROOT / ".agent", Path.home() / ".harmony-agent"):
        try:
            candidate.mkdir(parents=True, exist_ok=True)
            probe = candidate / ".write-probe"
            probe.write_text("ok", encoding="ascii")
            probe.unlink()
            _STATE_DIR = candidate
            return candidate
        except OSError:
            continue
    _STATE_DIR = Path(tempfile.gettempdir()) / "harmony-agent"
    _STATE_DIR.mkdir(parents=True, exist_ok=True)
    return _STATE_DIR

_ENV_MAP = {
    "hdc": ("WB_HDC", "HARMONY_HDC"),
    "target": ("WB_TARGET", "HARMONY_TARGET"),
    "com": ("WB_COM", "HARMONY_COM"),
    "python": ("WB_PYTHON", "HARMONY_PYTHON"),
    "shots_dir": ("WB_SHOTS", "HARMONY_SHOTS"),
}


@dataclass
class Config:
    """Everything a Device needs to talk to the phone and the board."""

    hdc: str = ""
    target: str = ""
    com: str = ""
    python: str = ""
    shots_dir: str = ""
    screen_w: int = 1320
    screen_h: int = 2232
    obs_ttl: float = 60.0
    history: str = ""
    board_module: str = "combo"
    sources: dict[str, str] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    def describe(self) -> str:
        lines = []
        for key in ("hdc", "target", "com", "python", "shots_dir"):
            origin = self.sources.get(key, "?")
            lines.append(f"{key:10s} = {getattr(self, key)!r}  [{origin}]")
        lines.append(f"screen     = {self.screen_w}x{self.screen_h}")
        return "\n".join(lines)


def _first_env(names: tuple[str, ...]) -> str | None:
    for name in names:
        value = os.environ.get(name, "").strip()
        if value:
            return value
    return None


def _read_config_file() -> tuple[dict[str, Any], str | None]:
    for candidate in [REPO_ROOT / name for name in CONFIG_NAMES] + [USER_CONFIG]:
        try:
            if candidate.is_file():
                data = json.loads(candidate.read_text(encoding="utf-8"))
                if isinstance(data, dict):
                    return data, str(candidate)
        except Exception:
            continue
    return {}, None


def find_hdc() -> str | None:
    found = shutil.which("hdc")
    if found:
        return found
    candidates = [
        r"E:\Tools\HapInstaller\Release\data\flutter_assets\assets\windows\hdc.exe",
        r"E:\Tools\HapInstaller\assets\windows\hdc.exe",
        str(Path(os.environ.get("LOCALAPPDATA", "")) / "Huawei/Sdk/toolchains/hdc.exe"),
        str(Path(os.environ.get("USERPROFILE", "")) / "AppData/Local/Huawei/Sdk/toolchains/hdc.exe"),
    ]
    for path in candidates:
        if path and Path(path).is_file():
            return path
    return None


def find_target(hdc: str | None, timeout: float = 8.0) -> str | None:
    """Return the first wireless-debug target hdc can see."""
    if not hdc:
        return None
    try:
        out = subprocess.run([hdc, "list", "targets"], capture_output=True,
                             text=True, timeout=timeout, encoding="utf-8",
                             errors="replace").stdout
    except Exception:
        return None
    for line in out.splitlines():
        token = line.strip()
        if _TARGET_RE.match(token):
            return token
    return None


def remembered_target() -> str | None:
    """The last target that actually answered.

    ``hdc list targets`` is per-process, so a freshly started client usually
    sees nothing even while the phone is paired. The cache keeps the project
    usable without exporting WB_TARGET every time.
    """
    try:
        path = state_dir() / "target.txt"
        if path.is_file():
            value = path.read_text(encoding="utf-8").strip()
            return value or None
    except OSError:
        pass
    return None


def remember_target(target: str) -> None:
    if not target:
        return
    try:
        (state_dir() / "target.txt").write_text(target, encoding="utf-8")
    except OSError:
        pass


def find_com() -> str | None:
    """Prefer a CH343/CH340 USB-serial port; that is the board's REPL port."""
    try:
        from serial.tools import list_ports  # type: ignore
    except Exception:
        list_ports = None
    if list_ports is not None:
        ports = list(list_ports.comports())
        for port in ports:
            blob = f"{port.device} {port.description} {port.manufacturer}".lower()
            if "ch343" in blob or "ch340" in blob or "usb-serial" in blob or "usb serial" in blob:
                return port.device
        if len(ports) == 1:
            return ports[0].device
    return None


def find_python() -> str | None:
    """A python.exe that can ``import mpremote``."""
    candidates = [sys.executable, r"E:\Projects\esptool-env\Scripts\python.exe"]
    for exe in candidates:
        if not exe or not Path(exe).is_file():
            continue
        try:
            probe = subprocess.run([exe, "-c", "import mpremote"], capture_output=True,
                                   timeout=20)
            if probe.returncode == 0:
                return exe
        except Exception:
            continue
    return None


def load(**overrides: Any) -> Config:
    """Build a Config; every field can also be overridden by keyword."""
    file_data, file_path = _read_config_file()
    cfg = Config()
    sources: dict[str, str] = {}

    def resolve(key: str, detector=None):
        if overrides.get(key):
            setattr(cfg, key, overrides[key])
            sources[key] = "argument"
            return
        env = _first_env(_ENV_MAP.get(key, ()))
        if env:
            setattr(cfg, key, env)
            sources[key] = "env"
            return
        if file_data.get(key):
            setattr(cfg, key, str(file_data[key]))
            sources[key] = file_path or "config file"
            return
        if detector is not None:
            detected = detector()
            if detected:
                setattr(cfg, key, detected)
                sources[key] = "auto-detected"

    resolve("hdc", find_hdc)
    resolve("target", lambda: find_target(cfg.hdc) or remembered_target())
    resolve("com", find_com)
    resolve("python", find_python)

    shots = overrides.get("shots_dir") or _first_env(_ENV_MAP["shots_dir"]) \
        or file_data.get("shots_dir")
    cfg.shots_dir = str(shots) if shots else str(state_dir() / "shots")
    sources["shots_dir"] = "argument/env/file" if shots else "default (.agent/shots)"
    Path(cfg.shots_dir).mkdir(parents=True, exist_ok=True)

    cfg.screen_w = int(overrides.get("screen_w") or file_data.get("screen_w") or cfg.screen_w)
    cfg.screen_h = int(overrides.get("screen_h") or file_data.get("screen_h") or cfg.screen_h)
    cfg.obs_ttl = float(overrides.get("obs_ttl") or file_data.get("obs_ttl") or cfg.obs_ttl)

    history = overrides.get("history") or file_data.get("history")
    cfg.history = str(history) if history else str(state_dir() / "history.jsonl")
    cfg.sources = sources
    return cfg
