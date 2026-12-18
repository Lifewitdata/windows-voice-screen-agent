"""Instant commands that need no model call.

English, Hindi (roman) and Hinglish variants are supported for the most
common commands. Anything not matched here goes to the planner.
"""
from __future__ import annotations

import re

from .actions import Action, validate_action

_BARE_APPS = {"chrome", "paint", "notepad", "calculator", "vs code", "code", "edge", "explorer"}
_FOLDERS = {"downloads", "documents", "desktop", "pictures", "music", "videos", "home"}
_DOMAIN_RE = re.compile(r"^(?:https?://)?(?:www\.)?[a-z0-9-]+(?:\.[a-z0-9-]+)+(?:/\S*)?$", re.IGNORECASE)


def _clean(text: str) -> str:
    return re.sub(r"\s+", " ", text.strip().strip(".!")).strip()


def parse_instant_command(text: str) -> Action | None:
    original = _clean(text)
    if not original:
        return None
    low = original.lower()

    # Scroll: English + Hinglish ("neeche scroll karo", "upar karo")
    match = re.search(r"\bscroll\s+(down|up)(?:\s+(\d+))?\b", low)
    if match:
        return validate_action({"action": "scroll", "direction": match.group(1),
                                "amount": int(match.group(2) or 5), "reason": "instant command"})
    if re.search(r"\b(neeche|niche)\b.*\b(scroll|karo|kar)\b", low) or low in {"neeche karo", "niche karo"}:
        return validate_action({"action": "scroll", "direction": "down", "amount": 5, "reason": "instant command"})
    if re.search(r"\b(upar|oopar)\b.*\b(scroll|karo|kar)\b", low) or low in {"upar karo", "oopar karo"}:
        return validate_action({"action": "scroll", "direction": "up", "amount": 5, "reason": "instant command"})

    # Tabs
    if low in {"next tab", "agla tab", "next tab karo"}:
        return validate_action({"action": "press_keys", "keys": ["ctrl", "tab"], "reason": "instant command"})
    if low in {"previous tab", "prev tab", "pichla tab", "pichhla tab"}:
        return validate_action({"action": "press_keys", "keys": ["ctrl", "shift", "tab"], "reason": "instant command"})

    # Zoom
    if low in {"zoom in", "bada karo", "zoom karo"}:
        return validate_action({"action": "press_keys", "keys": ["ctrl", "="], "reason": "instant command"})
    if low in {"zoom out", "chota karo", "chhota karo"}:
        return validate_action({"action": "press_keys", "keys": ["ctrl", "-"], "reason": "instant command"})

    # Clicks at current pointer
    if low in {"click", "click karo"}:
        return validate_action({"action": "click", "reason": "instant command"})
    if low in {"double click", "double click karo"}:
        return validate_action({"action": "double_click", "reason": "instant command"})
    if low in {"right click", "right click karo"}:
        return validate_action({"action": "right_click", "reason": "instant command"})

    # Press keys: "press ctrl+t", "press enter", "enter dabao"
    match = re.match(r"^press\s+(.+)$", low)
    if match:
        keys = [k.strip() for k in re.split(r"[+\s]+", match.group(1)) if k.strip()]
        try:
            return validate_action({"action": "press_keys", "keys": keys, "reason": "instant command"})
        except ValueError:
            return None
    match = re.match(r"^(.+?)\s+(dabao|press karo)$", low)
    if match and len(match.group(1).split()) <= 3:
        keys = [k.strip() for k in re.split(r"[+\s]+", match.group(1)) if k.strip()]
        try:
            return validate_action({"action": "press_keys", "keys": keys, "reason": "instant command"})
        except ValueError:
            return None

    # Type: 'type hello world', 'type "hello"', 'hello likho'
    match = re.match(r'^type\s+"([^"]+)"$', original, re.IGNORECASE) or re.match(r"^type\s+(.+)$", original, re.IGNORECASE)
    if match:
        return validate_action({"action": "type_text", "text": match.group(1), "reason": "instant command"})
    match = re.match(r"^(.+?)\s+likho$", original, re.IGNORECASE)
    if match:
        return validate_action({"action": "type_text", "text": match.group(1), "reason": "instant command"})

    # Bare app name: voice may clip "open", so "chrome" alone still opens it
    if low in _BARE_APPS:
        return validate_action({"action": "open_app", "app": original, "reason": "instant command"})

    # Open: "open chrome", "open downloads", "open example.com", "chrome kholo"
    match = re.match(r"^open\s+(?:the\s+)?(.+?)(?:\s+folder)?$", original, re.IGNORECASE)
    target = None
    if match:
        target = match.group(1).strip()
    else:
        match = re.match(r"^(.+?)\s+kholo$", original, re.IGNORECASE)
        if match:
            target = match.group(1).strip()
    if target:
        target = re.sub(r"\s+(please|karo)$", "", target, flags=re.IGNORECASE).strip()
        target_low = target.lower()
        if target_low in _FOLDERS:
            return validate_action({"action": "open_folder", "folder": target_low, "reason": "instant command"})
        if _DOMAIN_RE.match(target) and " " not in target:
            url = target if target.lower().startswith(("http://", "https://")) else f"https://{target}"
            return validate_action({"action": "open_url", "url": url, "reason": "instant command"})
        if target_low.startswith("mailto:"):
            return validate_action({"action": "open_url", "url": target, "reason": "instant command"})
        try:
            return validate_action({"action": "open_app", "app": target, "reason": "instant command"})
        except ValueError:
            return None
    return None
