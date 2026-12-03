"""Device facade: one observation -> one validated action -> fresh observation.

The protocol follows the design that made shenlan-ai/esp32-android-agent
workable rather than flaky:

* an **observation** bundles a screenshot, a control tree and an id;
* an action must reference a live observation id, and is rejected when that
  observation is stale (``obs_ttl``), already consumed, or from another session;
* every action returns "observe again" instead of claiming success;
* ``stop`` releases input unconditionally.

The difference from the pixel-only designs is that targets can be resolved
against the element tree, so the same action is reproducible on a different
resolution and can be asserted afterwards.
"""
from __future__ import annotations

import json
import time
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .board import Board
from .config import Config, remember_target
from .hdc import Hdc, jpeg_size
from .uitree import UiTree, norm_to_px

_ASCII_KEYS = {"ENTER": "ENTER", "TAB": "TAB", "ESC": "ESC", "SPACE": "SPACE",
               "BACKSPACE": "BACKSPACE", "DELETE": "DELETE", "LEFT": "LEFT",
               "RIGHT": "RIGHT", "UP": "UP", "DOWN": "DOWN"}


class ActionError(RuntimeError):
    pass


@dataclass
class Observation:
    oid: str
    seq: int
    created: float
    width: int
    height: int
    shot: Path | None
    tree: UiTree
    consumed: bool = False

    def age(self) -> float:
        return time.time() - self.created

    def to_dict(self, include_elements: bool = True, limit: int = 200) -> dict[str, Any]:
        data = {
            "observation_id": self.oid,
            "age_s": round(self.age(), 2),
            "screen_kind": self.tree.screen_kind(),
            "screen": {"width": self.width, "height": self.height},
            "element_count": len(self.tree),
            "screenshot": str(self.shot) if self.shot else None,
        }
        if include_elements:
            data["elements"] = [e.to_dict() for e in self.tree.visible_labels(limit)]
        return data


class Device:
    def __init__(self, cfg: Config, input_mode: str = "auto"):
        self.cfg = cfg
        self.input_mode = input_mode
        self.hdc = Hdc(cfg.hdc, cfg.target)
        self.board = Board(cfg.python, cfg.com, cfg.board_module)
        self.observation: Observation | None = None
        self._seq = 0
        self._hid_ready: bool | None = None
        self.history_path = Path(cfg.history) if cfg.history else None

    # ------------------------------------------------------------------ channels
    def hid_ready(self, refresh: bool = False) -> bool:
        """Whether input should go through the board.

        ``is_open()`` alone is not trustworthy (it stays True after the cable is
        pulled), so a real endpoint probe decides. When the phone is reachable
        over HDC but the cable is out, actions fall back to uitest instead of
        silently disappearing into a dead USB endpoint.
        """
        if self.input_mode == "hdc":
            return False
        if self._hid_ready is None or refresh:
            if not self.board.ensure():
                self._hid_ready = False
            else:
                probed = self.board.probe()
                self._hid_ready = True if probed is None else bool(probed["live"])
        return self._hid_ready

    def status(self) -> dict[str, Any]:
        """Readiness snapshot. Note: this *activates* the HID device if needed,
        because a status that reports "not ready" without trying is useless to an
        agent that is about to act."""
        info: dict[str, Any] = {
            "target": self.cfg.target,
            "com": self.cfg.com,
            "hdc": self.cfg.hdc,
            "input_mode": self.input_mode,
        }
        try:
            info["phone_alive"] = self.hdc.alive()
            if info["phone_alive"]:
                remember_target(self.cfg.target)
        except Exception as exc:  # noqa: BLE001
            info["phone_alive"] = False
            info["phone_error"] = str(exc)[:200]

        info["board_reachable"] = self.board.ping()
        if info["board_reachable"]:
            info["hid_open"] = self.board.ensure()
            probed = self.board.probe() if info["hid_open"] else None
            info["hid_live"] = probed["live"] if probed else None
            if probed is not None:
                info["hid_endpoints"] = {"touch": probed["touch"],
                                         "keyboard": probed["keyboard"]}
            self._hid_ready = bool(probed["live"]) if probed else info["hid_open"]
        else:
            info["hid_open"] = False
            info["hid_live"] = False
            self._hid_ready = False
        info["input_effective"] = "hid" if self._hid_ready else (
            "hdc" if info.get("phone_alive") else "none")
        info["transport"] = self.board.last_transport
        info["observation"] = self.observation.to_dict(include_elements=False) \
            if self.observation else None
        info["actions"] = self.available_actions()
        return info

    def available_actions(self) -> list[str]:
        actions = ["observe", "tap", "swipe", "text", "key", "wait", "stop"]
        if self._hid_ready is not False:
            actions += ["long_press", "home", "notify", "scroll"]
        return actions

    # ------------------------------------------------------------------ observe
    def observe(self, include_image: bool = True) -> Observation:
        tree_payload = self.hdc.dump_layout()
        shot: Path | None = None
        width, height = self.cfg.screen_w, self.cfg.screen_h
        if include_image:
            stamp = time.strftime("%H%M%S") + f"-{int(time.time() * 1000) % 1000:03d}"
            shot = Path(self.cfg.shots_dir) / f"obs-{stamp}.jpeg"
            self.hdc.screenshot(shot)
            size = jpeg_size(shot)
            if size:
                width, height = size
        self._seq += 1
        observation = Observation(
            oid=uuid.uuid4().hex[:10],
            seq=self._seq,
            created=time.time(),
            width=width,
            height=height,
            shot=shot,
            tree=UiTree(tree_payload, width, height),
        )
        self.observation = observation
        self._log({"event": "observe", "oid": observation.oid,
                   "elements": len(observation.tree), "shot": str(shot)})
        return observation

    def _require_observation(self, oid: str | None) -> Observation:
        obs = self.observation
        if obs is None:
            raise ActionError("no observation yet: call observe first")
        if oid and oid != obs.oid:
            raise ActionError(f"observation {oid} is not the current one ({obs.oid}); "
                              "observe again")
        if obs.consumed:
            raise ActionError("observation already consumed; observe again")
        if obs.age() > self.cfg.obs_ttl:
            raise ActionError(f"observation expired ({obs.age():.1f}s > "
                              f"{self.cfg.obs_ttl:.0f}s); observe again")
        return obs

    # ------------------------------------------------------------------- action
    def action(self, oid: str | None, spec: dict[str, Any]) -> dict[str, Any]:
        obs = self._require_observation(oid)
        kind = str(spec.get("type") or "").lower()
        if not kind:
            raise ActionError("action needs a type")
        handler = getattr(self, f"_do_{kind}", None)
        if handler is None:
            raise ActionError(f"unsupported action type: {kind}")
        result = handler(obs, spec)
        obs.consumed = True
        self._log({"event": "action", "oid": obs.oid, "spec": spec,
                   "result": result})
        return {"ok": True, "action": {"type": kind, **result},
                "observation_id": obs.oid,
                "next": "observe again to verify the effect"}

    # ---------------------------------------------------------------- resolvers
    def _resolve_point(self, obs: Observation, spec: dict[str, Any]) -> tuple[int, int, str]:
        if spec.get("element") is not None:
            element = obs.tree.require(int(spec["element"]))
            target = obs.tree.actionable(element)
            center = target.center
            if center is None:
                raise ActionError(f"element {element.eid} has no bounds")
            note = f"element {element.eid}"
            if target.eid != element.eid:
                note += f" -> clickable container {target.eid}"
            return center[0], center[1], f"{note} ({element.label[:24]})"
        if spec.get("text") is not None:
            element = obs.tree.one(text=str(spec["text"]))
            target = obs.tree.actionable(element)
            center = target.center
            if center is None:
                raise ActionError(f"element {element.eid} has no bounds")
            return (center[0], center[1],
                    f'text "{spec["text"]}" -> element {target.eid}')
        if "x" in spec and "y" in spec:
            space = str(spec.get("space") or "normalized").lower()
            if space in ("normalized", "norm", "0-1000"):
                x, y = norm_to_px(float(spec["x"]), float(spec["y"]),
                                  obs.width, obs.height)
            else:
                x, y = int(spec["x"]), int(spec["y"])
            return x, y, f"{space} ({spec['x']},{spec['y']}) -> px ({x},{y})"
        raise ActionError("action needs one of: element, text, or x/y")

    def _tap_px(self, x: int, y: int, hold_ms: int = 90) -> str:
        if self.hid_ready():
            return self.board.tap(x, y, hold_ms)
        return self.hdc.ui_click(x, y)

    # ------------------------------------------------------------------ actions
    def _do_tap(self, obs: Observation, spec: dict[str, Any]) -> dict[str, Any]:
        x, y, how = self._resolve_point(obs, spec)
        self._tap_px(x, y, int(spec.get("hold_ms") or 90))
        return {"x": x, "y": y, "resolved_by": how}

    def _do_long_press(self, obs: Observation, spec: dict[str, Any]) -> dict[str, Any]:
        x, y, how = self._resolve_point(obs, spec)
        self._tap_px(x, y, int(spec.get("hold_ms") or 800))
        return {"x": x, "y": y, "hold_ms": int(spec.get("hold_ms") or 800),
                "resolved_by": how}

    def _do_swipe(self, obs: Observation, spec: dict[str, Any]) -> dict[str, Any]:
        start = spec.get("from") or spec.get("start") or {}
        end = spec.get("to") or spec.get("end") or {}
        x0, y0, how0 = self._resolve_point(obs, {**start, "type": "point"})
        x1, y1, how1 = self._resolve_point(obs, {**end, "type": "point"})
        duration = int(spec.get("duration_ms") or 320)
        steps = max(4, min(24, duration // 28))
        points = [(int(x0 + (x1 - x0) * i / (steps - 1)),
                   int(y0 + (y1 - y0) * i / (steps - 1))) for i in range(steps)]
        if self.hid_ready():
            self.board.swipe(points, max(8, duration // steps))
        else:
            self.hdc.ui_swipe(x0, y0, x1, y1, duration)
        return {"from": [x0, y0], "to": [x1, y1], "duration_ms": duration,
                "resolved_by": [how0, how1]}

    def _do_text(self, obs: Observation, spec: dict[str, Any]) -> dict[str, Any]:
        text = str(spec.get("text") or "")
        if not text:
            raise ActionError("text action needs text")
        channel = str(spec.get("channel") or "auto").lower()
        ascii_only = all(ord(ch) < 128 for ch in text)
        use_hid = self.hid_ready() and ascii_only and channel in ("auto", "hid")
        if use_hid:
            self.board.type_text(text, int(spec.get("delay_ms") or 45))
            channel_used = "hid"
        else:
            self.hdc.ui_text(text)
            channel_used = "hdc"
        return {"text": text, "channel": channel_used, "length": len(text)}

    def _do_key(self, obs: Observation, spec: dict[str, Any]) -> dict[str, Any]:
        name = str(spec.get("name") or spec.get("key") or "").upper()
        times = int(spec.get("times") or 1)
        if not name:
            raise ActionError("key action needs a name")
        if name in ("BACK", "RECENTS", "POWER"):
            # HarmonyOS does not map HID ESC to Back (FINDINGS #1)
            mapped = {"BACK": "Back", "RECENTS": "Recents", "POWER": "Power"}[name]
            for _ in range(times):
                self.hdc.key_event(mapped)
            return {"name": name, "channel": "hdc", "times": times}
        if name == "HOME":
            if self.hid_ready():
                self.board.home()
                return {"name": name, "channel": "hid"}
            self.hdc.key_event("Home")
            return {"name": name, "channel": "hdc"}
        if name in ("ENTER", "RETURN") and not self.hid_ready():
            for _ in range(times):
                self.hdc.key_event("66")
            return {"name": "ENTER", "channel": "hdc", "times": times}
        hid_name = _ASCII_KEYS.get(name)
        if hid_name is None:
            raise ActionError(f"unsupported key: {name} (allowed: "
                              f"{sorted(set(list(_ASCII_KEYS) + ['HOME', 'BACK', 'POWER']))})")
        self.board.key(hid_name, times)
        return {"name": name, "channel": "hid", "times": times}

    def _do_home(self, obs: Observation, spec: dict[str, Any]) -> dict[str, Any]:
        if self.hid_ready():
            self.board.home()
            return {"channel": "hid"}
        self.hdc.key_event("Home")
        return {"channel": "hdc"}

    def _do_notify(self, obs: Observation, spec: dict[str, Any]) -> dict[str, Any]:
        if not self.hid_ready():
            raise ActionError("notification gesture needs HID touch")
        self.board.notify()
        return {"channel": "hid"}

    def _do_wait(self, obs: Observation, spec: dict[str, Any]) -> dict[str, Any]:
        ms = int(spec.get("ms") or 500)
        time.sleep(max(0, ms) / 1000.0)
        return {"ms": ms}

    # ------------------------------------------------------------------ stop
    def stop(self) -> dict[str, Any]:
        self.board.release()
        if self.observation:
            self.observation.consumed = True
        self._log({"event": "stop"})
        return {"ok": True, "input_released": True}

    # ------------------------------------------------------------------ helper
    def expect(self, text: str, exact: bool = False) -> dict[str, Any]:
        """Content-level assertion against the *current* screen (fresh dump)."""
        payload = self.hdc.dump_layout()
        tree = UiTree(payload, self.cfg.screen_w, self.cfg.screen_h)
        hits = tree.find(text=text, exact=exact)
        return {
            "text": text,
            "found": bool(hits),
            "count": len(hits),
            "matches": [h.to_dict() for h in hits[:5]],
        }

    def _log(self, record: dict[str, Any]) -> None:
        if not self.history_path:
            return
        try:
            self.history_path.parent.mkdir(parents=True, exist_ok=True)
            record = {**record, "ts": time.strftime("%Y-%m-%dT%H:%M:%S")}
            with self.history_path.open("a", encoding="utf-8") as handle:
                handle.write(json.dumps(record, ensure_ascii=False) + "\n")
        except OSError:
            pass
