"""Unit tests for Azure Functions idempotent queue message contracts."""

import pytest
from pydantic import ValidationError

from shared.contracts import (
    CancellationEventMessage,
    NotificationDispatchMessage,
    WaitingListOfferMessage,
    build_idempotency_key,
)


def test_idempotency_key_is_deterministic() -> None:
    first = build_idempotency_key("Reminder24h", 42, "SMS")
    second = build_idempotency_key("Reminder24h", 42, "SMS")
    different = build_idempotency_key("Reminder1h", 42, "SMS")
    assert first == second
    assert first != different
    assert len(first) == 48


def test_cancellation_event_validates_fields() -> None:
    msg = CancellationEventMessage(
        idempotency_key=build_idempotency_key("cancel", 101),
        appointment_id=101,
        slot_id=202,
        doctor_id=7,
        preferred_date="2026-12-20",
    )
    assert msg.appointment_id == 101


def test_notification_dispatch_rejects_unsupported_channel() -> None:
    with pytest.raises(ValidationError):
        NotificationDispatchMessage(
            idempotency_key=build_idempotency_key("notify", 5),
            notification_id=5,
            channel="Push",  # type: ignore[arg-type]
            notification_type="Reminder24h",
        )


def test_waiting_list_offer_validates_date_format() -> None:
    with pytest.raises(ValidationError):
        WaitingListOfferMessage(
            idempotency_key=build_idempotency_key("waitlist", 9),
            slot_id=9,
            doctor_id=1,
            preferred_date="20-12-2026",
        )
