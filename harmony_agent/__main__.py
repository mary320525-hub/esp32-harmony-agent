"""Command line entry point: ``python -m harmony_agent <command>``.

Everything is usable without an MCP client, which matters for debugging: when a
tool call misbehaves, the same operation can be reproduced by hand.
"""
from __future__ import annotations

import argparse
import json
import sys

from . import __version__
from .config import load
from .device import ActionError, Device
from .hdc import HdcError
from .provider import ProviderError


def _device(args) -> Device:
    cfg = load(hdc=args.hdc, target=args.target, com=args.com, python=args.python)
    if args.verbose:
        sys.stderr.write(cfg.describe() + "\n")
    return Device(cfg, input_mode=args.input)


def _print(payload) -> None:
    print(json.dumps(payload, ensure_ascii=False, indent=2))


def _act(dev: Device, spec: dict, include_image: bool = False) -> dict:
    obs = dev.observe(include_image=include_image)
    result = dev.action(obs.oid, spec)
    return {"observation": {"id": obs.oid, "elements": len(obs.tree),
                            "screen": [obs.width, obs.height]}, "result": result}


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="harmony_agent",
                                     description="HarmonyOS phone agent: HDC eyes + ESP32 HID hands")
    parser.add_argument("--hdc", default="")
    parser.add_argument("--target", default="")
    parser.add_argument("--com", default="")
    parser.add_argument("--python", default="")
    parser.add_argument("--input", default="auto", choices=["auto", "hid", "hdc"])
    parser.add_argument("-v", "--verbose", action="store_true")
    parser.add_argument("--version", action="version", version=f"harmony_agent {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("status", help="readiness of phone, board, and observation")

    observe = sub.add_parser("observe", help="one screenshot + control tree")
    observe.add_argument("--no-image", action="store_true")
    observe.add_argument("--limit", type=int, default=60)
    observe.add_argument("--json", action="store_true")

    tap = sub.add_parser("tap", help="tap an element id, text, or coordinate")
    tap.add_argument("element", nargs="?", type=int)
    tap.add_argument("--text", default="")
    tap.add_argument("--x", type=float)
    tap.add_argument("--y", type=float)
    tap.add_argument("--pixel", action="store_true", help="x/y are pixels, not 0..1000")

    swipe = sub.add_parser("swipe", help="swipe between two pixel points")
    swipe.add_argument("x0", type=int)
    swipe.add_argument("y0", type=int)
    swipe.add_argument("x1", type=int)
    swipe.add_argument("y1", type=int)
    swipe.add_argument("--duration", type=int, default=320)

    text = sub.add_parser("text", help="type text into the focused field")
    text.add_argument("value")
    text.add_argument("--channel", default="auto", choices=["auto", "hid", "hdc"])

    key = sub.add_parser("key", help="press a key (ENTER/TAB/ESC/BACK/HOME/...)")
    key.add_argument("name")
    key.add_argument("--times", type=int, default=1)

    sub.add_parser("home", help="go to the launcher")
    sub.add_parser("back", help="system back")
    wait = sub.add_parser("wait", help="wait")
    wait.add_argument("ms", type=int, default=500)

    find = sub.add_parser("find", help="query the element tree")
    find.add_argument("text")
    find.add_argument("--exact", action="store_true")
    find.add_argument("--clickable", action="store_true")

    expect = sub.add_parser("expect", help="content assertion (exit 0 when found)")
    expect.add_argument("text")
    expect.add_argument("--exact", action="store_true")

    sub.add_parser("stop", help="release input")
    sub.add_parser("probe", help="check whether the phone still drains HID reports")

    run = sub.add_parser("run", help="run a goal with a vision model (task loop)")
    run.add_argument("task", help="the goal, in natural language")
    run.add_argument("--max-steps", type=int, default=15)
    run.add_argument("--budget", type=float, default=300.0, help="wall-clock seconds")
    run.add_argument("--base-url", default="", help="override HARMONY_MODEL_BASE_URL")
    run.add_argument("--model", default="", help="override HARMONY_MODEL")
    run.add_argument("--max-elements", type=int, default=120)

    sub.add_parser("mcp", help="run the MCP stdio server")
    return parser


def main(argv: list[str] | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        try:
            sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass
    args = build_parser().parse_args(argv)
    try:
        if args.command == "mcp":
            from .mcp_server import main as mcp_main
            cfg = load(hdc=args.hdc, target=args.target, com=args.com, python=args.python)
            if args.verbose:
                sys.stderr.write(cfg.describe() + "\n")
            return mcp_main(cfg, input_mode=args.input)

        dev = _device(args)

        if args.command == "status":
            _print({"config": {"target": dev.cfg.target, "com": dev.cfg.com,
                               "input_mode": dev.input_mode},
                    "status": dev.status()})
            return 0

        if args.command == "run":
            import os  # noqa: PLC0415

            from .agent import Runner  # noqa: PLC0415
            from .provider import OpenAICompatProvider  # noqa: PLC0415

            if args.base_url or args.model:
                provider = OpenAICompatProvider(
                    base_url=args.base_url, model=args.model,
                    api_key=os.environ.get("HARMONY_API_KEY", ""))
            else:
                provider = OpenAICompatProvider.from_env()
            runner = Runner(dev, provider, max_steps=args.max_steps,
                            budget_s=args.budget, max_elements=args.max_elements,
                            logger=lambda message: print(message, file=sys.stderr))
            outcome = runner.run(args.task)
            _print(outcome.to_dict())
            return 0 if outcome.ok else 1

        if args.command == "observe":
            obs = dev.observe(include_image=not args.no_image)
            if args.json:
                _print(obs.to_dict(limit=args.limit))
            else:
                print(f"observation {obs.oid}  screen {obs.width}x{obs.height}  "
                      f"kind {obs.tree.screen_kind()}  elements {len(obs.tree)}")
                for element in obs.tree.visible_labels(args.limit):
                    print(element.line())
                if obs.shot:
                    print(f"\nscreenshot: {obs.shot}")
            return 0

        if args.command == "tap":
            spec: dict = {"type": "tap"}
            if args.element is not None:
                spec["element"] = args.element
            elif args.text:
                spec["text"] = args.text
            elif args.x is not None and args.y is not None:
                spec["x"], spec["y"] = args.x, args.y
                spec["space"] = "pixel" if args.pixel else "normalized"
            else:
                raise ActionError("tap needs an element id, --text, or --x/--y")
            _print(_act(dev, spec))
            return 0

        if args.command == "swipe":
            spec = {"type": "swipe",
                    "from": {"x": args.x0, "y": args.y0, "space": "pixel"},
                    "to": {"x": args.x1, "y": args.y1, "space": "pixel"},
                    "duration_ms": args.duration}
            _print(_act(dev, spec))
            return 0

        if args.command == "text":
            _print(_act(dev, {"type": "text", "text": args.value,
                              "channel": args.channel}))
            return 0

        if args.command == "key":
            _print(_act(dev, {"type": "key", "name": args.name, "times": args.times}))
            return 0

        if args.command == "home":
            _print(_act(dev, {"type": "home"}))
            return 0

        if args.command == "back":
            _print(_act(dev, {"type": "key", "name": "BACK"}))
            return 0

        if args.command == "wait":
            _print(_act(dev, {"type": "wait", "ms": args.ms}))
            return 0

        if args.command == "find":
            obs = dev.observe(include_image=False)
            hits = obs.tree.find(text=args.text, exact=args.exact,
                                 clickable=True if args.clickable else None)
            _print({"observation": obs.oid, "count": len(hits),
                    "matches": [h.to_dict() for h in hits]})
            return 0 if hits else 1

        if args.command == "expect":
            result = dev.expect(args.text, exact=args.exact)
            _print(result)
            return 0 if result["found"] else 1

        if args.command == "stop":
            _print(dev.stop())
            return 0

        if args.command == "probe":
            open_now = dev.board.status()
            probed = dev.board.probe() if open_now else None
            _print({"hid_open": open_now, "probe": probed,
                    "verdict": ("host is draining reports"
                                if probed and probed["live"] else
                                "no host listening (cable out, suspended, or board idle)")})
            return 0 if probed and probed["live"] else 1

        return 2
    except (ActionError, HdcError, ProviderError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2
    except KeyboardInterrupt:
        return 130


if __name__ == "__main__":
    sys.exit(main())
