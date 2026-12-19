"""Protocol contract for publishing idempotent messages to Azure Queue Storage."""

from typing import Literal, Protocol

from pydantic import BaseModel, ConfigDict, Field, field_validator


class QueueNames:
    """Canonical Azure Queue Storage queue names shared with `functions/` workers."""

    CANCELLATION_EVENTS = "appointment-cancellations"
    WAITING_LIST_EVENTS = "waiting-list-offers"
    NOTIFICATION_DISPATCH = "notification-dispatch"


def _validate_positive_hospital_id(value: object) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
        raise ValueError("hospital_id must be a positive integer (booleans are rejected).")
    return value


class IdempotentQueueMessage(BaseModel):
    """Base envelope for every tenant-owned asynchronous MediConnect queue message."""

    model_config = ConfigDict(extra="forbid")

    hospital_id: int
    idempotency_key: str = Field(min_length=8, max_length=128)
    event_type: str = Field(min_length=3, max_length=64)
    correlation_id: str | None = None
    payload: dict[str, object]

    @field_validator("hospital_id", mode="before")
    @classmethod
    def _check_hospital_id(cls, value: object) -> int:
        return _validate_positive_hospital_id(value)

    @property
    def scoped_idempotency_key(self) -> str:
        """Return a tenant-isolated idempotency key preventing cross-hospital collisions."""
        prefix = f"hospital:{self.hospital_id}:"
        if self.idempotency_key.startswith(prefix):
            return self.idempotency_key
        return f"{prefix}{self.idempotency_key}"


class GlobalIdempotentQueueMessage(BaseModel):
    """Explicitly global queue envelope reserved for non-tenant platform operations."""

    model_config = ConfigDict(extra="forbid")

    scope: Literal["global"] = "global"
    idempotency_key: str = Field(min_length=8, max_length=128)
    event_type: str = Field(min_length=3, max_length=64)
    correlation_id: str | None = None
    payload: dict[str, object]

    @property
    def scoped_idempotency_key(self) -> str:
        """Return a global-prefixed idempotency key."""
        prefix = "global:"
        if self.idempotency_key.startswith(prefix):
            return self.idempotency_key
        return f"{prefix}{self.idempotency_key}"


class QueuePublisherPort(Protocol):
    """Domain-facing queue publishing abstraction decoupled from azure-storage-queue SDK."""

    async def enqueue(
        self,
        *,
        queue_name: str,
        message: IdempotentQueueMessage | GlobalIdempotentQueueMessage,
    ) -> None:
        """Enqueue an idempotent job payload for Azure Functions consumption."""
        ...
