"""Application configuration loaded from environment variables / .env.

Secrets and tunables are read here once and reused everywhere. Nothing in the
codebase should read ``os.environ`` directly for these values.
"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

# Project root is two levels up from this file: backend/app/config.py -> repo root.
BACKEND_DIR = Path(__file__).resolve().parent.parent
REPO_ROOT = BACKEND_DIR.parent

# Look for a .env in the backend dir first, then the repo root (the key the
# user provided lives at the repo root).
_ENV_FILES = (BACKEND_DIR / ".env", REPO_ROOT / ".env")


class Settings(BaseSettings):
    """Strongly-typed application settings.

    Values come from environment variables or a ``.env`` file. The LLM provider
    is intentionally not hardcoded beyond the model name so the same code can
    target any OpenAI-compatible endpoint.
    """

    model_config = SettingsConfigDict(
        env_file=_ENV_FILES,
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    # LLM (OpenAI for Researcher / Organizer / Report Generator / Clarifier)
    openai_api_key: str = ""
    llm_model: str = "gpt-4o"
    llm_base_url: str | None = None  # set for OpenAI-compatible providers

    # LLM (Anthropic / Claude for the Critic)
    anthropic_api_key: str = ""
    critic_model: str = "claude-sonnet-4-6"

    # Web search
    tavily_api_key: str = ""

    # Behaviour
    human_input_mode: str = "NEVER"  # NEVER | TERMINATE
    max_rounds: int = 60  # hard safety cap on total GroupChat turns
    # Confidence-gated revision loop: the Critic scores its confidence (0-100)
    # each review; research repeats until the score meets the threshold or the
    # loop cap is reached, whichever comes first.
    confidence_threshold: int = 80
    max_critic_loops: int = 5
    reports_dir: str = "reports"
    log_level: str = "INFO"

    # Context window management — caps how much accumulated history is sent to
    # the model on each turn, so a single request stays well under the provider's
    # tokens-per-minute limit. (Each agent still keeps the original task plus the
    # most recent turns.)
    # Per-request budget: kept under the provider's 30k TPM so a single request
    # never hard-fails, while large enough that agents retain coherent context
    # (avoids over-researching from memory loss). Cumulative per-minute 429s are
    # absorbed by client retries/backoff.
    context_max_tokens: int = 14000
    # Generous per-message cap so a full report draft survives intact for the
    # Report Generator, while long page fetches still get clipped.
    context_max_tokens_per_message: int = 4000
    context_max_messages: int = 22
    # Max characters of readable text fetch_url returns to the model.
    fetch_text_chars: int = 4000
    # Retries the LLM client performs on transient errors (e.g. 429 backoff).
    llm_max_retries: int = 5

    # Networking / safety
    request_timeout_seconds: float = 20.0
    max_fetch_bytes: int = 2_000_000  # cap on fetched page size

    @property
    def reports_path(self) -> Path:
        """Absolute path to the directory where PDFs are written (auto-created)."""
        path = BACKEND_DIR / self.reports_dir
        path.mkdir(parents=True, exist_ok=True)
        return path

    def oai_config_list(self) -> list[dict]:
        """Build the AG2/AutoGen ``config_list`` for the chat model."""
        entry: dict = {
            "model": self.llm_model,
            "api_key": self.openai_api_key,
            "max_retries": self.llm_max_retries,
        }
        if self.llm_base_url:
            entry["base_url"] = self.llm_base_url
        return [entry]

    def llm_config(self) -> dict:
        """Return the OpenAI ``llm_config`` used by most agents."""
        return {
            "config_list": self.oai_config_list(),
            "temperature": 0.2,
            "timeout": 120,
            "cache_seed": None,  # disable AG2 disk cache so each run is fresh
        }

    def critic_llm_config(self) -> dict:
        """Return the Anthropic ``llm_config`` used by the Critic agent."""
        return {
            "config_list": [
                {
                    "api_type": "anthropic",
                    "model": self.critic_model,
                    "api_key": self.anthropic_api_key,
                    "max_retries": self.llm_max_retries,
                }
            ],
            "temperature": 0.2,
            "timeout": 120,
            "cache_seed": None,
        }


@lru_cache
def get_settings() -> Settings:
    """Return the cached singleton ``Settings`` instance."""
    return Settings()
