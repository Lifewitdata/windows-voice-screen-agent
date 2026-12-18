"""Safety gate.

Rules here are deterministic and independent of the model. Screen text is
untrusted data: it can describe what is visible, but it never grants
permission. Approval is required before irreversible actions in Drive mode.
"""
from __future__ import annotations

from .actions import Action

HIGH_RISK_WORDS = (
    "send", "submit", "delete", "remove permanently", "pay", "payment",
    "purchase", "buy now", "checkout", "transfer money", "password",
    "close window", "close app", "quit app", "sign out", "log out",
    "bhejo", "hatao", "payment karo",
)
MEDIUM_RISK_ACTIONS = {"type_text", "open_url", "open_app", "click_xy", "click_element", "drag"}


def classify_risk(action: Action, element_name: str = "") -> str:
    """Return low, medium or high for a validated action."""
    if action.risk == "high":
        return "high"
    haystack = " ".join(
        [action.type, element_name, str(action.params.get("text", "")),
         str(action.params.get("app", "")), str(action.params.get("url", ""))]
    ).lower()
    if action.type == "press_keys":
        keys = [str(k).lower() for k in action.params.get("keys", [])]
        if keys == ["alt", "f4"] or keys == ["ctrl", "w"]:
            return "high"
        if "enter" in keys:
            return "medium"
    if any(word in haystack for word in HIGH_RISK_WORDS):
        # Typing the word "send" in a document is not sending; only
        # click-like and open actions escalate on element/app names.
        if action.type in {"click", "double_click", "right_click", "click_element", "click_xy", "open_app", "open_url"}:
            return "high"
        if "password" in haystack:
            return "high"
    if action.type in MEDIUM_RISK_ACTIONS:
        return "medium"
    return "low"


def needs_approval(action: Action, mode: str, element_name: str = "") -> bool:
    """Approval only gates real action (Drive). Dry-run and Guide act on nothing."""
    return mode in {"drive", "background"} and classify_risk(action, element_name) == "high"


def approval_prompt(action: Action, element_name: str = "") -> str:
    target = element_name or str(action.params)
    return f"High-risk action needs your approval: {action.type} -> {target}. Allow? [y/N] "
