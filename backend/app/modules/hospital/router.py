"""Hospital master data route group (departments, specializations, configuration — Phase 4)."""

from fastapi import APIRouter

router = APIRouter(prefix="/hospital", tags=["Hospital Master Data"])
