"""Phase 2 floating companion overlay (optional, PySide6).

A small always-on-top pill: type or speak a command, pick Dry-run/Drive,
and watch live step progress. Importing this module never requires
PySide6; run_overlay explains what to install when it is missing.
"""
from __future__ import annotations

STATES = ("Idle", "Listening", "Thinking", "Working", "Waiting for approval", "Done", "Stopped", "Error")


def overlay_available() -> bool:
    import importlib.util

    try:
        return importlib.util.find_spec("PySide6") is not None
    except (ImportError, ValueError):
        return False


def run_overlay(settings=None) -> int:
    if not overlay_available():
        print("Overlay needs PySide6: pip install -r requirements-phase2.txt")
        print('The CLI works without it: sam-ai run --text "scroll down" --mode dry-run')
        return 2
    if settings is None:
        from .config import Settings

        settings = Settings.from_env()

    import threading

    from PySide6.QtCore import QObject, Qt, Signal
    from PySide6.QtWidgets import (
        QApplication, QCheckBox, QComboBox, QHBoxLayout, QLabel, QLineEdit,
        QMessageBox, QPushButton, QVBoxLayout, QWidget,
    )

    from .agent import build_agent
    from .hotkeys import start_hotkeys
    from .speech import speak_text
    from .voice import VoiceUnavailable, listen_for_command

    class Signals(QObject):
        status = Signal(str)
        finished = Signal(str)
        approval = Signal(str)
        talk = Signal()

    signals = Signals()
    app = QApplication([])
    window = QWidget()
    window.setWindowTitle("Sam AI")
    window.setWindowFlags(Qt.WindowType.WindowStaysOnTopHint)
    window.setStyleSheet(
        "QWidget { background: #111827; color: white; border-radius: 16px; }"
        "QLineEdit { background: #1f2937; color: white; padding: 8px; border-radius: 8px; }"
        "QPushButton { background: #2563eb; color: white; padding: 8px 14px; border-radius: 8px; }"
        "QComboBox { background: #1f2937; color: white; padding: 6px; border-radius: 8px; }"
    )
    title = QLabel("Sam AI - Idle")
    title.setStyleSheet("font-size: 15px; font-weight: bold;")
    entry = QLineEdit()
    entry.setPlaceholderText("Type a command, e.g. open paint")
    mode_box = QComboBox()
    mode_box.addItems(["dry-run", "drive", "guide", "background"])
    run_button = QPushButton("Run")
    voice_button = QPushButton("Speak")
    live_button = QPushButton("Live")
    live_state = {"on": False}
    private_box = QCheckBox("Private: this app only")
    speak_box = QCheckBox("Speak replies")
    speak_box.setChecked(True)
    status = QLabel("Ready. Ctrl+Space to talk, Esc twice to stop.")
    status.setWordWrap(True)

    def set_status(text: str) -> None:
        status.setText(text)
        title.setText(f"Sam AI - {text.split(':')[0][:28]}")

    signals.status.connect(set_status)
    signals.finished.connect(set_status)
    guide_state = {"target": None}
    stop_event = threading.Event()
    approval_state = {"event": threading.Event(), "answer": False}

    def ask_approval(prompt: str) -> None:
        box = QMessageBox(window)
        box.setWindowTitle("Sam AI approval")
        box.setText(prompt)
        box.setStandardButtons(QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No)
        box.setDefaultButton(QMessageBox.StandardButton.No)
        approval_state["answer"] = box.exec() == QMessageBox.StandardButton.Yes
        approval_state["event"].set()

    signals.approval.connect(ask_approval)

    def approval_callback(prompt, action) -> bool:
        approval_state["event"].clear()
        approval_state["answer"] = False
        signals.approval.emit(prompt)
        approval_state["event"].wait(timeout=60)
        return bool(approval_state["answer"])

    def run_command(command: str) -> None:
        mode = mode_box.currentText()
        provider = "gemini" if (settings.gemini_key_present or settings.groq_key_present) else "demo"

        stop_event.clear()

        def work() -> None:
            try:
                agent = build_agent(
                    provider, settings,
                    approval_callback=approval_callback, stop_event=stop_event, private=private_box.isChecked(),
                    progress_callback=lambda message: signals.status.emit(message),
                )
                result = agent.run(command, mode=mode)
                signals.finished.emit(
                    f"{'Done' if result.success else 'Error'}: {result.message} "
                    f"({result.steps} steps, {result.duration_ms:.0f} ms)"
                )
                guide_state["target"] = result.guide_target
                if speak_box.isChecked():
                    speak_text(result.message)
            except Exception as exc:  # surface, never crash the overlay
                signals.finished.emit(f"Error: {exc}")

        signals.status.emit(f"Working: {command}")
        threading.Thread(target=work, daemon=True).start()

    def on_run() -> None:
        command = entry.text().strip()
        if command:
            run_command(command)

    def on_voice() -> None:
        def work() -> None:
            try:
                signals.status.emit("Listening: wait 1 second, then speak (7 seconds)...")
                command = listen_for_command(settings, seconds=7.0)
                signals.status.emit(f"Heard: {command}")
                entry.setText(command)
                run_command(command)
            except Exception as exc:  # show in overlay, never leak a traceback
                signals.finished.emit(f"Error: {exc}")

        threading.Thread(target=work, daemon=True).start()

    run_button.clicked.connect(on_run)
    entry.returnPressed.connect(on_run)
    voice_button.clicked.connect(on_voice)

    def on_live() -> None:
        live_state["on"] = not live_state["on"]
        live_button.setText("Stop Live" if live_state["on"] else "Live")
        if not live_state["on"]:
            signals.status.emit("Live off.")
            return
        def work() -> None:
            signals.status.emit("Live on: speak commands, say stop to end.")
            while live_state["on"]:
                try:
                    command = listen_for_command(settings, seconds=7.0)
                except Exception as exc:
                    signals.finished.emit(f"Error: {exc}"); break
                if not command:
                    continue
                signals.status.emit(f"Heard: {command}")
                entry.setText(command)
                if command.strip().lower() in ("stop", "stop live", "band karo"):
                    live_state["on"] = False
                    signals.status.emit("Live off.")
                    break
                run_command(command)
        threading.Thread(target=work, daemon=True).start()

    live_button.clicked.connect(on_live)

    row = QHBoxLayout()
    row.addWidget(mode_box)
    row.addWidget(run_button)
    row.addWidget(voice_button)
    row.addWidget(live_button)
    layout = QVBoxLayout(window)
    layout.addWidget(title)
    layout.addWidget(entry)
    layout.addLayout(row)
    layout.addWidget(private_box)
    layout.addWidget(speak_box)
    layout.addWidget(status)
    highlight = {"window": None}

    def show_highlight(target) -> None:
        if not target:
            return
        left, top, right, bottom = [int(v) for v in target["rect"]]
        label = QLabel(f"  {target.get('label', 'Target')}  ")
        label.setStyleSheet("background: rgba(37,99,235,220); color: white; font-size: 14px; font-weight: bold; border: 3px solid #f59e0b; border-radius: 10px;")
        label.setWindowFlags(Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint | Qt.WindowType.Tool)
        label.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, False)
        label.resize(max(120, right - left), max(44, bottom - top))
        label.move(left, top)
        label.show()
        highlight["window"] = label
        from PySide6.QtCore import QTimer
        QTimer.singleShot(4000, label.close)

    signals.finished.connect(lambda _text: show_highlight(guide_state.get("target")))
    signals.talk.connect(lambda: on_voice())
    start_hotkeys(
        on_talk=lambda: signals.talk.emit(),
        on_stop=lambda: (stop_event.set(), signals.status.emit("Stopped: Esc twice pressed.")),
    )
    window.resize(420, 220)
    window.setMaximumSize(460, 270)
    window.move(40, 40)
    window.show()
    return int(app.exec())
