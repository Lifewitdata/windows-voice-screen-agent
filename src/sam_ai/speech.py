"""Phase 3 spoken replies (optional, Windows voice via pyttsx3)."""
from __future__ import annotations

import threading


def speech_available() -> bool:
    import importlib.util
    try:
        return importlib.util.find_spec("pyttsx3") is not None
    except (ImportError, ValueError):
        return False


def speak_text(text: str) -> bool:
    """Speak text in a background thread. Returns False if unavailable."""
    clean = " ".join((text or "").split())[:300]
    if not clean or not speech_available():
        return False

    def _speak() -> None:
        try:
            import pyttsx3
            engine = pyttsx3.init()
            engine.setProperty("rate", 175)
            engine.say(clean)
            engine.runAndWait()
            engine.stop()
        except Exception:
            pass  # voice reply is optional, never crash the agent

    threading.Thread(target=_speak, daemon=True).start()
    return True
