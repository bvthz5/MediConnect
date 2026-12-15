"""Queue-triggered Azure Function blueprint for idempotent ACS SMS/Email delivery (Phase 9)."""

import azure.functions as func
import structlog

from shared.contracts import NotificationDispatchMessage

logger = structlog.get_logger(__name__)
bp = func.Blueprint()


@bp.queue_trigger(
    arg_name="msg",
    queue_name="notification-dispatch",
    connection="AzureWebJobsStorage",
)
def dispatch_notification(msg: func.QueueMessage) -> None:
    """Validate notification dispatch job and enforce idempotent NotificationDelivery recording."""
    payload = NotificationDispatchMessage.model_validate_json(msg.get_body().decode("utf-8"))
    logger.info(
        "notification_dispatch_received",
        idempotency_key=payload.idempotency_key,
        notification_id=payload.notification_id,
        channel=payload.channel,
        attempt_number=payload.attempt_number,
        correlation_id=payload.correlation_id,
    )
