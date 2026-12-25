from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    database_url: str = "postgresql://cnr:cnr@localhost:5432/cnr"
    valkey_url: str = "redis://localhost:6379/0"


settings = Settings()
