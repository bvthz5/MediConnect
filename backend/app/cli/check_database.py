"""Azure SQL Database connectivity, schema, transaction, and pool diagnostic CLI.

Usage:
    python -m app.cli.check_database
    python -m app.cli.check_database --json

Never prints passwords, access tokens, or full connection strings.
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from dataclasses import asdict, dataclass
from typing import Any

from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from app.core.config import Settings, get_settings
from app.database.bootstrap import DatabaseInitializationError, get_alembic_head_revision
from app.database.connection import (
    classify_azure_sql_error,
    connect_with_serverless_retry,
    create_database_engine,
)


@dataclass(slots=True)
class DatabaseDiagnosticReport:
    """Secret-free structured diagnostic report for Azure SQL Database."""

    database_provider: str
    azure_sql_host: str | None = None
    azure_sql_port: int | None = None
    configured_database: str | None = None
    live_database_name: str | None = None
    current_user: str | None = None
    login_name: str | None = None
    is_db_owner: bool | None = None
    runtime_auth_mode: str | None = None
    migration_auth_mode: str | None = None
    driver: str | None = None
    tls_enabled: bool = False
    trust_server_certificate: bool = False
    connection_status: str = "failed"
    query_status: str = "failed"
    sql_version: str | None = None
    engine_edition: int | None = None
    azure_sql_compatible: bool = False
    current_alembic_revision: str | None = None
    expected_alembic_revision: str | None = None
    schema_ready: bool = False
    transaction_commit_ok: bool = False
    transaction_rollback_ok: bool = False
    pool_recovery_ok: bool = False
    connect_attempts: int = 0
    serverless_wakeup_retried: bool = False
    latency_ms: float | None = None
    detail: str | None = None

    @property
    def is_healthy(self) -> bool:
        return (
            self.connection_status == "connected"
            and self.query_status == "ok"
            and self.azure_sql_compatible
            and self.schema_ready
            and self.transaction_commit_ok
            and self.transaction_rollback_ok
            and self.pool_recovery_ok
        )


def run_database_diagnostics(
    settings: Settings | None = None,
    *,
    max_attempts: int = 3,
    retry_delay_seconds: float = 3.0,
) -> DatabaseDiagnosticReport:
    """Run read-safe Azure SQL diagnostics covering connectivity, schema, tx, and pool recovery."""
    start = time.perf_counter()
    cfg = settings or get_settings()

    expected_rev: str | None = None
    try:
        expected_rev = get_alembic_head_revision()
    except DatabaseInitializationError:
        expected_rev = None

    report = DatabaseDiagnosticReport(
        database_provider=cfg.database_provider,
        tls_enabled=cfg.db_encrypt,
        trust_server_certificate=cfg.db_trust_server_certificate,
        expected_alembic_revision=expected_rev,
    )

    try:
        target = cfg.validate_database_configuration()
        report.azure_sql_host = target.host
        report.azure_sql_port = target.port
        report.configured_database = target.database
        report.driver = target.driver
        report.runtime_auth_mode = cfg.resolved_db_auth_mode(use_migration_credentials=False)
        report.migration_auth_mode = cfg.resolved_db_auth_mode(use_migration_credentials=True)
    except ValueError as exc:
        report.latency_ms = round((time.perf_counter() - start) * 1000.0, 2)
        report.detail = f"Invalid Azure SQL configuration: {exc}"
        return report

    engine = create_database_engine(cfg)
    try:
        conn, attempts = connect_with_serverless_retry(
            engine,
            max_attempts=max_attempts,
            base_delay_seconds=retry_delay_seconds,
        )
        report.connect_attempts = attempts
        report.serverless_wakeup_retried = attempts > 1
        report.connection_status = "connected"

        try:
            # 1. Basic query, DB_NAME(), identity/role, version, and EngineEdition
            probe = conn.execute(
                text(
                    "SELECT 1, DB_NAME(), CAST(@@VERSION AS NVARCHAR(256)), "
                    "CAST(SERVERPROPERTY('EngineEdition') AS INT), "
                    "USER_NAME(), ORIGINAL_LOGIN(), IS_ROLEMEMBER('db_owner')"
                )
            ).one()
            report.query_status = "ok" if int(probe[0]) == 1 else "failed"
            report.live_database_name = str(probe[1])
            report.sql_version = str(probe[2]).splitlines()[0].strip()
            report.engine_edition = int(probe[3]) if probe[3] is not None else None
            report.current_user = str(probe[4]) if probe[4] is not None else None
            report.login_name = str(probe[5]) if probe[5] is not None else None
            report.is_db_owner = bool(int(probe[6]) == 1) if probe[6] is not None else None
            # EngineEdition 5 = Azure SQL Database, 8 = Azure SQL Managed Instance
            report.azure_sql_compatible = report.engine_edition in (5, 8)

            # 2. Current Alembic revision & schema readiness
            try:
                rev_row = conn.execute(
                    text("SELECT version_num FROM dbo.alembic_version")
                ).scalar()
                report.current_alembic_revision = str(rev_row) if rev_row is not None else None
            except SQLAlchemyError:
                report.current_alembic_revision = None
            report.schema_ready = (
                expected_rev is not None and report.current_alembic_revision == expected_rev
            )
            conn.commit()
        finally:
            conn.close()

        # 3. Safe transaction commit check (non-mutating session-local temp table)
        with engine.begin() as tx_commit:
            tx_commit.execute(text("CREATE TABLE #mc_diag_tx (Val INT NOT NULL)"))
            tx_commit.execute(text("INSERT INTO #mc_diag_tx (Val) VALUES (1)"))
            committed_val: Any = tx_commit.execute(
                text("SELECT Val FROM #mc_diag_tx")
            ).scalar_one()
            tx_commit.execute(text("DROP TABLE #mc_diag_tx"))
            report.transaction_commit_ok = int(committed_val) == 1

        # 4. Safe transaction rollback check (session-local temp table created inside outer tx)
        with engine.connect() as tx_rb_conn:
            tx_rb_conn.execute(text("CREATE TABLE #mc_diag_rb (Val INT NOT NULL)"))
            tx_rb_conn.commit()
            tx = tx_rb_conn.begin()
            tx_rb_conn.execute(text("INSERT INTO #mc_diag_rb (Val) VALUES (99)"))
            tx.rollback()
            remaining: Any = tx_rb_conn.execute(
                text("SELECT COUNT(*) FROM #mc_diag_rb")
            ).scalar_one()
            tx_rb_conn.execute(text("DROP TABLE #mc_diag_rb"))
            tx_rb_conn.commit()
            report.transaction_rollback_ok = int(remaining) == 0

        # 5. Connection pool recovery check after connection invalidation
        with engine.connect() as invalid_conn:
            invalid_conn.invalidate()
        with engine.connect() as recovered_conn:
            rec_val: Any = recovered_conn.execute(text("SELECT 1")).scalar_one()
            report.pool_recovery_ok = int(rec_val) == 1

        report.latency_ms = round((time.perf_counter() - start) * 1000.0, 2)
        if not report.is_healthy:
            issues: list[str] = []
            if not report.azure_sql_compatible:
                issues.append(f"unexpected EngineEdition={report.engine_edition}")
            if not report.schema_ready:
                issues.append(
                    f"alembic={report.current_alembic_revision} (expected {expected_rev})"
                )
            if not report.transaction_commit_ok:
                issues.append("transaction commit check failed")
            if not report.transaction_rollback_ok:
                issues.append("transaction rollback check failed")
            if not report.pool_recovery_ok:
                issues.append("pool recovery check failed")
            report.detail = "; ".join(issues)
        return report
    except (SQLAlchemyError, OSError, RuntimeError, ValueError) as exc:
        report.latency_ms = round((time.perf_counter() - start) * 1000.0, 2)
        report.detail = classify_azure_sql_error(exc)
        return report
    finally:
        engine.dispose()


def _format_human_report(report: DatabaseDiagnosticReport) -> str:
    status_label = "READY" if report.is_healthy else "UNHEALTHY"
    lines = [
        f"MediConnect Azure SQL Diagnostics: {status_label}",
        f"  Database Provider     : {report.database_provider}",
        f"  Azure SQL Host        : {report.azure_sql_host}:{report.azure_sql_port}",
        f"  Database Name         : {report.live_database_name or report.configured_database}",
        f"  Runtime Auth Mode     : {report.runtime_auth_mode}",
        f"  Migration Auth Mode   : {report.migration_auth_mode}",
        f"  ODBC Driver           : {report.driver}",
        f"  TLS Enabled           : {report.tls_enabled} "
        f"(TrustServerCertificate={report.trust_server_certificate})",
        f"  Connection Status     : {report.connection_status} "
        f"(attempts={report.connect_attempts}, wakeup_retried={report.serverless_wakeup_retried})",
        f"  Query Status          : {report.query_status}",
        f"  SQL Version           : {report.sql_version}",
        f"  Azure SQL Compatible  : {report.azure_sql_compatible} "
        f"(EngineEdition={report.engine_edition})",
        f"  Alembic Revision      : {report.current_alembic_revision} "
        f"(expected={report.expected_alembic_revision})",
        f"  Schema Ready          : {report.schema_ready}",
        f"  Transaction Commit    : {report.transaction_commit_ok}",
        f"  Transaction Rollback  : {report.transaction_rollback_ok}",
        f"  Pool Recovery         : {report.pool_recovery_ok}",
        f"  Total Latency         : {report.latency_ms} ms",
    ]
    if report.detail:
        lines.append(f"  Detail                : {report.detail}")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="python -m app.cli.check_database",
        description="Verify MediConnect Azure SQL connectivity, schema readiness, and pooling.",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        dest="as_json",
        help="Emit structured JSON output instead of human-readable text.",
    )
    parser.add_argument(
        "--max-attempts",
        type=int,
        default=3,
        help="Maximum connection attempts to handle Azure SQL Serverless auto-resume.",
    )
    args = parser.parse_args(argv)

    report = run_database_diagnostics(max_attempts=max(1, args.max_attempts))
    if args.as_json:
        payload = asdict(report)
        payload["healthy"] = report.is_healthy
        print(json.dumps(payload, indent=2))
    else:
        print(_format_human_report(report))

    return 0 if report.is_healthy else 1


if __name__ == "__main__":
    sys.exit(main())
