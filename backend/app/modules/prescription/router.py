"""Electronic prescription and secure PDF route group (implemented in Phase 8)."""

from fastapi import APIRouter

router = APIRouter(prefix="/prescriptions", tags=["Prescriptions"])
