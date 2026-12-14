from collections.abc import Iterator

from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from .settings import settings

engine = create_engine(settings.database_url, pool_pre_ping=True)
SessionLocal = sessionmaker(engine, expire_on_commit=False)


class Base(DeclarativeBase):
    """Every table model inherits this; Alembic compares migrations against its metadata."""


def get_session() -> Iterator[Session]:
    with SessionLocal() as session:
        yield session
