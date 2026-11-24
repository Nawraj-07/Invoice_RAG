from pathlib import Path

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


PROJECT_ROOT = Path(__file__).resolve().parents[3]


class Settings(BaseSettings):
    DATA_ROOT: Path = Path(r"D:\data")

    DATABASE_URL: str = (
        "postgresql+psycopg://rag:rag@localhost:5432/invoice_rag"
    )

    REDIS_URL: str = "redis://localhost:6379/0"

    QDRANT_URL: str = "http://localhost:6333"

    OPENAI_API_KEY: str = ""

    QDRANT_COLLECTION: str = "invoice_rag_chunks"
    EMBEDDING_MODEL: str = "text-embedding-3-small"
    EMBEDDING_DIMS: int = 1536
    CHAT_MODEL: str = "gpt-4o-mini"
    CHAT_MODEL_SIMPLE: str = "gpt-4o-mini"
    CHAT_MODEL_COMPLEX: str = "gpt-4o-mini"

    # Live web search (optional). General/firm chat works without this.
    SEARCH_PROVIDER: str = "tavily"
    TAVILY_API_KEY: str = ""
    SEARCH_TIMEOUT_SECONDS: float = 20.0

    # Token / context budgets (approximate; ~4 chars per token).
    MAX_HISTORY_TURNS: int = 8
    TOKEN_BUDGET_HISTORY: int = 1200
    TOKEN_BUDGET_CONTEXT: int = 2500
    TOKEN_BUDGET_WEB: int = 1500
    RETRIEVAL_SCORE_MIN: float = 0.45
    OPENAI_MAX_RETRIES: int = 1
    # Optional USD pricing per 1M tokens for estimates (gpt-4o-mini defaults).
    PRICE_INPUT_PER_1M: float = 0.15
    PRICE_OUTPUT_PER_1M: float = 0.60

    # Discover walks DATA_ROOT and may hash files. Cap below full corpus (~1k
    # allowlisted files) but above /ingest/run's max for previews.
    DISCOVER_MAX_LIMIT: int = 2000

    # Progressive ingest waves (full-corpus capable; still skip ZIP/legacy).
    INGEST_RUN_MAX_LIMIT: int = 2000
    EMBED_BATCH_SIZE: int = 64

    # Round-2 feature flags (toggle for A/B vs prior benchmark).
    LEGAL_VERIFIER_ENABLED: bool = True
    QUERY_TRANSLATE_ENABLED: bool = True
    HYBRID_FTS_ENABLED: bool = True
    RETRIEVAL_DEBUG_ENABLED: bool = False
    FIRM_MANDATORY_PHRASE_ENABLED: bool = True
    DOC_TYPE_RANKING_ENABLED: bool = True
    CLAIM_CITATIONS_ENABLED: bool = True
    REPLY_LANGUAGE_MATCH_ENABLED: bool = True
    THRESHOLD_INJECT_ENABLED: bool = True
    TOPIC_CHECKLISTS_ENABLED: bool = True
    # Round 3: post-generation structure / grounding validation
    ANSWER_QUALITY_VALIDATION_ENABLED: bool = True

    model_config = SettingsConfigDict(
        env_file=PROJECT_ROOT / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    @field_validator("OPENAI_API_KEY", "TAVILY_API_KEY", mode="before")
    @classmethod
    def strip_api_key_quotes(cls, value: object) -> object:
        if isinstance(value, str):
            return value.strip().strip("\"'")
        return value


settings = Settings()

