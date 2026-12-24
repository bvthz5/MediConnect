"""Contracts for MediConnect Entra B2B invitations and transactional email delivery."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Literal, Protocol

GraphInvitationOutcome = Literal[
    "invitation_created",
    "email_delivery_failed",
    "already_redeemed",
    "not_configured",
    "permission_denied",
    "throttled",
    "delivery_failed",
]

TransactionalEmailType = Literal[
    "appointment_confirmation",
    "onboarding_notification",
    "appointment_reminder",
    "account_notification",
    "administrative_alert",
]


@dataclass(frozen=True, slots=True)
class GraphInvitationRequest:
    """Parameters sent to Microsoft Graph B2B Invitations API."""

    invited_email: str
    display_name: str
    hospital_name: str
    hospital_code: str
    redirect_url: str
    from_name: str = "MediConnect"
    expires_at: datetime | None = None
    role_label: str = "HospitalAdmin"
    reset_redemption: bool = False


GraphInvitationDeliveryMode = Literal[
    "graph_b2b_invitation",
    "branded_html_email",
]


@dataclass(frozen=True, slots=True)
class GraphInvitationResult:
    """Structured outcome from Microsoft Graph B2B invitation creation."""

    outcome: GraphInvitationOutcome
    http_status: int | None = None
    graph_invitation_id: str | None = None
    invited_user_oid: str | None = None
    invite_redeem_url: str | None = None
    graph_status: str | None = None
    graph_request_id: str | None = None
    graph_correlation_id: str | None = None
    tenant_invitations_blocked: bool = False
    delivery_mode: GraphInvitationDeliveryMode | None = None
    email_delivery_status: str | None = None
    email_provider: str | None = None
    email_provider_message_id: str | None = None
    email_delivery_detail: str | None = None
    error_code: str | None = None
    graph_error_code: str | None = None
    error_detail: str | None = None
    retry_after_seconds: int | None = None
    failure_category: str | None = None
    circuit_state: str | None = None
    retryable: bool = False


class EntraB2BInvitationProvider(Protocol):
    """Abstraction for creating/resending Microsoft Entra B2B guest invitations."""

    def send_invitation(self, request: GraphInvitationRequest) -> GraphInvitationResult:
        """Create or resend a Microsoft Entra B2B guest invitation."""
        ...


@dataclass(frozen=True, slots=True)
class TransactionalEmailMessage:
    """Domain-facing transactional email payload (future appointment & alert emails)."""

    email_type: TransactionalEmailType
    recipient_email: str
    recipient_name: str
    subject: str
    plain_body: str
    html_body: str | None = None
    hospital_id: int | None = None
    correlation_id: str | None = None


@dataclass(frozen=True, slots=True)
class TransactionalEmailReceipt:
    """Provider acknowledgement for transactional email (accepted != inbox delivered)."""

    accepted: bool
    provider: str
    provider_message_ref: str | None = None
    status: Literal["accepted", "not_configured", "failed"] = "not_configured"
    error_code: str | None = None
    error_detail: str | None = None


class TransactionalEmailProvider(Protocol):
    """Optional provider abstraction for transactional MediConnect emails."""

    def send_email(self, message: TransactionalEmailMessage) -> TransactionalEmailReceipt:
        """Submit a transactional email to the configured provider."""
        ...


EntraDirectoryUserStatus = Literal[
    "active",
    "disabled",
    "deleted_recoverable",
    "not_found",
    "not_linked",
    "not_configured",
    "permission_denied",
    "failed",
]


@dataclass(frozen=True, slots=True)
class EntraDirectoryUserResult:
    """Live Microsoft Entra ID directory state for a single immutable Object ID."""

    status: EntraDirectoryUserStatus
    http_status: int | None = None
    entra_oid: str | None = None
    account_enabled: bool | None = None
    error_code: str | None = None
    error_detail: str | None = None
    required_permission: str | None = None


@dataclass(frozen=True, slots=True)
class EntraDirectoryDeletionResult:
    """Result of moving a Microsoft Entra user to the recoverable deleted-users state."""

    outcome: Literal[
        "deleted_in_entra",
        "already_deleted",
        "not_found",
        "not_linked",
        "not_configured",
        "permission_denied",
        "failed",
    ]
    http_status: int | None = None
    entra_oid: str | None = None
    error_code: str | None = None
    error_detail: str | None = None
    required_permission: str | None = None


class EntraDirectoryUserProvider(Protocol):
    """Abstraction for inspecting and soft-deleting Entra users by immutable Object ID."""

    def get_user_status(self, entra_oid: str) -> EntraDirectoryUserResult:
        """Fetch Entra user state by immutable Object ID (never by email alone)."""
        ...

    def delete_user(self, entra_oid: str) -> EntraDirectoryDeletionResult:
        """Move Entra user to recoverable deleted-users state by immutable Object ID."""
        ...

    def restore_deleted_user(self, entra_oid: str) -> EntraDirectoryDeletionResult:
        """Restore a soft-deleted Entra user from /directory/deletedItems by Object ID."""
        ...
