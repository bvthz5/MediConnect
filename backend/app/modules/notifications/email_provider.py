"""Provider-independent transactional email delivery abstraction for MediConnect.

Supported providers (zero paid defaults, zero hardcoded secrets):
- `none`: Unconfigured / disabled (reports clearly; never claims delivery succeeded).
- `smtp`: Generic SMTP with STARTTLS / TLS (`SMTP_HOST`, `SMTP_PORT`, `SMTP_USERNAME`,
  `SMTP_PASSWORD`, `SMTP_USE_TLS`).
- `resend`: Resend HTTPS API (`EMAIL_API_KEY`, optional `EMAIL_API_BASE_URL`).
- `brevo`: Brevo Transactional Email API (`EMAIL_API_KEY`, optional `EMAIL_API_BASE_URL`).
- `sendgrid`: SendGrid v3 Mail Send API (`EMAIL_API_KEY`, optional `EMAIL_API_BASE_URL`).

Microsoft Graph sendMail is NOT used as the default branded email provider because the
tenant does not require an Exchange Online mailbox. Azure Communication Services is NOT
selected as a new default provider.
"""

from __future__ import annotations

import smtplib
import ssl
from dataclasses import dataclass, field
from email.message import EmailMessage as StdlibEmailMessage
from typing import Any, Literal, Protocol

import httpx

from app.core.config import Settings
from app.core.email_validation import is_non_routable_email_domain, is_valid_email_address
from app.core.graph_safety import enforce_external_email_dispatch_guard
from app.core.logging import get_logger

logger = get_logger(__name__)

BrandedEmailProviderName = Literal["none", "smtp", "resend", "brevo", "sendgrid"]
EmailSendStatus = Literal["sent", "accepted", "not_configured", "failed"]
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
                "No branded email delivery provider is configured. Set EMAIL_BRANDED_PROVIDER "
                "(smtp, resend, brevo, or sendgrid) and provider credentials in .env."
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
                "Branded email delivery is not configured. Configure SMTP or an API provider "
                "(Resend, Brevo, or SendGrid) with a verified sender address."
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
                client.send_message(msg)
            message_id = msg.get("Message-ID") or payload.idempotency_key
            logger.info("branded_email_submitted", provider="smtp", has_message_id=bool(message_id))
            return EmailSendResult(
                accepted=True,
                provider="smtp",
                status="accepted",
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
                status="failed",
                error_code="provider_timeout",
                error_detail="SMTP server timed out before accepting the email.",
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


class ResendEmailProvider(_BaseEmailProvider):
    """Resend Transactional Email HTTPS API provider."""

    provider_name = "resend"
    DEFAULT_BASE_URL = "https://api.resend.com"

    def __init__(
        self,
        settings: Settings,
        *,
        http_client: httpx.Client | None = None,
    ) -> None:
        super().__init__(settings)
        self._http_client = http_client

    @property
    def _base_url(self) -> str:
        return (self._settings.email_api_base_url or self.DEFAULT_BASE_URL).strip().rstrip("/")

    def _is_configured(self) -> bool:
        return bool(
            (self._settings.email_api_key or "").strip()
            and is_valid_email_address(self._sender_address)
        )

    def send_email(self, payload: EmailPayload) -> EmailSendResult:
        err = self._validate_payload(payload)
        if err is not None:
            return err
        if not self._is_configured():
            return EmailSendResult(
                accepted=False,
                provider="resend",
                status="not_configured",
                error_code="resend_not_configured",
                error_detail=(
                    "EMAIL_API_KEY and a verified EMAIL_FROM_ADDRESS are required for Resend."
                ),
            )

        headers = {
            "Authorization": f"Bearer {(self._settings.email_api_key or '').strip()}",
            "Content-Type": "application/json",
        }
        if payload.idempotency_key:
            headers["Idempotency-Key"] = payload.idempotency_key

        body: dict[str, Any] = {
            "from": f"{self._sender_name} <{self._sender_address}>",
            "to": [payload.recipient_email],
            "subject": payload.subject,
            "text": payload.plain_body,
        }
        if payload.html_body:
            body["html"] = payload.html_body
        if payload.reply_to and is_valid_email_address(payload.reply_to):
            body["reply_to"] = payload.reply_to

        enforce_external_email_dispatch_guard(
            provider_name="resend",
            settings=self._settings,
            http_client=self._http_client,
        )
        client_owned = self._http_client is None
        client = self._http_client or httpx.Client(timeout=15.0)
        try:
            resp = client.post(f"{self._base_url}/emails", headers=headers, json=body)
            if resp.status_code in (200, 201, 202):
                data = resp.json() if resp.content else {}
                msg_id = str(data.get("id")) if isinstance(data, dict) and data.get("id") else None
                logger.info(
                    "branded_email_submitted",
                    provider="resend",
                    has_message_id=bool(msg_id),
                )
                return EmailSendResult(
                    accepted=True,
                    provider="resend",
                    status="accepted",
                    message_id=msg_id,
                    http_status=resp.status_code,
                )
            if resp.status_code in (401, 403):
                return EmailSendResult(
                    accepted=False,
                    provider="resend",
                    status="failed",
                    http_status=resp.status_code,
                    error_code="api_auth_failed",
                    error_detail=(
                        "Resend API authentication failed. "
                        "Verify EMAIL_API_KEY and verified sender domain."
                    ),
                )
            return EmailSendResult(
                accepted=False,
                provider="resend",
                status="failed",
                http_status=resp.status_code,
                error_code=f"resend_http_{resp.status_code}",
                error_detail=_safe_api_error_message(resp, "Resend rejected the email submission."),
            )
        except httpx.TimeoutException:
            return EmailSendResult(
                accepted=False,
                provider="resend",
                status="failed",
                error_code="provider_timeout",
                error_detail="Resend API timed out before accepting the email.",
            )
        except httpx.HTTPError as exc:
            return EmailSendResult(
                accepted=False,
                provider="resend",
                status="failed",
                error_code="provider_network_error",
                error_detail=f"Resend API request failed ({type(exc).__name__}).",
            )
        finally:
            if client_owned:
                client.close()

    def verify_provider(self) -> EmailProviderVerification:
        if not self._is_configured():
            return EmailProviderVerification(
                provider="resend",
                configured=False,
                sender_name=self._sender_name,
                sender_address=self._sender_address or None,
                connection_status="not_configured",
                detail="Configure EMAIL_API_KEY and a verified EMAIL_FROM_ADDRESS for Resend.",
            )
        return EmailProviderVerification(
            provider="resend",
            configured=True,
            sender_name=self._sender_name,
            sender_address=self._sender_address,
            connection_status="configured",
            detail=f"Resend configured for sender {self._sender_address} ({self._base_url}).",
        )

    def get_delivery_status(self, message_id: str) -> EmailDeliveryStatusResult:
        if not self._is_configured() or not (message_id or "").strip():
            return EmailDeliveryStatusResult(
                provider="resend",
                message_id=message_id,
                supported=True,
                status="unavailable",
                detail="Resend is not configured or message_id is empty.",
            )
        client_owned = self._http_client is None
        client = self._http_client or httpx.Client(timeout=10.0)
        try:
            resp = client.get(
                f"{self._base_url}/emails/{message_id.strip()}",
                headers={"Authorization": f"Bearer {(self._settings.email_api_key or '').strip()}"},
            )
            if resp.status_code == 200:
                data = resp.json()
                last_event = str(data.get("last_event") or "submitted")
                return EmailDeliveryStatusResult(
                    provider="resend",
                    message_id=message_id,
                    supported=True,
                    status=last_event,
                    detail=f"Resend last_event={last_event}",
                )
            return EmailDeliveryStatusResult(
                provider="resend",
                message_id=message_id,
                supported=True,
                status="unknown",
                detail=f"Resend status lookup returned HTTP {resp.status_code}.",
            )
        except httpx.HTTPError as exc:
            return EmailDeliveryStatusResult(
                provider="resend",
                message_id=message_id,
                supported=True,
                status="error",
                detail=f"Resend status lookup failed ({type(exc).__name__}).",
            )
        finally:
            if client_owned:
                client.close()


class BrevoEmailProvider(_BaseEmailProvider):
    """Brevo (formerly Sendinblue) Transactional Email HTTPS API provider."""

    provider_name = "brevo"
    DEFAULT_BASE_URL = "https://api.brevo.com"

    def __init__(
        self,
        settings: Settings,
        *,
        http_client: httpx.Client | None = None,
    ) -> None:
        super().__init__(settings)
        self._http_client = http_client

    @property
    def _base_url(self) -> str:
        return (self._settings.email_api_base_url or self.DEFAULT_BASE_URL).strip().rstrip("/")

    def _is_configured(self) -> bool:
        return bool(
            (self._settings.email_api_key or "").strip()
            and is_valid_email_address(self._sender_address)
        )

    def send_email(self, payload: EmailPayload) -> EmailSendResult:
        err = self._validate_payload(payload)
        if err is not None:
            return err
        if not self._is_configured():
            return EmailSendResult(
                accepted=False,
                provider="brevo",
                status="not_configured",
                error_code="brevo_not_configured",
                error_detail=(
                    "EMAIL_API_KEY and a verified EMAIL_FROM_ADDRESS are required for Brevo."
                ),
            )

        headers = {
            "api-key": (self._settings.email_api_key or "").strip(),
            "Content-Type": "application/json",
            "Accept": "application/json",
        }
        to_entry: dict[str, str] = {"email": payload.recipient_email}
        if payload.recipient_name:
            to_entry["name"] = payload.recipient_name
        body: dict[str, Any] = {
            "sender": {"name": self._sender_name, "email": self._sender_address},
            "to": [to_entry],
            "subject": payload.subject,
            "textContent": payload.plain_body,
        }
        if payload.html_body:
            body["htmlContent"] = payload.html_body

        enforce_external_email_dispatch_guard(
            provider_name="brevo",
            settings=self._settings,
            http_client=self._http_client,
        )
        client_owned = self._http_client is None
        client = self._http_client or httpx.Client(timeout=15.0)
        try:
            resp = client.post(f"{self._base_url}/v3/smtp/email", headers=headers, json=body)
            if resp.status_code in (200, 201, 202):
                data = resp.json() if resp.content else {}
                msg_id = (
                    str(data.get("messageId"))
                    if isinstance(data, dict) and data.get("messageId")
                    else None
                )
                return EmailSendResult(
                    accepted=True,
                    provider="brevo",
                    status="accepted",
                    message_id=msg_id,
                    http_status=resp.status_code,
                )
            if resp.status_code in (401, 403):
                return EmailSendResult(
                    accepted=False,
                    provider="brevo",
                    status="failed",
                    http_status=resp.status_code,
                    error_code="api_auth_failed",
                    error_detail="Brevo API authentication failed. Verify EMAIL_API_KEY.",
                )
            return EmailSendResult(
                accepted=False,
                provider="brevo",
                status="failed",
                http_status=resp.status_code,
                error_code=f"brevo_http_{resp.status_code}",
                error_detail=_safe_api_error_message(resp, "Brevo rejected the email submission."),
            )
        except httpx.TimeoutException:
            return EmailSendResult(
                accepted=False,
                provider="brevo",
                status="failed",
                error_code="provider_timeout",
                error_detail="Brevo API timed out before accepting the email.",
            )
        except httpx.HTTPError as exc:
            return EmailSendResult(
                accepted=False,
                provider="brevo",
                status="failed",
                error_code="provider_network_error",
                error_detail=f"Brevo API request failed ({type(exc).__name__}).",
            )
        finally:
            if client_owned:
                client.close()

    def verify_provider(self) -> EmailProviderVerification:
        if not self._is_configured():
            return EmailProviderVerification(
                provider="brevo",
                configured=False,
                sender_name=self._sender_name,
                sender_address=self._sender_address or None,
                connection_status="not_configured",
                detail="Configure EMAIL_API_KEY and a verified EMAIL_FROM_ADDRESS for Brevo.",
            )
        return EmailProviderVerification(
            provider="brevo",
            configured=True,
            sender_name=self._sender_name,
            sender_address=self._sender_address,
            connection_status="configured",
            detail=f"Brevo configured for sender {self._sender_address} ({self._base_url}).",
        )


class SendGridEmailProvider(_BaseEmailProvider):
    """SendGrid v3 Mail Send HTTPS API provider."""

    provider_name = "sendgrid"
    DEFAULT_BASE_URL = "https://api.sendgrid.com"

    def __init__(
        self,
        settings: Settings,
        *,
        http_client: httpx.Client | None = None,
    ) -> None:
        super().__init__(settings)
        self._http_client = http_client

    @property
    def _base_url(self) -> str:
        return (self._settings.email_api_base_url or self.DEFAULT_BASE_URL).strip().rstrip("/")

    def _is_configured(self) -> bool:
        return bool(
            (self._settings.email_api_key or "").strip()
            and is_valid_email_address(self._sender_address)
        )

    def send_email(self, payload: EmailPayload) -> EmailSendResult:
        err = self._validate_payload(payload)
        if err is not None:
            return err
        if not self._is_configured():
            return EmailSendResult(
                accepted=False,
                provider="sendgrid",
                status="not_configured",
                error_code="sendgrid_not_configured",
                error_detail=(
                    "EMAIL_API_KEY and a verified EMAIL_FROM_ADDRESS are required for SendGrid."
                ),
            )

        headers = {
            "Authorization": f"Bearer {(self._settings.email_api_key or '').strip()}",
            "Content-Type": "application/json",
        }
        content = [{"type": "text/plain", "value": payload.plain_body}]
        if payload.html_body:
            content.append({"type": "text/html", "value": payload.html_body})
        to_entry: dict[str, str] = {"email": payload.recipient_email}
        if payload.recipient_name:
            to_entry["name"] = payload.recipient_name
        body: dict[str, Any] = {
            "personalizations": [{"to": [to_entry], "subject": payload.subject}],
            "from": {"email": self._sender_address, "name": self._sender_name},
            "content": content,
        }

        enforce_external_email_dispatch_guard(
            provider_name="sendgrid",
            settings=self._settings,
            http_client=self._http_client,
        )
        client_owned = self._http_client is None
        client = self._http_client or httpx.Client(timeout=15.0)
        try:
            resp = client.post(f"{self._base_url}/v3/mail/send", headers=headers, json=body)
            if resp.status_code in (200, 201, 202):
                msg_id = resp.headers.get("X-Message-Id") or resp.headers.get("x-message-id")
                return EmailSendResult(
                    accepted=True,
                    provider="sendgrid",
                    status="accepted",
                    message_id=msg_id,
                    http_status=resp.status_code,
                )
            if resp.status_code in (401, 403):
                return EmailSendResult(
                    accepted=False,
                    provider="sendgrid",
                    status="failed",
                    http_status=resp.status_code,
                    error_code="api_auth_failed",
                    error_detail="SendGrid API authentication failed. Verify EMAIL_API_KEY.",
                )
            return EmailSendResult(
                accepted=False,
                provider="sendgrid",
                status="failed",
                http_status=resp.status_code,
                error_code=f"sendgrid_http_{resp.status_code}",
                error_detail=_safe_api_error_message(
                    resp, "SendGrid rejected the email submission."
                ),
            )
        except httpx.TimeoutException:
            return EmailSendResult(
                accepted=False,
                provider="sendgrid",
                status="failed",
                error_code="provider_timeout",
                error_detail="SendGrid API timed out before accepting the email.",
            )
        except httpx.HTTPError as exc:
            return EmailSendResult(
                accepted=False,
                provider="sendgrid",
                status="failed",
                error_code="provider_network_error",
                error_detail=f"SendGrid API request failed ({type(exc).__name__}).",
            )
        finally:
            if client_owned:
                client.close()

    def verify_provider(self) -> EmailProviderVerification:
        if not self._is_configured():
            return EmailProviderVerification(
                provider="sendgrid",
                configured=False,
                sender_name=self._sender_name,
                sender_address=self._sender_address or None,
                connection_status="not_configured",
                detail="Configure EMAIL_API_KEY and a verified EMAIL_FROM_ADDRESS for SendGrid.",
            )
        return EmailProviderVerification(
            provider="sendgrid",
            configured=True,
            sender_name=self._sender_name,
            sender_address=self._sender_address,
            connection_status="configured",
            detail=f"SendGrid configured for sender {self._sender_address} ({self._base_url}).",
        )


def _safe_api_error_message(resp: httpx.Response, fallback: str) -> str:
    try:
        data = resp.json()
        if isinstance(data, dict):
            msg = data.get("message") or data.get("error")
            if isinstance(msg, str) and msg.strip():
                return msg.strip()[:300]
            errors = data.get("errors")
            if isinstance(errors, list) and errors and isinstance(errors[0], dict):
                first_msg = errors[0].get("message")
                if isinstance(first_msg, str) and first_msg.strip():
                    return first_msg.strip()[:300]
    except ValueError:
        logger.debug("email_provider_error_body_unparseable")
    return fallback


def resolve_branded_email_provider_name(settings: Settings) -> BrandedEmailProviderName:
    """Resolve the active transactional HTML email provider (no paid/M365 default)."""
    explicit = (settings.email_branded_provider or "auto").strip().lower()
    if explicit in ("none", "smtp", "resend", "brevo", "sendgrid"):
        return explicit  # type: ignore[return-value]

    primary = (settings.email_provider or "none").strip().lower()
    if primary in ("smtp", "resend", "brevo", "sendgrid"):
        return primary  # type: ignore[return-value]

    # Auto-detect only when explicitly configured via SMTP_HOST
    if (settings.smtp_host or "").strip() and is_valid_email_address(settings.email_from_address):
        return "smtp"
    return "none"


def create_email_provider(
    settings: Settings,
    *,
    http_client: httpx.Client | None = None,
    smtp_factory: Any | None = None,
) -> EmailProvider:
    """Instantiate the configured provider-independent transactional email provider."""
    provider_name = resolve_branded_email_provider_name(settings)
    if provider_name == "smtp":
        return SmtpEmailProvider(settings, smtp_factory=smtp_factory)
    if provider_name == "resend":
        return ResendEmailProvider(settings, http_client=http_client)
    if provider_name == "brevo":
        return BrevoEmailProvider(settings, http_client=http_client)
    if provider_name == "sendgrid":
        return SendGridEmailProvider(settings, http_client=http_client)
    return NullEmailProvider(settings)
