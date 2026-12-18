from sam_ai.cli import main
from sam_ai.config import Settings


def test_config_summary_never_contains_key():
    settings = Settings(gemini_api_key="secret-value-that-must-not-print")
    summary = settings.public_summary()
    assert summary["gemini_key_present"] is True
    assert "secret-value" not in str(summary)


def test_config_defaults():
    settings = Settings()
    assert settings.gemini_model == "gemini-3.5-flash-lite"
    assert settings.gemini_key_present is False


def test_cli_doctor(capsys):
    assert main(["doctor"]) == 0
    output = capsys.readouterr().out
    assert "Sam AI doctor" in output
    assert "key present" in output


def test_cli_demo_run_and_analytics(tmp_path, capsys, monkeypatch):
    monkeypatch.setenv("SAM_AI_LOG_PATH", str(tmp_path / "runs.jsonl"))
    assert main(["run", "--text", "scroll down", "--mode", "dry-run", "--provider", "demo"]) == 0
    output = capsys.readouterr().out
    assert '"success": true' in output
    assert main(["analytics"]) == 0
    assert '"total_runs": 1' in capsys.readouterr().out
