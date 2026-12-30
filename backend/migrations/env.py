"""Alembic migration environment configured for Microsoft Azure SQL and SQLAlchemy 2.x.

Design rules:
- Loads connection settings dynamically from `app.core.config.get_settings()` (zero secrets).
- Supports Entra-only managed identity authentication via `create_database_engine()`.
- Uses `Base.metadata` from `app.database.base` so all 27 Phase 2 ORM models are discovered cleanly.
- Enforces expand/contract backward-compatible migrations for blue-green App Service slot swaps.
"""

from logging.config import fileConfig

from alembic import context
from sqlalchemy import pool

from app.core.config import get_settings
from app.database import models as _models  # noqa: F401  # Register all 27 ORM models
from app.database.base import Base
from app.database.connection import connect_with_serverless_retry, create_database_engine

config = context.config

if config.config_file_name is not None:
    fileConfig(config.config_file_name, disable_existing_loggers=False)

target_metadata = Base.metadata


def run_migrations_offline() -> None:
    """Run migrations in 'offline' mode to emit SQL scripts without a live DB connection."""
    settings = get_settings()
    url = settings.build_sqlalchemy_url(use_migration_credentials=True)
    context.configure(
        url=url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        compare_type=True,
        compare_server_default=True,
    )

    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    """Run migrations in 'online' mode using the dedicated migration account / Azure SQL engine."""
    settings = config.attributes.get("settings") or get_settings()
    connectable = create_database_engine(
        settings,
        use_migration_credentials=True,
        poolclass=pool.NullPool,
    )

    connection, _attempts = connect_with_serverless_retry(
        connectable,
        max_attempts=max(3, settings.db_init_max_retries),
        base_delay_seconds=max(2.0, settings.db_init_retry_delay_seconds),
    )
    try:
        context.configure(
            connection=connection,
            target_metadata=target_metadata,
            compare_type=True,
            compare_server_default=True,
        )

        with context.begin_transaction():
            context.run_migrations()
        connection.commit()
    finally:
        connection.close()

    connectable.dispose()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
