"""Minimal MCP (Model Context Protocol) stdio server.

Dependency-free on purpose: the repository should run on a bare Python install
without pulling a package tree. The transport is newline-delimited JSON-RPC 2.0
on stdin/stdout, which is what MCP clients speak.

Tools mirror the protocol that keeps phone automation honest:

    harmony_status    - readiness, control channels, current observation
    harmony_observe   - one screenshot + one control tree + an observation id
    harmony_action    - exactly one action, bound to a live observation
    harmony_stop      - release input, invalidate observations

The element tree is the differentiator: actions can target an element id or a
text label instead of a guessed pixel, and the same tree is the assertion.
"""
from __future__ import annotations

import base64
import json
import sys
import traceback
from typing import Any

from .config import Config
from .device import ActionError, Device
from .hdc import HdcError

SERVER_INFO = {"name": "harmony-agent", "version": "0.2.0"}
PROTOCOL_VERSION = "2024-11-05"

_ACTION_SCHEMA = {
    "type": "object",
    "description": "One action bound to the current observation.",
    "properties": {
        "type": {
            "type": "string",
            "enum": ["tap", "long_press", "swipe", "text", "key", "home",
                     "notify", "wait"],
        },
        "element": {"type": "integer",
                    "description": "Element id from harmony_observe (preferred)."},
        "text": {"type": "string",
                 "description": "For tap: match an element by text. For text: the string to type."},
        "x": {"type": "number", "description": "X coordinate when no element/text target."},
        "y": {"type": "number", "description": "Y coordinate when no element/text target."},
        "space": {"type": "string", "enum": ["normalized", "pixel"],
                  "description": "normalized = 0..1000 over the screenshot (default)."},
        "from": {"type": "object", "description": "Swipe start: {element|text|x,y,space}."},
        "to": {"type": "object", "description": "Swipe end: {element|text|x,y,space}."},
        "duration_ms": {"type": "integer"},
        "channel": {"type": "string", "enum": ["auto", "hid", "hdc"],
                    "description": "auto = physical HID when the board is up, else HDC."},
        "name": {"type": "string",
                 "description": "Key name: ENTER, TAB, ESC, BACK, HOME, LEFT, ..."},
        "times": {"type": "integer"},
        "ms": {"type": "integer", "description": "For wait."},
        "hold_ms": {"type": "integer", "description": "For tap/long_press."},
    },
    "required": ["type"],
    "additionalProperties": False,
}

TOOLS = [
    {
        "name": "harmony_status",
        "description": ("Report readiness: whether the phone is reachable over HDC, "
                        "whether the HID board enumerated, the input mode actually in "
                        "use, the live observation and the advertised actions. Call this "
                        "before anything else and after reconnects."),
        "inputSchema": {"type": "object", "properties": {}, "additionalProperties": False},
    },
    {
        "name": "harmony_observe",
        "description": ("Take one fresh screenshot plus the HarmonyOS control tree and "
                        "return an observation_id. Act only with ids from the newest "
                        "observation; ids expire."),
        "inputSchema": {
            "type": "object",
            "properties": {
                "include_image": {"type": "boolean", "default": True},
                "limit": {"type": "integer", "default": 120,
                          "description": "Max elements to list."},
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "harmony_action",
        "description": ("Execute exactly ONE input action against the current "
                        "observation. Prefer element ids over coordinates. After the "
                        "call, observe again to verify the screen actually changed; a "
                        "successful call only means the input was delivered."),
        "inputSchema": {
            "type": "object",
            "properties": {
                "observation_id": {"type": "string"},
                "action": _ACTION_SCHEMA,
            },
            "required": ["observation_id", "action"],
            "additionalProperties": False,
        },
    },
    {
        "name": "harmony_stop",
        "description": ("Release all input immediately and invalidate the current "
                        "observation. Use on errors, on uncertainty, or when the task "
                        "is finished."),
        "inputSchema": {"type": "object", "properties": {}, "additionalProperties": False},
    },
]


class McpServer:
    def __init__(self, cfg: Config, input_mode: str = "auto", out=None):
        self.cfg = cfg
        self.device = Device(cfg, input_mode=input_mode)
        self.out = out or sys.stdout
        self._shutdown = False

    # ------------------------------------------------------------------ transport
    def _send(self, payload: dict[str, Any]) -> None:
        self.out.write(json.dumps(payload, ensure_ascii=False) + "\n")
        self.out.flush()

    def _result(self, rid: Any, result: dict[str, Any]) -> None:
        self._send({"jsonrpc": "2.0", "id": rid, "result": result})

    def _error(self, rid: Any, code: int, message: str) -> None:
        self._send({"jsonrpc": "2.0", "id": rid,
                    "error": {"code": code, "message": message}})

    def serve(self, stream=None) -> None:
        stream = stream or sys.stdin
        for line in stream:
            line = line.strip()
            if not line:
                continue
            try:
                message = json.loads(line)
            except json.JSONDecodeError:
                self._error(None, -32700, "parse error")
                continue
            self.handle(message)
            if self._shutdown:
                break

    # ------------------------------------------------------------------ dispatch
    def handle(self, message: dict[str, Any]) -> None:
        method = message.get("method")
        rid = message.get("id")
        params = message.get("params") or {}
        if method is None:
            return
        if method == "initialize":
            self._result(rid, {
                "protocolVersion": PROTOCOL_VERSION,
                "capabilities": {"tools": {}},
                "serverInfo": SERVER_INFO,
            })
            return
        if method in ("notifications/initialized", "initialized",
                      "notifications/cancelled"):
            return
        if method == "ping":
            self._result(rid, {})
            return
        if method == "tools/list":
            self._result(rid, {"tools": TOOLS})
            return
        if method == "tools/call":
            self._call_tool(rid, params)
            return
        if method == "shutdown":
            self._shutdown = True
            self._result(rid, {})
            return
        self._error(rid, -32601, f"method not found: {method}")

    def _call_tool(self, rid: Any, params: dict[str, Any]) -> None:
        name = params.get("name")
        args = params.get("arguments") or {}
        try:
            if name == "harmony_status":
                result = self._tool_status()
            elif name == "harmony_observe":
                result = self._tool_observe(args)
            elif name == "harmony_action":
                result = self._tool_action(args)
            elif name == "harmony_stop":
                result = self._tool_stop()
            else:
                self._error(rid, -32602, f"unknown tool: {name}")
                return
            self._result(rid, result)
        except (ActionError, HdcError) as exc:
            self._result(rid, {"content": [{"type": "text", "text": f"ERROR: {exc}"}],
                               "isError": True})
        except Exception as exc:  # noqa: BLE001 - never kill the server
            detail = traceback.format_exc(limit=3)
            sys.stderr.write(detail)
            self._result(rid, {"content": [{"type": "text",
                                            "text": f"ERROR: {type(exc).__name__}: {exc}"}],
                               "isError": True})

    # --------------------------------------------------------------------- tools
    def _tool_status(self) -> dict[str, Any]:
        status = self.device.status()
        return {"content": [{"type": "text",
                             "text": json.dumps(status, ensure_ascii=False, indent=2)}]}

    def _tool_observe(self, args: dict[str, Any]) -> dict[str, Any]:
        include_image = bool(args.get("include_image", True))
        limit = max(1, min(400, int(args.get("limit", 120))))
        obs = self.device.observe(include_image=include_image)
        lines = [
            f"observation_id={obs.oid}",
            f"screen={obs.width}x{obs.height}",
            f"elements={len(obs.tree)}",
            "",
            "elements (id  text/desc  bounds  flags):",
        ]
        for element in obs.tree.visible_labels(limit):
            lines.append(element.line())
        header = {
            "observation_id": obs.oid,
            "screen_kind": obs.tree.screen_kind(),
            "screen": {"width": obs.width, "height": obs.height},
            "element_count": len(obs.tree),
        }
        content: list[dict[str, Any]] = [
            {"type": "text", "text": json.dumps(header, ensure_ascii=False)},
            {"type": "text", "text": "\n".join(lines)},
        ]
        if include_image and obs.shot and obs.shot.exists():
            blob = base64.b64encode(obs.shot.read_bytes()).decode("ascii")
            content.append({"type": "image", "data": blob, "mimeType": "image/jpeg"})
        return {"content": content}

    def _tool_action(self, args: dict[str, Any]) -> dict[str, Any]:
        oid = args.get("observation_id")
        action = args.get("action")
        if not isinstance(action, dict):
            raise ActionError("action must be an object")
        result = self.device.action(oid, action)
        return {"content": [{"type": "text",
                             "text": json.dumps(result, ensure_ascii=False)}]}

    def _tool_stop(self) -> dict[str, Any]:
        result = self.device.stop()
        return {"content": [{"type": "text",
                             "text": json.dumps(result, ensure_ascii=False)}]}


def main(cfg: Config, input_mode: str = "auto") -> int:
    if hasattr(sys.stdout, "reconfigure"):
        try:
            sys.stdout.reconfigure(encoding="utf-8", errors="replace")
            sys.stdin.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass
    server = McpServer(cfg, input_mode=input_mode)
    server.serve()
    return 0
