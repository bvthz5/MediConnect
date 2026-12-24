"""Idempotently initialize MediConnect Azure SQL migrations, canonical roles, and SuperAdmin.

Usage:
    uv run python -m scripts.initialize_database
"""

from __future__ import annotations

import argparse
import sys

from app.core.config import get_settings
from app.database.bootstrap import (
    ensure_initial_superadmin_on_startup,
    ensure_reference_data,
    run_alembic_migrations_locked,
    verify_database_initialization,
)


def main() -> int:
    parser = argparse.ArgumentParser(
        description=(
            "Idempotently apply pending migrations, reference data, and SuperAdmin bootstrap."
        )
    )
    parser.add_argument(
        "--skip-migrations",
        action="store_true",
        help="Skip running Alembic upgrade head.",
    )
    args = parser.parse_args()

    settings = get_settings()
    if not args.skip_migrations:
        migrated = run_alembic_migrations_locked(settings)
        print(f"migrations_applied={migrated}")

    inserted_roles = ensure_reference_data(settings)
    print(f"canonical_roles_inserted={inserted_roles}")

    bootstrapped = ensure_initial_superadmin_on_startup(settings)
    print(f"superadmin_bootstrapped={bootstrapped}")

    status = verify_database_initialization(settings)
    print(f"status={status.status} revision={status.current_revision}")
    if status.detail:
        print(f"detail={status.detail}")
    return 0 if status.status == "ready" else 1


if __name__ == "__main__":
    sys.exit(main())
