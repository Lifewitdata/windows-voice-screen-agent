"""Executor: Dry-run records, Guide points, Drive acts.

Drive mode is the only mode that touches the real mouse and keyboard, and it
only does so through validated actions that already passed the safety gate.
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
import time
import webbrowser
from dataclasses import dataclass, field
from pathlib import Path

from .actions import Action
from .uia_tree import UIElement

_FOLDERS = {
    "downloads": "Downloads", "documents": "Documents", "desktop": "Desktop",
    "pictures": "Pictures", "music": "Music", "videos": "Videos", "home": "",
}
_APP_ALIASES = {"chrome": "chrome", "notepad": "notepad", "calculator": "calc",
                "paint": "mspaint", "explorer": "explorer", "file explorer": "explorer",
                "vs code": "code", "visual studio code": "code"}


def _windows_app_candidates(command: str) -> list[str]:
    """Real executable paths to try before the shell 'start' fallback.

    Windows 11 ships Notepad/Calculator as Store apps behind execution
    aliases; launching the bare alias can fail with 'The system cannot
    find the path specified', so prefer concrete paths when they exist.
    """
    candidates: list[str] = []
    exe = command if command.lower().endswith(".exe") else f"{command}.exe"
    system_root = os.environ.get("SystemRoot", r"C:\Windows")
    candidates.append(str(Path(system_root) / "System32" / exe))
    local_app_data = os.environ.get("LOCALAPPDATA", "")
    if local_app_data:
        candidates.append(str(Path(local_app_data) / "Microsoft" / "WindowsApps" / exe))
    found = shutil.which(command)
    if found:
        candidates.append(found)
    seen: set[str] = set()
    unique: list[str] = []
    for candidate in candidates:
        key = candidate.lower()
        if key not in seen:
            seen.add(key)
            unique.append(candidate)
    return unique


@dataclass
class ExecutionResult:
    success: bool
    message: str
    acted: bool = False


@dataclass
class Executor:
    mode: str = "dry-run"  # dry-run | drive | guide | background
    elements: dict[int, UIElement] = field(default_factory=dict)
    executed: list[Action] = field(default_factory=list)
    stop_requested: bool = False
    last_guide_target: dict | None = None

    def set_elements(self, elements: list[UIElement]) -> None:
        self.elements = {element.id: element for element in elements}

    def request_stop(self) -> None:
        self.stop_requested = True

    def _describe(self, action: Action) -> str:
        if action.type == "click_element":
            element = self.elements.get(int(action.params["element_id"]))
            if element is None:
                return f"click element #{action.params['element_id']} (not in current element list)"
            return f"click '{element.name or element.control_type}' at {element.center}"
        if action.type == "click_xy":
            return f"click at ({action.params['x']:.0f}, {action.params['y']:.0f})"
        return f"{action.type} {action.params}".strip()

    def execute(self, action: Action) -> ExecutionResult:
        if self.stop_requested:
            return ExecutionResult(False, "Stopped by user (Esc).", acted=False)
        description = self._describe(action)
        if self.mode == "dry-run":
            self.executed.append(action)
            return ExecutionResult(True, f"[dry-run] Would {description}. Nothing was clicked.", acted=False)
        if self.mode == "guide":
            self.executed.append(action)
            self.last_guide_target = self._guide_target(action)
            return ExecutionResult(True, f"[guide] Target: {description}. Follow the highlight; nothing was clicked.", acted=False)
        if self.mode == "background":
            result = self._execute_background(action)
            if result.success:
                self.executed.append(action)
            return result
        if self.mode != "drive":
            return ExecutionResult(False, f"Unknown mode: {self.mode}", acted=False)
        result = self._execute_drive(action)
        if result.success:
            self.executed.append(action)
        return result

    def _guide_target(self, action: Action) -> dict | None:
        if action.type == "click_element":
            element = self.elements.get(int(action.params["element_id"]))
            if element is None:
                return None
            return {"rect": list(element.rect), "label": element.name or element.control_type}
        if action.type == "click_xy":
            x, y = float(action.params["x"]), float(action.params["y"])
            return {"rect": [int(x - 40), int(y - 40), int(x + 40), int(y + 40)], "label": "Target"}
        return None

    def _find_uia_control(self, element: UIElement):
        """Re-find a live UIA control matching name + rectangle."""
        if sys.platform != "win32":
            return None
        try:
            import uiautomation as auto
        except ImportError:
            return None
        try:
            root = auto.GetForegroundControl()
        except Exception:
            return None
        found = []

        def walk(control, depth):
            if found or depth > 8:
                return
            try:
                rect = control.BoundingRectangle
                if (control.Name or "").strip() == element.name and                         (int(rect.left), int(rect.top), int(rect.right), int(rect.bottom)) == element.rect:
                    found.append(control)
                    return
                for child in control.GetChildren():
                    walk(child, depth + 1)
            except Exception:
                return

        if root is not None:
            walk(root, 0)
        return found[0] if found else None

    def _execute_background(self, action: Action) -> ExecutionResult:
        """Act through UI Automation patterns; pointer never moves."""
        if action.type in {"done", "ask_user"}:
            return ExecutionResult(True, str(action.params.get("message", "Done.")), acted=False)
        if action.type == "open_app":
            return self._execute_drive(action)
        if action.type != "click_element":
            return ExecutionResult(False, f"Background mode supports click_element and open_app, not {action.type}. Use Drive for this.", acted=False)
        element = self.elements.get(int(action.params["element_id"]))
        if element is None:
            return ExecutionResult(False, "Element is no longer on screen; replanning needed.", acted=False)
        if element.is_password:
            return ExecutionResult(False, "Refusing to click a password field.", acted=False)
        control = self._find_uia_control(element)
        if control is None:
            return ExecutionResult(False, f"Could not re-find '{element.name}' via UI Automation. Try Drive mode.", acted=False)
        try:
            pattern = control.GetInvokePattern()
            if pattern is not None:
                pattern.Invoke()
                return ExecutionResult(True, f"[background] Invoked '{element.name}' via UI Automation; pointer did not move.", acted=True)
            toggle = control.GetTogglePattern()
            if toggle is not None:
                toggle.Toggle()
                return ExecutionResult(True, f"[background] Toggled '{element.name}'; pointer did not move.", acted=True)
            select = control.GetSelectionItemPattern()
            if select is not None:
                select.Select()
                return ExecutionResult(True, f"[background] Selected '{element.name}'; pointer did not move.", acted=True)
            control.SetFocus()
            return ExecutionResult(True, f"[background] Focused '{element.name}' (no invoke pattern); pointer did not move.", acted=True)
        except Exception as exc:
            return ExecutionResult(False, f"Background UIA action failed: {exc}", acted=False)

    def _pyautogui(self):
        try:
            import pyautogui

            pyautogui.FAILSAFE = True  # moving mouse to a corner aborts
            return pyautogui
        except ImportError:
            return None

    def _execute_drive(self, action: Action) -> ExecutionResult:
        kind = action.type
        if kind in {"done", "ask_user"}:
            return ExecutionResult(True, str(action.params.get("message", "Done.")), acted=False)
        if kind == "wait":
            time.sleep(int(action.params["ms"]) / 1000)
            return ExecutionResult(True, "Waited.", acted=True)
        if kind == "open_url":
            webbrowser.open(str(action.params["url"]))
            return ExecutionResult(True, f"Opened {action.params['url']}", acted=True)
        if kind == "open_folder":
            folder = Path.home() / _FOLDERS.get(str(action.params["folder"]), "")
            if sys.platform == "win32":
                os.startfile(str(folder))  # noqa: S606 - validated known folder
            else:
                return ExecutionResult(False, "open_folder drive mode needs Windows.", acted=False)
            return ExecutionResult(True, f"Opened folder {folder}", acted=True)
        if kind == "open_app":
            app = str(action.params["app"])
            command = _APP_ALIASES.get(app.lower(), app)
            if sys.platform != "win32":
                return ExecutionResult(False, "open_app drive mode needs Windows.", acted=False)
            errors: list[str] = []
            for candidate in _windows_app_candidates(command):
                if not Path(candidate).exists():
                    continue
                try:
                    subprocess.Popen([candidate], shell=False)  # noqa: S603 - validated, no shell
                    return ExecutionResult(True, f"Opened {app}.", acted=True)
                except OSError as exc:
                    errors.append(str(exc))
            try:
                # Shell 'start' resolves App Paths entries and Store aliases.
                subprocess.Popen(["cmd", "/c", "start", "", command], shell=False)  # noqa: S603
                return ExecutionResult(True, f"Opened {app}.", acted=True)
            except OSError as exc:
                errors.append(str(exc))
            return ExecutionResult(False, f"Could not open '{app}': {'; '.join(errors)}", acted=False)

        gui = self._pyautogui()
        if gui is None:
            return ExecutionResult(False, "pyautogui is not installed; run pip install -r requirements.txt", acted=False)
        try:
            if kind == "click":
                gui.click()
            elif kind == "double_click":
                gui.doubleClick()
            elif kind == "right_click":
                gui.rightClick()
            elif kind == "click_xy":
                gui.click(x=float(action.params["x"]), y=float(action.params["y"]))
            elif kind == "click_element":
                element = self.elements.get(int(action.params["element_id"]))
                if element is None:
                    return ExecutionResult(False, "Element is no longer on screen; replanning needed.", acted=False)
                if element.is_password:
                    return ExecutionResult(False, "Refusing to click a password field.", acted=False)
                x, y = element.center
                gui.click(x=x, y=y)
            elif kind == "type_text":
                gui.write(str(action.params["text"]), interval=0.01)
            elif kind == "press_keys":
                gui.hotkey(*[str(k) for k in action.params["keys"]])
            elif kind == "scroll":
                amount = int(action.params["amount"]) * 120
                gui.scroll(amount if action.params["direction"] == "up" else -amount)
            elif kind == "drag":
                gui.moveTo(float(action.params["x1"]), float(action.params["y1"]))
                gui.dragTo(float(action.params["x2"]), float(action.params["y2"]), duration=0.4)
            else:
                return ExecutionResult(False, f"Drive mode does not support {kind}.", acted=False)
        except Exception as exc:
            return ExecutionResult(False, f"Drive action failed: {exc}", acted=False)
        return ExecutionResult(True, f"Did: {self._describe(action)}", acted=True)


def start_esc_listener(executor: Executor):
    """Start an optional global Esc listener (pynput). Returns listener or None."""
    try:
        from pynput import keyboard
    except ImportError:
        return None

    def on_press(key):
        if key == keyboard.Key.esc:
            executor.request_stop()
            return False
        return None

    listener = keyboard.Listener(on_press=on_press)
    listener.daemon = True
    listener.start()
    return listener
