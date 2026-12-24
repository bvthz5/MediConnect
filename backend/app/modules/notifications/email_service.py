"""High-level provider-independent MediConnect email service & preview/test facade."""

from __future__ import annotations

from typing import Any

from app.core.config import Settings, get_settings
from app.modules.notifications.email_provider import (
    EmailDeliveryStatusResult,
    EmailPayload,
    EmailProvider,
    EmailProviderVerification,
    EmailSendResult,
    create_email_provider,
    is_valid_email_address,
)
from app.modules.notifications.template_renderer import (
    SUPPORTED_TEMPLATE_METADATA,
    EmailTemplateKey,
    RenderedTemplateEmail,
    build_sample_template_context,
    render_email_template,
)


class MediConnectEmailService:
    """Orchestrates template rendering, provider verification, and transactional email sending."""

    def __init__(
        self,
        settings: Settings | None = None,
        *,
        provider: EmailProvider | None = None,
    ) -> None:
        self._settings = settings or get_settings()
        self._provider = provider or create_email_provider(self._settings)

    @property
    def provider_name(self) -> str:
        return self._provider.provider_name

    def verify_provider(self) -> EmailProviderVerification:
        return self._provider.verify_provider()

    def get_delivery_status(self, message_id: str) -> EmailDeliveryStatusResult:
        return self._provider.get_delivery_status(message_id)

    def send_email(
        self,
        *,
        recipient_email: str,
        subject: str,
        plain_body: str,
        html_body: str | None = None,
        recipient_name: str | None = None,
        idempotency_key: str | None = None,
    ) -> EmailSendResult:
        if not is_valid_email_address(recipient_email):
            return EmailSendResult(
                accepted=False,
                provider=self.provider_name,
                status="failed",
                error_code="invalid_recipient",
                error_detail="Recipient email address is invalid.",
            )
        return self._provider.send_email(
            EmailPayload(
                recipient_email=recipient_email,
                recipient_name=recipient_name,
                subject=subject,
                plain_body=plain_body,
                html_body=html_body,
                idempotency_key=idempotency_key,
            )
        )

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
        if not is_valid_email_address(recipient_email):
            return EmailSendResult(
                accepted=False,
                provider=self.provider_name,
                status="failed",
                error_code="invalid_recipient",
                error_detail="Recipient email address is invalid.",
            )
        return self._provider.send_html_email(
            recipient_email=recipient_email,
            recipient_name=recipient_name,
            subject=subject,
            html_body=html_body,
            plain_body=plain_body,
            idempotency_key=idempotency_key,
        )

    def send_template_email(
        self,
        *,
        template_key: EmailTemplateKey,
        recipient_email: str,
        context: dict[str, Any],
        recipient_name: str | None = None,
        idempotency_key: str | None = None,
    ) -> tuple[RenderedTemplateEmail, EmailSendResult]:
        merged_context = dict(context)
        merged_context.setdefault("brand_name", self._settings.email_from_name or "MediConnect")
        merged_context.setdefault(
            "support_address",
            (self._settings.email_support_address or "").strip() or "support@mediconnect.example",
        )
        merged_context.setdefault("recipient_email", recipient_email)
        if recipient_name:
            merged_context.setdefault("recipient_name", recipient_name)

        rendered = render_email_template(
            template_key,
            merged_context,
            is_sample_preview=False,
            allow_http_localhost=self._settings.environment in ("local", "development", "test"),
        )
        result = self.send_html_email(
            recipient_email=recipient_email,
            recipient_name=recipient_name or str(merged_context.get("recipient_name") or ""),
            subject=rendered.subject,
            html_body=rendered.html_body,
            plain_body=rendered.plain_body,
            idempotency_key=idempotency_key,
        )
        return rendered, result

    def preview_template(
        self,
        template_key: EmailTemplateKey,
        *,
        overrides: dict[str, Any] | None = None,
    ) -> RenderedTemplateEmail:
        """Render a safe administrator preview using sample values only (never sends emails)."""
        allow_localhost = self._settings.environment in ("local", "development", "test")
        sample = build_sample_template_context(
            template_key,
            portal_base_url=(
                (self._settings.email_template_base_url or "").strip()
                or "https://admin.mediconnect.example"
            ),
            support_address=(
                (self._settings.email_support_address or "").strip()
                or "support@mediconnect.example"
            ),
            allow_http_localhost=allow_localhost,
        )
        sample["brand_name"] = self._settings.email_from_name or "MediConnect"
        if overrides:
            for allowed in (
                "recipient_name",
                "hospital_name",
                "hospital_code",
                "role_name",
                "inviter_name",
            ):
                if overrides.get(allowed):
                    sample[allowed] = overrides[allowed]
        return render_email_template(
            template_key,
            sample,
            is_sample_preview=True,
            allow_http_localhost=allow_localhost,
        )

    def send_test_email(
        self,
        *,
        template_key: EmailTemplateKey,
        recipient_email: str,
        confirmed: bool,
        idempotency_key: str | None = None,
    ) -> tuple[RenderedTemplateEmail | None, EmailSendResult]:
        """Send a clearly marked sample test email only when explicitly confirmed by admin."""
        if not confirmed:
            return None, EmailSendResult(
                accepted=False,
                provider=self.provider_name,
                status="failed",
                error_code="confirmation_required",
                error_detail=(
                    "Explicit administrator confirmation is required before sending a test email."
                ),
            )
        if not is_valid_email_address(recipient_email):
            return None, EmailSendResult(
                accepted=False,
                provider=self.provider_name,
                status="failed",
                error_code="invalid_recipient",
                error_detail="Enter a valid recipient email address for the test email.",
            )

        rendered = self.preview_template(template_key)
        test_subject = rendered.subject.replace("[Preview]", "[MediConnect Test]")
        result = self.send_html_email(
            recipient_email=recipient_email.strip(),
            recipient_name="MediConnect Test Recipient",
            subject=test_subject,
            html_body=rendered.html_body,
            plain_body=rendered.plain_body,
            idempotency_key=idempotency_key,
        )
        return rendered, result

    @staticmethod
    def list_available_templates() -> list[dict[str, str]]:
        return [
            {
                "template_key": key,
                "label": meta["label"],
                "eyebrow": meta["eyebrow"],
            }
            for key, meta in SUPPORTED_TEMPLATE_METADATA.items()
        ]
