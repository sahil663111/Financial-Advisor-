from pydantic_settings import BaseSettings
from typing import Optional


class Settings(BaseSettings):
    # MongoDB
    MONGODB_URI: str
    MONGODB_DB_NAME: str = "Financial_Advisor"

    # Security
    JWT_SECRET: str
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 15
    REFRESH_TOKEN_EXPIRE_DAYS: int = 7

    # AI
    LLM_PROVIDER: str = "gemini"
    LLM_BASE_URL: str = "https://generativelanguage.googleapis.com/v1beta/openai/"
    LLM_API_KEY: str = ""
    LLM_FALLBACK_API_KEYS: str = ""
    LLM_MODEL: str = "gemini-3.6-flash"
    LLM_FALLBACK_MODEL: str = "gemini-3.5-flash-lite"
    LLM_REASONING_EFFORT: Optional[str] = None
    LMSTUDIO_FALLBACK_URL: str = "http://127.0.0.1:1234/v1"
    LMSTUDIO_FALLBACK_MODEL: str = "qwen_qwen3.5-4b.gguf"
    OPENROUTER_API_KEY: str = ""
    OPENROUTER_MODEL: str = "qwen/qwen3.8-27b:free"

    # External Projects
    LIQUIDITY_PROJECT_URL: str = ""

    # Market Data
    MARKET_DATA_API_KEY: Optional[str] = None

    # App
    ALLOWED_ORIGINS: str = "http://localhost:3000"
    ENVIRONMENT: str = "development"

    @property
    def allowed_origins_list(self) -> list[str]:
        return [origin.strip() for origin in self.ALLOWED_ORIGINS.split(",") if origin.strip()]

    @property
    def gemini_api_keys_list(self) -> list[str]:
        """Ordered deduplicated list of primary + comma-separated fallback Gemini keys."""
        raw = [self.LLM_API_KEY, *self.LLM_FALLBACK_API_KEYS.split(",")]
        seen: set[str] = set()
        ordered: list[str] = []
        for item in raw:
            k = (item or "").strip()
            if k and k not in seen:
                seen.add(k)
                ordered.append(k)
        return ordered

    class Config:
        env_file = ".env"
        case_sensitive = True


settings = Settings()
