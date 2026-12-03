"""The task loop: goal -> observe -> model decides one action -> verify -> repeat.

This is deliberately thin. The hard guarantees live in ``device`` (observation
ids, expiry, single use); the loop adds the things a multi-step task needs:

* a step budget and a wall-clock budget, so a confused model cannot run forever;
* strict validation of what the model returns (unknown action types are refused
  before anything touches the phone);
* a post-action observation, so "the screen did not change" is fed back to the
  model instead of being silently treated as success;
* unconditional ``stop`` at the end, including on errors.

It is written against a small duck-typed interface (observe/action/stop) so the
whole loop can be tested with a fake phone and a scripted provider.
"""
from __future__ import annotations

import time
from dataclasses import asdict, dataclass, field
from typing import Any

from .provider import ALLOWED_ACTIONS, ProviderError


class RunnerError(RuntimeError):
    pass


@dataclass
class Step:
    index: int
    action: dict
    observation_id: str
    ok: bool
    screen_changed: bool | None = None
    screen_kind: str = ""
    error: str | None = None

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class RunResult:
    ok: bool
    status: str
    summary: str = ""
    steps: list[Step] = field(default_factory=list)
    elapsed_s: float = 0.0
    final_screen_kind: str = ""

    def to_dict(self) -> dict:
        return {
            "ok": self.ok,
            "status": self.status,
            "summary": self.summary,
            "elapsed_s": round(self.elapsed_s, 1),
            "final_screen_kind": self.final_screen_kind,
            "steps": [s.to_dict() for s in self.steps],
        }


class Runner:
    CONTROL_ACTIONS = {"done", "fail"}

    def __init__(self, device: Any, provider: Any, max_steps: int = 15,
                 budget_s: float = 300.0, max_elements: int = 120, logger=None):
        self.device = device
        self.provider = provider
        self.max_steps = max(1, int(max_steps))
        self.budget_s = float(budget_s)
        self.max_elements = int(max_elements)
        self.log = logger or (lambda message: None)

    # ------------------------------------------------------------------ helpers
    @staticmethod
    def _validate(decision: Any) -> dict:
        if not isinstance(decision, dict):
            raise RunnerError(f"model returned {type(decision).__name__}, expected an object")
        kind = str(decision.get("type") or "").lower()
        if kind not in ALLOWED_ACTIONS:
            raise RunnerError(f"model asked for unsupported action: {kind!r}")
        payload = dict(decision)
        payload["type"] = kind
        return payload

    # --------------------------------------------------------------------- run
    def run(self, task: str) -> RunResult:
        started = time.time()
        deadline = started + self.budget_s
        steps: list[Step] = []
        observation = None
        result = RunResult(ok=False, status="error")

        try:
            observation = self.device.observe()
            for index in range(self.max_steps):
                if time.time() > deadline:
                    result = RunResult(False, "budget_exceeded",
                                       f"wall-clock budget {self.budget_s:.0f}s exceeded")
                    break

                decision = self.provider.decide(
                    task, observation, [s.to_dict() for s in steps],
                    max_elements=self.max_elements)
                decision = self._validate(decision)
                kind = decision["type"]

                if kind == "done":
                    result = RunResult(True, "done", str(decision.get("summary") or ""))
                    break
                if kind == "fail":
                    result = RunResult(False, "failed",
                                       str(decision.get("reason") or "model gave up"))
                    break

                previous = observation
                step = Step(index=index, action=decision, observation_id=previous.oid, ok=False)
                try:
                    self.device.action(previous.oid, decision)
                    step.ok = True
                except Exception as exc:  # noqa: BLE001 - reported, not raised
                    step.error = str(exc)[:300]
                    steps.append(step)
                    result = RunResult(False, "action_failed", step.error)
                    break

                # the protocol's whole point: look again, and compare content
                observation = self.device.observe()
                step.screen_kind = observation.tree.screen_kind()
                step.screen_changed = (observation.tree.fingerprint()
                                       != previous.tree.fingerprint())
                steps.append(step)
                self.log(f"step {index}: {kind} ok, screen_changed={step.screen_changed}, "
                         f"kind={step.screen_kind}")
            else:
                result = RunResult(False, "max_steps",
                                   f"stopped after {self.max_steps} steps without finishing")

            result.steps = steps
        except (RunnerError, ProviderError) as exc:
            result = RunResult(False, "runner_error", str(exc)[:400], steps)
        except Exception as exc:  # noqa: BLE001 - device/hdc failures
            result = RunResult(False, "error", f"{type(exc).__name__}: {str(exc)[:300]}", steps)
        finally:
            try:
                self.device.stop()
            except Exception:  # noqa: BLE001
                pass
            result.elapsed_s = time.time() - started
            if observation is not None:
                result.final_screen_kind = observation.tree.screen_kind()
        return result
