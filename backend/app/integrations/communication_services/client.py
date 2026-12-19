"""Protocol contracts for Azure Communication Services (SMS, Email, Video Calls)."""

from dataclasses import dataclass
from typing import Protocol

from app.core.exceptions import DomainValidationError


def validate_communication_hospital_id(hospital_id: object) -> int:
    """Validate that a communication hospital_id is a strict positive integer."""
    if isinstance(hospital_id, bool) or not isinstance(hospital_id, int) or hospital_id <= 0:
        raise DomainValidationError(
            "Communication operations require a valid positive integer hospital_id.",
            error_code="invalid_hospital_id",
        )
    return hospital_id


@dataclass(frozen=True, slots=True)
class DeliveryReceipt:
    """Provider acknowledgement persisted in NotificationDelivery."""

    provider_message_ref: str
    accepted: bool
    failure_code: str | None = None


@dataclass(frozen=True, slots=True)
class VideoSessionToken:
    """Short-lived participant join credential issued for an authorized telehealth session."""

    provider_session_ref: str
    participant_token: str
    expires_at_utc: str


class CommunicationServicesPort(Protocol):
    """Domain-facing messaging and video calling abstraction."""

    async def send_sms(
        self,
        *,
        hospital_id: int,
        recipient_phone: str,
        message_body: str,
    ) -> DeliveryReceipt:
        """Send a hospital-scoped SMS notification via Azure Communication Services."""
        ...

    async def send_email(
        self,
        *,
        hospital_id: int,
        recipient_email: str,
        subject: str,
        plain_body: str,
    ) -> DeliveryReceipt:
        """Send a hospital-scoped Email notification via Azure Communication Services."""
        ...

    async def issue_video_token(
        self,
        *,
        hospital_id: int,
        appointment_id: int,
        actor_subject_id: str,
    ) -> VideoSessionToken:
        """Issue a short-lived ACS calling token for an eligible telehealth participant."""
        ...
