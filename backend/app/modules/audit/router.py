"""Immutable audit trail and patient-record access log query route group (Phase 4/8)."""

from fastapi import APIRouter

router = APIRouter(prefix="/audit", tags=["Audit & Accountability"])
