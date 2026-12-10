"""Service configuration. Every field can be overridden with an ASSIST_<NAME> env var."""
from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="ASSIST_")

    service_name: str = "assist-api"
    log_level: str = "INFO"
    otlp_endpoint: str = ""  # e.g. http://jaeger:4318; empty disables trace export

    # Storage
    database_url: str = "postgresql://assist:assist@localhost:5432/assist"
    db_pool_min: int = 2
    db_pool_max: int = 10
    db_statement_timeout_ms: int = 250  # interactive queries must be fast
    redis_url: str = "redis://localhost:6379/0"
    redis_timeout_s: float = 0.25

    # Model gateway (OpenAI-compatible)
    llm_base_url: str = "http://localhost:8001/v1"
    llm_api_key: str = "local-dev-key"
    chat_model: str = "chat-small-1"
    embedding_model: str = "embed-english-small-v1"
    embedding_dim: int = 384
    llm_timeout_s: float = 10.0
    llm_max_connections: int = 20
    llm_max_attempts: int = 4
    llm_backoff_base_s: float = 0.25
    llm_backoff_cap_s: float = 4.0
    llm_retry_after_cap_s: float = 20.0

    # Retrieval
    retrieval_candidates: int = 20
    default_top_k: int = 5
    rerank_lexical_weight: float = 0.3
    chunk_max_words: int = 120
    embed_batch_size: int = 32

    # Generation
    ask_max_tokens: int = 256
    extract_max_tokens: int = 512
    context_token_budget: int = 1800
    history_turns: int = 4

    # Caching
    answer_cache_ttl_s: int = 300
    embedding_cache_ttl_s: int = 3600


@lru_cache
def get_settings() -> Settings:
    return Settings()
