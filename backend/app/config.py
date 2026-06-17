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

    # LLM
    openai_api_key: str = ""
    llm_model: str = "gpt-4o"
    llm_base_url: str | None = None  # set for OpenAI-compatible providers

    # Web search
    tavily_api_key: str = ""

    # Behaviour
    human_input_mode: str = "NEVER"  # NEVER | TERMINATE
    max_rounds: int = 30
    reports_dir: str = "reports"
    log_level: str = "INFO"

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
        entry: dict = {"model": self.llm_model, "api_key": self.openai_api_key}
        if self.llm_base_url:
            entry["base_url"] = self.llm_base_url
        return [entry]

    def llm_config(self) -> dict:
        """Return the ``llm_config`` dict shared by all agents."""
        return {
            "config_list": self.oai_config_list(),
            "temperature": 0.2,
            "timeout": 120,
            "cache_seed": None,  # disable AG2 disk cache so each run is fresh
        }


@lru_cache
def get_settings() -> Settings:
    """Return the cached singleton ``Settings`` instance."""
    return Settings()
