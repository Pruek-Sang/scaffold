"""
Core Configuration — Single Source of Truth
Pydantic Settings with .env support

Philosophy: All config via environment variables (12-Factor App)
"""
from typing import List, Optional
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Centralized application settings."""

    # === Application ===
    APP_NAME: str = "SCAFFOLD"
    APP_VERSION: str = "0.1.0"
    ENVIRONMENT: str = "development"
    DEBUG: bool = True
    LOG_LEVEL: str = "INFO"

    # === Server ===
    HOST: str = "0.0.0.0"
    PORT: int = 8080
    CORS_ORIGINS: List[str] = ["http://localhost:3000", "http://127.0.0.1:3000"]
    ALLOWED_HOSTS: List[str] = ["*"]

    # === Security ===
    SECRET_KEY: str = "change-me-in-production"
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 30

    # === Database (Neon Serverless PostgreSQL) ===
    # ⚠️  DATABASE_URL default is a placeholder — always override via .env with real Neon URL
    # SSL is mandatory for Neon — set DATABASE_SSL=true in .env
    DATABASE_URL: str = "postgresql+asyncpg://user:password@localhost:5432/scaffold"
    DATABASE_SSL: bool = True
    DATABASE_POOL_SIZE: int = 5      # Conservative for Neon free tier (~10 limit)
    DATABASE_MAX_OVERFLOW: int = 0    # Never exceed pool_size on serverless

    # === Redis ===
    REDIS_URL: str = "redis://localhost:6379/0"

    # === Vector DB ===
    VECTOR_DB_URL: str = "http://localhost:6333"

    # === LLM / AI ===
    GOOGLE_API_KEY: Optional[str] = None
    OPENAI_API_KEY: Optional[str] = None
    LLM_MODEL_NAME: str = "gemini-2.5-flash-lite"
    LLM_MAX_TOKENS: int = 8192
    LLM_TEMPERATURE: float = 0.0

    # === MCP Core ===
    MCP_CORE_URL: str = "http://localhost:5001"
    MCP_TIMEOUT: float = 60.0

    # === Supabase ===
    SUPABASE_URL: Optional[str] = None
    SUPABASE_SERVICE_ROLE_KEY: Optional[str] = None

    # === Rate Limiting ===
    RATE_LIMIT_ENABLED: bool = True
    RATE_LIMIT_REQUESTS: int = 100
    RATE_LIMIT_WINDOW_SECONDS: int = 60

    # === Monitoring ===
    PROMETHEUS_ENABLED: bool = True
    OTEL_ENABLED: bool = False

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )


# Global singleton
settings = Settings()
