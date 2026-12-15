"""Notification history and delivery monitoring route group (implemented in Phase 9)."""

from fastapi import APIRouter

router = APIRouter(prefix="/notifications", tags=["Notifications"])
