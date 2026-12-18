"""Command-line interface: doctor, run, analytics."""
from __future__ import annotations

import argparse
import importlib.util
import json
import platform
import sys

from .agent import build_agent
from .analytics import load_runs, summarize
from .config import Settings

_OPTIONAL_DEPS = ["mss", "pyautogui", "pynput", "uiautomation", "pywinauto", "google.genai", "PIL", "dotenv"]


def _dep_available(name: str) -> bool:
    try:
        return importlib.util.find_spec(name) is not None
    except (ImportError, ValueError):
        return False


def cmd_doctor(settings: Settings) -> int:
    print("Sam AI doctor")
    print(f"  Platform: {platform.system()} {platform.release()} ({sys.platform})")
    print(f"  Python: {platform.python_version()}")
    print(f"  Gemini model: {settings.gemini_model}")
    print(f"  Gemini key present: {'yes' if settings.gemini_key_present else 'no'} (value never printed)")
    print(f"  Groq model: {settings.groq_model}")
    print(f"  Groq key present: {'yes' if settings.groq_key_present else 'no'} (value never printed)")
    for dep in _OPTIONAL_DEPS:
        print(f"  {dep}: {'available' if _dep_available(dep) else 'not installed'}")
    if sys.platform != "win32":
        print("  Note: this is not Windows. Demo and dry-run work; real clicking needs Windows.")
    print("  Safety: dry-run is the default. Drive mode asks before send/delete/pay/password actions.")
    return 0


def _approval(prompt: str, action) -> bool:
    try:
        answer = input(prompt).strip().lower()
    except EOFError:
        return False
    return answer in {"y", "yes"}


def cmd_run(args, settings: Settings) -> int:
    if args.max_steps:
        settings = Settings(
            gemini_api_key=settings.gemini_api_key, gemini_model=settings.gemini_model,
            groq_api_key=settings.groq_api_key, groq_model=settings.groq_model,
            provider=settings.provider, max_steps=args.max_steps,
            log_path=settings.log_path, excluded_apps=settings.excluded_apps,
        )
    def _progress(message: str) -> None:
        print(message, file=sys.stderr, flush=True)

    try:
        agent = build_agent(args.provider, settings, approval_callback=_approval, progress_callback=_progress)
    except Exception as exc:
        print(f"Could not start: {exc}")
        return 2
    result = agent.run(args.text, mode=args.mode)
    print(json.dumps({
        "success": result.success, "message": result.message, "steps": result.steps,
        "source": result.source, "provider": args.provider, "mode": args.mode,
        "safety_blocks": result.safety_blocks, "duration_ms": result.duration_ms,
        "actions": result.actions,
    }, indent=2, ensure_ascii=False))
    return 0 if result.success else 1


def cmd_voice(args, settings: Settings) -> int:
    from .voice import VoiceUnavailable, listen_for_command

    print(f"Listening for {args.seconds:.0f} seconds... speak now.", file=sys.stderr, flush=True)
    try:
        command = listen_for_command(settings, seconds=args.seconds)
    except VoiceUnavailable as exc:
        print(f"Voice unavailable: {exc}")
        return 2
    print(f"Heard: {command}", file=sys.stderr, flush=True)
    args.text = command
    return cmd_run(args, settings)


def cmd_overlay(args, settings: Settings) -> int:
    from .overlay import run_overlay

    return run_overlay(settings)


def cmd_mcp(args, settings: Settings) -> int:
    from .mcp_server import serve_mcp
    return serve_mcp()

def cmd_serve(args, settings: Settings) -> int:
    from .mcp_server import serve_brain
    return serve_brain(port=args.port)

def cmd_benchmark(args, settings: Settings) -> int:
    from .benchmark import benchmark
    print(json.dumps(benchmark(load_runs(settings.log_path)), indent=2))
    return 0

def cmd_replay(args, settings: Settings) -> int:
    from .benchmark import replay
    print(json.dumps(replay(load_runs(settings.log_path), last=args.last), indent=2))
    return 0

def cmd_analytics(args, settings: Settings) -> int:
    records = load_runs(args.path or settings.log_path)
    if not records:
        print("No runs recorded yet. Run a command first, for example:")
        print('  sam-ai run --text "scroll down" --mode dry-run --provider demo')
        return 0
    print(json.dumps(summarize(records), indent=2, ensure_ascii=False))
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="sam-ai", description="Sam AI - Windows voice + screen agent")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("doctor", help="Check platform, key presence and optional dependencies")
    run = sub.add_parser("run", help="Run one text command")
    run.add_argument("--text", required=True, help='Command, e.g. "scroll down" or "search for data analyst jobs"')
    run.add_argument("--mode", choices=["dry-run", "drive", "guide", "background"], default="dry-run")
    run.add_argument("--provider", choices=["demo", "gemini"], default="demo")
    run.add_argument("--max-steps", type=int, default=None)
    voice = sub.add_parser("voice", help="Speak a command (push-to-talk, 7 seconds)")
    voice.add_argument("--mode", choices=["dry-run", "drive", "guide", "background"], default="dry-run")
    voice.add_argument("--provider", choices=["demo", "gemini"], default="gemini")
    voice.add_argument("--seconds", type=float, default=7.0)
    voice.add_argument("--max-steps", type=int, default=None)
    sub.add_parser("overlay", help="Open the floating companion overlay")
    sub.add_parser("mcp", help="MCP stdio server for other agents")
    serve = sub.add_parser("serve", help="Local brain HTTP server")
    serve.add_argument("--port", type=int, default=8765)
    sub.add_parser("benchmark", help="Benchmark report from recorded runs")
    replay = sub.add_parser("replay", help="Replay last recorded runs")
    replay.add_argument("--last", type=int, default=10)
    analytics = sub.add_parser("analytics", help="Summarize local run history")
    analytics.add_argument("--path", default=None, help="Path to runs.jsonl")
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    settings = Settings.from_env()
    if args.command == "doctor":
        return cmd_doctor(settings)
    if args.command == "run":
        return cmd_run(args, settings)
    if args.command == "voice":
        return cmd_voice(args, settings)
    if args.command == "overlay":
        return cmd_overlay(args, settings)
    if args.command == "mcp":
        return cmd_mcp(args, settings)
    if args.command == "serve":
        return cmd_serve(args, settings)
    if args.command == "benchmark":
        return cmd_benchmark(args, settings)
    if args.command == "replay":
        return cmd_replay(args, settings)
    if args.command == "analytics":
        return cmd_analytics(args, settings)
    parser.print_help()
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
