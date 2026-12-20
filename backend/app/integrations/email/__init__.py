"""Email & Microsoft Graph B2B invitation provider abstractions."""

from app.integrations.email.acs_email import AzureCommunicationServicesEmailProvider
from app.integrations.email.contracts import (
    EntraB2BInvitationProvider,
    GraphInvitationOutcome,
    GraphInvitationRequest,
    GraphInvitationResult,
    TransactionalEmailMessage,
    TransactionalEmailProvider,
    TransactionalEmailReceipt,
    TransactionalEmailType,
)
from app.integrations.email.microsoft_graph import MicrosoftGraphInvitationProvider

__all__ = [
    "AzureCommunicationServicesEmailProvider",
    "EntraB2BInvitationProvider",
    "GraphInvitationOutcome",
    "GraphInvitationRequest",
    "GraphInvitationResult",
    "MicrosoftGraphInvitationProvider",
    "TransactionalEmailMessage",
    "TransactionalEmailProvider",
    "TransactionalEmailReceipt",
    "TransactionalEmailType",
]
