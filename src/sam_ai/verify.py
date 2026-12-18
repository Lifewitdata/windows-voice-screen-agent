"""Basic post-action verification.

Phase 1 verification is deliberately simple and honest: it checks the
executor result and, for element clicks, whether the target still exists in a
fresh element list. It does not claim semantic success it cannot see.
"""
from __future__ import annotations

from dataclasses import dataclass

from .actions import Action
from .executor import ExecutionResult
from .uia_tree import UIElement


@dataclass(frozen=True)
class Verification:
    ok: bool
    message: str


def verify_action(action: Action, result: ExecutionResult,
                  after_elements: list[UIElement] | None = None) -> Verification:
    if not result.success:
        return Verification(False, result.message)
    if action.type == "done":
        return Verification(True, "Task reported done by planner.")
    if action.type == "click_element" and after_elements:
        element_id = int(action.params["element_id"])
        still_present = any(element.id == element_id for element in after_elements)
        if still_present:
            return Verification(True, "Action executed; target element still visible, planner will re-check.")
        return Verification(True, "Action executed; screen changed after click.")
    return Verification(True, "Action executed.")
