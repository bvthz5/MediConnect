"""Azure SQL Database migration locking, startup verification, and reference-data checks.

Cloud-only database design rules:
- Automatic local database creation (`CREATE DATABASE`) is permanently removed.
- Uses Azure SQL `sp_getapplock` so concurrent workers serialize Alembic migrations.
- Uses Alembic as the sole schema source of truth (never calls `Base.metadata.create_all()`).
- Retries transient cloud errors (including Azure SQL Serverless auto-pause resume) with bounded
  exponential backoff.
- Never logs or returns passwords, secrets, or credential-bearing connection strings.
"""

from __future__ import annotations

import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from alembic import command as alembic_command
from alembic.config import Config as AlembicConfig
from alembic.script import ScriptDirectory
from sqlalchemy import pool, text
from sqlalchemy.exc import IntegrityError, OperationalError, SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.logging import get_logger
from app.database.connection import (
    classify_azure_sql_error,
    connect_with_serverless_retry,
    create_database_engine,
)
from app.modules.identity.bootstrap_superadmin import bootstrap_initial_superadmin

logger = get_logger(__name__)

CANONICAL_ROLES: tuple[str, ...] = ("Doctor", "HospitalAdmin", "Patient", "SuperAdmin")
REQUIRED_SCHEMAS: tuple[str, ...] = ("dbo", "sec")
REQUIRED_TABLES: tuple[str, ...] = (
    "Hospital",
    "UserAccount",
    "Role",
    "UserRole",
    "HospitalMembership",
    "AuditEvent",
    "Department",
    "Specialization",
)
REQUIRED_PROCEDURES: tuple[tuple[str, str], ...] = (("sec", "usp_record_global_audit_event"),)
MIGRATION_APPLOCK_RESOURCE = "MediConnect_Alembic_Migration"
ADMIN_BOOTSTRAP_APPLOCK_RESOURCE = "MediConnect_SuperAdmin_Bootstrap"
MIGRATION_APPLOCK_TIMEOUT_MS = 30_000


class DatabaseInitializationError(RuntimeError):
    """Raised when Azure SQL startup verification, migration, or initialization fails."""


@dataclass(frozen=True, slots=True)
class DatabaseInitStatus:
    """Secret-free structured status of Azure SQL database readiness."""

    status: Literal["ready", "degraded"]
    database_exists: bool = False
    database_online: bool = False
    database_created: bool = False
    migrations_applied: bool = False
    current_revision: str | None = None
    head_revision: str | None = None
    schemas_verified: bool = False
    tables_verified: bool = False
    procedures_verified: bool = False
    roles_verified: bool = False
    latency_ms: float | None = None
    detail: str | None = None


def _backend_root() -> Path:
    return Path(__file__).resolve().parents[2]


def _build_alembic_config() -> AlembicConfig:
    root = _backend_root()
    ini_path = root / "alembic.ini"
    cfg = AlembicConfig(str(ini_path))
    cfg.set_main_option("script_location", str(root / "migrations"))
    return cfg


def get_alembic_head_revision() -> str:
    """Resolve the current Alembic HEAD revision from the repository's migrations directory."""
    script = ScriptDirectory.from_config(_build_alembic_config())
    heads = script.get_heads()
    if not heads:
        raise DatabaseInitializationError("Unable to determine Alembic HEAD revision.")
    if len(heads) > 1:
        raise DatabaseInitializationError(
            f"Multiple Alembic heads detected ({', '.join(heads)}); merge heads before startup."
        )
    return str(heads[0])


def _is_permission_error(exc: Exception) -> bool:
    msg = str(exc).lower()
    return any(
        token in msg
        for token in (
            "permission was denied",
            "login failed",
            "cannot open database",
            "firewall",
            "(262)",
            "(229)",
            "(18456)",
            "(40615)",
        )
    )


def _with_retry[T](
    operation: Callable[[], T],
    *,
    max_retries: int,
    base_delay_seconds: float,
    operation_name: str,
) -> T:
    """Retry transient Azure SQL connectivity/serverless-resume errors with bounded backoff."""
    last_exc: Exception | None = None
    for attempt in range(1, max_retries + 1):
        try:
            return operation()
        except (OperationalError, OSError) as exc:
            if _is_permission_error(exc):
                raise
            last_exc = exc
            if attempt >= max_retries:
                break
            sleep_for = base_delay_seconds * (2 ** (attempt - 1))
            logger.warning(
                "db_init_transient_retry",
                operation=operation_name,
                attempt=attempt,
                max_retries=max_retries,
                retry_delay_s=sleep_for,
                error_type=type(exc).__name__,
            )
            if sleep_for > 0:
                time.sleep(sleep_for)
    assert last_exc is not None
    raise DatabaseInitializationError(
        f"Azure SQL Database unavailable during {operation_name} after {max_retries} attempt(s) "
        f"({type(last_exc).__name__})."
    ) from last_exc


def _probe_target_database(settings: Settings) -> bool:
    """Return True if the configured Azure SQL database accepts a `SELECT 1` probe."""
    engine = create_database_engine(settings, poolclass=pool.NullPool)
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        return True
    finally:
        engine.dispose()


def _can_connect_target_database(settings: Settings) -> bool:
    """Probe Azure SQL reachability with bounded retries for serverless resume."""
    try:
        return _with_retry(
            lambda: _probe_target_database(settings),
            max_retries=settings.db_init_max_retries,
            base_delay_seconds=settings.db_init_retry_delay_seconds,
            operation_name="azure_sql_connectivity_probe",
        )
    except (DatabaseInitializationError, SQLAlchemyError, OSError, ValueError):
        return False


def _read_current_alembic_revision(conn: object) -> str | None:
    try:
        row = conn.execute(text("SELECT version_num FROM dbo.alembic_version")).scalar()  # type: ignore[attr-defined]
        return str(row) if row is not None else None
    except SQLAlchemyError:
        return None


def run_alembic_migrations_locked(settings: Settings) -> bool:
    """Apply pending Alembic migrations against Azure SQL under session `sp_getapplock`.

    Returns True if Alembic upgrade executed, False if database was already at HEAD.
    """
    head_rev = get_alembic_head_revision()
    lock_engine = create_database_engine(
        settings, use_migration_credentials=True, poolclass=pool.NullPool
    )
    try:
        with lock_engine.connect() as conn:
            lock_res: int = int(
                conn.execute(
                    text(
                        "DECLARE @r INT; "
                        "EXEC @r = sp_getapplock "
                        "@Resource = :res, @LockMode = 'Exclusive', "
                        "@LockOwner = 'Session', @LockTimeout = :timeout; "
                        "SELECT @r;"
                    ),
                    {"res": MIGRATION_APPLOCK_RESOURCE, "timeout": MIGRATION_APPLOCK_TIMEOUT_MS},
                ).scalar_one()
            )
            if lock_res < 0:
                raise DatabaseInitializationError(
                    f"Unable to acquire Azure SQL migration lock (sp_getapplock code={lock_res})."
                )
            try:
                current_rev = _read_current_alembic_revision(conn)
                if current_rev == head_rev:
                    logger.info("db_migrations_already_current", revision=current_rev)
                    return False

                logger.info(
                    "db_migrations_upgrading",
                    current_revision=current_rev,
                    target_revision=head_rev,
                )
                alembic_cfg = _build_alembic_config()
                alembic_cfg.attributes["settings"] = settings
                alembic_command.upgrade(alembic_cfg, "head")
                return True
            finally:
                try:
                    conn.execute(
                        text("EXEC sp_releaseapplock @Resource = :res, @LockOwner = 'Session';"),
                        {"res": MIGRATION_APPLOCK_RESOURCE},
                    )
                except SQLAlchemyError:
                    logger.warning("db_migration_lock_release_failed")
    except DatabaseInitializationError:
        raise
    except (SQLAlchemyError, OSError, ValueError) as exc:
        raise DatabaseInitializationError(
            f"Alembic migration failed for Azure SQL database ({type(exc).__name__})."
        ) from exc
    finally:
        lock_engine.dispose()


def ensure_reference_data(settings: Settings) -> int:
    """Deterministically & idempotently ensure canonical system roles exist.

    Never creates fake users, fake patients, or hardcoded personal email accounts.
    Returns count of newly inserted reference rows.
    """
    engine = create_database_engine(settings, poolclass=pool.NullPool)
    inserted = 0
    try:
        with engine.begin() as conn:
            for role_name in CANONICAL_ROLES:
                exists: int = int(
                    conn.execute(
                        text("SELECT COUNT(*) FROM dbo.Role WHERE RoleName = :rn"),
                        {"rn": role_name},
                    ).scalar_one()
                )
                if exists == 0:
                    conn.execute(
                        text("INSERT INTO dbo.Role (RoleName) VALUES (:rn)"),
                        {"rn": role_name},
                    )
                    inserted += 1
        return inserted
    except (SQLAlchemyError, ValueError) as exc:
        raise DatabaseInitializationError(
            f"Reference data initialization failed ({type(exc).__name__})."
        ) from exc
    finally:
        engine.dispose()


def ensure_initial_superadmin_on_startup(settings: Settings) -> bool:
    """Provision the configured initial SuperAdmin idempotently under an Azure SQL applock.

    Returns True if a new SuperAdmin account was created, False if disabled or preserved.
    """
    if not settings.mediconnect_bootstrap_admin_enabled:
        return False

    engine = create_database_engine(settings, poolclass=pool.NullPool)
    try:
        with engine.connect() as lock_conn:
            lock_res: int = int(
                lock_conn.execute(
                    text(
                        "DECLARE @r INT; "
                        "EXEC @r = sp_getapplock "
                        "@Resource = :res, @LockMode = 'Exclusive', "
                        "@LockOwner = 'Session', @LockTimeout = :timeout; "
                        "SELECT @r;"
                    ),
                    {
                        "res": ADMIN_BOOTSTRAP_APPLOCK_RESOURCE,
                        "timeout": MIGRATION_APPLOCK_TIMEOUT_MS,
                    },
                ).scalar_one()
            )
            if lock_res < 0:
                raise DatabaseInitializationError(
                    f"Unable to acquire SuperAdmin bootstrap lock (sp_getapplock code={lock_res})."
                )
            try:
                with Session(engine) as session:
                    result = bootstrap_initial_superadmin(
                        session,
                        external_subject_id=settings.mediconnect_bootstrap_admin_oid,
                        email=settings.mediconnect_bootstrap_admin_email,
                        display_name=settings.mediconnect_bootstrap_admin_name,
                        deactivate_hospital_admin_role=False,
                        preserve_existing_account=True,
                    )
                if result.changed:
                    logger.info(
                        "initial_superadmin_bootstrapped",
                        user_id=result.user_id,
                        role="SuperAdmin",
                    )
                return result.changed
            except IntegrityError:
                logger.info("initial_superadmin_already_provisioned_concurrently")
                return False
            finally:
                try:
                    lock_conn.execute(
                        text("EXEC sp_releaseapplock @Resource = :res, @LockOwner = 'Session';"),
                        {"res": ADMIN_BOOTSTRAP_APPLOCK_RESOURCE},
                    )
                except SQLAlchemyError:
                    logger.warning("superadmin_bootstrap_lock_release_failed")
    except DatabaseInitializationError:
        raise
    except (ValueError, SQLAlchemyError) as exc:
        raise DatabaseInitializationError(
            f"Initial SuperAdmin provisioning failed ({type(exc).__name__})."
        ) from exc
    finally:
        engine.dispose()


def verify_database_initialization(
    settings: Settings,
    *,
    database_created: bool = False,
    migrations_applied: bool = False,
) -> DatabaseInitStatus:
    """Verify Azure SQL connectivity, ONLINE state, HEAD revision, schemas, tables, and roles."""
    start = time.perf_counter()
    head_rev: str | None = None
    try:
        head_rev = get_alembic_head_revision()
    except DatabaseInitializationError:
        head_rev = None

    try:
        engine = create_database_engine(settings, poolclass=pool.NullPool)
    except ValueError as exc:
        latency_ms = round((time.perf_counter() - start) * 1000.0, 2)
        return DatabaseInitStatus(
            status="degraded",
            database_exists=False,
            database_online=False,
            database_created=database_created,
            migrations_applied=migrations_applied,
            current_revision=None,
            head_revision=head_rev,
            latency_ms=latency_ms,
            detail=f"Invalid Azure SQL configuration ({type(exc).__name__})",
        )

    try:
        conn, _attempts = connect_with_serverless_retry(
            engine,
            max_attempts=settings.db_init_max_retries,
            base_delay_seconds=settings.db_init_retry_delay_seconds,
        )
        try:
            state = str(
                conn.execute(
                    text("SELECT CAST(DATABASEPROPERTYEX(DB_NAME(), 'Status') AS NVARCHAR(40))")
                ).scalar_one()
            )
            db_online = state.upper() == "ONLINE"
            current_rev = _read_current_alembic_revision(conn)

            existing_schemas = {
                str(r[0])
                for r in conn.execute(
                    text("SELECT name FROM sys.schemas WHERE name IN ('dbo', 'sec')")
                ).fetchall()
            }
            schemas_ok = all(s in existing_schemas for s in REQUIRED_SCHEMAS)

            existing_tables = {
                str(r[0])
                for r in conn.execute(
                    text("SELECT name FROM sys.tables WHERE is_ms_shipped = 0")
                ).fetchall()
            }
            tables_ok = all(t in existing_tables for t in REQUIRED_TABLES)

            procs_ok = all(
                conn.execute(
                    text("SELECT OBJECT_ID(:obj, N'P')"), {"obj": f"{sch}.{proc}"}
                ).scalar()
                is not None
                for sch, proc in REQUIRED_PROCEDURES
            )

            existing_roles = {
                str(r[0]) for r in conn.execute(text("SELECT RoleName FROM dbo.Role")).fetchall()
            }
            roles_ok = all(r in existing_roles for r in CANONICAL_ROLES)
        finally:
            conn.close()

        latency_ms = round((time.perf_counter() - start) * 1000.0, 2)
        rev_ok = head_rev is not None and current_rev == head_rev
        all_ok = db_online and rev_ok and schemas_ok and tables_ok and procs_ok and roles_ok
        detail = None
        if not all_ok:
            problems: list[str] = []
            if not db_online:
                problems.append(f"state={state}")
            if not rev_ok:
                problems.append(f"alembic={current_rev} (expected {head_rev})")
            if not schemas_ok:
                problems.append("missing required schemas")
            if not tables_ok:
                problems.append("missing required tables")
            if not procs_ok:
                problems.append("missing required stored procedures")
            if not roles_ok:
                problems.append("missing canonical roles")
            detail = "; ".join(problems)

        return DatabaseInitStatus(
            status="ready" if all_ok else "degraded",
            database_exists=True,
            database_online=db_online,
            database_created=database_created,
            migrations_applied=migrations_applied,
            current_revision=current_rev,
            head_revision=head_rev,
            schemas_verified=schemas_ok,
            tables_verified=tables_ok,
            procedures_verified=procs_ok,
            roles_verified=roles_ok,
            latency_ms=latency_ms,
            detail=detail,
        )
    except (SQLAlchemyError, OSError) as exc:
        latency_ms = round((time.perf_counter() - start) * 1000.0, 2)
        return DatabaseInitStatus(
            status="degraded",
            database_exists=False,
            database_online=False,
            database_created=database_created,
            migrations_applied=migrations_applied,
            current_revision=None,
            head_revision=head_rev,
            latency_ms=latency_ms,
            detail=classify_azure_sql_error(exc),
        )
    finally:
        engine.dispose()


def initialize_database_on_startup(settings: Settings) -> DatabaseInitStatus:
    """Verify Azure SQL readiness and run optional startup migrations/seeding if explicitly enabled.

    Never attempts to create a local database or fall back to local SQL Server.
    """
    if settings.db_auto_create:
        raise DatabaseInitializationError(
            "DB_AUTO_CREATE is prohibited; Azure SQL Database must be provisioned externally."
        )

    target = settings.validate_database_configuration()
    if not _can_connect_target_database(settings):
        raise DatabaseInitializationError(
            f"Azure SQL Database '{target.database}' on '{target.host}' is unreachable."
        )

    migrations_applied = False
    if settings.db_auto_migrate:
        migrations_applied = run_alembic_migrations_locked(settings)

    if settings.db_auto_seed:
        ensure_reference_data(settings)

    if settings.mediconnect_bootstrap_admin_enabled:
        ensure_initial_superadmin_on_startup(settings)

    status_result = verify_database_initialization(
        settings,
        database_created=False,
        migrations_applied=migrations_applied,
    )
    if status_result.status != "ready":
        raise DatabaseInitializationError(
            f"Azure SQL initialization verification failed: {status_result.detail}"
        )

    logger.info(
        "db_startup_initialization_complete",
        provider=settings.database_provider,
        host=target.host,
        db_name=target.database,
        migrations_applied=migrations_applied,
        revision=status_result.current_revision,
        latency_ms=status_result.latency_ms,
    )
    return status_result
