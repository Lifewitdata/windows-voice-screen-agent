"""Offline evaluation: demo provider + dry-run/guide only. No real clicking,
no model calls. Results describe the parser and agent loop, not Windows."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from sam_ai.agent import build_agent  # noqa: E402
from sam_ai.analytics import summarize  # noqa: E402
from sam_ai.config import Settings  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description="Run Sam offline evaluation")
    parser.add_argument("--output", default=str(ROOT / "eval" / "results.json"))
    args = parser.parse_args()

    spec = json.loads((ROOT / "eval" / "tasks.json").read_text(encoding="utf-8"))
    settings = Settings(log_path=Path(args.output).with_suffix(".jsonl"))
    rows = []
    for task in spec["tasks"]:
        agent = build_agent(task["provider"], settings)
        result = agent.run(task["text"], mode=task["mode"])
        rows.append({
            "id": task["id"], "text": task["text"], "mode": task["mode"],
            "provider": task["provider"], "success": result.success,
            "steps": result.steps, "source": result.source,
            "duration_ms": result.duration_ms, "safety_blocks": result.safety_blocks,
            "message": result.message,
        })
        print(f"{task['id']}: {'PASS' if result.success else 'FAIL'} "
              f"({result.steps} steps, {result.source}, {result.duration_ms:.1f} ms)")
    summary = summarize([
        {"success": r["success"], "steps": r["steps"], "duration_ms": r["duration_ms"],
         "source": r["source"], "safety_blocks": r["safety_blocks"],
         "failure_reason": "" if r["success"] else "eval_failure"}
        for r in rows
    ])
    output = {"note": "Offline demo evaluation only; not a live Windows or Gemini measurement.",
              "summary": summary, "tasks": rows}
    Path(args.output).write_text(json.dumps(output, indent=2), encoding="utf-8")
    print(json.dumps(summary, indent=2))
    print(f"Results written to {args.output}")
    return 0 if all(row["success"] for row in rows) else 1


if __name__ == "__main__":
    raise SystemExit(main())
