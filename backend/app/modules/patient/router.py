"""Patient profile and consent route group (implemented in Phase 6)."""

from fastapi import APIRouter

router = APIRouter(prefix="/patients", tags=["Patients"])
