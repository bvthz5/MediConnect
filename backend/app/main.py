"""FastAPI application factory for the MediConnect Modular Monolith.

Exposes:
- `/health/live`: Process liveness probe for App Service & Application Gateway (no DB dependency).
- `/health/ready`: Readiness probe verifying Azure SQL / SQL Server connectivity (blue-green swap).
- `/api/v1/*`: Versioned REST API routers across all 13 modular monolith domains.
- `/docs` & `/api/v1/openapi.json`: OpenAPI documentation.
"""

import os
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from sqlalchemy.orm import sessionmaker

from app.api.router import api_router
from app.core.config import Settings, get_settings
from app.core.exceptions import register_exception_handlers
from app.core.logging import configure_logging, get_logger
from app.core.token_revocation import configure_token_revocation_store
from app.database import models as _registered_models  # noqa: F401
from app.database.bootstrap import initialize_database_on_startup, verify_database_initialization
from app.database.connection import create_database_engine, dispose_engine
from app.database.health import check_database_health
from app.shared.constants.headers import HOSPITAL_ID_HEADER
from app.shared.middleware.correlation_id import CorrelationIdMiddleware
from app.shared.middleware.rate_limit import RateLimitMiddleware
from app.shared.middleware.request_guard import RequestGuardMiddleware
from app.shared.middleware.security_headers import SecurityHeadersMiddleware
from app.shared.utilities.datetime_utils import utc_now

logger = get_logger(__name__)


class LivenessResponse(BaseModel):
    status: str
    service: str
    version: str
    timestamp_utc: str


class ReadinessResponse(BaseModel):
    status: str
    service: str
    version: str
    database_provider: str = "azure_sql"
    database_status: str
    database_latency_ms: float | None = None
    alembic_revision: str | None = None
    alembic_head: str | None = None
    schema_ready: bool | None = None
    detail: str | None = None
    timestamp_utc: str


def create_app(settings: Settings | None = None) -> FastAPI:
    """Create and configure the MediConnect FastAPI ASGI application."""
    cfg = settings or get_settings()
    configure_logging(cfg)

    @asynccontextmanager
    async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
        logger.info(
            "mediconnect_api_starting",
            environment=cfg.environment,
            version=cfg.app_version,
            auth_mode=cfg.auth_mode,
            database_provider=cfg.database_provider,
            db_auth_mode=cfg.db_auth_mode,
            db_host=cfg.db_host,
            db_name=cfg.db_name,
            db_auto_create=cfg.db_auto_create,
            db_auto_migrate=cfg.db_auto_migrate,
            db_auto_seed=cfg.db_auto_seed,
        )
        if not os.getenv("PYTEST_CURRENT_TEST"):
            cfg.validate_database_configuration()
            if (
                cfg.db_auto_create
                or cfg.db_auto_migrate
                or cfg.db_auto_seed
                or cfg.mediconnect_bootstrap_admin_enabled
            ):
                initialize_database_on_startup(cfg)
            else:
                init_status = verify_database_initialization(cfg)
                if init_status.status != "ready":
                    from app.database.bootstrap import DatabaseInitializationError

                    if (
                        init_status.database_exists
                        and init_status.database_online
                        and init_status.head_revision is not None
                        and init_status.current_revision != init_status.head_revision
                    ):
                        logger.error(
                            "mediconnect_startup_schema_mismatch",
                            db_host=cfg.db_host,
                            db_name=cfg.db_name,
                            current_revision=init_status.current_revision,
                            expected_revision=init_status.head_revision,
                            action="Run 'uv run alembic upgrade head' with migration privileges.",
                        )
                        raise DatabaseInitializationError(
                            "Azure SQL startup readiness verification failed: "
                            f"schema migration pending (current={init_status.current_revision}, "
                            f"expected={init_status.head_revision}). Run "
                            "'uv run alembic upgrade head' with a migration-privileged identity."
                        )

                    logger.error(
                        "mediconnect_startup_database_unreachable",
                        db_host=cfg.db_host,
                        db_name=cfg.db_name,
                        detail=init_status.detail,
                    )
                    raise DatabaseInitializationError(
                        f"Azure SQL startup readiness verification failed: {init_status.detail}"
                    )
        elif (
            cfg.db_auto_create
            or cfg.db_auto_migrate
            or cfg.db_auto_seed
            or cfg.mediconnect_bootstrap_admin_enabled
        ):
            initialize_database_on_startup(cfg)
        if cfg.token_revocation_backend == "redis" or (  # noqa: S105
            cfg.token_revocation_backend == "auto" and (cfg.redis_url or "").strip()  # noqa: S105
        ):
            configure_token_revocation_store(cfg)
        elif cfg.token_revocation_backend == "database" or (  # noqa: S105
            cfg.token_revocation_backend == "auto"  # noqa: S105
            and (
                cfg.environment in ("staging", "production")
                or not os.getenv("PYTEST_CURRENT_TEST")
            )
        ):
            try:
                session_factory = sessionmaker(
                    bind=create_database_engine(cfg), autoflush=False, autocommit=False
                )
            except Exception:
                session_factory = None
            configure_token_revocation_store(cfg, session_factory=session_factory)
        else:
            configure_token_revocation_store(cfg)
        yield
        dispose_engine()
        logger.info("mediconnect_api_stopped")

    is_production = cfg.environment == "production"

    application = FastAPI(
        title=cfg.app_name,
        version=cfg.app_version,
        description=(
            "MediConnect Hospital Appointment Management and Telehealth Platform — "
            "FastAPI Modular Monolith API backed by Microsoft Azure SQL."
        ),
        openapi_url=None if is_production else f"{cfg.api_v1_prefix}/openapi.json",
        docs_url=None if is_production else "/docs",
        redoc_url=None if is_production else "/redoc",
        lifespan=lifespan,
    )

    # Middleware order: last added = outer-most (executes first on request, last on response)
    # Request flow: CorrelationId -> SecurityHeaders -> CORS -> RequestGuard -> RateLimit -> Router
    application.add_middleware(
        RateLimitMiddleware,
        enabled=cfg.rate_limit_enabled,
        requests_per_minute=cfg.rate_limit_requests_per_minute,
        sensitive_requests_per_minute=cfg.rate_limit_sensitive_requests_per_minute,
    )
    application.add_middleware(
        RequestGuardMiddleware,
        allowed_origins=cfg.cors_origins,
        max_body_bytes=cfg.max_request_body_bytes,
    )
    application.add_middleware(
        CORSMiddleware,
        allow_origins=cfg.cors_origins,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type", "X-Correlation-ID", HOSPITAL_ID_HEADER],
        expose_headers=["X-Correlation-ID", "X-RateLimit-Limit", "X-RateLimit-Remaining"],
    )
    application.add_middleware(SecurityHeadersMiddleware, enforce_hsts=is_production)
    application.add_middleware(CorrelationIdMiddleware)

    register_exception_handlers(application)

    @application.get(
        "/health/live",
        response_model=LivenessResponse,
        tags=["Probes"],
        summary="Application liveness probe",
    )
    async def health_live() -> LivenessResponse:
        return LivenessResponse(
            status="alive",
            service=cfg.app_name,
            version=cfg.app_version,
            timestamp_utc=utc_now().isoformat(),
        )

    @application.get(
        "/health/ready",
        response_model=ReadinessResponse,
        tags=["Probes"],
        summary="Application readiness probe (includes Azure SQL connectivity check)",
        responses={status.HTTP_503_SERVICE_UNAVAILABLE: {"model": ReadinessResponse}},
    )
    async def health_ready() -> JSONResponse:
        db_health = check_database_health(cfg if settings is not None else None)
        is_ready = db_health.status == "healthy" and db_health.schema_ready is not False
        payload = ReadinessResponse(
            status="ready" if is_ready else "degraded",
            service=cfg.app_name,
            version=cfg.app_version,
            database_provider=cfg.database_provider,
            database_status=db_health.status,
            database_latency_ms=db_health.latency_ms,
            alembic_revision=db_health.alembic_revision,
            alembic_head=db_health.alembic_head,
            schema_ready=db_health.schema_ready,
            detail=db_health.detail,
            timestamp_utc=utc_now().isoformat(),
        )
        return JSONResponse(
            status_code=status.HTTP_200_OK if is_ready else status.HTTP_503_SERVICE_UNAVAILABLE,
            content=payload.model_dump(),
        )

    @application.get(
        "/health/db",
        tags=["Probes"],
        summary="Database initialization, schema, migration, procedure, and role verification",
    )
    async def health_db() -> JSONResponse:
        init_status = verify_database_initialization(cfg)
        is_ready = init_status.status == "ready"
        return JSONResponse(
            status_code=status.HTTP_200_OK if is_ready else status.HTTP_503_SERVICE_UNAVAILABLE,
            content={
                "status": init_status.status,
                "database_provider": cfg.database_provider,
                "database_exists": init_status.database_exists,
                "database_online": init_status.database_online,
                "alembic_revision": init_status.current_revision,
                "alembic_head": init_status.head_revision,
                "schemas_verified": init_status.schemas_verified,
                "tables_verified": init_status.tables_verified,
                "procedures_verified": init_status.procedures_verified,
                "roles_verified": init_status.roles_verified,
                "latency_ms": init_status.latency_ms,
                "detail": init_status.detail,
                "timestamp_utc": utc_now().isoformat(),
            },
        )

    application.include_router(api_router)
    return application


app = create_app()
