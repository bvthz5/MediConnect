"""Idempotent queue message contracts shared by all MediConnect background workers.

Design rule:
Every worker message carries a deterministic `idempotency_key` so Azure Queue Storage
at-least-once delivery and retries never produce duplicate notifications or waiting-list offers.
"""

import hashlib
from typing import Literal

from pydantic import BaseModel, Field


def build_idempotency_key(*parts: str | int) -> str:
    """Create a deterministic SHA-256 idempotency key from canonical domain identifiers."""
    canonical = ":".join(str(part).strip() for part in parts)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()[:48]


class CancellationEventMessage(BaseModel):
    """Published to `appointment-cancellations` when an appointment is cancelled."""

    idempotency_key: str = Field(min_length=8, max_length=128)
    appointment_id: int = Field(gt=0)
    slot_id: int = Field(gt=0)
    doctor_id: int = Field(gt=0)
    preferred_date: str = Field(pattern=r"^\d{4}-\d{2}-\d{2}$")
    correlation_id: str | None = None


class WaitingListOfferMessage(BaseModel):
    """Published to `waiting-list-offers` when a released slot matches waiting patients."""

    idempotency_key: str = Field(min_length=8, max_length=128)
    slot_id: int = Field(gt=0)
    doctor_id: int = Field(gt=0)
    preferred_date: str = Field(pattern=r"^\d{4}-\d{2}-\d{2}$")
    correlation_id: str | None = None


class NotificationDispatchMessage(BaseModel):
    """Published to `notification-dispatch` for ACS SMS or Email delivery with retry tracking."""

    idempotency_key: str = Field(min_length=8, max_length=128)
    notification_id: int = Field(gt=0)
    channel: Literal["SMS", "Email"]
    notification_type: Literal[
        "Confirmation", "Reminder24h", "Reminder1h", "Cancellation", "WaitingList"
    ]
    attempt_number: int = Field(default=1, ge=1, le=5)
    correlation_id: str | None = None
