"""Phase 3 global hotkeys: Ctrl+Space talk, Esc twice stop (pynput)."""
from __future__ import annotations

import time
from typing import Callable


class EscTwiceDetector:
    """Pure logic: True when Esc pressed twice within the window."""

    def __init__(self, window_seconds: float = 1.0):
        self.window = window_seconds
        self._last = 0.0

    def press(self, now: float | None = None) -> bool:
        now = time.monotonic() if now is None else now
        hit = (now - self._last) <= self.window
        self._last = 0.0 if hit else now
        return hit


def hotkeys_available() -> bool:
    import importlib.util
    try:
        return importlib.util.find_spec("pynput") is not None
    except (ImportError, ValueError):
        return False


def start_hotkeys(on_talk: Callable[[], None], on_stop: Callable[[], None]):
    """Start global listener. Returns listener or None if pynput missing."""
    if not hotkeys_available():
        return None
    from pynput import keyboard

    detector = EscTwiceDetector()
    pressed: set[str] = set()

    def name(key) -> str:
        if key in (keyboard.Key.ctrl_l, keyboard.Key.ctrl_r):
            return "ctrl"
        if key == keyboard.Key.space:
            return "space"
        if key == keyboard.Key.esc:
            return "esc"
        return ""

    def on_press(key):
        key_name = name(key)
        if not key_name:
            return
        if key_name == "esc" and detector.press():
            on_stop()
            return
        pressed.add(key_name)
        if {"ctrl", "space"} <= pressed:
            pressed.clear()
            on_talk()

    def on_release(key):
        pressed.discard(name(key))

    listener = keyboard.Listener(on_press=on_press, on_release=on_release, daemon=True)
    listener.start()
    return listener
