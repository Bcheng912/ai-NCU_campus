"""Runtime configuration, read from environment variables / backend/.env.

API keys live only here on the server side; nothing in this module is ever
sent to the browser.
"""
from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

BACKEND_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BACKEND_DIR / "data"

load_dotenv(BACKEND_DIR / ".env")


def _bool(name: str, default: bool) -> bool:
    value = os.getenv(name)
    if value is None or value.strip() == "":
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


@dataclass(frozen=True)
class Settings:
    # auto | openrouter | anthropic | foundry | mock
    llm_provider: str
    openrouter_api_key: str | None
    openrouter_model: str
    model: str
    effort: str
    enable_fallbacks: bool
    fallback_to_mock_on_error: bool
    foundry_resource: str | None
    cors_origins: list[str]
    max_message_chars: int
    max_history_turns: int
    max_agent_steps: int

    @property
    def resolved_provider(self) -> str:
        """Which agent actually runs. `auto` uses Claude when a key is configured."""
        if self.llm_provider != "auto":
            return self.llm_provider
        if self.openrouter_api_key:
            return "openrouter"
        if os.getenv("ANTHROPIC_API_KEY") or os.getenv("ANTHROPIC_AUTH_TOKEN"):
            return "anthropic"
        if os.getenv("ANTHROPIC_FOUNDRY_API_KEY") and self.foundry_resource:
            return "foundry"
        return "mock"


def load_settings() -> Settings:
    origins = os.getenv("CORS_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173")
    return Settings(
        llm_provider=os.getenv("LLM_PROVIDER", "auto").strip().lower(),
        openrouter_api_key=(os.getenv("OPENROUTER_API_KEY") or "").strip() or None,
        openrouter_model=os.getenv("OPENROUTER_MODEL", "anthropic/claude-haiku-5.5"),
        model=os.getenv("CLAUDE_MODEL", "claude-opus-5-5"),
        effort=os.getenv("CLAUDE_EFFORT", "low"),
        enable_fallbacks=_bool("CLAUDE_ENABLE_FALLBACKS", True),
        fallback_to_mock_on_error=_bool("FALLBACK_TO_MOCK_ON_ERROR", True),
        foundry_resource=os.getenv("ANTHROPIC_FOUNDRY_RESOURCE") or None,
        cors_origins=[o.strip() for o in origins.split(",") if o.strip()],
        max_message_chars=int(os.getenv("MAX_MESSAGE_CHARS", "500")),
        max_history_turns=int(os.getenv("MAX_HISTORY_TURNS", "10")),
        max_agent_steps=int(os.getenv("MAX_AGENT_STEPS", "6")),
    )


settings = load_settings()
