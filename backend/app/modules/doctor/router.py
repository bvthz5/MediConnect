"""Doctor directory and profile route group (implemented in Phases 4-5)."""

from fastapi import APIRouter

router = APIRouter(prefix="/doctors", tags=["Doctors"])
