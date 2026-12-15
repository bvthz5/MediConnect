"""Versioned API v1 health and service metadata endpoints."""

from typing import Annotated

from fastapi import APIRouter, Depends
from pydantic import BaseModel

from app.core.config import Settings, get_settings
from app.modules import (
    appointment,
    audit,
    consultation,
    doctor,
    documents,
    hospital,
    identity,
    notification,
    patient,
    prescription,
    reporting,
    scheduling,
    telehealth,
)
from app.shared.utilities.datetime_utils import utc_now

router = APIRouter(tags=["System Health"])

REGISTERED_MODULES = (
    identity,
    hospital,
    doctor,
    patient,
    scheduling,
    appointment,
    consultation,
    prescription,
    telehealth,
    documents,
    notification,
    audit,
    reporting,
)


class ModuleManifestItem(BaseModel):
    """Describes one registered modular monolith domain package and its owned tables."""

    name: str
    owned_tables: list[str]


class ApiHealthResponse(BaseModel):
    """Public diagnostic status payload for /api/v1/health."""

    status: str
    service: str
    version: str
    environment: str
    api_version: str
    timestamp_utc: str
    registered_modules: list[ModuleManifestItem]


@router.get(
    "/health",
    response_model=ApiHealthResponse,
    summary="API v1 health and modular monolith manifest",
)
async def api_v1_health(
    settings: Annotated[Settings, Depends(get_settings)],
) -> ApiHealthResponse:
    """Return service metadata and registered modular monolith domain inventory."""
    return ApiHealthResponse(
        status="ok",
        service=settings.app_name,
        version=settings.app_version,
        environment=settings.environment,
        api_version="v1",
        timestamp_utc=utc_now().isoformat(),
        registered_modules=[
            ModuleManifestItem(name=mod.MODULE_NAME, owned_tables=list(mod.OWNED_TABLES))
            for mod in REGISTERED_MODULES
        ],
    )
