"""Tests for the model interface and the task loop - no phone, no model, no network.

Run with:
    python -m unittest discover -s tests -v
"""
from __future__ import annotations

import sys
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from harmony_agent.agent import Runner  # noqa: E402
from harmony_agent.device import Observation  # noqa: E402
from harmony_agent.provider import (  # noqa: E402
    ProviderError, ScriptedProvider, describe_observation, extract_json)
from harmony_agent.uitree import UiTree  # noqa: E402


def payload(labels: list[str]) -> dict:
    children = []
    for index, label in enumerate(labels):
        children.append({
            "attributes": {"type": "Stack", "text": "", "description": "",
                           "bounds": f"[{index * 200},200][{index * 200 + 180},400]",
                           "clickable": "true", "id": f"node_{index}"},
            "children": [{"attributes": {"type": "Text", "text": label, "description": "",
                                         "bounds": f"[{index * 200 + 20},300][{index * 200 + 160},380]",
                                         "clickable": "false", "id": ""}, "children": []}],
        })
    return {"attributes": {"type": "WindowScene", "bounds": "[0,0][1320,2232]",
                           "id": "SCBDesktop_root"}, "children": children}


class FakeDevice:
    """Duck-typed phone: replays a list of screens and records actions."""

    def __init__(self, screens: list[UiTree], fail_action: bool = False):
        self.screens = screens
        self.index = 0
        self.actions: list[tuple[str, dict]] = []
        self.stopped = False
        self.fail_action = fail_action

    def observe(self, include_image: bool = True) -> Observation:
        tree = self.screens[min(self.index, len(self.screens) - 1)]
        self.index += 1
        return Observation(oid=f"o{self.index}", seq=self.index, created=time.time(),
                           width=1320, height=2232, shot=None, tree=tree)

    def action(self, oid: str, spec: dict) -> dict:
        self.actions.append((oid, spec))
        if self.fail_action:
            raise RuntimeError("device refused the action")
        return {"ok": True}

    def stop(self) -> dict:
        self.stopped = True
        return {"ok": True}


class ExtractJsonTests(unittest.TestCase):
    def test_bare_object(self):
        self.assertEqual(extract_json('{"type":"tap","element":3}'),
                         {"type": "tap", "element": 3})

    def test_fenced_object(self):
        text = 'Sure, here you go:\n```json\n{"type":"done","summary":"ok"}\n```'
        self.assertEqual(extract_json(text), {"type": "done", "summary": "ok"})

    def test_prose_with_object(self):
        text = 'I will press back now. {"type":"key","name":"BACK"} hope that helps'
        self.assertEqual(extract_json(text), {"type": "key", "name": "BACK"})

    def test_trailing_comma_tolerated(self):
        self.assertEqual(extract_json('{"type":"wait","ms":300,}'),
                         {"type": "wait", "ms": 300})

    def test_garbage_raises(self):
        with self.assertRaises(ProviderError):
            extract_json("I cannot help with that")
        with self.assertRaises(ProviderError):
            extract_json("")


class DescribeObservationTests(unittest.TestCase):
    def test_includes_screen_kind_and_elements(self):
        tree = UiTree(payload(["阅读", "备忘录"]), 1320, 2232)
        observation = Observation(oid="abc", seq=1, created=time.time(),
                                  width=1320, height=2232, shot=None, tree=tree)
        text = describe_observation(observation, max_elements=10)
        self.assertIn("screen_kind: home", text)
        self.assertIn("observation_id: abc", text)
        self.assertIn("备忘录", text)


class RunnerTests(unittest.TestCase):
    def build(self, replies, screens=None, **kwargs):
        screens = screens or [UiTree(payload(["阅读"]), 1320, 2232),
                              UiTree(payload(["备忘录"]), 1320, 2232)]
        device = FakeDevice(screens, fail_action=kwargs.pop("fail_action", False))
        provider = ScriptedProvider(replies)
        return Runner(device, provider, **kwargs), device, provider

    def test_tap_then_done(self):
        runner, device, provider = self.build([
            {"type": "tap", "element": 0},
            {"type": "done", "summary": "opened"},
        ])
        result = runner.run("open notes")
        self.assertTrue(result.ok)
        self.assertEqual(result.status, "done")
        self.assertEqual(result.summary, "opened")
        self.assertEqual(len(result.steps), 1)
        self.assertTrue(result.steps[0].ok)
        self.assertTrue(result.steps[0].screen_changed)
        self.assertEqual(len(device.actions), 1)
        self.assertTrue(device.stopped)

    def test_action_must_use_the_current_observation(self):
        runner, device, provider = self.build([
            {"type": "tap", "element": 0},
            {"type": "done", "summary": "ok"},
        ])
        runner.run("anything")
        oid, _ = device.actions[0]
        # the first action is bound to the first observation
        self.assertEqual(oid, "o1")

    def test_unchanged_screen_is_reported(self):
        same = UiTree(payload(["阅读"]), 1320, 2232)
        runner, _, _ = self.build(
            [{"type": "tap", "element": 0}, {"type": "done", "summary": "ok"}],
            screens=[same, UiTree(payload(["阅读"]), 1320, 2232)])
        result = runner.run("noop")
        self.assertFalse(result.steps[0].screen_changed)

    def test_unsupported_action_is_refused_before_touching_the_phone(self):
        runner, device, _ = self.build([{"type": "teleport", "x": 1}])
        result = runner.run("bad")
        self.assertFalse(result.ok)
        self.assertEqual(result.status, "runner_error")
        self.assertEqual(device.actions, [])
        self.assertTrue(device.stopped)

    def test_model_failure_stops(self):
        runner, device, _ = self.build([{"type": "fail", "reason": "no such app"}])
        result = runner.run("bad")
        self.assertFalse(result.ok)
        self.assertEqual(result.status, "failed")
        self.assertIn("no such app", result.summary)
        self.assertTrue(device.stopped)

    def test_action_error_is_captured(self):
        runner, device, _ = self.build([{"type": "tap", "element": 0}], fail_action=True)
        result = runner.run("boom")
        self.assertFalse(result.ok)
        self.assertEqual(result.status, "action_failed")
        self.assertIn("refused", result.summary)
        self.assertTrue(device.stopped)

    def test_max_steps_is_enforced(self):
        replies = [{"type": "tap", "element": 0}] * 3
        runner, device, _ = self.build(replies, max_steps=2)
        result = runner.run("loop forever")
        self.assertFalse(result.ok)
        self.assertEqual(result.status, "max_steps")
        self.assertEqual(len(device.actions), 2)
        self.assertTrue(device.stopped)

    def test_provider_running_out_is_an_error(self):
        runner, device, _ = self.build([{"type": "tap", "element": 0}], max_steps=3)
        result = runner.run("run out")
        self.assertFalse(result.ok)
        self.assertEqual(result.status, "runner_error")
        self.assertTrue(device.stopped)

    def test_budget_is_enforced(self):
        runner, device, _ = self.build([{"type": "wait", "ms": 1}] * 5, budget_s=-1)
        result = runner.run("too slow")
        self.assertEqual(result.status, "budget_exceeded")
        self.assertTrue(device.stopped)

    def test_result_is_serialisable(self):
        runner, _, _ = self.build([{"type": "done", "summary": "ok"}])
        payload_dict = runner.run("x").to_dict()
        self.assertEqual(payload_dict["status"], "done")
        self.assertIsInstance(payload_dict["steps"], list)


if __name__ == "__main__":
    unittest.main(verbosity=2)
