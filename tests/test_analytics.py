from sam_ai.analytics import RunRecord, append_run, load_runs, summarize


def _record(**overrides):
    base = dict(task="scroll down", mode="dry-run", provider="demo", source="instant",
                success=True, steps=1, duration_ms=100.0)
    base.update(overrides)
    return RunRecord(**base)


def test_summary_math():
    records = [
        {"success": True, "steps": 1, "duration_ms": 100, "source": "instant", "safety_blocks": 0},
        {"success": True, "steps": 3, "duration_ms": 300, "source": "model", "safety_blocks": 1},
        {"success": False, "steps": 8, "duration_ms": 900, "source": "model",
         "failure_reason": "max_steps_reached", "safety_blocks": 0},
        {"success": True, "steps": 2, "duration_ms": 200, "source": "demo", "safety_blocks": 0},
    ]
    summary = summarize(records)
    assert summary["total_runs"] == 4
    assert summary["success_rate"] == 0.75
    assert summary["p50_latency_ms"] == 200
    assert summary["p95_latency_ms"] == 900
    assert summary["avg_steps"] == 3.5
    assert summary["failure_reasons"] == {"max_steps_reached": 1}
    assert summary["safety_blocks"] == 1
    assert summary["instant_share"] == 0.25
    assert summary["model_share"] == 0.5


def test_empty_summary():
    summary = summarize([])
    assert summary["total_runs"] == 0
    assert summary["success_rate"] == 0.0


def test_jsonl_roundtrip(tmp_path):
    path = tmp_path / "runs" / "runs.jsonl"
    append_run(path, _record())
    append_run(path, _record(success=False, failure_reason="execution_failed"))
    records = load_runs(path)
    assert len(records) == 2
    assert records[1]["failure_reason"] == "execution_failed"
    assert load_runs(tmp_path / "missing.jsonl") == []
