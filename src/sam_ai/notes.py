"""Per-app notes: notes/<app>.md is added to the planner prompt."""
from __future__ import annotations
import re
from pathlib import Path

def app_slug(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", (name or "").lower()).strip("-")

def load_app_note(app_name: str, notes_dir: str | Path = "notes") -> str:
    slug = app_slug(app_name)
    if not slug:
        return ""
    path = Path(notes_dir) / f"{slug}.md"
    try:
        return path.read_text(encoding="utf-8").strip()[:2000]
    except OSError:
        return ""
