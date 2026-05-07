import os
from pydantic_settings import BaseSettings
from dotenv import load_dotenv

app_env = os.getenv("APP_ENV", "dev").lower()

env_file = f".env.{app_env}"
load_dotenv(env_file)
class Settings(BaseSettings):
    DB_HOST: str
    DB_PORT: int
    DB_USER: str
    DB_NAME: str
    ECHO_SQL: bool = False

    DB_PASSWORD: str

    @property
    def DATABASE_URL(self) -> str:
        return (
            f"mysql+aiomysql://{self.DB_USER}:{self.DB_PASSWORD}"
            f"@{self.DB_HOST}:{self.DB_PORT}/{self.DB_NAME}"
        )
        
try:
    settings = Settings()
except Exception as e:
    print(f"配置加载失败，请检查.env.{app_env}文件或环境变量DB_PASSWORD是否设置。")
    raise e
