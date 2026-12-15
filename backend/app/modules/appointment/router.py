"""Appointment booking, rescheduling, cancellation, and waiting-list route group (Phase 7)."""

from fastapi import APIRouter

router = APIRouter(prefix="/appointments", tags=["Appointments"])
