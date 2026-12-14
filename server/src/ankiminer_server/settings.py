from pydantic import Field
from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    database_url: str = "postgresql+psycopg://ankiminer:ankiminer@localhost:5433/ankiminer"
    # signs the access tokens; no default, so production can't start with a known key
    secret_key: str = Field(min_length=32)


settings = Settings()
