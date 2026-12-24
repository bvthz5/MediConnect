"""Check Azure SQL database health, Alembic revision, and schema/constraint integrity.

Usage:
    uv run python -m scripts.check_database --json
"""

from __future__ import annotations

import argparse
import json
import sys

from sqlalchemy import pool, text
from sqlalchemy.exc import SQLAlchemyError

from app.core.config import get_settings
from app.database.bootstrap import verify_database_initialization
from app.database.connection import create_database_engine


def run_check() -> tuple[dict[str, object], int]:
    settings = get_settings()
    init_status = verify_database_initialization(settings)

    stale_constraints: list[str] = []
    if init_status.database_online:
        engine = create_database_engine(settings, poolclass=pool.NullPool)
        try:
            with engine.connect() as conn:
                rows: list[object] = list(
                    conn.execute(
                        text(
                            "SELECT name FROM sys.check_constraints "
                            "WHERE name = N'CK_AuthActionToken_CK_AuthActionToken_TokenType'"
                        )
                    )
                    .scalars()
                    .all()
                )
                stale_constraints = [str(r) for r in rows]
        except SQLAlchemyError:
            stale_constraints = []
        finally:
            engine.dispose()

    healthy = init_status.status == "ready" and not stale_constraints
    payload: dict[str, object] = {
        "provider": settings.database_provider,
        "server": settings.db_host,
        "database": settings.db_name,
        "connectivity": "healthy" if init_status.database_online else "unreachable",
        "migration_status": (
            "current"
            if init_status.current_revision == init_status.head_revision
            and init_status.head_revision is not None
            else "pending_or_mismatch"
        ),
        "current_revision": init_status.current_revision,
        "head_revision": init_status.head_revision,
        "schemas_verified": init_status.schemas_verified,
        "tables_verified": init_status.tables_verified,
        "procedures_verified": init_status.procedures_verified,
        "roles_verified": init_status.roles_verified,
        "stale_constraints": stale_constraints,
        "overall_status": "healthy" if healthy else "degraded",
        "detail": init_status.detail,
    }
    return payload, (0 if healthy else 1)


def main() -> int:
    parser = argparse.ArgumentParser(description="Validate MediConnect Azure SQL readiness.")
    parser.add_argument("--json", action="store_true", help="Print output as JSON.")
    args = parser.parse_args()

    payload, code = run_check()
    if args.json:
        print(json.dumps(payload, indent=2))
    else:
        for k, v in payload.items():
            print(f"{k}: {v}")
    return code


if __name__ == "__main__":
    sys.exit(main())
