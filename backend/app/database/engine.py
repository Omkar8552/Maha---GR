"""
GR Sarthi – SQLAlchemy async database engine, session management, and safe migrations.
Structured cleanly to support SQLite locally and PostgreSQL in production.
"""

from __future__ import annotations

import logging
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.core.config import settings

logger = logging.getLogger("gr_sarthi.database")

engine = create_async_engine(
    settings.database_url,
    echo=False,
    future=True,
    # SQLite-specific: allow async access from multiple coroutines
    connect_args={"check_same_thread": False}
    if "sqlite" in settings.database_url
    else {},
)

async_session_factory = async_sessionmaker(
    engine,
    class_=AsyncSession,
    expire_on_commit=False,
)


async def get_session() -> AsyncSession:  # type: ignore[misc]
    """FastAPI dependency that yields an async database session."""
    async with async_session_factory() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise


async def _run_sqlite_column_migrations(conn) -> None:
    """Safely add newly introduced columns to existing SQLite tables without data loss."""
    migrations = {
        "documents": [
            ("file_size_bytes", "INTEGER DEFAULT 0"),
            ("processing_stage", "VARCHAR(64) DEFAULT 'uploaded'"),
            ("indexing_status", "VARCHAR(64) DEFAULT 'pending'"),
            ("ocr_required", "BOOLEAN DEFAULT 0"),
            ("error_message", "TEXT"),
            ("current_version", "INTEGER DEFAULT 1"),
        ],
        "conversations": [
            ("user_id", "INTEGER"),
        ],
        "processing_jobs": [
            ("stage", "VARCHAR(64) DEFAULT 'uploaded'"),
        ],
    }

    for table_name, cols in migrations.items():
        res = await conn.execute(text(f"PRAGMA table_info({table_name})"))
        existing_cols = {row[1] for row in res.fetchall()}
        for col_name, col_def in cols:
            if col_name not in existing_cols:
                logger.info(f"Migrating table '{table_name}': adding column '{col_name}'")
                await conn.execute(text(f"ALTER TABLE {table_name} ADD COLUMN {col_name} {col_def}"))


async def init_db() -> None:
    """Create all tables and run incremental column migrations."""
    from app.database.models import Base  # noqa: E402

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
        if "sqlite" in settings.database_url:
            await _run_sqlite_column_migrations(conn)


async def close_db() -> None:
    """Dispose of the engine (called on application shutdown)."""
    await engine.dispose()
