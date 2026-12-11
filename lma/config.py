"""Runtime settings, loaded from the environment and `.env` (never committed)."""

from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path
from urllib.parse import quote

from dotenv import dotenv_values
from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

REPO_ROOT = Path(__file__).resolve().parents[1]
# cwd-relative first, then the repo's own .env, so subprocesses (e.g. the MCP server
# started by a worker from another directory) find the same settings.
ENV_FILES = (".env", str(REPO_ROOT / ".env"))


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=ENV_FILES, env_file_encoding="utf-8", extra="ignore")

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
    lma_tool_timeout_s: float = 60.0  # per MCP tool call; the model gets an error result
    # OTLP/HTTP endpoint for `lma trace-export` (e.g. http://localhost:4318). Empty = none:
    # traces stay local JSONL files and nothing is sent anywhere.
    lma_otlp_endpoint: str = ""

    # Workflow (LangGraph) + workers. Worker per node: claude_sdk | generic | none
    # (none = deterministic node, no LLM). JSON in env, e.g.
    # LMA_NODE_WORKERS='{"answerer": "generic"}' (merged over the defaults below).
    lma_node_workers: dict[str, str] = {}
    lma_generic_model: str = ""  # e.g. openai:gpt-5.1, gemini (pinned model), ollama:qwen3
    lma_checkpointer: str = "postgres"  # postgres | memory

    lma_workspace_root: Path = Path("./workspaces")

    # .NET adapter: Roslyn sidecar image (`make roslyn`), or a local command instead of Docker
    lma_roslyn_image: str = "lma-roslyn:2"  # protocol 2: one Function node per overload
    lma_roslyn_cmd: str | None = None
    # `lma fetch --packages` only: the NuGet v3 flat-container feed (a client's internal mirror)
    lma_nuget_url: str = "https://api.nuget.org/v3-flatcontainer"

    # Windows host for .NET Framework runs (D25, lma/winhost). Empty provider = no host:
    # every Windows-only step stays gated. The GCP project is always passed explicitly,
    # never taken from the gcloud default configuration.
    lma_winhost_provider: str = ""  # gcp | "" (none)
    lma_gcp_project: str = ""
    lma_gcp_zone: str = "us-central1-a"
    lma_gcp_network: str = "default"
    lma_winhost_machine_type: str = "e2-standard-4"
    lma_winhost_image_family: str = "windows-2022"
    lma_winhost_image_project: str = "windows-cloud"
    lma_winhost_golden_family: str = ""  # e.g. lma-winhost, after `lma winhost bake-image`
    lma_winhost_disk_gb: int = 64
    lma_winhost_max_minutes: int = 120  # server-side auto-delete (--max-run-duration)
    lma_winhost_operator_cidr: str = ""  # default: this machine's public IP /32
    lma_winhost_usd_per_hour: float | None = None  # machine price, from the pricing page
    # Embeddings: a local ONNX model (fastembed), CPU, offline after the one-time weight
    # download into the cache folder. No code or summary text leaves the machine.
    lma_embed_model: str = "BAAI/bge-small-en-v1.5"
    lma_embed_cache: Path = Path.home() / ".cache" / "lma" / "fastembed"


DEFAULT_NODE_WORKERS = {
    "planner": "none",
    "cartographer": "none",
    "contract": "none",
    "answerer": "claude_sdk",
}


def node_workers(s: Settings) -> dict[str, str]:
    return {**DEFAULT_NODE_WORKERS, **s.lma_node_workers}


def postgres_dsn(s: Settings) -> str:
    pw = quote(s.postgres_password.get_secret_value(), safe="")
    return (
        f"postgresql://{s.postgres_user}:{pw}@{s.postgres_host}:{s.postgres_port}/{s.postgres_db}"
    )


def lookup_secret(name: str) -> str | None:
    """A provider key from the shell or `.env` (cwd or repo root); None when absent/empty."""
    value = os.environ.get(name)
    if not value:
        for f in ENV_FILES:
            if Path(f).is_file():
                value = dotenv_values(f).get(name) or value
                if value:
                    break
    return value or None


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
