"""Agent loop: instant first, then capture -> plan -> validate -> safety ->
execute -> verify -> replan, with a hard step limit."""
from __future__ import annotations

import json
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable

from .actions import Action, ActionValidationError, validate_action
from .analytics import RunRecord, append_run
from .capture import CaptureUnavailable, Screenshot, capture_screen, demo_screenshot
from .executor import Executor
from .instant import parse_instant_command
from .planner import DemoPlanner, PlannerUnavailable
from .safety import approval_prompt, classify_risk, needs_approval
from .uia_tree import UIElement, demo_elements, foreground_app_name, list_elements
from .notes import load_app_note
from .verify import verify_action

ApprovalCallback = Callable[[str, Action], bool]


@dataclass
class AgentResult:
    success: bool
    message: str
    steps: int = 0
    source: str = "demo"
    safety_blocks: int = 0
    duration_ms: float = 0.0
    actions: list[dict[str, Any]] = field(default_factory=list)
    guide_target: dict | None = None


def _action_signature(action: Action) -> str:
    """Stable identity of an action, ignoring the free-text reason."""
    params = {k: v for k, v in sorted(action.params.items()) if k not in {"reason", "message"}}
    return f"{action.type}:{params}"


class SamAgent:
    def __init__(self, planner=None, executor: Executor | None = None,
                 capture_fn: Callable[[], Screenshot] | None = None,
                 elements_fn: Callable[[], list[UIElement]] | None = None,
                 approval_callback: ApprovalCallback | None = None,
                 progress_callback: Callable[[str], None] | None = None,
                 max_steps: int = 8, log_path: str | Path | None = None,
                 provider_name: str = "demo", stop_event: threading.Event | None = None):
        self.planner = planner or DemoPlanner()
        self.executor = executor or Executor()
        self.capture_fn = capture_fn or capture_screen
        self.elements_fn = elements_fn or list_elements
        # Default is deny: Drive mode never performs a high-risk action silently.
        self.approval_callback = approval_callback or (lambda prompt, action: False)
        self.progress_callback = progress_callback or (lambda message: None)
        self.max_steps = max(1, max_steps)
        self.log_path = Path(log_path) if log_path else None
        self.provider_name = provider_name
        self.stop_event = stop_event or threading.Event()

    def _record(self, task: str, mode: str, result: AgentResult, failure_reason: str = "") -> None:
        if self.log_path is None:
            return
        append_run(self.log_path, RunRecord(
            task=task, mode=mode, provider=self.provider_name, source=result.source,
            success=result.success, steps=result.steps, duration_ms=result.duration_ms,
            failure_reason=failure_reason, safety_blocks=result.safety_blocks,
            actions=result.actions,
        ))

    def run(self, task: str, mode: str = "dry-run") -> AgentResult:
        _note = load_app_note(foreground_app_name())
        if _note:
            task = task + '\nApp note: ' + _note
        started = time.perf_counter()
        self.executor.mode = mode
        result = AgentResult(success=False, message="", source="demo")
        failure_reason = ""
        try:
            instant = self._repeat_command(task) or parse_instant_command(task)
            if instant is not None:
                result.source = "instant"
                result.steps = 1
                result.actions.append(instant.to_dict())
                self._remember_scroll(instant)
                outcome = self._execute_with_safety(instant, mode, result, elements=[])
                result.success = outcome[0]
                result.message = outcome[1]
                if not result.success:
                    failure_reason = "safety_blocked" if result.safety_blocks else "execution_failed"
                return self._finish(task, mode, result, started, failure_reason)
            return self._run_planned(task, mode, result, started)
        except (CaptureUnavailable, PlannerUnavailable, ActionValidationError) as exc:
            result.success = False
            result.message = str(exc)
            return self._finish(task, mode, result, started, type(exc).__name__)

    def _last_scroll_path(self) -> Path | None:
        return self.log_path.parent / "last_scroll.json" if self.log_path else None

    def _remember_scroll(self, action: Action) -> None:
        path = self._last_scroll_path()
        if path is None or action.type != "scroll":
            return
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps(action.params), encoding="utf-8")
        except OSError:
            pass

    def _repeat_command(self, task: str) -> Action | None:
        low = " ".join(task.lower().split()).strip(".!")
        if low not in {"again", "a little more", "phir se", "aur karo", "repeat"}:
            return None
        path = self._last_scroll_path()
        if path is None or not path.exists():
            return validate_action({"action": "done", "message": "Nothing to repeat yet. Scroll first, then say again.", "reason": "repeat"})
        try:
            params = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return None
        amount = int(params.get("amount", 5))
        if low == "a little more":
            amount = max(1, amount // 2)
        return validate_action({"action": "scroll", "direction": params.get("direction", "down"),
                                "amount": amount, "reason": "repeat last scroll"})

    def _finish(self, task, mode, result, started, failure_reason=""):
        result.guide_target = getattr(self.executor, "last_guide_target", None)
        result.duration_ms = round((time.perf_counter() - started) * 1000, 2)
        self._record(task, mode, result, failure_reason)
        return result

    def _execute_with_safety(self, action: Action, mode: str, result: AgentResult,
                             elements: list[UIElement]) -> tuple[bool, str]:
        element_name = ""
        if action.type == "click_element":
            match = next((e for e in elements if e.id == int(action.params["element_id"])), None)
            element_name = match.name if match else ""
            if match is not None and match.is_password:
                result.safety_blocks += 1
                return False, "Blocked: password fields are never clicked or read."
        if needs_approval(action, mode, element_name):
            approved = self.approval_callback(approval_prompt(action, element_name), action)
            if not approved:
                result.safety_blocks += 1
                return False, "Blocked by safety gate: approval was not given."
        execution = self.executor.execute(action)
        verification = verify_action(action, execution)
        return verification.ok, execution.message

    def _run_planned(self, task: str, mode: str, result: AgentResult, started: float) -> AgentResult:
        result.source = getattr(self.planner, "source", "model")
        history: list[dict[str, Any]] = []
        failure_reason = "max_steps_reached"
        last_signature = ""
        repeat_count = 0
        for step in range(1, self.max_steps + 1):
            if self.stop_event.is_set() or self.executor.stop_requested:
                result.message = "Stopped by user (Esc)."
                failure_reason = "stopped_by_user"
                break
            self.progress_callback(f"Step {step}/{self.max_steps}: capturing screen, asking planner...")
            screenshot = self.capture_fn()
            elements = self.elements_fn()
            self.executor.set_elements(elements)
            action = validate_action(self.planner.plan(task, screenshot, elements, history))
            result.steps = step
            result.actions.append(action.to_dict())
            self.progress_callback(f"Step {step}: planner chose {action.type}")
            if action.type == "done":
                result.success = True
                result.message = str(action.params.get("message") or "Done.")
                failure_reason = ""
                break
            if action.type == "ask_user":
                result.success = False
                result.message = str(action.params.get("message") or "The agent needs your input.")
                failure_reason = "needs_user_input"
                break
            signature = _action_signature(action)
            repeat_count = repeat_count + 1 if signature == last_signature else 1
            last_signature = signature
            if repeat_count >= 2 and mode in {"dry-run", "guide"}:
                # The screen cannot change in dry-run/guide, so a planner
                # repeating the identical action means the plan is complete,
                # not that it should loop until max_steps.
                result.success = True
                result.message = (
                    f"{mode} plan complete: planner repeated the same action, "
                    "so the requested step is already planned."
                )
                failure_reason = ""
                break
            if repeat_count >= 3 and mode == "drive":
                result.success = False
                result.message = "Stopped: planner repeated the same action 3 times (loop detected)."
                failure_reason = "loop_detected"
                break
            ok, message = self._execute_with_safety(action, mode, result, elements)
            history.append({"step": step, "action": action.to_dict(), "ok": ok, "message": message,
                            "risk": classify_risk(action)})
            if not ok:
                result.message = message
                failure_reason = "safety_blocked" if result.safety_blocks else "execution_failed"
                break
            result.message = message
        else:
            result.message = f"Stopped after {self.max_steps} steps without a done signal."
        return self._finish(task, mode, result, started, failure_reason)


def build_agent(provider: str, settings, approval_callback=None, progress_callback=None, stop_event=None, private: bool = False) -> SamAgent:
    """Build an agent for demo or gemini. Demo uses labelled fake screen data."""
    if provider == "demo":
        return SamAgent(
            planner=DemoPlanner(), capture_fn=demo_screenshot, elements_fn=demo_elements,
            approval_callback=approval_callback, progress_callback=progress_callback, max_steps=settings.max_steps,
            log_path=settings.log_path, provider_name="demo", stop_event=stop_event,
        )
    if provider == "gemini":
        from .planner import FallbackPlanner, GeminiPlanner, GroqPlanner

        planner = GeminiPlanner(settings) if settings.gemini_key_present else GroqPlanner(settings)
        if settings.gemini_key_present and settings.groq_key_present:
            planner = FallbackPlanner(GeminiPlanner(settings), GroqPlanner(settings))
        return SamAgent(
            planner=planner, capture_fn=lambda: capture_screen(private=private), elements_fn=list_elements,
            approval_callback=approval_callback, progress_callback=progress_callback, max_steps=settings.max_steps,
            log_path=settings.log_path, provider_name="gemini", stop_event=stop_event,
        )
    raise ValueError(f"Unknown provider: {provider}. Use demo or gemini.")
