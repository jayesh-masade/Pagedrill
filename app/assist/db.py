"""Postgres access: connection pool, pgvector codec and schema migrations."""
import logging
from pathlib import Path

import asyncpg

from assist.config import Settings

log = logging.getLogger("assist.db")

MIGRATIONS_DIR = Path(__file__).resolve().parent.parent / "migrations"


def _encode_vector(values: list[float]) -> str:
    return "[" + ",".join(repr(float(v)) for v in values) + "]"


def _decode_vector(text: str) -> list[float]:
    return [float(v) for v in text[1:-1].split(",")]


async def _init_connection(conn: asyncpg.Connection) -> None:
    await conn.set_type_codec("vector", encoder=_encode_vector, decoder=_decode_vector, format="text")


async def migrate(settings: Settings) -> None:
    """Apply any SQL files in migrations/ that have not run yet, in filename order."""
    conn = await asyncpg.connect(settings.database_url)
    try:
        await conn.execute(
            "CREATE TABLE IF NOT EXISTS schema_migrations ("
            "version text PRIMARY KEY, applied_at timestamptz NOT NULL DEFAULT now())"
        )
        applied = {row["version"] for row in await conn.fetch("SELECT version FROM schema_migrations")}
        for path in sorted(MIGRATIONS_DIR.glob("*.sql")):
            if path.stem in applied:
                continue
            async with conn.transaction():
                await conn.execute(path.read_text())
                await conn.execute("INSERT INTO schema_migrations (version) VALUES ($1)", path.stem)
            log.info("migration_applied", extra={"version": path.stem})
    finally:
        await conn.close()


async def create_pool(settings: Settings) -> asyncpg.Pool:
    return await asyncpg.create_pool(
        settings.database_url,
        min_size=settings.db_pool_min,
        max_size=settings.db_pool_max,
        init=_init_connection,
        server_settings={"statement_timeout": str(settings.db_statement_timeout_ms)},
    )
