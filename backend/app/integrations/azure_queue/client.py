"""Protocol contract for publishing idempotent messages to Azure Queue Storage."""

from typing import Protocol

from pydantic import BaseModel, Field


class QueueNames:
    """Canonical Azure Queue Storage queue names shared with `functions/` workers."""

    CANCELLATION_EVENTS = "appointment-cancellations"
    WAITING_LIST_EVENTS = "waiting-list-offers"
    NOTIFICATION_DISPATCH = "notification-dispatch"


class IdempotentQueueMessage(BaseModel):
    """Base envelope for every asynchronous MediConnect queue message."""

    idempotency_key: str = Field(min_length=8, max_length=128)
    event_type: str = Field(min_length=3, max_length=64)
    correlation_id: str | None = None
    payload: dict[str, object]


class QueuePublisherPort(Protocol):
    """Domain-facing queue publishing abstraction decoupled from azure-storage-queue SDK."""

    async def enqueue(self, *, queue_name: str, message: IdempotentQueueMessage) -> None:
        """Enqueue an idempotent job payload for Azure Functions consumption."""
        ...
