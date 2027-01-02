"""Microsoft Azure SQL Database SQLAlchemy 2.x engine factory (ODBC Driver 18 + pyodbc).

Cloud-only database architecture:
- Connects exclusively to Microsoft Azure SQL Database configured via `DATABASE_URL`.
- Supports Microsoft Entra authentication (`entra`, `entra_managed_identity`, `entra_default`)
  via `SQL_COPT_SS_ACCESS_TOKEN` (mandatory in staging/production).
- Supports temporary least-privilege contained SQL user auth (`sql_password`) in local/dev only
  (strictly blocked in staging/production).
- Handles Azure SQL Serverless wake-up delays via targeted transient-error retries only.
- Never falls back to local SQL Server, Docker SQL Server, or SQLite.
- Never logs passwords, access tokens, or full connection strings.
"""

import struct
import threading
import time
from typing import Any
from weakref import WeakSet

from sqlalchemy import Connection, Engine, Pool, create_engine, event, pool, text
from sqlalchemy.exc import DisconnectionError, OperationalError

from app.core.config import Settings, get_settings
from app.core.logging import get_logger

logger = get_logger(__name__)

# Microsoft ODBC Driver constant for passing an Entra OAuth2 access token to Azure SQL
SQL_COPT_SS_ACCESS_TOKEN = 1256
AZURE_SQL_TOKEN_SCOPE = "https://database.windows.net/.default"  # noqa: S105
_RLS_HOOKED_ENGINES: WeakSet[Engine] = WeakSet()

# Azure SQL Serverless wake-up and transient connectivity markers (never retry auth/firewall)
_NON_RETRYABLE_DB_TOKENS: tuple[str, ...] = (
    "login failed",
    "permission was denied",
    "permission denied",
    "firewall",
    "(18456)",
    "(40615)",
    "(262)",
    "(229)",
)
_TRANSIENT_AZURE_SQL_TOKENS: tuple[str, ...] = (
    "(40613)",  # Database is currently unavailable / Serverless resuming
    "(40197)",  # Transient service error processing request
    "(40501)",  # Service is currently busy
    "(49918)",  # Not enough resources to process request
    "(49919)",  # Cannot process create/update request
    "(49920)",  # Too many operations in progress
    "(258)",  # TCP Provider timeout / Serverless cold resume delay
    "08001",  # Connection/login timeout during wake-up
    "hyt00",  # Login timeout expired
    "login timeout expired",
    "not currently available",
    "currently resuming",
    "communication link failure",
)

_engine: Engine | None = None
_ENTRA_TOKEN_LOCK = threading.Lock()
_ENTRA_TOKEN_CACHE: dict[str, tuple[str, float]] = {}


def is_transient_azure_sql_error(exc: Exception) -> bool:
    """Return True only for retryable Azure SQL Serverless wake-up / transient errors."""
    msg = str(exc).lower()
    if any(token in msg for token in _NON_RETRYABLE_DB_TOKENS):
        return False
    if isinstance(exc, (OperationalError, TimeoutError, OSError)):
        return any(token in msg for token in _TRANSIENT_AZURE_SQL_TOKENS) or isinstance(
            exc, TimeoutError
        )
    return any(token in msg for token in _TRANSIENT_AZURE_SQL_TOKENS)


def classify_azure_sql_error(exc: Exception) -> str:
    """Return a secret-free, actionable diagnosis for an Azure SQL connection failure."""
    msg = str(exc).lower()
    if (
        "(40615)" in msg
        or "not allowed to access the server" in msg
        or "firewall" in msg
    ):
        return (
            "Azure SQL firewall blocked this client IP (SQL error 40615). "
            "Update the Azure SQL server firewall rule for your current outbound public IP."
        )
    if "(40613)" in msg or "not currently available" in msg or "currently resuming" in msg:
        return (
            "Azure SQL Serverless database is resuming from auto-pause (SQL error 40613). "
            "Wait a few seconds and retry."
        )
    if "(18456)" in msg or "login failed" in msg:
        return (
            "Azure SQL authentication failed (SQL error 18456). "
            "Verify the configured runtime database identity and credentials."
        )
    if (
        "(262)" in msg
        or "(229)" in msg
        or "permission was denied" in msg
        or "permission denied" in msg
    ):
        return (
            "Azure SQL permission denied for the configured database identity. "
            "Verify least-privilege database role grants."
        )
    if (
        "(258)" in msg
        or "hyt00" in msg
        or "login timeout expired" in msg
        or isinstance(exc, TimeoutError)
    ):
        return (
            "Azure SQL connection timed out. Check outbound network access to port 1433, "
            "firewall rules, or Serverless wake-up latency."
        )
    return f"Azure SQL Database unreachable ({type(exc).__name__})"


def connect_with_serverless_retry(
    engine: Engine,
    *,
    max_attempts: int = 3,
    base_delay_seconds: float = 2.0,
) -> tuple[Connection, int]:
    """Open a verified Azure SQL connection, retrying transient Serverless wake-up delays.

    Returns `(connection, attempts_used)`. Raises immediately on auth/firewall errors.
    """
    attempts = max(1, max_attempts)
    last_exc: Exception | None = None
    for attempt in range(1, attempts + 1):
        try:
            conn = engine.connect()
            try:
                conn.execute(text("SELECT 1"))
            except Exception:
                conn.close()
                raise
            return conn, attempt
        except Exception as exc:
            last_exc = exc
            if attempt >= attempts or not is_transient_azure_sql_error(exc):
                raise
            delay = base_delay_seconds * (2 ** (attempt - 1))
            logger.warning(
                "azure_sql_serverless_wakeup_retry",
                attempt=attempt,
                max_attempts=attempts,
                retry_delay_s=delay,
                error_type=type(exc).__name__,
            )
            if delay > 0:
                time.sleep(delay)
    assert last_exc is not None
    raise last_exc


def _encode_azure_sql_token(raw_token: str) -> bytes:
    """Encode an Entra JWT access token into the UTF-16-LE length-prefixed struct pyodbc expects."""
    token_bytes = raw_token.encode("utf-16-le")
    return struct.pack(f"<I{len(token_bytes)}s", len(token_bytes), token_bytes)


def _clear_dbapi_tenant_context(dbapi_conn: Any) -> None:
    """Clear Azure SQL SESSION_CONTEXT tenant keys on a raw DBAPI connection."""
    cursor = dbapi_conn.cursor()
    try:
        cursor.execute("EXEC sec.usp_clear_tenant_context")
    finally:
        cursor.close()
    if not getattr(dbapi_conn, "autocommit", False):
        dbapi_conn.commit()


def _invalidate_dbapi_connection(dbapi_conn: Any, conn_record: Any, exc: Exception) -> None:
    """Invalidate and close a physical DBAPI connection after a cleanup failure."""
    if conn_record is not None and hasattr(conn_record, "invalidate"):
        conn_record.invalidate(exc)
    try:
        dbapi_conn.close()
    except Exception:
        logger.warning("Failed to close invalidated DBAPI connection cleanly.", exc_info=True)


def has_rls_pool_hooks(engine: Engine) -> bool:
    """Return True when RLS SESSION_CONTEXT pool cleanup hooks are registered on engine."""
    return engine in _RLS_HOOKED_ENGINES


def _register_rls_pool_hooks(engine: Engine) -> None:
    """Register idempotent checkout/checkin SESSION_CONTEXT cleanup hooks on a pooled Engine."""
    if engine in _RLS_HOOKED_ENGINES:
        return
    _RLS_HOOKED_ENGINES.add(engine)

    @event.listens_for(engine, "checkout")
    def _on_checkout(dbapi_conn: Any, conn_record: Any, _conn_proxy: Any) -> None:
        try:
            _clear_dbapi_tenant_context(dbapi_conn)
        except Exception as exc:
            _invalidate_dbapi_connection(dbapi_conn, conn_record, exc)
            raise DisconnectionError(
                "Failed to clear tenant SESSION_CONTEXT on connection checkout."
            ) from exc

    @event.listens_for(engine, "checkin")
    def _on_checkin(dbapi_conn: Any, conn_record: Any) -> None:
        try:
            _clear_dbapi_tenant_context(dbapi_conn)
        except Exception as exc:
            _invalidate_dbapi_connection(dbapi_conn, conn_record, exc)
            raise


def create_database_engine(
    settings: Settings | None = None,
    *,
    use_migration_credentials: bool = False,
    poolclass: type[Pool] | None = None,
) -> Engine:
    """Construct a configured SQLAlchemy 2.x Engine strictly for Microsoft Azure SQL."""
    cfg = settings or get_settings()
    target = cfg.validate_database_configuration(
        use_migration_credentials=use_migration_credentials
    )
    url = cfg.build_sqlalchemy_url(use_migration_credentials=use_migration_credentials)
    effective_auth = cfg.resolved_db_auth_mode(use_migration_credentials=use_migration_credentials)

    effective_poolclass = poolclass
    engine_kwargs: dict[str, Any] = {
        "echo": cfg.debug,
        "future": True,
    }
    if effective_poolclass is pool.NullPool:
        engine_kwargs["poolclass"] = pool.NullPool
    else:
        if effective_poolclass is not None:
            engine_kwargs["poolclass"] = effective_poolclass
        engine_kwargs.update(
            {
                "pool_pre_ping": cfg.db_pool_pre_ping,
                "pool_size": cfg.db_pool_size,
                "max_overflow": cfg.db_max_overflow,
                "pool_timeout": cfg.db_pool_timeout,
                "pool_recycle": cfg.db_pool_recycle,
            }
        )

    engine = create_engine(url, **engine_kwargs)

    # Apply per-connection query timeout on pyodbc connections when supported
    query_timeout = cfg.db_query_timeout
    if isinstance(engine, Engine):

        @event.listens_for(engine, "connect")
        def _configure_query_timeout(dbapi_conn: Any, _conn_rec: Any) -> None:
            if hasattr(dbapi_conn, "timeout"):
                try:
                    dbapi_conn.timeout = query_timeout
                except Exception:
                    logger.debug("Unable to set DBAPI query timeout.", exc_info=True)

    if (
        cfg.db_rls_enabled
        and not use_migration_credentials
        and effective_poolclass is not pool.NullPool
    ):
        _register_rls_pool_hooks(engine)

    if effective_auth in ("entra_managed_identity", "entra_default"):
        from uuid import UUID

        from azure.identity import (
            AzureCliCredential,
            ChainedTokenCredential,
            DefaultAzureCredential,
            ManagedIdentityCredential,
        )

        credential: Any
        if effective_auth == "entra_managed_identity":
            if not cfg.azure_client_id:
                raise ValueError(
                    "AZURE_CLIENT_ID (or MANAGED_IDENTITY_CLIENT_ID) must be set when "
                    "db_auth_mode='entra_managed_identity'."
                )
            try:
                UUID(cfg.azure_client_id)
            except ValueError as exc:
                raise ValueError("AZURE_CLIENT_ID must be a valid UUID.") from exc
            credential = ManagedIdentityCredential(client_id=cfg.azure_client_id)
        elif cfg.environment == "local":
            credential = ChainedTokenCredential(
                AzureCliCredential(process_timeout=30),
                DefaultAzureCredential(),
            )
        else:
            credential = DefaultAzureCredential()

        @event.listens_for(engine, "do_connect")
        def _inject_entra_token(
            _dialect: Any,
            _conn_rec: Any,
            _cargs: Any,
            cparams: dict[str, Any],
        ) -> None:
            for conflict_key in ("authentication", "Authentication", "uid", "UID", "pwd", "PWD"):
                cparams.pop(conflict_key, None)
            now_epoch = time.time()
            cache_key = f"{effective_auth}:{cfg.azure_client_id}"
            cached = _ENTRA_TOKEN_CACHE.get(cache_key)
            if cached is not None and cached[1] - 120.0 > now_epoch:
                token_str = cached[0]
            else:
                with _ENTRA_TOKEN_LOCK:
                    now_epoch = time.time()
                    cached = _ENTRA_TOKEN_CACHE.get(cache_key)
                    if cached is not None and cached[1] - 120.0 > now_epoch:
                        token_str = cached[0]
                    else:
                        access_token = credential.get_token(AZURE_SQL_TOKEN_SCOPE)
                        token_str = access_token.token
                        _ENTRA_TOKEN_CACHE[cache_key] = (token_str, float(access_token.expires_on))
            attrs_before = dict(cparams.get("attrs_before") or {})
            attrs_before[SQL_COPT_SS_ACCESS_TOKEN] = _encode_azure_sql_token(token_str)
            cparams["attrs_before"] = attrs_before

    logger.info(
        "database_engine_configured",
        provider=cfg.database_provider,
        auth_mode=effective_auth,
        host=target.host,
        database=target.database,
        always_encrypted=cfg.db_always_encrypted or target.column_encryption,
        migration_mode=use_migration_credentials,
    )

    return engine


def get_engine() -> Engine:
    """Return the singleton Azure SQL SQLAlchemy Engine, initializing lazily on first use."""
    global _engine
    if _engine is None:
        _engine = create_database_engine()
    return _engine


def dispose_engine() -> None:
    """Cleanly dispose pooled connections during FastAPI shutdown."""
    global _engine
    if _engine is not None:
        _engine.dispose()
        _engine = None
