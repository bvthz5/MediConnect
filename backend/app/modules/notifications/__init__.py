"""MediConnect provider-independent notifications & branded HTML email module."""

from app.modules.notifications.email_provider import (
    BrandedEmailProviderName,
    EmailDeliveryStatusResult,
    EmailPayload,
    EmailProvider,
    EmailProviderVerification,
    EmailSendResult,
    NullEmailProvider,
    SmtpEmailProvider,
    create_email_provider,
    is_valid_email_address,
    resolve_branded_email_provider_name,
)
from app.modules.notifications.email_service import MediConnectEmailService
from app.modules.notifications.template_renderer import (
    SUPPORTED_TEMPLATE_METADATA,
    EmailTemplateKey,
    RenderedTemplateEmail,
    build_sample_template_context,
    render_email_template,
)

__all__ = [
    "SUPPORTED_TEMPLATE_METADATA",
    "BrandedEmailProviderName",
    "EmailDeliveryStatusResult",
    "EmailPayload",
    "EmailProvider",
    "EmailProviderVerification",
    "EmailSendResult",
    "EmailTemplateKey",
    "MediConnectEmailService",
    "NullEmailProvider",
    "RenderedTemplateEmail",
    "SmtpEmailProvider",
    "build_sample_template_context",
    "create_email_provider",
    "is_valid_email_address",
    "render_email_template",
    "resolve_branded_email_provider_name",
]
