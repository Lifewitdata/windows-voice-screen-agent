"""Local run analytics: JSONL log plus summary statistics.

No telemetry leaves the machine. The summary is what powers the README KPI
cards, and every number in it comes from real recorded runs.
"""
from __future__ import annotations

import json
import math
from collections import Counter
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


@dataclass
class RunRecord:
    task: str
    mode: str
    provider: str
    source: str  # instant | model | demo
    success: bool
    steps: int
    duration_ms: float
    failure_reason: str = ""
    safety_blocks: int = 0
    actions: list[dict[str, Any]] = field(default_factory=list)
    timestamp: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())


def append_run(path: str | Path, record: RunRecord) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(asdict(record), ensure_ascii=False) + "\n")


def load_runs(path: str | Path) -> list[dict[str, Any]]:
    path = Path(path)
    if not path.exists():
        return []
    records = []
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line:
            try:
                records.append(json.loads(line))
            except json.JSONDecodeError:
                continue
    return records


def _percentile(values: list[float], pct: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    rank = math.ceil(pct / 100 * len(ordered))
    index = max(0, min(rank - 1, len(ordered) - 1))
    return float(ordered[index])


def summarize(records: list[dict[str, Any]]) -> dict[str, Any]:
    total = len(records)
    if total == 0:
        return {
            "total_runs": 0, "success_rate": 0.0, "p50_latency_ms": 0.0,
            "p95_latency_ms": 0.0, "avg_steps": 0.0, "failure_reasons": {},
            "safety_blocks": 0, "instant_share": 0.0, "model_share": 0.0,
            "demo_share": 0.0,
        }
    successes = sum(1 for r in records if r.get("success"))
    durations = [float(r.get("duration_ms", 0)) for r in records]
    failures = Counter(str(r.get("failure_reason")) for r in records
                       if not r.get("success") and r.get("failure_reason"))
    sources = Counter(str(r.get("source", "")) for r in records)
    return {
        "total_runs": total,
        "success_rate": round(successes / total, 4),
        "p50_latency_ms": round(_percentile(durations, 50), 2),
        "p95_latency_ms": round(_percentile(durations, 95), 2),
        "avg_steps": round(sum(int(r.get("steps", 0)) for r in records) / total, 2),
        "failure_reasons": dict(failures.most_common()),
        "safety_blocks": sum(int(r.get("safety_blocks", 0)) for r in records),
        "instant_share": round(sources.get("instant", 0) / total, 4),
        "model_share": round(sources.get("model", 0) / total, 4),
        "demo_share": round(sources.get("demo", 0) / total, 4),
    }
