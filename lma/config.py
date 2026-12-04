"""Runtime settings, loaded from the environment and `.env` (never committed)."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    neo4j_uri: str = "bolt://localhost:7687"
    neo4j_user: str = "neo4j"
    neo4j_password: SecretStr = SecretStr("")

    postgres_host: str = "localhost"
    postgres_port: int = 5433
    postgres_user: str = "lma"
    postgres_password: SecretStr = SecretStr("")
    postgres_db: str = "lma"

    # Model gateway
    # claude_code = local Claude Code login (default) | anthropic (API key) | bedrock | vertex
    lma_llm_provider: str = "claude_code"
    anthropic_api_key: SecretStr = SecretStr("")
    lma_default_model: str = "claude-opus-5-5"
    lma_effort: str = "high"
    lma_refusal_fallback: str = "default"  # server-side fallback mode; "" disables
    lma_max_cost_usd_per_run: float = 2.0
    lma_max_agent_turns: int = 12

    lma_workspace_root: Path = Path("./workspaces")


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
