"""Email & Microsoft Graph B2B invitation provider abstractions."""

from app.integrations.email.acs_email import AzureCommunicationServicesEmailProvider
from app.integrations.email.contracts import (
    EntraB2BInvitationProvider,
    EntraDirectoryDeletionResult,
    EntraDirectoryUserProvider,
    EntraDirectoryUserResult,
    EntraDirectoryUserStatus,
    GraphInvitationOutcome,
    GraphInvitationRequest,
    GraphInvitationResult,
    TransactionalEmailMessage,
    TransactionalEmailProvider,
    TransactionalEmailReceipt,
    TransactionalEmailType,
)
from app.integrations.email.graph_mail import MicrosoftGraphMailProvider
from app.integrations.email.microsoft_graph import (
    MicrosoftGraphDirectoryProvider,
    MicrosoftGraphInvitationProvider,
)
from app.integrations.email.templates import (
    RenderedEmail,
    render_graph_b2b_custom_message,
    render_hospital_admin_invitation_email,
    render_transactional_notification_email,
)

__all__ = [
    "AzureCommunicationServicesEmailProvider",
    "EntraB2BInvitationProvider",
    "EntraDirectoryDeletionResult",
    "EntraDirectoryUserProvider",
    "EntraDirectoryUserResult",
    "EntraDirectoryUserStatus",
    "GraphInvitationOutcome",
    "GraphInvitationRequest",
    "GraphInvitationResult",
    "MicrosoftGraphDirectoryProvider",
    "MicrosoftGraphInvitationProvider",
    "MicrosoftGraphMailProvider",
    "RenderedEmail",
    "TransactionalEmailMessage",
    "TransactionalEmailProvider",
    "TransactionalEmailReceipt",
    "TransactionalEmailType",
    "render_graph_b2b_custom_message",
    "render_hospital_admin_invitation_email",
    "render_transactional_notification_email",
]
