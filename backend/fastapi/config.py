from pydantic_settings import BaseSettings
from typing import List


class Settings(BaseSettings):
    DATABASE_URL: str = "postgresql+asyncpg://postgres:postgres@localhost/karuna"
    JWT_SECRET: str = "karuna-hackathon-2026-super-secret-jwt-key-256-bit-token"
    JWT_ISSUER: str = "karuna"
    GEMINI_API_KEY: str = ""
    GROQ_API_KEY: str = ""
    GOOGLE_CLIENT_ID: str = ""
    TOMTOM_API_KEY: str = "TZvW08tuU15aMfSov899sTfeSj98vTMu"
    ALLOWED_ORIGINS: str = "http://localhost:5173,http://localhost:5174,http://localhost:8501"
    SERVER_PORT: int = 8081

    @property
    def allowed_origins_list(self) -> List[str]:
        return [o.strip() for o in self.ALLOWED_ORIGINS.split(",") if o.strip()]

    model_config = {"env_file": ".env", "env_file_encoding": "utf-8", "extra": "ignore"}


settings = Settings()
