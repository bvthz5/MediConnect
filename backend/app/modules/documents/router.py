"""Medical document metadata upload and short-lived SAS download route group (Phase 8)."""

from fastapi import APIRouter

router = APIRouter(prefix="/documents", tags=["Medical Documents"])
