"""Clinical consultation and versioned notes route group (implemented in Phase 8)."""

from fastapi import APIRouter

router = APIRouter(prefix="/consultations", tags=["Consultations"])
