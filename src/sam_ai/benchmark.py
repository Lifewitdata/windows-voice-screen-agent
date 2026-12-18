"""Benchmarks + replay from real recorded runs (runs/runs.jsonl).

Benchmark: success/latency/steps grouped by mode and source, slowest runs,
failure reasons. Replay: last N runs with task, actions and outcome, so a
failed run can be re-run in dry-run to see if it passes now.
"""
from __future__ import annotations
from collections import Counter
from typing import Any
from .analytics import _percentile

def _group(records, key):
    groups = {}
    for r in records:
        groups.setdefault(str(r.get(key, "?")), []).append(r)
    out = {}
    for name, rows in sorted(groups.items()):
        durations = [float(r.get("duration_ms", 0)) for r in rows]
        out[name] = {
            "runs": len(rows),
            "success_rate": round(sum(1 for r in rows if r.get("success")) / len(rows), 4),
            "p50_ms": round(_percentile(durations, 50), 2),
            "p95_ms": round(_percentile(durations, 95), 2),
            "avg_steps": round(sum(int(r.get("steps", 0)) for r in rows) / len(rows), 2),
        }
    return out

def benchmark(records: list[dict[str, Any]]) -> dict[str, Any]:
    if not records:
        return {"total_runs": 0, "note": "No runs yet. Use Sam AI first, then benchmark."}
    durations = [float(r.get("duration_ms", 0)) for r in records]
    slowest = sorted(records, key=lambda r: float(r.get("duration_ms", 0)), reverse=True)[:5]
    return {
        "total_runs": len(records),
        "success_rate": round(sum(1 for r in records if r.get("success")) / len(records), 4),
        "p50_ms": round(_percentile(durations, 50), 2),
        "p95_ms": round(_percentile(durations, 95), 2),
        "by_mode": _group(records, "mode"),
        "by_source": _group(records, "source"),
        "by_provider": _group(records, "provider"),
        "failure_reasons": dict(Counter(str(r.get("failure_reason")) for r in records
                                         if not r.get("success") and r.get("failure_reason")).most_common()),
        "slowest_runs": [{"task": r.get("task", "")[:80], "mode": r.get("mode"),
                          "duration_ms": r.get("duration_ms"), "success": r.get("success")}
                         for r in slowest],
    }

def replay(records: list[dict[str, Any]], last: int = 10) -> list[dict[str, Any]]:
    return [{
        "timestamp": r.get("timestamp", ""), "task": r.get("task", ""),
        "mode": r.get("mode"), "source": r.get("source"), "success": r.get("success"),
        "steps": r.get("steps"), "duration_ms": r.get("duration_ms"),
        "failure_reason": r.get("failure_reason", ""),
        "actions": [a.get("type", "?") for a in r.get("actions", []) if isinstance(a, dict)],
    } for r in records[-last:]]
