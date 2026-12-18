"""Configuration loading. API keys are read from the environment only."""
from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Settings:
    gemini_api_key: str | None = None
    gemini_model: str = "gemini-3.5-flash-lite"
    groq_api_key: str = ""
    groq_model: str = "qwen/qwen3.8-27b"
    provider: str = "demo"
    max_steps: int = 8
    log_path: Path = Path("runs/runs.jsonl")
    excluded_apps: tuple[str, ...] = ()

    @property
    def gemini_key_present(self) -> bool:
        return bool(self.gemini_api_key)

    @property
    def groq_key_present(self) -> bool:
        return bool(self.groq_api_key)

    def public_summary(self) -> dict[str, object]:
        """Summary that is safe to print: it never contains the key value."""
        return {
            "provider": self.provider,
            "gemini_model": self.gemini_model,
            "gemini_key_present": self.gemini_key_present,
            "groq_model": self.groq_model,
            "groq_key_present": self.groq_key_present,
            "max_steps": self.max_steps,
            "log_path": str(self.log_path),
            "excluded_apps": list(self.excluded_apps),
        }

    @classmethod
    def from_env(cls, dotenv_path: str | Path | None = ".env") -> "Settings":
        if dotenv_path is not None:
            try:
                from dotenv import load_dotenv

                load_dotenv(dotenv_path=dotenv_path, override=False)
            except ImportError:
                pass
        excluded = tuple(
            part.strip() for part in os.getenv("SAM_AI_EXCLUDED_APPS", "").split(",") if part.strip()
        )
        try:
            max_steps = int(os.getenv("SAM_AI_MAX_STEPS", "8"))
        except ValueError:
            max_steps = 8
        model = os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite").strip().strip('"').strip("'")
        if model.startswith("GEMINI_MODEL="):
            model = model.removeprefix("GEMINI_MODEL=").strip()
        return cls(
            gemini_api_key=os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY") or None,
            gemini_model=model or "gemini-3.5-flash-lite",
            groq_api_key=os.getenv("GROQ_API_KEY", "").strip(),
            groq_model=os.getenv("GROQ_MODEL", "qwen/qwen3.8-27b").strip() or "qwen/qwen3.8-27b",
            provider=os.getenv("SAM_AI_PROVIDER", "demo").lower(),
            max_steps=max(1, min(max_steps, 30)),
            log_path=Path(os.getenv("SAM_AI_LOG_PATH", "runs/runs.jsonl")),
            excluded_apps=excluded,
        )
