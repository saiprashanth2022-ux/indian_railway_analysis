"""SQLAlchemy connection factory."""
from __future__ import annotations

from sqlalchemy import create_engine
from sqlalchemy.engine import Engine

from config import DATABASE_URL


def create_db_engine(database_url: str | None = None) -> Engine:
    url = database_url if database_url is not None else DATABASE_URL
    if not url or "Sql@1919" in url.lower():
        raise ValueError("DATABASE_URL is not configured. Update it in the project's .env file.")
    return create_engine(url, pool_pre_ping=True, future=True)
