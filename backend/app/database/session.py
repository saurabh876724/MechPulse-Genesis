"""Engine and session-factory construction with backend-aware pooling.

The locked development database is SQLite (file-based, no server required),
while the schema and models stay PostgreSQL-compatible:

- SQLite ignores server connection-pool sizing, so it gets a pool class that
  works with file databases plus ``PRAGMA foreign_keys=ON`` (SQLite disables
  FK enforcement by default, which would silently skip every FK check).
- PostgreSQL URLs (``postgresql+psycopg://``) get sized pooling,
  ``pool_pre_ping`` and ``pool_recycle``; the psycopg driver is imported only
  when such an engine is actually built.
"""

from __future__ import annotations

from pathlib import Path

from sqlalchemy import Engine, create_engine, event
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import NullPool

DEFAULT_DATABASE_URL = "sqlite:///./mechpulse.db"

SQLITE_CONNECT_ARGS = {"check_same_thread": False}


def is_sqlite_url(url: str) -> bool:
    return make_url(url).get_backend_name() == "sqlite"


def _sqlite_database_path(url: str) -> Path | None:
    database = make_url(url).database
    if not database or database == ":memory:":
        return None
    return Path(database)


def build_engine(
    database_url: str,
    *,
    echo: bool = False,
    pool_size: int = 5,
    max_overflow: int = 10,
    pool_recycle_seconds: int = 1800,
) -> Engine:
    if is_sqlite_url(database_url):
        path = _sqlite_database_path(database_url)
        if path is not None:
            path.parent.mkdir(parents=True, exist_ok=True)
        engine = create_engine(
            database_url,
            echo=echo,
            connect_args=SQLITE_CONNECT_ARGS,
            poolclass=NullPool,
        )

        @event.listens_for(engine, "connect")
        def _enable_sqlite_foreign_keys(dbapi_connection, connection_record) -> None:
            cursor = dbapi_connection.cursor()
            cursor.execute("PRAGMA foreign_keys=ON")
            cursor.close()

        return engine

    return create_engine(
        database_url,
        echo=echo,
        pool_size=pool_size,
        max_overflow=max_overflow,
        pool_pre_ping=True,
        pool_recycle=pool_recycle_seconds,
    )


def create_session_factory(engine: Engine, *, expire_on_commit: bool = False) -> sessionmaker[Session]:
    return sessionmaker(bind=engine, autoflush=False, expire_on_commit=expire_on_commit)


class DatabaseManager:
    """Owns one engine and its session factory for the application lifetime."""

    def __init__(
        self,
        database_url: str,
        *,
        echo: bool = False,
        pool_size: int = 5,
        max_overflow: int = 10,
        pool_recycle_seconds: int = 1800,
    ) -> None:
        self.database_url = database_url
        self.engine = build_engine(
            database_url,
            echo=echo,
            pool_size=pool_size,
            max_overflow=max_overflow,
            pool_recycle_seconds=pool_recycle_seconds,
        )
        self.session_factory = create_session_factory(self.engine)

    def dispose(self) -> None:
        self.engine.dispose()
