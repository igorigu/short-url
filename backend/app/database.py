import logging
from collections.abc import Iterator

from fastapi import Request
from sqlalchemy import Engine, create_engine, inspect, text
from sqlalchemy.orm import DeclarativeBase, Session
from sqlalchemy.pool import StaticPool


class Base(DeclarativeBase):
    pass


def build_engine(url: str) -> Engine:
    if url.startswith("sqlite"):
        kwargs: dict = {"connect_args": {"check_same_thread": False}}
        if url in ("sqlite://", "sqlite:///:memory:"):
            kwargs["poolclass"] = StaticPool
        return create_engine(url, **kwargs)
    # pool_recycle: bancos serverless (Neon) fecham conexões paradas.
    # prepare_threshold=None: sem prepared statements no servidor, para funcionar
    # também pela conexão com pooling do Neon (PgBouncer).
    return create_engine(
        url,
        pool_pre_ping=True,
        pool_recycle=300,
        connect_args={"prepare_threshold": None},
    )


_ADDED_COLUMNS = [
    ("tb_urls", "stats_token", "VARCHAR(64)"),
    ("tb_clicks", "visitor_hash", "VARCHAR(32)"),
    ("tb_urls", "creator_hash", "VARCHAR(32)"),
    ("tb_clicks", "via", "VARCHAR(16)"),
]


def run_migrations(engine: Engine) -> None:
    Base.metadata.create_all(engine)
    insp = inspect(engine)
    for table, column, sql_type in _ADDED_COLUMNS:
        if column not in {c["name"] for c in insp.get_columns(table)}:
            logging.getLogger("short_url").info("Migrating: adding %s.%s", table, column)
            with engine.begin() as conn:
                conn.execute(text(f"ALTER TABLE {table} ADD COLUMN {column} {sql_type}"))


def get_db(request: Request) -> Iterator[Session]:
    with request.app.state.session_factory() as session:
        yield session
