from pydantic_settings import BaseSettings, SettingsConfigDict

class Settings(BaseSettings):
    APP_NAME: str = "OpsAction AI"
    APP_VERSION: str = "0.1.0"
    ENVIRONMENT: str = "development"
    DEBUG: bool = True
    API_V1_PREFIX: str = "/api/v1"
    SUPABASE_URL: str
    SUPABASE_PUBLISHABLE_KEY: str
    SUPABASE_SECRET_KEY: str | None = None
    WAREHOUSE_DIR: str = "data/warehouses"
    DOCUMENT_TEXT_MAX_CHARS: int = 1_000_000
    CREDENTIAL_ENCRYPTION_KEY: str | None = None
    POSTGRES_ALLOWED_HOSTS: str = ""
    AGENT_CHECKPOINT_DB: str = "data/agent_checkpoints.sqlite3"
    GEMINI_API_KEY: str | None = None
    GEMINI_API_ENABLED: bool = True
    GEMINI_MODEL: str = "gemini-3.1-flash-lite"
    LANGFUSE_PUBLIC_KEY: str | None = None
    LANGFUSE_SECRET_KEY: str | None = None
    LANGFUSE_BASE_URL: str = "https://cloud.langfuse.com"

    model_config = SettingsConfigDict(
        env_file = ".env",
        env_file_encoding= "utf-8",
        extra = "ignore",
    )

settings = Settings()
