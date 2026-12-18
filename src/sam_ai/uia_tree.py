"""Windows UI Automation element listing.

UI Automation first, pixels second: real control names and rectangles are
more reliable than coordinate guessing. Password field values are never read;
password controls are flagged and their names are withheld from the planner.
"""
from __future__ import annotations

import sys
from dataclasses import dataclass


@dataclass(frozen=True)
class UIElement:
    id: int
    name: str
    control_type: str
    rect: tuple[int, int, int, int]  # left, top, right, bottom
    is_password: bool = False

    @property
    def center(self) -> tuple[int, int]:
        left, top, right, bottom = self.rect
        return ((left + right) // 2, (top + bottom) // 2)

    def to_prompt_dict(self) -> dict[str, object]:
        return {
            "id": self.id,
            "name": "[password field]" if self.is_password else self.name,
            "control_type": self.control_type,
            "center": list(self.center),
            "is_password": self.is_password,
        }


def demo_elements() -> list[UIElement]:
    """Labelled fake elements for the offline demo and evaluation."""
    return [
        UIElement(0, "Address bar", "Edit", (100, 40, 900, 76)),
        UIElement(1, "Search box", "Edit", (200, 160, 700, 200)),
        UIElement(2, "Search", "Button", (710, 160, 820, 200)),
        UIElement(3, "Export", "Button", (880, 100, 980, 140)),
        UIElement(4, "Password", "Edit", (200, 260, 700, 300), is_password=True),
    ]


def list_elements(limit: int = 40, max_depth: int = 6) -> list[UIElement]:
    """List visible controls of the foreground window on Windows.

    Returns an empty list on non-Windows platforms or when the optional
    uiautomation package is missing, so callers can fall back to pixels.
    """
    if sys.platform != "win32":
        return []
    try:
        import uiautomation as auto
    except ImportError:
        return []

    elements: list[UIElement] = []
    try:
        root = auto.GetForegroundControl()
    except Exception:
        return []
    if root is None:
        return []

    def walk(control, depth: int) -> None:
        if len(elements) >= limit or depth > max_depth:
            return
        try:
            rect = control.BoundingRectangle
            name = (control.Name or "").strip()
            control_type = str(control.ControlTypeName or "").replace("Control", "")
            is_password = bool(getattr(control, "IsPassword", False))
            width = rect.right - rect.left
            height = rect.bottom - rect.top
            if width > 0 and height > 0 and (name or control_type in {"Button", "Edit", "MenuItem", "TabItem", "CheckBox", "ComboBox", "Hyperlink"}):
                elements.append(UIElement(
                    id=len(elements), name=name[:120], control_type=control_type,
                    rect=(int(rect.left), int(rect.top), int(rect.right), int(rect.bottom)),
                    is_password=is_password,
                ))
            for child in control.GetChildren():
                walk(child, depth + 1)
                if len(elements) >= limit:
                    return
        except Exception:
            return

    walk(root, 0)
    return elements


def foreground_app_name() -> str:
    try:
        import uiautomation as auto
        control = auto.GetForegroundControl()
        return (control.Name or "").strip()
    except Exception:
        return ""
