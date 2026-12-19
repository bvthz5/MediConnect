"""FastAPI application factory for the MediConnect Modular Monolith.

Exposes:
- `/health/live`: Process liveness probe for App Service & Application Gateway (no DB dependency).
- `/health/ready`: Readiness probe verifying Azure SQL / SQL Server connectivity (blue-green swap).
- `/api/v1/*`: Versioned REST API routers across all 13 modular monolith domains.
- `/docs` & `/api/v1/openapi.json`: OpenAPI documentation.
"""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from app.api.router import api_router
from app.core.config import Settings, get_settings
from app.core.exceptions import register_exception_handlers
from app.core.logging import configure_logging, get_logger
from app.database import models as _registered_models  # noqa: F401
from app.database.connection import dispose_engine
from app.database.health import check_database_health
from app.shared.constants.headers import HOSPITAL_ID_HEADER
from app.shared.middleware.correlation_id import CorrelationIdMiddleware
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
    database_status: str
    database_latency_ms: float | None = None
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
            db_auth_mode=cfg.db_auth_mode,
        )
        yield
        dispose_engine()
        logger.info("mediconnect_api_stopped")

    application = FastAPI(
        title=cfg.app_name,
        version=cfg.app_version,
        description=(
            "MediConnect Hospital Appointment Management and Telehealth Platform — "
            "FastAPI Modular Monolith API backed by Microsoft Azure SQL."
        ),
        openapi_url=f"{cfg.api_v1_prefix}/openapi.json",
        docs_url="/docs",
        redoc_url="/redoc",
        lifespan=lifespan,
    )

    # Middleware order: outer-most executes first
    application.add_middleware(
        CORSMiddleware,
        allow_origins=cfg.cors_origins,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type", "X-Correlation-ID", HOSPITAL_ID_HEADER],
        expose_headers=["X-Correlation-ID"],
    )
    application.add_middleware(SecurityHeadersMiddleware)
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
        db_health = check_database_health()
        is_ready = db_health.status == "healthy"
        payload = ReadinessResponse(
            status="ready" if is_ready else "degraded",
            service=cfg.app_name,
            version=cfg.app_version,
            database_status=db_health.status,
            database_latency_ms=db_health.latency_ms,
            detail=db_health.detail,
            timestamp_utc=utc_now().isoformat(),
        )
        return JSONResponse(
            status_code=status.HTTP_200_OK if is_ready else status.HTTP_503_SERVICE_UNAVAILABLE,
            content=payload.model_dump(),
        )

    application.include_router(api_router)
    return application


app = create_app()
