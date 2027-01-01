import os
from typing import List, Optional
from pydantic import AliasChoices, Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

class Settings(BaseSettings):
    PROJECT_NAME: str = "Evidence-Grounded Multilingual AI Assistant"
    VERSION: str = "1.0.0"
    API_V1_STR: str = "/api/v1"
    
    # Security — REQUIRED; no hardcoded fallback allowed
    SECRET_KEY: str = ""
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60 * 24 * 7  # 7 days
    ALGORITHM: str = "HS256"

    # Rate Limiting (uses Redis when REDIS_URL is set, else single-process in-memory)
    RATE_LIMIT_AUTH_PER_MIN: int = 10
    RATE_LIMIT_CHAT_PER_MIN: int = 30
    REDIS_URL: Optional[str] = None
    ANON_COOKIE_SECURE: bool = False
    # Strictly False in production — use `alembic upgrade head` for schema changes
    AUTO_CREATE_TABLES: bool = False

    @field_validator("SECRET_KEY")
    @classmethod
    def _require_secret_key(cls, v: str) -> str:
        if not v or not v.strip():
            raise ValueError(
                "SECRET_KEY environment variable must be set and non-empty. "
                "See .env.example."
            )
        return v
    
    # CORS
    BACKEND_CORS_ORIGINS: List[str] = [
        "http://localhost:3000",
        "http://localhost:5173",
        "http://127.0.0.1:3000",
        "http://127.0.0.1:5173",
    ]
    
    # Database
    DATABASE_URL: str = os.getenv("DATABASE_URL", "sqlite:///./gov_assistant.db")
    
    # Vector DB
    CHROMA_PERSIST_DIRECTORY: str = Field(
        default="./chroma_data",
        validation_alias=AliasChoices("CHROMA_PERSIST_DIR", "CHROMA_PERSIST_DIRECTORY"),
    )
    CHROMA_COLLECTION_NAME: str = "gov_schemes_knowledge"
    
    # Embeddings & Models
    EMBEDDING_MODEL: str = os.getenv("EMBEDDING_MODEL", "sentence-transformers/all-MiniLM-L6-v2")
    DEVICE: str = os.getenv("DEVICE", "cpu")
    HF_HOME: Optional[str] = None
    HF_HUB_OFFLINE: bool = True
    HF_MAX_RETRIES: int = 3

    # RAG Safety Bounds
    MAX_QUERY_LENGTH: int = 2000
    MAX_CONTEXT_CHARS_PER_PASSAGE: int = 1200
    MAX_TOTAL_CONTEXT_CHARS: int = 6000
    LOG_LEVEL: str = "INFO"
    
    # LLM Settings
    LLM_PROVIDER: str = os.getenv("LLM_PROVIDER", "gemini")  # "gemini", "openai", "mock"
    GEMINI_API_KEY: Optional[str] = os.getenv("GEMINI_API_KEY", None)
    OPENAI_API_KEY: Optional[str] = os.getenv("OPENAI_API_KEY", None)
    LLM_MODEL_NAME: str = os.getenv("LLM_MODEL_NAME", "gemini-2.0-flash")
    
    # Cross-lingual & Retriever flags (default stays MiniLM until approved)
    USE_CROSS_LINGUAL_GLOSSARY: bool = True
    CHROMA_E5_PERSIST_DIRECTORY: str = Field(
        default="./chroma_data_e5_small",
        validation_alias=AliasChoices("CHROMA_E5_PERSIST_DIR", "CHROMA_E5_PERSIST_DIRECTORY"),
    )
    CHROMA_E5_COLLECTION_NAME: str = "gov_schemes_e5_small"

    # Research Thresholds
    CLAIM_VERIFIER_MODE: str = os.getenv("CLAIM_VERIFIER_MODE", "cosine")  # "cosine", "nli", "hybrid"
    CLAIM_ENTAILMENT_THRESHOLD: float = 0.60
    CLAIM_PARTIAL_THRESHOLD: float = 0.45
    CLAIM_ENTAILMENT_THRESHOLD_E5: float = 0.84
    CLAIM_PARTIAL_THRESHOLD_E5: float = 0.78
    CLAIM_CONTRADICTION_THRESHOLD: float = 0.55
    ABSTENTION_MIN_SIMILARITY: Optional[float] = None  # Explicit override; else per-embedder below
    ABSTENTION_MIN_SIMILARITY_MINILM: float = 0.38
    ABSTENTION_MIN_SIMILARITY_E5_SMALL: float = 0.835
    RERANKER_MIN_SCORE: Optional[float] = None
    ABSTENTION_RATIO_THRESHOLD: float = 0.40  # If <40% of claims are supported, trigger abstention
    CONTRADICTION_SIMILARITY_THRESHOLD: float = 0.70
    
    model_config = SettingsConfigDict(
        case_sensitive=True,
        env_file=".env",
        extra="ignore",
    )

settings = Settings()
