"""Optional Azure Communication Services Email provider for future transactional emails.

Evaluated as the production transactional email provider for:
- Appointment confirmations & reminders
- Passwordless onboarding notifications
- Account notifications & administrative alerts

Never uses Gmail app-password SMTP or Microsoft 365 SMTP basic authentication.
"""

from __future__ import annotations

from app.core.config import Settings
from app.core.logging import get_logger
from app.integrations.email.contracts import (
    TransactionalEmailMessage,
    TransactionalEmailProvider,
    TransactionalEmailReceipt,
)

logger = get_logger(__name__)


class AzureCommunicationServicesEmailProvider(TransactionalEmailProvider):
    """Azure Communication Services Email provider abstraction."""

    def __init__(self, settings: Settings) -> None:
        self._settings = settings

    def send_email(self, message: TransactionalEmailMessage) -> TransactionalEmailReceipt:
        if not self._settings.is_acs_email_configured:
            return TransactionalEmailReceipt(
                accepted=False,
                provider="azure_communication_services",
                status="not_configured",
                error_code="acs_email_not_configured",
                error_detail=(
                    "Azure Communication Services Email endpoint or sender address is not "
                    "configured."
                ),
            )

        try:
            from azure.communication.email import EmailClient  # type: ignore[import-untyped]
        except ImportError:
            logger.warning("acs_email_sdk_missing")
            return TransactionalEmailReceipt(
                accepted=False,
                provider="azure_communication_services",
                status="not_configured",
                error_code="acs_sdk_not_installed",
                error_detail="azure-communication-email package is not installed.",
            )

        try:
            if self._settings.acs_email_connection_string:
                client = EmailClient.from_connection_string(
                    self._settings.acs_email_connection_string
                )
            else:
                from azure.identity import DefaultAzureCredential

                endpoint = (
                    self._settings.acs_email_endpoint.strip()
                    or self._settings.azure_communication_endpoint.strip()
                )
                client = EmailClient(endpoint, DefaultAzureCredential())

            poller = client.begin_send(
                {
                    "senderAddress": self._settings.email_from_address.strip(),
                    "recipients": {
                        "to": [
                            {
                                "address": message.recipient_email,
                                "displayName": message.recipient_name,
                            }
                        ]
                    },
                    "content": {
                        "subject": message.subject,
                        "plainText": message.plain_body,
                        **({"html": message.html_body} if message.html_body else {}),
                    },
                }
            )
            result = poller.result()
            msg_id = str(result.get("id") or "") if isinstance(result, dict) else ""
            return TransactionalEmailReceipt(
                accepted=True,
                provider="azure_communication_services",
                provider_message_ref=msg_id or None,
                status="accepted",
            )
        except Exception as exc:
            logger.warning("acs_email_send_failed", exc_type=type(exc).__name__)
            return TransactionalEmailReceipt(
                accepted=False,
                provider="azure_communication_services",
                status="failed",
                error_code="acs_send_failed",
                error_detail=f"ACS Email submission failed ({type(exc).__name__}).",
            )
