"""Model providers for the task loop.

The loop only needs one thing from a model: given the current screen and the
goal, return **one** action as JSON. Keeping that interface tiny means the model
can be swapped without touching the runner, and the runner can be tested with a
scripted fake.

Design decisions worth knowing:

* OpenAI-compatible chat completions over plain urllib, so no SDK is required.
* The API key is read from the environment and never written to disk, never
  logged, and redacted from error messages.
* Parsing is deliberately forgiving (fenced JSON, prose around it, trailing
  commas) because models rarely return clean JSON, but the *action* is then
  validated strictly by the runner.
"""
from __future__ import annotations

import base64
import json
import os
import re
import urllib.error
import urllib.request
from dataclasses import dataclass
from typing import Any, Protocol

ALLOWED_ACTIONS = {
    "tap", "long_press", "swipe", "text", "key", "home", "notify", "wait",
    "done", "fail",
}

SYSTEM_PROMPT = """You are operating a real HarmonyOS phone through a tool that
gives you a screenshot and a control tree. You act one step at a time.

Rules you must follow:
- Reply with ONE JSON object and nothing else. No prose, no markdown fences.
- Prefer "element": <id> over coordinates; element ids come from the tree you were just shown.
- Coordinates, when unavoidable, are "x"/"y" in 0..1000 over the whole screenshot ("space":"normalized").
- A previous action succeeding does NOT mean the screen changed. Look at the new screen.
- If the goal is achieved, reply {"type":"done","summary":"..."}.
- If it is impossible or you are stuck, reply {"type":"fail","reason":"..."}.

Action schema:
{"type":"tap","element":12}
{"type":"tap","text":"备忘录"}
{"type":"tap","x":500,"y":500,"space":"normalized"}
{"type":"long_press","element":12,"hold_ms":800}
{"type":"swipe","from":{"x":500,"y":800},"to":{"x":500,"y":300},"duration_ms":320}
{"type":"text","text":"hello"}
{"type":"key","name":"BACK"}
{"type":"home"}
{"type":"wait","ms":500}
{"type":"done","summary":"..."}
{"type":"fail","reason":"..."}
"""


class ProviderError(RuntimeError):
    pass


class Provider(Protocol):
    def decide(self, task: str, observation: Any, history: list[dict],
               max_elements: int = 120) -> dict:
        ...


# --------------------------------------------------------------------------- io
def _redact(text: str, secret: str) -> str:
    if secret and secret in text:
        return text.replace(secret, "<redacted>")
    return text


def _image_data_url(path) -> str:
    data = base64.b64encode(open(path, "rb").read()).decode("ascii")
    return "data:image/jpeg;base64," + data


def describe_observation(observation: Any, max_elements: int = 120) -> str:
    lines = [
        f"screen_kind: {observation.tree.screen_kind()}",
        f"size: {observation.width}x{observation.height}",
        f"observation_id: {observation.oid}",
        f"elements ({len(observation.tree)} total, showing {max_elements}):",
    ]
    for element in observation.tree.visible_labels(max_elements):
        lines.append(element.line())
    return "\n".join(lines)


def extract_json(text: str) -> dict:
    """Find the first JSON object in a model reply, tolerating fences and prose."""
    if not text:
        raise ProviderError("empty model reply")
    fenced = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", text, re.S)
    candidates = [fenced.group(1)] if fenced else []
    candidates.append(text.strip())
    start = text.find("{")
    if start >= 0:
        depth = 0
        for index in range(start, len(text)):
            if text[index] == "{":
                depth += 1
            elif text[index] == "}":
                depth -= 1
                if depth == 0:
                    candidates.append(text[start:index + 1])
                    break
    for candidate in candidates:
        for attempt in (candidate, candidate.replace(",\n}", "\n}").replace(",}", "}")):
            try:
                payload = json.loads(attempt)
                if isinstance(payload, dict):
                    return payload
            except json.JSONDecodeError:
                continue
    raise ProviderError(f"no JSON object in model reply: {text[:200]!r}")


# --------------------------------------------------------------------- providers
@dataclass
class OpenAICompatProvider:
    """Any server exposing POST {base_url}/chat/completions."""

    base_url: str
    model: str
    api_key: str = ""
    timeout: float = 90.0
    temperature: float = 0.1

    @classmethod
    def from_env(cls) -> "OpenAICompatProvider":
        base = os.environ.get("HARMONY_MODEL_BASE_URL", "").strip()
        model = os.environ.get("HARMONY_MODEL", "").strip()
        key = os.environ.get("HARMONY_API_KEY", "").strip()
        if not base or not model:
            raise ProviderError(
                "no model configured: set HARMONY_MODEL_BASE_URL and HARMONY_MODEL "
                "(optionally HARMONY_API_KEY). Example:\n"
                "  $env:HARMONY_MODEL_BASE_URL='https://api.example.com/v1'\n"
                "  $env:HARMONY_MODEL='some-vision-model'")
        return cls(base_url=base.rstrip("/"), model=model, api_key=key)

    def decide(self, task: str, observation: Any, history: list[dict],
               max_elements: int = 120) -> dict:
        messages: list[dict] = [{"role": "system", "content": SYSTEM_PROMPT}]
        if history:
            condensed = json.dumps(history[-6:], ensure_ascii=False)
            messages.append({"role": "user",
                             "content": f"Previous steps:\n{condensed}"})
        content: list[dict] = [
            {"type": "text", "text": f"Goal: {task}\n\n{describe_observation(observation, max_elements)}"}
        ]
        if observation.shot is not None:
            content.append({"type": "image_url",
                            "image_url": {"url": _image_data_url(observation.shot)}})
        messages.append({"role": "user", "content": content})

        payload = {
            "model": self.model,
            "messages": messages,
            "temperature": self.temperature,
            "max_tokens": 600,
        }
        request = urllib.request.Request(
            self.base_url + "/chat/completions",
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json",
                     **({"Authorization": f"Bearer {self.api_key}"} if self.api_key else {})},
            method="POST",
        )
        try:
            with urllib.request.urlopen(request, timeout=self.timeout) as response:
                body = json.loads(response.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            detail = _redact(exc.read().decode("utf-8", "replace")[:400], self.api_key)
            raise ProviderError(f"model HTTP {exc.code}: {detail}") from exc
        except Exception as exc:  # noqa: BLE001
            raise ProviderError(_redact(f"model call failed: {exc}", self.api_key)) from exc

        try:
            text = body["choices"][0]["message"]["content"]
        except (KeyError, IndexError, TypeError) as exc:
            raise ProviderError(f"unexpected model response: {str(body)[:300]}") from exc
        if isinstance(text, list):  # some servers return content parts
            text = "".join(part.get("text", "") for part in text if isinstance(part, dict))
        return extract_json(text)


class ScriptedProvider:
    """Deterministic provider for tests and offline replays."""

    def __init__(self, replies: list[dict | str]):
        self.replies = list(replies)
        self.calls: list[dict] = []

    def decide(self, task: str, observation: Any, history: list[dict],
               max_elements: int = 120) -> dict:
        self.calls.append({"task": task, "observation_id": observation.oid,
                           "history_len": len(history)})
        if not self.replies:
            raise ProviderError("scripted provider ran out of replies")
        reply = self.replies.pop(0)
        if isinstance(reply, str):
            return extract_json(reply)
        return reply
