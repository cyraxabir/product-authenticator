from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    DATABASE_URL: str = "postgresql+asyncpg://postgres:postgres@localhost:5432/authenticator"
    REDIS_URL: str = "redis://localhost:6379/0"
    RATE_LIMIT_PER_MINUTE: int = 20
    HMAC_MASTER_SECRET: str = "change-me-in-production"

    BOOTSTRAP_ADMIN_API_KEY: str = ""
    BOOTSTRAP_TENANT_NAME: str = "Default Tenant"
    BOOTSTRAP_TENANT_PREFIX: str = "ACME"

    model_config = {"env_file": ".env", "env_file_encoding": "utf-8"}


settings = Settings()
