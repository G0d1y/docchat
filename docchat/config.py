"""All settings come from environment variables. See .env.example."""
import os
from dataclasses import dataclass


@dataclass(frozen=True)
class Config:
    database_url: str
    admin_key: str
    # Any server that speaks the OpenAI format: Ollama on your own computer, or a hosted service.
    # Empty means demo mode: no AI, only the search, so the project can be tried without a key.
    llm_url: str = ""
    llm_key: str = ""
    chat_model: str = ""
    embed_model: str = ""
    embed_size: int = 512
    min_score: float = 0.35
    daily_tokens: int = 200_000
    questions_per_minute: int = 10
    keep_days: int = 90


def from_env() -> Config:
    admin_key = os.environ.get("ADMIN_KEY", "")
    if len(admin_key) < 32:
        raise SystemExit("Set ADMIN_KEY to a random secret of at least 32 characters")
    env = os.environ.get
    return Config(
        database_url=os.environ["DATABASE_URL"],
        admin_key=admin_key,
        llm_url=env("LLM_URL", "").rstrip("/"),
        llm_key=env("LLM_KEY", ""),
        chat_model=env("CHAT_MODEL", ""),
        embed_model=env("EMBED_MODEL", ""),
        embed_size=int(env("EMBED_SIZE", "512")),
        # The demo compares letters, which gives lower scores than a real model.
        min_score=float(env("MIN_SCORE", "0.35" if env("LLM_URL") else "0.2")),
        daily_tokens=int(env("DAILY_TOKENS", "200000")),
        questions_per_minute=int(env("QUESTIONS_PER_MINUTE", "10")),
        keep_days=int(env("KEEP_DAYS", "90")),
    )
