"""
Core Configuration — Single Source of Truth
Pydantic Settings with .env support

Philosophy: All config via environment variables (12-Factor App)
"""
import json
from typing import Any, List, Optional
from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Centralized application settings."""

    # === Application ===
    APP_NAME: str = "SCAFFOLD"
    APP_VERSION: str = "0.1.0"
    ENVIRONMENT: str = "development"
    DEBUG: bool = True
    LOG_LEVEL: str = "INFO"

    # === Runtime Role ===
    APP_RUNTIME_ROLE: str = Field(
        default="gateway",
        description="Runtime role for this process. 'gateway' = API gateway (can call external RAG), "
                    "'rag' = standalone RAG service (no downstream RAG config required).",
    )

    # === Server ===
    HOST: str = "0.0.0.0"
    PORT: int = 8080
    MCP_READ_ONLY_ENABLED: bool = False
    CORS_ORIGINS: str = "*"
    ALLOWED_HOSTS: List[str] = ["*"]

    @property
    def cors_origins_list(self) -> List[str]:
        """Parse comma-separated CORS_ORIGINS string into a list.

        This is a plain str so it passes through gcloud --set-env-vars
        without JSON/array parsing issues.
        """
        return [o.strip() for o in self.CORS_ORIGINS.split(",") if o.strip()]

    @field_validator("ALLOWED_HOSTS", mode="before")
    @classmethod
    def parse_allowed_hosts(cls, v: object) -> List[str]:
        """Accept comma-separated string OR JSON array from environment variables."""
        if isinstance(v, list):
            return v
        if isinstance(v, str):
            v = v.strip()
            if v.startswith("["):
                return json.loads(v)  # type: ignore[no-any-return]
            if "," in v:
                return [s.strip() for s in v.split(",") if s.strip()]
            return [v]
        raise ValueError(f"Expected list or string, got {type(v)}")

    # === Security ===
    SECRET_KEY: str = "change-me-in-production"

    # === Auth / JWT ===
    JWT_PRIVATE_KEY_PATH: str = "/etc/secrets/jwt/private.pem"
    JWT_PUBLIC_KEY_PATH: str = "/etc/secrets/jwt/public.pem"
    JWT_ALGORITHM: str = "RS256"
    JWT_KID: str = "v1"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 15
    REFRESH_TOKEN_EXPIRE_DAYS: int = 7

    # === TOTP ===
    TOTP_ISSUER_NAME: str = "SCAFFOLD"
    TOTP_SECRET_ENCRYPTION_KEY: str = ""  # Fernet key; derive from SECRET_KEY if empty

    # === Cookie ===
    COOKIE_REFRESH_NAME: str = "refresh_token"
    COOKIE_PATH: str = "/api/v1/auth"
    COOKIE_SAME_SITE: str = "none"
    COOKIE_SECURE: bool = True

    # === Rate Limiting (slowapi in-memory — Redis upgrade deferred to TD-004) ===
    RATE_LIMIT_GLOBAL_MAX: int = 100
    RATE_LIMIT_GLOBAL_WINDOW: str = "100/minute"
    RATE_LIMIT_LOGIN_MAX: int = 5
    RATE_LIMIT_LOGIN_WINDOW_SECONDS: int = 900
    RATE_LIMIT_REFRESH_MAX: int = 20
    RATE_LIMIT_REFRESH_WINDOW_SECONDS: int = 3600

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
    RAG_KNOWLEDGE_ROOT: str = "src/RAG Knowledge"
    RAG_EMBEDDING_MODEL: str = "gemini-embedding-2"
    RAG_EMBEDDING_DIM: int = 768

    # === RAG Service (standalone scaffold-rag) ===
    RAG_SERVICE_URL: str = Field(
        default="",
        description="URL of standalone scaffold-rag Cloud Run service. Empty = in-process / local.",
    )
    RAG_AUTH_MODE: str = Field(
        default="local-bypass",
        description="Auth mode for Gateway-to-RAG calls: 'local-bypass', 'google-id-token' "
                    "(Cloud Run only) or 'service-key' (any host).",
    )
    RAG_SERVICE_KEYS: SecretStr = Field(
        default=SecretStr(""),
        description="Service keys as id:secret, comma separated. The first signs, all are accepted.",
    )
    RAG_SERVICE_KEYS_FILE: str = Field(
        default="",
        description="File with the service keys. It is read again for each request, so keys can change live.",
    )
    AUTO_ISSUE_DOCUMENTS: bool = Field(
        default=True,
        description="Issue every document of a design run when it completes, without a request for them.",
    )
    JOB_RUNNER_URL: str = Field(
        default="",
        description="Address of this gateway. When set, long work runs inside a signed request to it, "
                    "so a host that stops the CPU between requests still finishes the work.",
    )
    JOB_RUNNER_KEYS: SecretStr = Field(
        default=SecretStr(""),
        description="Keys of those requests as id:secret, comma separated. The first signs, all are accepted.",
    )
    JOB_RUNNER_SECONDS: int = Field(
        default=480,
        description="Work of one request before the rest moves to a new one. Keep it well below the "
                    "request limit of the host, because the document in progress is finished first.",
    )
    RAG_TIMEOUT: int = Field(
        default=30,
        description="HTTP client timeout in seconds for Gateway-to-RAG calls.",
    )

    @field_validator("APP_RUNTIME_ROLE")
    @classmethod
    def validate_app_runtime_role(cls, v: str) -> str:
        allowed = ("gateway", "rag")
        if v not in allowed:
            raise ValueError(
                f"APP_RUNTIME_ROLE must be one of {allowed}, got '{v}'."
            )
        return v

    @field_validator("RAG_AUTH_MODE")
    @classmethod
    def validate_rag_auth_mode(cls, v: str, info: Any) -> str:
        allowed = ("local-bypass", "google-id-token", "service-key")
        if v not in allowed:
            raise ValueError(
                f"RAG_AUTH_MODE must be one of {allowed}, got '{v}'."
            )
        env = info.data.get("ENVIRONMENT", "development")
        role = info.data.get("APP_RUNTIME_ROLE", "gateway")
        # Production Gateway must authenticate to RAG at a configured URL.
        # Production RAG (standalone) does not need downstream RAG config.
        if env == "production" and role == "gateway":
            if v == "local-bypass":
                raise ValueError(
                    "RAG_AUTH_MODE=local-bypass is not allowed in production "
                    "for Gateway role. Set RAG_AUTH_MODE=google-id-token on Cloud "
                    "Run or RAG_AUTH_MODE=service-key on another host."
                )
            rag_url = info.data.get("RAG_SERVICE_URL", "")
            if not rag_url:
                raise ValueError(
                    "RAG_SERVICE_URL must be set in production for Gateway "
                    f"role when RAG_AUTH_MODE={v}."
                )
        return v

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
    TRUSTED_PROXY_IPS: list[str] = Field(
        default_factory=list,
        description="Trusted reverse proxy IPs for X-Forwarded-For header",
    )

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
