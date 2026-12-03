"""Structured control-tree model.

HarmonyOS exposes a real element tree through ``uitest dumpLayout``. That is the
main advantage this project has over pixel-only phone agents: an action can be
addressed to a semantic element ("the node whose text is 微信") instead of a
guessed coordinate, and the result can be asserted against the same tree.

Elements are numbered in pre-order and the id is stable **within one
observation** only. It is never valid across observations.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Iterable

from .hdc import parse_bounds


def _truthy(value: Any) -> bool:
    return str(value).strip().lower() in ("true", "1")


@dataclass
class Element:
    eid: int
    type: str = ""
    text: str = ""
    desc: str = ""
    bounds: tuple[int, int, int, int] | None = None
    clickable: bool = False
    checkable: bool = False
    checked: bool = False
    focused: bool = False
    scrollable: bool = False
    selected: bool = False
    enabled: bool = True
    node_id: str = ""
    accessibility_id: str = ""
    z: int = 0
    depth: int = 0
    parent: int | None = None
    children: list[int] = field(default_factory=list)

    @property
    def center(self) -> tuple[int, int] | None:
        if not self.bounds:
            return None
        x0, y0, x1, y1 = self.bounds
        return (x0 + x1) // 2, (y0 + y1) // 2

    @property
    def area(self) -> int:
        if not self.bounds:
            return 0
        x0, y0, x1, y1 = self.bounds
        return max(0, x1 - x0) * max(0, y1 - y0)

    @property
    def label(self) -> str:
        return self.text or self.desc or self.accessibility_id or ""

    def contains(self, x: int, y: int) -> bool:
        if not self.bounds:
            return False
        x0, y0, x1, y1 = self.bounds
        return x0 <= x <= x1 and y0 <= y <= y1

    def to_dict(self, detailed: bool = False) -> dict[str, Any]:
        data: dict[str, Any] = {
            "id": self.eid,
            "type": self.type,
            "bounds": list(self.bounds) if self.bounds else None,
        }
        if self.text:
            data["text"] = self.text
        if self.desc:
            data["desc"] = self.desc
        if self.accessibility_id:
            data["accessibility_id"] = self.accessibility_id
        if self.clickable:
            data["clickable"] = True
        if self.checkable:
            data["checkable"] = True
            data["checked"] = self.checked
        if self.focused:
            data["focused"] = True
        if self.scrollable:
            data["scrollable"] = True
        if self.selected:
            data["selected"] = True
        if not self.enabled:
            data["enabled"] = False
        if detailed:
            if self.node_id:
                data["node_id"] = self.node_id
            data["depth"] = self.depth
            data["parent"] = self.parent
        return data

    def line(self) -> str:
        bits = [f"{self.eid:>3}"]
        if self.text:
            bits.append(f'text="{self.text}"')
        if self.desc and self.desc != self.text:
            bits.append(f'desc="{self.desc}"')
        if self.bounds:
            bits.append(f"bounds={list(self.bounds)}")
        flags = []
        if self.clickable:
            flags.append("clickable")
        if self.checkable:
            flags.append("checked" if self.checked else "unchecked")
        if self.focused:
            flags.append("focused")
        if self.scrollable:
            flags.append("scrollable")
        if flags:
            bits.append("[" + ",".join(flags) + "]")
        if self.type:
            bits.append(f"<{self.type}>")
        return "  ".join(bits)


class UiTree:
    """Flat, queryable view over one dumpLayout payload."""

    def __init__(self, payload: dict, width: int = 0, height: int = 0):
        self.raw = payload
        self.width = width
        self.height = height
        self.elements: list[Element] = []
        self._by_id: dict[int, Element] = {}
        self._build(payload)

    # ------------------------------------------------------------------ parsing
    def _build(self, payload: dict) -> None:
        counter = 0

        def walk(node: dict, depth: int, parent: int | None) -> None:
            nonlocal counter
            attrs = node.get("attributes") or {}
            eid = counter
            counter += 1
            element = Element(
                eid=eid,
                type=str(attrs.get("type") or ""),
                text=str(attrs.get("text") or "").strip(),
                desc=str(attrs.get("description") or "").strip(),
                bounds=parse_bounds(str(attrs.get("bounds") or "")),
                clickable=_truthy(attrs.get("clickable")),
                checkable=_truthy(attrs.get("checkable")),
                checked=_truthy(attrs.get("checked")),
                focused=_truthy(attrs.get("focused")),
                scrollable=_truthy(attrs.get("scrollable")),
                selected=_truthy(attrs.get("selected")),
                enabled=_truthy(attrs.get("enabled")) if attrs.get("enabled") else True,
                node_id=str(attrs.get("id") or ""),
                accessibility_id=str(attrs.get("accessibilityId") or ""),
                z=int(attrs.get("zIndex") or 0) if str(attrs.get("zIndex") or "0").lstrip("-").isdigit() else 0,
                depth=depth,
                parent=parent,
            )
            self.elements.append(element)
            self._by_id[eid] = element
            if parent is not None:
                self._by_id[parent].children.append(eid)
            for child in node.get("children") or []:
                walk(child, depth + 1, eid)

        walk(payload, 0, None)

    # ------------------------------------------------------------------- access
    def __len__(self) -> int:
        return len(self.elements)

    def get(self, eid: int) -> Element | None:
        return self._by_id.get(eid)

    def require(self, eid: int) -> Element:
        element = self.get(eid)
        if element is None:
            raise KeyError(f"no element with id {eid} in this observation")
        return element

    def labelled(self) -> list[Element]:
        return [e for e in self.elements
                if e.label or e.clickable or e.checkable or e.scrollable]

    def visible_labels(self, limit: int = 200) -> list[Element]:
        items = [e for e in self.labelled() if e.bounds]
        return items[:limit]

    # ------------------------------------------------------------------ queries
    def find(
        self,
        text: str | None = None,
        desc: str | None = None,
        type_: str | None = None,
        clickable: bool | None = None,
        exact: bool = False,
        limit: int = 20,
    ) -> list[Element]:
        results = []
        for element in self.elements:
            if text is not None:
                hay = element.text or element.accessibility_id
                if not self._match(hay, text, exact):
                    continue
            if desc is not None and not self._match(element.desc, desc, exact):
                continue
            if type_ is not None and type_.lower() not in element.type.lower():
                continue
            if clickable is not None and element.clickable != clickable:
                continue
            results.append(element)
            if len(results) >= limit:
                break
        return results

    @staticmethod
    def _match(hay: str, needle: str, exact: bool) -> bool:
        if not hay:
            return False
        if exact:
            return hay == needle
        return needle in hay

    def one(self, **kwargs: Any) -> Element:
        hits = self.find(**kwargs)
        if not hits:
            raise LookupError(f"no element matched {kwargs}")
        if len(hits) > 1:
            # prefer the smallest clickable hit: that is the actual control
            clickable = [h for h in hits if h.clickable]
            pool = clickable or hits
            return min(pool, key=lambda e: e.area or 10 ** 9)
        return hits[0]

    def at(self, x: int, y: int) -> Element | None:
        """Deepest (smallest) element containing the point, ignoring the root."""
        candidates = [e for e in self.elements if e.bounds and e.contains(x, y)]
        if not candidates:
            return None
        return max(candidates, key=lambda e: (e.depth, -e.area))

    def actionable(self, element: Element, max_ratio: float = 6.0,
                   levels: int = 3) -> Element:
        """Resolve a label to the control that actually accepts a tap.

        HarmonyOS marks the icon/slot container ``clickable`` but leaves the
        Text node inside it un-marked, and tapping a label's edge or its
        surroundings misses (docs/FINDINGS.md #17). Walking up to the nearest
        clickable ancestor - refusing ancestors that are absurdly larger than
        the label, which would be a whole list row - reproduces what a human
        does when aiming at an icon.
        """
        current = element
        for _ in range(levels):
            if current.clickable:
                return current
            if current.parent is None:
                break
            parent = self.get(current.parent)
            if parent is None:
                break
            if parent.clickable:
                if current.area == 0 or parent.area <= current.area * max_ratio:
                    return parent
                return current
            current = parent
        return current

    def all_text(self) -> list[str]:
        return [e.text for e in self.elements if e.text]

    def screen_kind(self) -> str:
        """Coarse screen state, inferred from HarmonyOS component ids.

        The ids are stable system component names (``ScreenLockRootComponent``,
        ``SCBDesktop_...``), which makes this far more reliable than guessing
        from pixels. An agent needs this because the same gesture means
        different things on the lock screen, the launcher and inside an app.
        """
        ids = " ".join(e.node_id for e in self.elements if e.node_id)
        if "ScreenLockRoot" in ids or "Screen_Lock" in ids or "sl_clock" in ids:
            if "pinauth" in ids.lower() or any("密码" in (e.text or "") for e in self.elements):
                return "lockscreen-pin"
            return "lockscreen"
        if "SCBDesktop" in ids or "Desktop_" in ids:
            return "home"
        return "app"

    def fingerprint(self) -> str:
        parts = sorted(e.label for e in self.labelled() if e.label)
        return "|".join(parts)[:2000]


def norm_to_px(nx: float, ny: float, width: int, height: int) -> tuple[int, int]:
    """0..1000 normalised coordinate -> pixel coordinate."""
    nx = max(0.0, min(1000.0, float(nx)))
    ny = max(0.0, min(1000.0, float(ny)))
    return int(round(nx / 1000.0 * width)), int(round(ny / 1000.0 * height))


def px_to_norm(x: int, y: int, width: int, height: int) -> tuple[int, int]:
    if not width or not height:
        return 0, 0
    return int(round(x * 1000.0 / width)), int(round(y * 1000.0 / height))


def describe_many(elements: Iterable[Element]) -> str:
    return "\n".join(element.line() for element in elements)
