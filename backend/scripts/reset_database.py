"""Guarded one-time development database reset CLI (never invoked on API startup).

Usage:
    uv run python -m scripts.reset_database --dry-run
"""

from __future__ import annotations

import argparse
import sys

from sqlalchemy import pool, text

from app.core.config import get_settings
from app.database.bootstrap import (
    ensure_initial_superadmin_on_startup,
    ensure_reference_data,
    run_alembic_migrations_locked,
    verify_database_initialization,
)
from app.database.connection import create_database_engine

ALLOWED_DEV_ENVIRONMENTS = {"local", "development"}
PROTECTED_SYSTEM_DBS = {"master", "model", "msdb", "tempdb"}


def expected_confirmation_phrase(database_name: str) -> str:
    return (
        f"I AUTHORIZE THE ONE-TIME RESET OF AZURE SQL DATABASE {database_name} "
        "AND ACCEPT DELETION OF ALL EXISTING DEVELOPMENT DATA."
    )


def validate_reset_preconditions(
    *,
    environment: str,
    server: str,
    database: str,
    configured_server: str,
    configured_database: str,
    db_reset_allowed: bool,
    confirm_phrase: str | None,
    dry_run: bool,
) -> None:
    if environment not in ALLOWED_DEV_ENVIRONMENTS:
        raise ValueError(
            f"Database reset is strictly prohibited in environment '{environment}'."
        )
    if database.lower() in PROTECTED_SYSTEM_DBS:
        raise ValueError(f"Cannot reset protected system database '{database}'.")
    if server != configured_server or database != configured_database:
        raise ValueError(
            "Target --server and --database must exactly match configured settings "
            f"({configured_server} / {configured_database})."
        )
    if dry_run:
        return
    if not db_reset_allowed:
        raise ValueError(
            "DB_RESET_ALLOWED must be set to true to execute a destructive reset."
        )
    if confirm_phrase != expected_confirmation_phrase(configured_database):
        raise ValueError(
            "Exact confirmation phrase is required via --confirm. "
            f"Expected: '{expected_confirmation_phrase(configured_database)}'"
        )


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Guarded one-time development Azure SQL reset tool."
    )
    parser.add_argument("--server", help="Expected Azure SQL server hostname.")
    parser.add_argument("--database", help="Expected Azure SQL database name.")
    parser.add_argument("--environment", help="Expected environment (local/development).")
    parser.add_argument("--dry-run", action="store_true", help="Inspect without deleting data.")
    parser.add_argument("--confirm", help="Exact authorization phrase.")
    parser.add_argument(
        "--force",
        action="store_true",
        help="Ignored without --confirm and DB_RESET_ALLOWED=true.",
    )
    args = parser.parse_args()

    settings = get_settings()
    server = args.server or settings.db_host
    database = args.database or settings.db_name
    environment = args.environment or settings.environment

    try:
        validate_reset_preconditions(
            environment=environment,
            server=server,
            database=database,
            configured_server=settings.db_host,
            configured_database=settings.db_name,
            db_reset_allowed=settings.db_reset_allowed,
            confirm_phrase=args.confirm,
            dry_run=bool(args.dry_run),
        )
    except ValueError as exc:
        print(f"RESET BLOCKED: {exc}", file=sys.stderr)
        return 2

    if args.dry_run:
        engine = create_database_engine(settings, poolclass=pool.NullPool)
        try:
            with engine.connect() as conn:
                tables: int = int(
                    conn.execute(
                        text("SELECT COUNT(*) FROM sys.tables WHERE is_ms_shipped = 0")
                    ).scalar_one()
                )
                users: int = int(
                    conn.execute(text("SELECT COUNT(*) FROM dbo.UserAccount")).scalar_one()
                )
            print(
                f"DRY RUN OK: server={server} database={database} environment={environment} "
                f"tables={tables} user_accounts={users}"
            )
            print(f"Required confirmation phrase: {expected_confirmation_phrase(database)}")
            return 0
        finally:
            engine.dispose()

    # Destructive execution path (only reached when all safety gates pass)
    engine = create_database_engine(
        settings, use_migration_credentials=True, poolclass=pool.NullPool
    )
    try:
        with engine.begin() as conn:
            conn.execute(
                text(
                    "DECLARE @sql NVARCHAR(MAX) = N''; "
                    "SELECT @sql += N'ALTER TABLE ' "
                    "+ QUOTENAME(OBJECT_SCHEMA_NAME(parent_object_id)) "
                    "+ N'.' + QUOTENAME(OBJECT_NAME(parent_object_id)) + N' DROP CONSTRAINT ' "
                    "+ QUOTENAME(name) + N';' FROM sys.foreign_keys; "
                    "EXEC sp_executesql @sql;"
                )
            )
            conn.execute(
                text(
                    "DECLARE @sql NVARCHAR(MAX) = N''; "
                    "SELECT @sql += N'DROP TABLE ' + QUOTENAME(SCHEMA_NAME(schema_id)) "
                    "+ N'.' + QUOTENAME(name) + N';' "
                    "FROM sys.tables WHERE is_ms_shipped = 0; "
                    "EXEC sp_executesql @sql;"
                )
            )
    finally:
        engine.dispose()

    run_alembic_migrations_locked(settings)
    ensure_reference_data(settings)
    ensure_initial_superadmin_on_startup(settings)
    status = verify_database_initialization(settings)
    print(f"RESET COMPLETE: status={status.status} revision={status.current_revision}")
    print("Remember to set DB_RESET_ALLOWED=false in .env immediately.")
    return 0 if status.status == "ready" else 1


if __name__ == "__main__":
    sys.exit(main())
