"""Smoke-test the MCP stdio server without an MCP client.

Sends the same JSON-RPC frames a client would send and prints the replies, so a
broken tool schema or a crashing handler is caught before wiring the server into
Codex / Claude / DSH.

    python tools/mcp_smoke.py            # full: status, tools/list, observe, stop
    python tools/mcp_smoke.py --quick    # skip the observe (no screenshot)

The server is started as a real subprocess, exactly as a client would.
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def frame(rid: int, method: str, params: dict | None = None) -> str:
    payload = {"jsonrpc": "2.0", "id": rid, "method": method}
    if params is not None:
        payload["params"] = params
    return json.dumps(payload, ensure_ascii=False)


def summarize(reply: dict) -> str:
    if "error" in reply:
        return f"ERROR {reply['error']}"
    result = reply.get("result", {})
    if "content" in result:
        parts = []
        for item in result["content"]:
            if item.get("type") == "text":
                parts.append("text: " + item["text"][:220].replace("\n", " | "))
            elif item.get("type") == "image":
                parts.append(f"image: {len(item.get('data', ''))} b64 chars")
        return " ;; ".join(parts) or "(empty content)"
    if "tools" in result:
        return "tools: " + ", ".join(t["name"] for t in result["tools"])
    return json.dumps(result, ensure_ascii=False)[:300]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--quick", action="store_true")
    args = parser.parse_args(argv)

    requests = [
        frame(1, "initialize", {"protocolVersion": "2024-11-05", "capabilities": {},
                                "clientInfo": {"name": "smoke", "version": "0"}}),
        frame(2, "tools/list"),
        frame(3, "tools/call", {"name": "harmony_status", "arguments": {}}),
    ]
    if not args.quick:
        requests.append(frame(4, "tools/call", {
            "name": "harmony_observe", "arguments": {"include_image": False, "limit": 8}}))
        requests.append(frame(5, "tools/call", {"name": "harmony_stop", "arguments": {}}))

    stdin = "\n".join(requests) + "\n"
    proc = subprocess.run(
        [sys.executable, "-m", "harmony_agent", "mcp"],
        input=stdin, capture_output=True, text=True, encoding="utf-8",
        errors="replace", cwd=str(ROOT), timeout=180,
    )
    if proc.stderr.strip():
        print("--- stderr ---")
        print(proc.stderr.strip()[:2000])
    failures = 0
    for line in proc.stdout.splitlines():
        line = line.strip()
        if not line:
            continue
        reply = json.loads(line)
        ok = "error" not in reply and "isError" not in reply.get("result", {})
        print(f"[{'OK ' if ok else 'BAD'}] id={reply.get('id')} {summarize(reply)[:300]}")
        if not ok:
            failures += 1
    print(f"\n{failures} failure(s), {len(proc.stdout.splitlines())} replies")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
