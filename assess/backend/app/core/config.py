from pydantic_settings import BaseSettings
from typing import Optional
import os


class Settings(BaseSettings):
    """Application settings"""

    PROJECT_NAME: str = "LLM Assessment System"
    VERSION: str = "1.0.0"
    API_V1_STR: str = "/api/v1"

    # Server
    HOST: str = "0.0.0.0"
    PORT: int = 8800
    ENV: str = "dev"

    # Database
    MYSQL_HOST: str = "localhost"
    MYSQL_PORT: int = 3307
    MYSQL_USER: str = "assess_user"
    MYSQL_PASSWORD: str = "assess_pass"
    MYSQL_DATABASE: str = "assess_db"

    @property
    def DATABASE_URL(self) -> str:
        """Construct database URL"""
        return f"mysql+pymysql://{self.MYSQL_USER}:{self.MYSQL_PASSWORD}@{self.MYSQL_HOST}:{self.MYSQL_PORT}/{self.MYSQL_DATABASE}"

    # LLM API
    OPENAI_API_BASE: str = "https://api.openai.com/v1"
    OPENAI_API_KEY: str = ""
    LLM_TIMEOUT: int = 120

    class Config:
        # Dynamically determine env file based on ENV environment variable
        env = os.getenv("ENV", "dev")
        env_file = f".env.{env}" if env != "prod" else ".env"
        case_sensitive = True


settings = Settings()
