from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path


ROOT_DIR = Path(__file__).resolve().parents[3]
BACKEND_DIR = ROOT_DIR / "backend"
FRONTEND_DIR = ROOT_DIR / "frontend"
DATA_DIR = BACKEND_DIR / "data"
DB_PATH = DATA_DIR / "app.db"


def _load_env_file() -> None:
    env_path = ROOT_DIR / ".env"
    if not env_path.exists():
        return
    for raw_line in env_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip())


def _bool_env(name: str, default: bool) -> bool:
    value = os.getenv(name)
    if value is None:
        return default
    return value.lower() in {"1", "true", "yes", "on"}


@dataclass(frozen=True)
class Settings:
    app_host: str
    app_port: int
    mock_llm: bool
    llm_base_url: str
    llm_api_key: str
    llm_model: str
    llm_timeout_seconds: int
    llm_max_output_tokens: int
    llm_core_max_output_tokens: int
    llm_governance_max_output_tokens: int
    llm_structured_mode: str
    max_transcript_chars: int = 100_000


_load_env_file()
settings = Settings(
    app_host=os.getenv("APP_HOST", "127.0.0.1"),
    app_port=int(os.getenv("APP_PORT", "8765")),
    mock_llm=_bool_env("MOCK_LLM", True),
    llm_base_url=os.getenv("LLM_BASE_URL", ""),
    llm_api_key=os.getenv("LLM_API_KEY", ""),
    llm_model=os.getenv("LLM_MODEL", ""),
    llm_timeout_seconds=int(os.getenv("LLM_TIMEOUT_SECONDS", "120")),
    llm_max_output_tokens=int(os.getenv("LLM_MAX_OUTPUT_TOKENS", "16384")),
    llm_core_max_output_tokens=int(
        os.getenv("LLM_CORE_MAX_OUTPUT_TOKENS", "10000")
    ),
    llm_governance_max_output_tokens=int(
        os.getenv("LLM_GOVERNANCE_MAX_OUTPUT_TOKENS", "6000")
    ),
    llm_structured_mode=os.getenv("LLM_STRUCTURED_MODE", "auto").strip().lower(),
)
