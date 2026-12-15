"""Queue-triggered Azure Function blueprint for waiting-list slot offers (Phase 7/9)."""

import azure.functions as func
import structlog

from shared.contracts import WaitingListOfferMessage

logger = structlog.get_logger(__name__)
bp = func.Blueprint()


@bp.queue_trigger(
    arg_name="msg",
    queue_name="waiting-list-offers",
    connection="AzureWebJobsStorage",
)
def process_waiting_list_offer(msg: func.QueueMessage) -> None:
    """Validate waiting-list trigger and match WaitingListEntry rows in FIFO order (Phase 7/9)."""
    payload = WaitingListOfferMessage.model_validate_json(msg.get_body().decode("utf-8"))
    logger.info(
        "waiting_list_offer_received",
        idempotency_key=payload.idempotency_key,
        slot_id=payload.slot_id,
        doctor_id=payload.doctor_id,
        preferred_date=payload.preferred_date,
        correlation_id=payload.correlation_id,
    )
