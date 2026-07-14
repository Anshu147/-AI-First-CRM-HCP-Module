import os
from pydantic_settings import BaseSettings, SettingsConfigDict
from typing import Optional

class Settings(BaseSettings):
    # Database configuration
    # Default to local PostgreSQL. The user can override this in the .env file.
    DATABASE_URL: str = "postgresql://postgres:postgres@localhost:5432/crm"
    
    # Groq configuration for LangGraph agent
    GROQ_API_KEY: Optional[str] = None
    
    # Port to run FastAPI server
    PORT: int = 8000
    
    # Fallback to SQLite if true or if PostgreSQL connection fails
    FALLBACK_TO_SQLITE: bool = True

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore"
    )

settings = Settings()
