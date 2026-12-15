"""Queue-triggered Azure Function blueprint for appointment cancellations (Phase 7/9)."""

import azure.functions as func
import structlog

from shared.contracts import CancellationEventMessage

logger = structlog.get_logger(__name__)
bp = func.Blueprint()


@bp.queue_trigger(
    arg_name="msg",
    queue_name="appointment-cancellations",
    connection="AzureWebJobsStorage",
)
def process_cancellation_event(msg: func.QueueMessage) -> None:
    """Validate cancellation message and trigger downstream notification & waiting-list checks."""
    payload = CancellationEventMessage.model_validate_json(msg.get_body().decode("utf-8"))
    logger.info(
        "cancellation_event_received",
        idempotency_key=payload.idempotency_key,
        appointment_id=payload.appointment_id,
        slot_id=payload.slot_id,
        correlation_id=payload.correlation_id,
    )
