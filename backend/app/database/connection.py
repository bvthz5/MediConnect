"""Azure SQL / SQL Server SQLAlchemy 2.x engine factory using ODBC Driver 18 + pyodbc.

Supports two authentication modes:
- `entra_managed_identity` / `entra_default`: Entra-only authentication using Azure
  DefaultAzureCredential / ManagedIdentityCredential injected via SQL_COPT_SS_ACCESS_TOKEN
  (mandatory in staging/production per BR-04).
- `sql_password`: Local Docker SQL Server 2022 development only (blocked in staging/prod).
"""

import struct
from typing import Any
from weakref import WeakSet

from sqlalchemy import Engine, Pool, create_engine, event, pool
from sqlalchemy.exc import DisconnectionError

from app.core.config import Settings, get_settings
from app.core.logging import get_logger

logger = get_logger(__name__)

# Microsoft ODBC Driver constant for passing an Entra OAuth2 access token to Azure SQL
SQL_COPT_SS_ACCESS_TOKEN = 1256
AZURE_SQL_TOKEN_SCOPE = "https://database.windows.net/.default"  # noqa: S105
_RLS_HOOKED_ENGINES: WeakSet[Engine] = WeakSet()

_engine: Engine | None = None


def _encode_azure_sql_token(raw_token: str) -> bytes:
    """Encode an Entra JWT access token into the UTF-16-LE length-prefixed struct pyodbc expects."""
    token_bytes = raw_token.encode("utf-16-le")
    return struct.pack(f"<I{len(token_bytes)}s", len(token_bytes), token_bytes)


def _clear_dbapi_tenant_context(dbapi_conn: Any) -> None:
    """Clear SQL Server SESSION_CONTEXT tenant keys on a raw DBAPI connection."""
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
    """Construct a configured SQLAlchemy 2.x Engine for Microsoft Azure SQL / SQL Server."""
    cfg = settings or get_settings()
    url = cfg.build_sqlalchemy_url(use_migration_credentials=use_migration_credentials)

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
                "pool_pre_ping": True,
                "pool_size": cfg.db_pool_size,
                "max_overflow": cfg.db_max_overflow,
                "pool_timeout": cfg.db_pool_timeout,
                "pool_recycle": cfg.db_pool_recycle,
            }
        )

    engine = create_engine(url, **engine_kwargs)

    if (
        cfg.db_rls_enabled
        and not use_migration_credentials
        and effective_poolclass is not pool.NullPool
    ):
        _register_rls_pool_hooks(engine)

    if cfg.db_auth_mode in ("entra_managed_identity", "entra_default"):
        from uuid import UUID

        from azure.identity import DefaultAzureCredential, ManagedIdentityCredential

        credential: Any
        if cfg.db_auth_mode == "entra_managed_identity":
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
        else:
            credential = DefaultAzureCredential()

        @event.listens_for(engine, "do_connect")
        def _inject_entra_token(
            _dialect: Any,
            _conn_rec: Any,
            _cargs: Any,
            cparams: dict[str, Any],
        ) -> None:
            access_token = credential.get_token(AZURE_SQL_TOKEN_SCOPE)
            attrs_before = dict(cparams.get("attrs_before") or {})
            attrs_before[SQL_COPT_SS_ACCESS_TOKEN] = _encode_azure_sql_token(access_token.token)
            cparams["attrs_before"] = attrs_before

        logger.info(
            "database_engine_configured",
            auth_mode=cfg.db_auth_mode,
            host=cfg.db_host,
            database=cfg.db_name,
            always_encrypted=cfg.db_always_encrypted,
        )

    return engine


def get_engine() -> Engine:
    """Return the singleton SQLAlchemy Engine, initializing lazily on first use."""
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
