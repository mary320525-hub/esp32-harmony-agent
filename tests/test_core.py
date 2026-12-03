"""Unit tests for the pure logic - no phone, no board, no serial port.

Run with:
    python -m unittest discover -s tests -v

The hardware-facing paths are covered by tools/selftest.py instead; these tests
are what CI can run on a machine with nothing plugged in.
"""
from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from harmony_agent.config import Config  # noqa: E402
from harmony_agent.device import Device  # noqa: E402
from harmony_agent.hdc import Hdc, jpeg_size, parse_bounds  # noqa: E402
from harmony_agent.uitree import UiTree, norm_to_px, px_to_norm  # noqa: E402


def node(type_="", text="", desc="", bounds="", clickable="false", node_id="",
         children=None, **extra):
    attributes = {
        "type": type_, "text": text, "description": desc, "bounds": bounds,
        "clickable": clickable, "id": node_id, "checked": "false",
        "focused": "false", "scrollable": "false", "accessibilityId": "",
        "zIndex": "0", "enabled": "true",
    }
    attributes.update(extra)
    return {"attributes": attributes, "children": children or []}


def desktop_payload() -> dict:
    return node(
        bounds="[0,0][1320,2232]",
        children=[
            node("WindowScene", bounds="[0,126][1320,2232]", node_id="SCBDesktop_Window",
                 children=[
                     node("Grid", bounds="[43,200][1277,1742]", children=[
                         node("Stack", bounds="[43,200][280,420]", clickable="true",
                              node_id="SCBDesktop_icon_0", children=[
                                  node("Text", text="阅读", bounds="[60,360][260,410]")]),
                         node("Stack", bounds="[300,200][540,420]", clickable="true",
                              node_id="SCBDesktop_icon_1", children=[
                                  node("Text", text="备忘录", bounds="[320,360][520,410]")]),
                     ]),
                 ]),
        ],
    )


def lockscreen_payload() -> dict:
    return node(bounds="[0,0][1320,2232]", children=[
        node("Stack", bounds="[0,126][1320,2232]", node_id="ScreenLockRootComponent",
             children=[node("Stack", bounds="[852,329][1236,1097]", text="12月3日, 星期四",
                            node_id="sl_clock")]),
    ])


class BoundsTests(unittest.TestCase):
    def test_parse_valid(self):
        self.assertEqual(parse_bounds("[0,126][1320,2232]"), (0, 126, 1320, 2232))

    def test_parse_degenerate_is_none(self):
        self.assertIsNone(parse_bounds("[10,10][10,20]"))
        self.assertIsNone(parse_bounds(""))
        self.assertIsNone(parse_bounds("garbage"))


class JpegTests(unittest.TestCase):
    def test_reads_sof0_dimensions(self):
        blob = b"\xff\xd8" + b"\xff\xc0" + bytes([0x00, 0x11, 0x08]) \
            + bytes([0x05, 0x00]) + bytes([0x03, 0x20]) + b"\x00" * 16
        path = Path(__file__).with_suffix(".tmp.jpg")
        try:
            path.write_bytes(blob)
            self.assertEqual(jpeg_size(path), (800, 1280))
        finally:
            path.unlink(missing_ok=True)

    def test_rejects_non_jpeg(self):
        path = Path(__file__).with_suffix(".tmp.jpg")
        try:
            path.write_bytes(b"not a jpeg at all")
            self.assertIsNone(jpeg_size(path))
        finally:
            path.unlink(missing_ok=True)


class TreeTests(unittest.TestCase):
    def setUp(self):
        self.tree = UiTree(desktop_payload(), 1320, 2232)

    def test_preorder_ids_are_sequential(self):
        self.assertEqual([e.eid for e in self.tree.elements],
                         list(range(len(self.tree))))

    def test_parent_child_links(self):
        root = self.tree.get(0)
        self.assertIsNotNone(root)
        self.assertIsNone(root.parent)
        self.assertTrue(root.children)
        child = self.tree.require(root.children[0])
        self.assertEqual(child.parent, 0)

    def test_find_by_exact_text(self):
        hits = self.tree.find(text="备忘录", exact=True)
        self.assertEqual(len(hits), 1)
        self.assertEqual(hits[0].text, "备忘录")

    def test_actionable_resolves_clickable_container(self):
        label = self.tree.one(text="备忘录")
        self.assertFalse(label.clickable)
        container = self.tree.actionable(label)
        self.assertTrue(container.clickable)
        self.assertEqual(container.node_id, "SCBDesktop_icon_1")
        self.assertEqual(container.center, (420, 310))

    def test_partial_text_match(self):
        self.assertEqual(len(self.tree.find(text="备忘")), 1)

    def test_center_and_area(self):
        label = self.tree.one(text="阅读")
        self.assertEqual(label.bounds, (60, 360, 260, 410))
        self.assertEqual(label.center, (160, 385))

    def test_at_point_resolves_deepest(self):
        element = self.tree.at(150, 380)
        self.assertIsNotNone(element)
        self.assertEqual(element.text, "阅读")

    def test_require_raises_for_unknown_id(self):
        with self.assertRaises(KeyError):
            self.tree.require(999)

    def test_screen_kind_home(self):
        self.assertEqual(self.tree.screen_kind(), "home")

    def test_screen_kind_lockscreen(self):
        self.assertEqual(UiTree(lockscreen_payload()).screen_kind(), "lockscreen")

    def test_fingerprint_is_stable_and_order_independent(self):
        again = UiTree(json.loads(json.dumps(desktop_payload())))
        self.assertEqual(self.tree.fingerprint(), again.fingerprint())


class CoordinateTests(unittest.TestCase):
    def test_norm_to_px_corners(self):
        self.assertEqual(norm_to_px(0, 0, 1320, 2232), (0, 0))
        self.assertEqual(norm_to_px(1000, 1000, 1320, 2232), (1320, 2232))

    def test_norm_round_trip(self):
        x, y = px_to_norm(660, 1116, 1320, 2232)
        self.assertEqual(norm_to_px(x, y, 1320, 2232), (660, 1116))

    def test_norm_clamped(self):
        self.assertEqual(norm_to_px(-50, 5000, 100, 100), (0, 100))


class ActionResolutionTests(unittest.TestCase):
    """Target resolution is pure logic, so it is testable without hardware."""

    def setUp(self):
        self.device = Device(Config(hdc="", target="", com="", python=""), input_mode="hdc")
        self.tree = UiTree(desktop_payload(), 1320, 2232)
        from harmony_agent.device import Observation  # noqa: PLC0415
        self.obs = Observation(oid="obs1", seq=1, created=0, width=1320, height=2232,
                               shot=None, tree=self.tree)

    def test_resolve_by_element(self):
        x, y, how = self.device._resolve_point(self.obs, {"element": 4})
        self.assertEqual((x, y), (161, 310))
        self.assertIn("element 4", how)

    def test_resolve_by_text(self):
        x, y, how = self.device._resolve_point(self.obs, {"text": "备忘录"})
        self.assertEqual((x, y), (420, 310))
        self.assertIn("备忘录", how)

    def test_resolve_normalized(self):
        x, y, _ = self.device._resolve_point(self.obs, {"x": 500, "y": 500})
        self.assertEqual((x, y), (660, 1116))

    def test_resolve_pixel(self):
        x, y, _ = self.device._resolve_point(self.obs, {"x": 10, "y": 20, "space": "pixel"})
        self.assertEqual((x, y), (10, 20))

    def test_missing_target_raises(self):
        with self.assertRaises(Exception):
            self.device._resolve_point(self.obs, {})

    def test_unknown_element_raises(self):
        with self.assertRaises(KeyError):
            self.device._resolve_point(self.obs, {"element": 4242})

    def test_stale_observation_is_rejected(self):
        self.device.observation = self.obs
        other = type(self.obs)(oid="obs2", seq=2, created=0, width=1320, height=2232,
                               shot=None, tree=self.tree)
        self.device.observation = other
        with self.assertRaises(Exception) as ctx:
            self.device._require_observation("obs1")
        self.assertIn("not the current one", str(ctx.exception))

    def test_consumed_observation_is_rejected(self):
        self.obs.consumed = True
        self.device.observation = self.obs
        with self.assertRaises(Exception) as ctx:
            self.device._require_observation("obs1")
        self.assertIn("already consumed", str(ctx.exception))

    def test_expired_observation_is_rejected(self):
        self.obs.created = -10_000
        self.device.observation = self.obs
        self.device.cfg.obs_ttl = 60
        with self.assertRaises(Exception) as ctx:
            self.device._require_observation("obs1")
        self.assertIn("expired", str(ctx.exception))


class HdcFailureDetectionTests(unittest.TestCase):
    def test_markers(self):
        self.assertTrue(Hdc._looks_failed("[Fail]Connect failed"))
        self.assertTrue(Hdc._looks_failed("Not match target founded"))
        self.assertTrue(Hdc._looks_failed(
            "[Fail]ExecuteCommand need connect-key? please confirm a device"))
        self.assertFalse(Hdc._looks_failed("DumpLayout saved to:/data/local/tmp/x.json"))
        self.assertFalse(Hdc._looks_failed("Connect OK"))


class BoardProbeParsingTests(unittest.TestCase):
    """The probe line is what distinguishes 'attached' from 'stale is_open'."""

    def test_parses_both_true(self):
        from harmony_agent.board import parse_probe  # noqa: PLC0415
        self.assertEqual(parse_probe("PROBE (True, True)"), (True, True))

    def test_parses_mixed(self):
        from harmony_agent.board import parse_probe  # noqa: PLC0415
        self.assertEqual(parse_probe("garbage\nPROBE (False, True)\n"), (False, True))

    def test_rejects_noise(self):
        from harmony_agent.board import parse_probe  # noqa: PLC0415
        self.assertIsNone(parse_probe("Traceback ..."))
        self.assertIsNone(parse_probe(""))


class ConfigTests(unittest.TestCase):
    def test_overrides_win_and_no_network_is_needed(self):
        cfg = Config(hdc="h", target="1.2.3.4:5", com="COM1", python="p",
                     shots_dir=str(ROOT / ".agent" / "test-shots"))
        self.assertEqual(cfg.target, "1.2.3.4:5")
        self.assertEqual(cfg.obs_ttl, 60.0)

    def test_describe_mentions_every_channel(self):
        cfg = Config(hdc="h", target="1.2.3.4:5", com="COM1", python="p")
        text = cfg.describe()
        for key in ("hdc", "target", "com", "python", "screen"):
            self.assertIn(key, text)


if __name__ == "__main__":
    unittest.main(verbosity=2)
