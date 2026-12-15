"""Protocol contracts for Azure Communication Services (SMS, Email, Video Calls)."""

from dataclasses import dataclass
from typing import Protocol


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

    async def send_sms(self, *, recipient_phone: str, message_body: str) -> DeliveryReceipt:
        """Send an SMS notification via Azure Communication Services."""
        ...

    async def send_email(
        self,
        *,
        recipient_email: str,
        subject: str,
        plain_body: str,
    ) -> DeliveryReceipt:
        """Send an Email notification via Azure Communication Services."""
        ...

    async def issue_video_token(
        self,
        *,
        appointment_id: int,
        actor_subject_id: str,
    ) -> VideoSessionToken:
        """Issue a short-lived ACS calling token for an eligible telehealth participant."""
        ...
