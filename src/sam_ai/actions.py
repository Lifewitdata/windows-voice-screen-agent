"""Structured action schema for Sam AI.

The planner never controls the mouse directly. It proposes one action from a
small allow-list, and this module validates that proposal before safety checks
or execution.
"""
from __future__ import annotations

import re
from dataclasses import asdict, dataclass, field
from typing import Any

ALLOWED_ACTIONS = {
    "open_app", "open_url", "open_folder", "click", "double_click",
    "right_click", "click_element", "click_xy", "type_text", "press_keys",
    "scroll", "drag", "wait", "ask_user", "done",
}

_SHELL_CHARS = re.compile(r"[;&|`$<>\n\r]")
_KEY_RE = re.compile(r"^[a-z0-9_+\-= ]+$", re.IGNORECASE)


class ActionValidationError(ValueError):
    """Raised when a proposed action is unknown or unsafe to represent."""


@dataclass(frozen=True)
class Action:
    type: str
    params: dict[str, Any] = field(default_factory=dict)
    reason: str = ""
    risk: str = "low"

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def _require(params: dict[str, Any], name: str) -> Any:
    if name not in params or params[name] in (None, ""):
        raise ActionValidationError(f"Action requires parameter: {name}")
    return params[name]


def _non_negative_number(value: Any, name: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ActionValidationError(f"{name} must be a number")
    if value < 0:
        raise ActionValidationError(f"{name} must not be negative")
    return float(value)


def validate_action(raw: Any) -> Action:
    """Validate a dict (or Action) and return a normalized Action."""
    if isinstance(raw, Action):
        raw = raw.to_dict()
    if not isinstance(raw, dict):
        raise ActionValidationError("Action must be a JSON object")

    action_type = str(raw.get("action") or raw.get("type") or "").strip().lower()
    if action_type not in ALLOWED_ACTIONS:
        raise ActionValidationError(f"Unknown action: {action_type or '(empty)'}")

    params = raw.get("params") if isinstance(raw.get("params"), dict) else {}
    # Accept flat planner output too: {"action":"type_text","text":"hello"}
    for key, value in raw.items():
        if key not in {"action", "type", "params", "reason", "risk"}:
            params.setdefault(key, value)

    reason = str(raw.get("reason", ""))[:300]
    risk = str(raw.get("risk", "low")).lower()
    if risk not in {"low", "medium", "high"}:
        risk = "medium"

    if action_type == "open_app":
        app = str(_require(params, "app")).strip()
        if len(app) > 120 or _SHELL_CHARS.search(app):
            raise ActionValidationError("Unsafe application name")
        params = {"app": app}
    elif action_type == "open_url":
        url = str(_require(params, "url")).strip()
        if not re.match(r"^(https?://|mailto:)", url, re.IGNORECASE):
            raise ActionValidationError("Only http, https and mailto URLs are allowed")
        if _SHELL_CHARS.search(url) or len(url) > 2048:
            raise ActionValidationError("Unsafe URL")
        params = {"url": url}
    elif action_type == "open_folder":
        folder = str(_require(params, "folder")).strip()
        if folder.lower() not in {"downloads", "documents", "desktop", "home", "pictures", "music", "videos"}:
            raise ActionValidationError("Only known user folders are allowed")
        params = {"folder": folder.lower()}
    elif action_type == "click_element":
        element_id = _require(params, "element_id")
        if isinstance(element_id, bool) or not isinstance(element_id, int) or element_id < 0:
            raise ActionValidationError("element_id must be a non-negative integer")
        params = {"element_id": element_id}
    elif action_type in {"click_xy", "drag"}:
        names = ("x", "y") if action_type == "click_xy" else ("x1", "y1", "x2", "y2")
        params = {name: _non_negative_number(_require(params, name), name) for name in names}
    elif action_type == "type_text":
        text = str(_require(params, "text"))
        if len(text) > 2000:
            raise ActionValidationError("type_text is limited to 2000 characters")
        params = {"text": text}
    elif action_type == "press_keys":
        keys = _require(params, "keys")
        if isinstance(keys, str):
            keys = [part.strip().lower() for part in keys.replace("+", " ").split() if part.strip()]
        if not isinstance(keys, list) or not keys or len(keys) > 5:
            raise ActionValidationError("keys must be a list of 1 to 5 keys")
        normalized = []
        for key in keys:
            key = str(key).strip().lower()
            if not _KEY_RE.match(key):
                raise ActionValidationError(f"Unsafe key name: {key}")
            normalized.append({"control": "ctrl", "cmd": "ctrl", "command": "ctrl"}.get(key, key))
        params = {"keys": normalized}
    elif action_type == "scroll":
        direction = str(params.get("direction", "down")).lower()
        if direction not in {"up", "down"}:
            raise ActionValidationError("scroll direction must be up or down")
        amount = params.get("amount", 5)
        if isinstance(amount, bool) or not isinstance(amount, int) or not 1 <= amount <= 50:
            raise ActionValidationError("scroll amount must be an integer from 1 to 50")
        params = {"direction": direction, "amount": amount}
    elif action_type == "wait":
        ms = params.get("ms", 500)
        if isinstance(ms, bool) or not isinstance(ms, int) or not 0 <= ms <= 10000:
            raise ActionValidationError("wait ms must be an integer from 0 to 10000")
        params = {"ms": ms}
    elif action_type in {"ask_user", "done"}:
        params = {"message": str(params.get("message", ""))[:500]}
    else:  # click / double_click / right_click at current pointer
        params = {}

    return Action(type=action_type, params=params, reason=reason, risk=risk)
