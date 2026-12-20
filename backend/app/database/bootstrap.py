"""Automatic SQL Server database provisioning, migration locking, and startup verification.

Separates one-time startup initialization from normal request handling:
- Uses a dedicated bootstrap identity (never grants sysadmin to the runtime app login).
- Uses SQL Server `sp_getapplock` so concurrent workers serialize Alembic migrations.
- Uses Alembic as the sole schema source of truth (never calls `Base.metadata.create_all()`).
- Never logs or returns passwords, secrets, or raw ODBC connection strings.
"""

from __future__ import annotations

import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Literal
from urllib.parse import quote_plus

from alembic import command as alembic_command
from alembic.config import Config as AlembicConfig
from alembic.script import ScriptDirectory
from sqlalchemy import create_engine, pool, text
from sqlalchemy.exc import (
    DBAPIError,
    IntegrityError,
    OperationalError,
    ProgrammingError,
    SQLAlchemyError,
)
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.logging import get_logger
from app.database.connection import create_database_engine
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
    """Raised when startup database provisioning, migration, or verification fails."""


@dataclass(frozen=True, slots=True)
class DatabaseInitStatus:
    """Secret-free structured status of SQL Server database initialization & readiness."""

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
    head = script.get_current_head()
    if not head:
        raise DatabaseInitializationError("Unable to determine Alembic HEAD revision.")
    return str(head)


def _is_permission_error(exc: Exception) -> bool:
    msg = str(exc).lower()
    return any(
        token in msg
        for token in (
            "permission was denied",
            "create database permission denied",
            "login failed",
            "cannot open database",
            "(262)",
            "(229)",
            "(18456)",
        )
    )


def _is_already_exists_error(exc: Exception) -> bool:
    msg = str(exc).lower()
    return "already exists" in msg or "(1801)" in msg


def _with_retry[T](
    operation: Callable[[], T],
    *,
    max_retries: int,
    base_delay_seconds: float,
    operation_name: str,
) -> T:
    """Retry transient connectivity errors with bounded exponential backoff."""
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
        f"SQL Server unavailable during {operation_name} after {max_retries} attempt(s) "
        f"({type(last_exc).__name__})."
    ) from last_exc


def _can_connect_target_database(settings: Settings) -> bool:
    """Return True if the target database already exists and accepts a SELECT 1 probe."""
    engine = create_database_engine(settings, poolclass=pool.NullPool)
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        return True
    except (SQLAlchemyError, OSError):
        return False
    finally:
        engine.dispose()


def _map_least_privilege_principals(settings: Settings) -> None:
    """Map configured migration (db_owner) and runtime app (reader/writer) principals."""
    odbc_str = settings.build_bootstrap_odbc_connection_string(database=settings.db_name)
    engine = create_engine(
        f"mssql+pyodbc:///?odbc_connect={quote_plus(odbc_str)}",
        isolation_level="AUTOCOMMIT",
        poolclass=pool.NullPool,
        future=True,
    )
    try:
        with engine.connect() as conn:
            if settings.db_migration_user:
                mig = settings.db_migration_user.replace("]", "]]")
                conn.execute(
                    text(
                        f"IF DATABASE_PRINCIPAL_ID(:u) IS NULL "
                        f"CREATE USER [{mig}] FOR LOGIN [{mig}];"
                    ),
                    {"u": settings.db_migration_user},
                )
                conn.execute(text(f"ALTER ROLE [db_owner] ADD MEMBER [{mig}];"))

            if settings.db_user:
                app_u = settings.db_user.replace("]", "]]")
                conn.execute(
                    text(
                        f"IF DATABASE_PRINCIPAL_ID(:u) IS NULL "
                        f"CREATE USER [{app_u}] FOR LOGIN [{app_u}];"
                    ),
                    {"u": settings.db_user},
                )
                conn.execute(text(f"ALTER ROLE [db_datareader] ADD MEMBER [{app_u}];"))
                conn.execute(text(f"ALTER ROLE [db_datawriter] ADD MEMBER [{app_u}];"))
    finally:
        engine.dispose()


def ensure_database_exists(settings: Settings) -> bool:
    """Ensure the configured SQL Server database exists using the separate bootstrap identity.

    Returns True if the database was newly created, False if it already existed.
    """
    if not settings.db_bootstrap_auth_mode:
        if _can_connect_target_database(settings):
            return False
        raise DatabaseInitializationError(
            f"Database '{settings.db_name}' is not reachable and DB_BOOTSTRAP_AUTH_MODE is not "
            "configured. Configure DB_BOOTSTRAP_AUTH_MODE ('windows_integrated' or "
            "'sql_password' with DB_BOOTSTRAP_USER/DB_BOOTSTRAP_PASSWORD) to auto-create "
            "the local development database."
        )

    def _create_if_missing() -> bool:
        odbc_str = settings.build_bootstrap_odbc_connection_string(database="master")
        engine = create_engine(
            f"mssql+pyodbc:///?odbc_connect={quote_plus(odbc_str)}",
            isolation_level="AUTOCOMMIT",
            poolclass=pool.NullPool,
            future=True,
        )
        try:
            with engine.connect() as conn:
                db_id = conn.execute(
                    text("SELECT DB_ID(:db_name)"), {"db_name": settings.db_name}
                ).scalar()
                if db_id is not None:
                    return False

                if not settings.db_auto_create:
                    raise DatabaseInitializationError(
                        f"Database '{settings.db_name}' does not exist and DB_AUTO_CREATE is false."
                    )

                safe_name = settings.db_name.replace("]", "]]")
                try:
                    conn.execute(
                        text(f"CREATE DATABASE [{safe_name}] COLLATE Latin1_General_CI_AS;")
                    )
                except DBAPIError as exc:
                    if _is_already_exists_error(exc):
                        return False
                    if _is_permission_error(exc):
                        raise DatabaseInitializationError(
                            f"Bootstrap identity lacks CREATE DATABASE permission on SQL Server "
                            f"to provision '{settings.db_name}'."
                        ) from exc
                    raise
                return True
        finally:
            engine.dispose()

    try:
        created = _with_retry(
            _create_if_missing,
            max_retries=settings.db_init_max_retries,
            base_delay_seconds=settings.db_init_retry_delay_seconds,
            operation_name="ensure_database_exists",
        )
    except DatabaseInitializationError:
        raise
    except (ProgrammingError, DBAPIError) as exc:
        if _is_permission_error(exc):
            raise DatabaseInitializationError(
                f"Bootstrap identity lacks permission to inspect or create '{settings.db_name}'."
            ) from exc
        raise DatabaseInitializationError(
            f"Failed to verify or create database '{settings.db_name}' ({type(exc).__name__})."
        ) from exc

    if created:
        logger.info("db_bootstrap_database_created", db_name=settings.db_name)
        _map_least_privilege_principals(settings)

    return created


def _read_current_alembic_revision(conn: object) -> str | None:
    try:
        row = conn.execute(text("SELECT version_num FROM dbo.alembic_version")).scalar()  # type: ignore[attr-defined]
        return str(row) if row is not None else None
    except SQLAlchemyError:
        return None


def run_alembic_migrations_locked(settings: Settings) -> bool:
    """Apply pending Alembic migrations under a SQL Server session-level `sp_getapplock`.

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
                    f"Unable to acquire SQL Server migration lock (sp_getapplock code={lock_res})."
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
    except (SQLAlchemyError, OSError) as exc:
        raise DatabaseInitializationError(
            f"Alembic migration failed for '{settings.db_name}' ({type(exc).__name__})."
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
    except SQLAlchemyError as exc:
        raise DatabaseInitializationError(
            f"Reference data initialization failed ({type(exc).__name__})."
        ) from exc
    finally:
        engine.dispose()


def ensure_initial_superadmin_on_startup(settings: Settings) -> bool:
    """Provision the configured initial SuperAdmin idempotently under a SQL Server applock.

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
    """Verify SQL Server connectivity, ONLINE state, HEAD revision, schemas, tables, and roles."""
    start = time.perf_counter()
    head_rev: str | None = None
    try:
        head_rev = get_alembic_head_revision()
    except DatabaseInitializationError:
        head_rev = None

    engine = create_database_engine(settings, poolclass=pool.NullPool)
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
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
            detail=f"Database unreachable ({type(exc).__name__})",
        )
    finally:
        engine.dispose()


def initialize_database_on_startup(settings: Settings) -> DatabaseInitStatus:
    """Run configured startup provisioning, migrations, seeding, and schema verification.

    Raises DatabaseInitializationError if any enabled step or verification fails so the
    application never serves requests against an incomplete schema.
    """
    database_created = False
    migrations_applied = False

    if settings.db_auto_create:
        database_created = ensure_database_exists(settings)
    elif not _can_connect_target_database(settings):
        raise DatabaseInitializationError(
            f"Database '{settings.db_name}' is unreachable and DB_AUTO_CREATE is disabled."
        )

    if settings.db_auto_migrate:
        migrations_applied = run_alembic_migrations_locked(settings)

    if settings.db_auto_seed:
        ensure_reference_data(settings)

    if settings.mediconnect_bootstrap_admin_enabled:
        ensure_initial_superadmin_on_startup(settings)

    status_result = verify_database_initialization(
        settings,
        database_created=database_created,
        migrations_applied=migrations_applied,
    )
    if status_result.status != "ready":
        raise DatabaseInitializationError(
            f"Database initialization verification failed: {status_result.detail}"
        )

    logger.info(
        "db_startup_initialization_complete",
        db_name=settings.db_name,
        database_created=database_created,
        migrations_applied=migrations_applied,
        revision=status_result.current_revision,
        latency_ms=status_result.latency_ms,
    )
    return status_result
