"""Telehealth video session metadata and ACS join-token route group (implemented in Phase 9)."""

from fastapi import APIRouter

router = APIRouter(prefix="/telehealth", tags=["Telehealth"])
