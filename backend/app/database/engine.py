"""
GR Sarthi – SQLAlchemy async database engine, session management, and safe migrations.
Structured cleanly to support SQLite locally and PostgreSQL in production.
"""

from __future__ import annotations

import logging
from sqlalchemy import event, text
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

if "sqlite" in settings.database_url:
    @event.listens_for(engine.sync_engine, "connect")
    def _enable_sqlite_foreign_keys(dbapi_conn, _conn_record):
        cursor = dbapi_conn.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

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
        "users": [
            ("phone_number", "VARCHAR(32)"),
            ("password_hash", "VARCHAR(255)"),
            ("auth_provider", "VARCHAR(32) DEFAULT 'local'"),
            ("google_sub", "VARCHAR(255)"),
            ("avatar_url", "VARCHAR(500)"),
            ("is_email_verified", "BOOLEAN DEFAULT 0"),
            ("is_phone_verified", "BOOLEAN DEFAULT 0"),
            ("is_active", "BOOLEAN DEFAULT 1"),
            ("last_login_at", "DATETIME"),
        ],
        "documents": [
            ("user_id", "INTEGER"),
            ("file_size_bytes", "INTEGER DEFAULT 0"),
            ("processing_stage", "VARCHAR(64) DEFAULT 'uploaded'"),
            ("indexing_status", "VARCHAR(64) DEFAULT 'pending'"),
            ("ocr_required", "BOOLEAN DEFAULT 0"),
            ("error_message", "TEXT"),
            ("current_version", "INTEGER DEFAULT 1"),
            ("source_url", "VARCHAR(1000)"),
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

    # Ensure unique indexes for phone_number & google_sub when added via ALTER TABLE
    await conn.execute(
        text("CREATE UNIQUE INDEX IF NOT EXISTS ix_users_phone_number ON users (phone_number) WHERE phone_number IS NOT NULL")
    )
    await conn.execute(
        text("CREATE UNIQUE INDEX IF NOT EXISTS ix_users_google_sub ON users (google_sub) WHERE google_sub IS NOT NULL")
    )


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
