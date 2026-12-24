"""Provider-independent transactional email delivery abstraction for MediConnect.

Supported providers (zero paid defaults, zero hardcoded secrets):
- `none`: Unconfigured / disabled (reports clearly; never claims delivery succeeded).
- `smtp`: Generic SMTP with STARTTLS / TLS (`SMTP_HOST`, `SMTP_PORT`, `SMTP_USERNAME`,
  `SMTP_PASSWORD`, `SMTP_USE_TLS`) — e.g. Gmail SMTP with an App Password.
"""

from __future__ import annotations

import smtplib
import ssl
from dataclasses import dataclass, field
from email.message import EmailMessage as StdlibEmailMessage
from typing import Any, Literal, Protocol

from app.core.config import Settings
from app.core.email_validation import is_non_routable_email_domain, is_valid_email_address
from app.core.graph_safety import enforce_external_email_dispatch_guard
from app.core.logging import get_logger

logger = get_logger(__name__)

BrandedEmailProviderName = Literal["none", "smtp"]
EmailSendStatus = Literal["sent", "accepted", "not_configured", "failed", "unknown"]
ProviderConnectionStatus = Literal["connected", "configured", "not_configured", "error"]


@dataclass(frozen=True, slots=True)
class EmailPayload:
    """Outbound email payload submitted to any configured EmailProvider."""

    recipient_email: str
    subject: str
    plain_body: str
    html_body: str | None = None
    recipient_name: str | None = None
    reply_to: str | None = None
    idempotency_key: str | None = None
    headers: dict[str, str] = field(default_factory=dict)


@dataclass(frozen=True, slots=True)
class EmailSendResult:
    """Normalized, secret-free delivery submission receipt."""

    accepted: bool
    provider: str
    status: EmailSendStatus
    message_id: str | None = None
    http_status: int | None = None
    error_code: str | None = None
    error_detail: str | None = None


@dataclass(frozen=True, slots=True)
class EmailProviderVerification:
    """Secret-free status of the configured transactional email provider."""

    provider: str
    configured: bool
    sender_name: str
    sender_address: str | None
    connection_status: ProviderConnectionStatus
    detail: str


@dataclass(frozen=True, slots=True)
class EmailDeliveryStatusResult:
    """Delivery status lookup result for providers that expose a delivery status API."""

    provider: str
    message_id: str
    supported: bool
    status: str
    detail: str | None = None


class EmailProvider(Protocol):
    """Provider-independent transactional email interface."""

    @property
    def provider_name(self) -> str: ...

    def send_email(self, payload: EmailPayload) -> EmailSendResult: ...

    def send_html_email(
        self,
        *,
        recipient_email: str,
        subject: str,
        html_body: str,
        plain_body: str,
        recipient_name: str | None = None,
        idempotency_key: str | None = None,
    ) -> EmailSendResult: ...

    def verify_provider(self) -> EmailProviderVerification: ...

    def get_delivery_status(self, message_id: str) -> EmailDeliveryStatusResult: ...


class _BaseEmailProvider:
    """Shared validation and convenience helpers for all EmailProvider implementations."""

    provider_name: str = "none"

    def __init__(self, settings: Settings) -> None:
        self._settings = settings

    @property
    def _sender_name(self) -> str:
        return (self._settings.email_from_name or "MediConnect").strip() or "MediConnect"

    @property
    def _sender_address(self) -> str:
        return (self._settings.email_from_address or "").strip()

    def _validate_payload(self, payload: EmailPayload) -> EmailSendResult | None:
        if not is_valid_email_address(payload.recipient_email):
            return EmailSendResult(
                accepted=False,
                provider=self.provider_name,
                status="failed",
                error_code="invalid_recipient",
                error_detail="Recipient email address is invalid.",
            )
        if is_non_routable_email_domain(payload.recipient_email):
            return EmailSendResult(
                accepted=False,
                provider=self.provider_name,
                status="failed",
                error_code="EMAIL_NON_ROUTABLE",
                error_detail="Non-routable local email domains cannot be sent externally.",
            )
        if not (payload.subject or "").strip():
            return EmailSendResult(
                accepted=False,
                provider=self.provider_name,
                status="failed",
                error_code="invalid_subject",
                error_detail="Email subject must not be blank.",
            )
        if not (payload.plain_body or "").strip() and not (payload.html_body or "").strip():
            return EmailSendResult(
                accepted=False,
                provider=self.provider_name,
                status="failed",
                error_code="empty_body",
                error_detail="Email content must not be empty.",
            )
        return None

    def send_html_email(
        self,
        *,
        recipient_email: str,
        subject: str,
        html_body: str,
        plain_body: str,
        recipient_name: str | None = None,
        idempotency_key: str | None = None,
    ) -> EmailSendResult:
        return self.send_email(
            EmailPayload(
                recipient_email=recipient_email,
                recipient_name=recipient_name,
                subject=subject,
                plain_body=plain_body,
                html_body=html_body,
                idempotency_key=idempotency_key,
            )
        )

    def send_email(self, payload: EmailPayload) -> EmailSendResult:  # pragma: no cover
        raise NotImplementedError

    def verify_provider(self) -> EmailProviderVerification:  # pragma: no cover
        raise NotImplementedError

    def get_delivery_status(self, message_id: str) -> EmailDeliveryStatusResult:
        return EmailDeliveryStatusResult(
            provider=self.provider_name,
            message_id=message_id,
            supported=False,
            status="unsupported",
            detail=f"Provider '{self.provider_name}' does not expose a delivery-status API.",
        )


class NullEmailProvider(_BaseEmailProvider):
    """Fail-closed placeholder used when no branded email provider is configured."""

    provider_name = "none"

    def send_email(self, payload: EmailPayload) -> EmailSendResult:
        err = self._validate_payload(payload)
        if err is not None:
            return err
        return EmailSendResult(
            accepted=False,
            provider="none",
            status="not_configured",
            error_code="email_provider_not_configured",
            error_detail=(
                "No email delivery provider is configured. Set EMAIL_PROVIDER=smtp "
                "and configure SMTP_HOST, SMTP_PORT, SMTP_USERNAME, SMTP_PASSWORD, "
                "and EMAIL_FROM_ADDRESS in .env."
            ),
        )

    def verify_provider(self) -> EmailProviderVerification:
        return EmailProviderVerification(
            provider="none",
            configured=False,
            sender_name=self._sender_name,
            sender_address=self._sender_address or None,
            connection_status="not_configured",
            detail=(
                "Email delivery is not configured. Configure SMTP_HOST, SMTP_PORT, "
                "SMTP_USERNAME, SMTP_PASSWORD, and EMAIL_FROM_ADDRESS in .env."
            ),
        )


class SmtpEmailProvider(_BaseEmailProvider):
    """Generic SMTP transactional email provider with STARTTLS / SSL support."""

    provider_name = "smtp"

    def __init__(
        self,
        settings: Settings,
        *,
        smtp_factory: Any | None = None,
        timeout_seconds: float = 15.0,
    ) -> None:
        super().__init__(settings)
        self._smtp_factory = smtp_factory
        self._timeout = timeout_seconds

    def _is_configured(self) -> bool:
        return bool(
            (self._settings.smtp_host or "").strip()
            and is_valid_email_address(self._sender_address)
        )

    def _open_client(self) -> smtplib.SMTP:
        enforce_external_email_dispatch_guard(
            provider_name="smtp",
            settings=self._settings,
            smtp_factory=self._smtp_factory,
        )
        host = (self._settings.smtp_host or "").strip()
        port = int(self._settings.smtp_port)
        use_tls = bool(self._settings.smtp_use_tls)

        if self._smtp_factory is not None:
            client: smtplib.SMTP = self._smtp_factory(host, port, timeout=self._timeout)
        elif port == 465 and use_tls:
            client = smtplib.SMTP_SSL(
                host,
                port,
                timeout=self._timeout,
                context=ssl.create_default_context(),
            )
        else:
            client = smtplib.SMTP(host, port, timeout=self._timeout)

        client.ehlo()
        if use_tls and not isinstance(client, smtplib.SMTP_SSL):
            client.starttls(context=ssl.create_default_context())
            client.ehlo()

        username = (self._settings.smtp_username or "").strip()
        password = self._settings.smtp_password or ""
        if username:
            client.login(username, password)
        return client

    def send_email(self, payload: EmailPayload) -> EmailSendResult:
        err = self._validate_payload(payload)
        if err is not None:
            return err
        if not self._is_configured():
            return EmailSendResult(
                accepted=False,
                provider="smtp",
                status="not_configured",
                error_code="smtp_not_configured",
                error_detail="SMTP_HOST and a valid EMAIL_FROM_ADDRESS are required for SMTP.",
            )

        msg = StdlibEmailMessage()
        msg["Subject"] = payload.subject
        msg["From"] = f"{self._sender_name} <{self._sender_address}>"
        msg["To"] = (
            f"{payload.recipient_name} <{payload.recipient_email}>"
            if payload.recipient_name
            else payload.recipient_email
        )
        if payload.reply_to and is_valid_email_address(payload.reply_to):
            msg["Reply-To"] = payload.reply_to
        if payload.idempotency_key:
            msg["X-MediConnect-Idempotency-Key"] = payload.idempotency_key
        for hk, hv in payload.headers.items():
            if "\r" not in hk and "\n" not in hk and "\r" not in hv and "\n" not in hv:
                msg[hk] = hv

        msg.set_content(payload.plain_body)
        if payload.html_body:
            msg.add_alternative(payload.html_body, subtype="html")

        try:
            with self._open_client() as client:
                refused = client.send_message(msg)
            if refused:
                logger.warning("smtp_recipient_refused", refused_count=len(refused))
                return EmailSendResult(
                    accepted=False,
                    provider="smtp",
                    status="failed",
                    error_code="smtp_recipient_refused",
                    error_detail="SMTP server refused one or more recipient addresses.",
                )
            message_id = msg.get("Message-ID") or payload.idempotency_key
            logger.info("branded_email_submitted", provider="smtp", has_message_id=bool(message_id))
            return EmailSendResult(
                accepted=True,
                provider="smtp",
                status="sent",
                message_id=str(message_id) if message_id else None,
            )
        except smtplib.SMTPAuthenticationError:
            logger.warning("smtp_authentication_failed")
            return EmailSendResult(
                accepted=False,
                provider="smtp",
                status="failed",
                error_code="smtp_auth_failed",
                error_detail="SMTP authentication failed. Verify SMTP_USERNAME and SMTP_PASSWORD.",
            )
        except TimeoutError:
            logger.warning("smtp_timeout")
            return EmailSendResult(
                accepted=False,
                provider="smtp",
                status="unknown",
                error_code="provider_timeout",
                error_detail=(
                    "SMTP server timed out during delivery; "
                    "outcome is ambiguous and was not retried."
                ),
            )
        except (smtplib.SMTPException, OSError) as exc:
            logger.warning("smtp_delivery_failed", exc_type=type(exc).__name__)
            return EmailSendResult(
                accepted=False,
                provider="smtp",
                status="failed",
                error_code="smtp_error",
                error_detail=f"SMTP email submission failed ({type(exc).__name__}).",
            )

    def verify_provider(self) -> EmailProviderVerification:
        if not self._is_configured():
            return EmailProviderVerification(
                provider="smtp",
                configured=False,
                sender_name=self._sender_name,
                sender_address=self._sender_address or None,
                connection_status="not_configured",
                detail="SMTP_HOST and valid EMAIL_FROM_ADDRESS are required.",
            )
        try:
            with self._open_client() as client:
                client.noop()
            return EmailProviderVerification(
                provider="smtp",
                configured=True,
                sender_name=self._sender_name,
                sender_address=self._sender_address,
                connection_status="connected",
                detail=(
                    f"SMTP connection verified "
                    f"({self._settings.smtp_host}:{self._settings.smtp_port})."
                ),
            )
        except smtplib.SMTPAuthenticationError:
            return EmailProviderVerification(
                provider="smtp",
                configured=True,
                sender_name=self._sender_name,
                sender_address=self._sender_address,
                connection_status="error",
                detail="SMTP authentication failed. Check SMTP_USERNAME and SMTP_PASSWORD.",
            )
        except (TimeoutError, smtplib.SMTPException, OSError) as exc:
            return EmailProviderVerification(
                provider="smtp",
                configured=True,
                sender_name=self._sender_name,
                sender_address=self._sender_address,
                connection_status="error",
                detail=f"SMTP connection check failed ({type(exc).__name__}).",
            )



def resolve_branded_email_provider_name(settings: Settings) -> BrandedEmailProviderName:
    """Resolve the active transactional HTML email provider (SMTP or none)."""
    primary = (settings.email_provider or "none").strip().lower()
    if primary == "smtp":
        return "smtp"
    if (settings.smtp_host or "").strip() and is_valid_email_address(settings.email_from_address):
        return "smtp"
    return "none"


def create_email_provider(
    settings: Settings,
    *,
    http_client: Any | None = None,
    smtp_factory: Any | None = None,
) -> EmailProvider:
    """Instantiate the configured transactional email provider (SMTP or Null)."""
    _ = http_client
    provider_name = resolve_branded_email_provider_name(settings)
    if provider_name == "smtp":
        return SmtpEmailProvider(settings, smtp_factory=smtp_factory)
    return NullEmailProvider(settings)
