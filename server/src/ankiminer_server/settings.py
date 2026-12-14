from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    database_url: str = "postgresql+psycopg://ankiminer:ankiminer@localhost:5433/ankiminer"


settings = Settings()
