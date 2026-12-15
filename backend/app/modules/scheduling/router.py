"""Doctor availability, working hours, leave, holidays, and slot route group (Phases 4-5)."""

from fastapi import APIRouter

router = APIRouter(prefix="/scheduling", tags=["Scheduling & Slots"])
