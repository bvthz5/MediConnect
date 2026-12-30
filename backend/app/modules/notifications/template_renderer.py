"""Responsive HTML & plain-text MediConnect email template renderer.

Security guarantees:
- Strictly HTML-escapes every dynamic value to prevent HTML/XSS injection.
- Enforces `https://` URLs on all CTA buttons (never invents an invitation redemption URL
  during real delivery; sample URLs are strictly limited to administrator preview mode).
- Displays expiry information only when a valid expiry timestamp is provided.
- Never renders access tokens, passwords, or secrets into templates.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from html import escape
from pathlib import Path
from typing import Any, Literal
from urllib.parse import urlparse

EmailTemplateKey = Literal[
    "hospital_admin_invitation",
    "hospital_admin_local_activation",
    "doctor_invitation",
    "doctor_local_activation",
    "password_reset",
    "password_changed",
    "patient_email_verification",
    "patient_password_reset",
    "patient_password_changed",
    "welcome",
    "invitation_reminder",
    "account_suspended",
    "account_activated",
    "invitation_revoked",
]

TEMPLATES_DIR = Path(__file__).resolve().parent / "templates"

SUPPORTED_TEMPLATE_METADATA: dict[EmailTemplateKey, dict[str, str]] = {
    "hospital_admin_invitation": {
        "label": "Hospital Administrator Invitation",
        "eyebrow": "Admin Onboarding",
        "file": "hospital_admin_invitation.html",
        "requires_cta_url": "true",
    },
    "hospital_admin_local_activation": {
        "label": "Hospital Administrator Account Activation",
        "eyebrow": "Admin Portal Activation",
        "file": "hospital_admin_local_activation.html",
        "requires_cta_url": "true",
    },
    "doctor_invitation": {
        "label": "Doctor Invitation",
        "eyebrow": "Clinical Onboarding",
        "file": "doctor_invitation.html",
        "requires_cta_url": "true",
    },
    "doctor_local_activation": {
        "label": "Doctor Account Activation",
        "eyebrow": "Doctor Portal Activation",
        "file": "doctor_local_activation.html",
        "requires_cta_url": "true",
    },
    "password_reset": {
        "label": "Doctor Password Reset",
        "eyebrow": "Account Security",
        "file": "password_reset.html",
        "requires_cta_url": "true",
    },
    "password_changed": {
        "label": "Doctor Password Changed",
        "eyebrow": "Security Notice",
        "file": "password_changed.html",
        "requires_cta_url": "false",
    },
    "patient_email_verification": {
        "label": "Patient Email Verification",
        "eyebrow": "Patient Onboarding",
        "file": "patient_email_verification.html",
        "requires_cta_url": "true",
    },
    "patient_password_reset": {
        "label": "Patient Password Reset",
        "eyebrow": "Account Security",
        "file": "patient_password_reset.html",
        "requires_cta_url": "true",
    },
    "patient_password_changed": {
        "label": "Patient Password Changed",
        "eyebrow": "Security Notice",
        "file": "patient_password_changed.html",
        "requires_cta_url": "false",
    },
    "invitation_reminder": {
        "label": "Invitation Reminder",
        "eyebrow": "Action Required",
        "file": "invitation_reminder.html",
        "requires_cta_url": "true",
    },
    "welcome": {
        "label": "Welcome & Access Active",
        "eyebrow": "Welcome",
        "file": "welcome.html",
        "requires_cta_url": "false",
    },
    "account_suspended": {
        "label": "Account Suspended",
        "eyebrow": "Access Governance",
        "file": "account_suspended.html",
        "requires_cta_url": "false",
    },
    "account_activated": {
        "label": "Account Activated",
        "eyebrow": "Access Restored",
        "file": "account_activated.html",
        "requires_cta_url": "false",
    },
    "invitation_revoked": {
        "label": "Invitation Revoked",
        "eyebrow": "Invitation Update",
        "file": "invitation_revoked.html",
        "requires_cta_url": "false",
    },
}


@dataclass(frozen=True, slots=True)
class RenderedTemplateEmail:
    """Rendered responsive HTML and plain-text email content."""

    template_key: EmailTemplateKey
    subject: str
    html_body: str
    plain_body: str
    is_sample_preview: bool = False


def _clean_text(value: Any, fallback: str = "") -> str:
    cleaned = " ".join(str(value or "").strip().split())
    return cleaned or fallback


def _validate_https_url(
    url: str | None,
    *,
    required: bool,
    allow_http_localhost: bool = False,
) -> str | None:
    cleaned = (url or "").strip()
    if not cleaned:
        if required:
            raise ValueError("A real https:// invitation or portal CTA URL is required.")
        return None
    parsed = urlparse(cleaned)
    scheme = parsed.scheme.lower()
    hostname = (parsed.hostname or "").lower()
    is_local_http = (
        allow_http_localhost
        and scheme == "http"
        and hostname in ("localhost", "127.0.0.1")
    )
    if (scheme != "https" and not is_local_http) or not parsed.netloc:
        raise ValueError("Email CTA URL must use a valid https:// address.")
    return cleaned


def _format_expiry(value: datetime | str | None) -> str | None:
    if value is None:
        return None
    if isinstance(value, str):
        stripped = value.strip()
        return stripped or None
    dt = value.astimezone(UTC) if value.tzinfo is not None else value.replace(tzinfo=UTC)
    return dt.strftime("%B %d, %Y at %H:%M UTC")


def _render_details_table(rows: list[tuple[str, str]]) -> tuple[str, str]:
    if not rows:
        return "", ""
    html_rows: list[str] = []
    plain_lines: list[str] = []
    for idx, (label, val) in enumerate(rows):
        border = "border-top:1px solid #E2E8F0;" if idx > 0 else ""
        html_rows.append(
            "<tr>"
            f'<td style="padding:9px 0;font-size:13px;color:#64748B;{border}">{escape(label)}</td>'
            f'<td align="right" style="padding:9px 0;font-size:13px;'
            f'font-weight:600;color:#0F172A;{border}">'
            f"{escape(val)}</td>"
            "</tr>"
        )
        plain_lines.append(f"{label}: {val}")
    table_html = (
        '<table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" '
        'style="margin:18px 0 0 0;background-color:#F8FAFC;'
        'border:1px solid #E2E8F0;border-radius:8px;">'
        '<tr><td style="padding:10px 18px;">'
        '<table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0">'
        + "".join(html_rows)
        + "</table></td></tr></table>"
    )
    return table_html, "\n".join(plain_lines)


def _render_cta_button(*, href: str, label: str) -> str:
    safe_href = escape(href, quote=True)
    safe_label = escape(label)
    return (
        '<table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" '
        'style="margin-top:24px;"><tr><td align="left">'
        "<!--[if mso]>"
        '<v:roundrect xmlns:v="urn:schemas-microsoft-com:vml" '
        'xmlns:w="urn:schemas-microsoft-com:office:word" '
        f'href="{safe_href}" style="height:44px;v-text-anchor:middle;width:248px;" '
        'arcsize="16%" strokecolor="#0F766E" fillcolor="#0F766E">'
        "<w:anchorlock/>"
        '<center style="color:#FFFFFF;font-family:\'Segoe UI\',Helvetica,Arial,sans-serif;'
        f'font-size:14px;font-weight:bold;">{safe_label}</center>'
        "</v:roundrect><![endif]-->"
        "<!--[if !mso]><!-->"
        '<table role="presentation" cellpadding="0" cellspacing="0" border="0"><tr>'
        '<td align="center" bgcolor="#0F766E" style="background-color:#0F766E;border-radius:8px;">'
        f'<a href="{safe_href}" target="_blank" rel="noopener noreferrer" '
        'style="display:inline-block;padding:12px 26px;font-size:14px;font-weight:600;'
        'line-height:1.2;color:#FFFFFF;text-decoration:none;border-radius:8px;">'
        f"{safe_label}</a></td></tr></table><!--<![endif]-->"
        "</td></tr></table>"
    )


def _render_fallback_link(href: str) -> str:
    safe_href = escape(href, quote=True)
    return (
        '<table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" '
        'style="margin-top:22px;border-top:1px solid #E2E8F0;"><tr>'
        '<td style="padding-top:14px;font-size:12px;line-height:1.55;color:#64748B;'
        'word-break:break-all;">'
        "If the button above does not open, copy and paste this secure link "
        "into your browser:<br />"
        f'<a href="{safe_href}" style="color:#0F766E;text-decoration:underline;">'
        f"{escape(href)}</a></td></tr></table>"
    )


def _load_template_file(filename: str) -> str:
    path = TEMPLATES_DIR / filename
    return path.read_text(encoding="utf-8")


def _substitute(template_html: str, replacements: dict[str, str]) -> str:
    output = template_html
    for key, val in replacements.items():
        output = output.replace(f"{{{{{key}}}}}", val)
    return output


def build_sample_template_context(
    template_key: EmailTemplateKey,
    *,
    portal_base_url: str = "https://admin.mediconnect.example",
    support_address: str = "support@mediconnect.example",
    allow_http_localhost: bool = False,
) -> dict[str, Any]:
    """Return safe, clearly labeled sample values for admin template preview only."""
    invite_keys = (
        "hospital_admin_invitation",
        "doctor_invitation",
        "doctor_local_activation",
        "password_reset",
        "patient_email_verification",
        "patient_password_reset",
        "invitation_reminder",
    )
    base_url = (
        _validate_https_url(
            portal_base_url,
            required=False,
            allow_http_localhost=allow_http_localhost,
        )
        or "https://admin.mediconnect.example"
    )
    sample_expiry = datetime.now(UTC) + timedelta(days=7)
    is_doctor = template_key in (
        "doctor_invitation",
        "doctor_local_activation",
        "password_reset",
        "password_changed",
    )
    return {
        "recipient_name": "Ananya Menon" if is_doctor else "Rohan Nair",
        "recipient_email": "sample.clinician@hospital.example",
        "hospital_name": "Apollo Medical Centre, Kottayam",
        "hospital_code": "MC_APOLLO_KTM",
        "role_name": "Doctor" if is_doctor else "HospitalAdmin",
        "inviter_name": "MediConnect Platform Administration",
        "cta_url": (
            "https://login.microsoftonline.com/redeem?sample=preview-only"
            if template_key in invite_keys
            else base_url
        ),
        "expires_at": sample_expiry if template_key in invite_keys else None,
        "reason": "Scheduled administrative access review (sample preview).",
        "support_address": support_address,
        "brand_name": "MediConnect",
    }


def render_email_template(
    template_key: EmailTemplateKey,
    context: dict[str, Any],
    *,
    is_sample_preview: bool = False,
    allow_http_localhost: bool = False,
) -> RenderedTemplateEmail:
    """Render a responsive MediConnect HTML + plain-text email from disk templates."""
    if template_key not in SUPPORTED_TEMPLATE_METADATA:
        raise ValueError(f"Unsupported MediConnect email template: {template_key!r}")

    meta = SUPPORTED_TEMPLATE_METADATA[template_key]
    requires_cta = meta["requires_cta_url"] == "true"

    brand_name = _clean_text(context.get("brand_name"), "MediConnect")
    recipient_name = _clean_text(context.get("recipient_name"), "Colleague")
    recipient_email = _clean_text(context.get("recipient_email"), "")
    hospital_name = _clean_text(context.get("hospital_name"), "Your Hospital")
    hospital_code = _clean_text(context.get("hospital_code"), "")
    role_name = _clean_text(
        context.get("role_name"),
        "Doctor" if template_key == "doctor_invitation" else "HospitalAdmin",
    )
    inviter_name = _clean_text(context.get("inviter_name"), f"{brand_name} Administration")
    support_address = _clean_text(context.get("support_address"), "support@mediconnect.example")
    reason = _clean_text(context.get("reason"), "")
    expiry_str = _format_expiry(context.get("expires_at"))

    cta_url = _validate_https_url(
        str(context.get("cta_url") or context.get("redeem_url") or ""),
        required=requires_cta,
        allow_http_localhost=allow_http_localhost,
    )

    subject_map: dict[EmailTemplateKey, tuple[str, str, str, str]] = {
        "hospital_admin_invitation": (
            f"Invitation to administer {hospital_name} on {brand_name}",
            f"Invitation to administer {hospital_name}",
            f"Accept your Microsoft Entra ID invitation for {hospital_name} on {brand_name}.",
            "Accept Invitation & Sign In",
        ),
        "hospital_admin_local_activation": (
            f"Activate your {brand_name} Hospital Administrator account for {hospital_name}",
            f"Activate your {brand_name} Admin account",
            f"Complete your Hospital Administrator account setup for {hospital_name}.",
            "Activate Account & Set Password",
        ),
        "doctor_invitation": (
            f"Invitation to join {hospital_name} as Doctor on {brand_name}",
            f"Invitation to join {hospital_name}",
            f"Accept your Microsoft Entra ID clinical invitation for {hospital_name}.",
            "Accept Clinical Invitation",
        ),
        "doctor_local_activation": (
            f"Activate your {brand_name} Doctor Portal account for {hospital_name}",
            f"Activate your {brand_name} Doctor account",
            f"Complete your account setup and create your password for {hospital_name}.",
            "Activate Account & Set Password",
        ),
        "password_reset": (
            f"Reset your {brand_name} Doctor Portal password",
            "Reset your Doctor Portal password",
            f"Use this single-use link to reset your {brand_name} Doctor Portal password.",
            "Reset Password",
        ),
        "password_changed": (
            f"Your {brand_name} Doctor Portal password was updated",
            "Password updated",
            f"Your {brand_name} Doctor Portal password has been changed.",
            "",
        ),
        "patient_email_verification": (
            f"Verify your {brand_name} account",
            f"Verify your {brand_name} email address",
            f"Verify your email address to activate your {brand_name} patient account.",
            "Verify Email Address",
        ),
        "patient_password_reset": (
            f"Reset your {brand_name} Patient Portal password",
            "Reset your Patient Portal password",
            f"Use this single-use link to reset your {brand_name} Patient Portal password.",
            "Reset Password",
        ),
        "patient_password_changed": (
            f"Your {brand_name} Patient Portal password was updated",
            "Password updated",
            f"Your {brand_name} Patient Portal password has been changed.",
            "",
        ),
        "invitation_reminder": (
            f"Reminder: Complete your {hospital_name} invitation on {brand_name}",
            f"Reminder: Pending invitation for {hospital_name}",
            f"Your {brand_name} invitation for {hospital_name} is awaiting redemption.",
            "Redeem Invitation Now",
        ),
        "welcome": (
            f"Welcome to {brand_name} — {hospital_name} access is active",
            f"Welcome to {brand_name}",
            f"Your {role_name} access for {hospital_name} is now active.",
            f"Open {brand_name} Portal",
        ),
        "account_suspended": (
            f"{brand_name} access suspended for {hospital_name}",
            "Account access temporarily suspended",
            f"Your {brand_name} access for {hospital_name} has been suspended.",
            "",
        ),
        "account_activated": (
            f"{brand_name} access activated for {hospital_name}",
            "Your MediConnect access is active",
            f"Your {brand_name} access for {hospital_name} has been activated.",
            f"Sign In to {brand_name}",
        ),
        "invitation_revoked": (
            f"{brand_name} invitation revoked for {hospital_name}",
            "Pending invitation revoked",
            f"Your pending {brand_name} invitation for {hospital_name} was revoked.",
            "",
        ),
    }

    subject, heading, preheader, cta_label = subject_map[template_key]
    if is_sample_preview:
        subject = f"[Preview] {subject}"

    is_local_auth_template = template_key in (
        "doctor_local_activation",
        "password_reset",
        "password_changed",
        "patient_email_verification",
        "patient_password_reset",
        "patient_password_changed",
    )
    is_patient_template = template_key in (
        "patient_email_verification",
        "patient_password_reset",
        "patient_password_changed",
    )
    detail_rows: list[tuple[str, str]] = []
    if template_key not in (
        "password_reset",
        "password_changed",
        "patient_email_verification",
        "patient_password_reset",
        "patient_password_changed",
    ):
        detail_rows.append(("Hospital", hospital_name))
        if hospital_code:
            detail_rows.append(("Hospital Code", hospital_code))
        detail_rows.append(("Assigned Role", role_name))
    elif is_patient_template:
        detail_rows.append(("Account Type", "MediConnect Patient"))
    if recipient_email:
        detail_rows.append(("Account Email", recipient_email))
    if template_key not in (
        "password_reset",
        "password_changed",
        "patient_email_verification",
        "patient_password_reset",
        "patient_password_changed",
    ):
        detail_rows.append(("Invited By", inviter_name))
    detail_rows.append(
        (
            "Authentication",
            (
                "MediConnect Doctor Portal (Email & Password)"
                if is_local_auth_template
                else "Microsoft Entra ID (MFA required)"
            ),
        )
    )
    if expiry_str:
        detail_rows.append(
            (
                "Link Expires" if template_key == "password_reset" else "Invitation Expires",
                expiry_str,
            )
        )
    if reason and template_key in ("account_suspended", "invitation_revoked"):
        detail_rows.append(("Note", reason))

    details_table_html, details_plain = _render_details_table(detail_rows)
    cta_button_html = (
        _render_cta_button(href=cta_url, label=cta_label) if (cta_url and cta_label) else ""
    )
    fallback_link_html = _render_fallback_link(cta_url) if (cta_url and cta_label) else ""

    inner_template = _load_template_file(meta["file"])
    content_html = _substitute(
        inner_template,
        {
            "brand_name": escape(brand_name),
            "recipient_name": escape(recipient_name),
            "hospital_name": escape(hospital_name),
            "hospital_code": escape(hospital_code),
            "role_name": escape(role_name),
            "inviter_name": escape(inviter_name),
            "details_table_html": details_table_html,
            "cta_button_html": cta_button_html,
            "fallback_link_html": fallback_link_html,
        },
    )

    base_template = _load_template_file("base.html")
    full_html = _substitute(
        base_template,
        {
            "brand_name": escape(brand_name),
            "eyebrow": escape(meta["eyebrow"]),
            "heading": escape(heading),
            "preheader": escape(preheader),
            "content_html": content_html,
            "support_address": escape(support_address),
        },
    )

    greeting = (
        f"Hello Dr. {recipient_name},"
        if template_key == "doctor_invitation"
        else f"Hello {recipient_name},"
    )
    cta_plain = f"\n{cta_label}:\n{cta_url}\n" if (cta_url and cta_label) else ""
    plain_body = (
        f"{brand_name} — {heading}\n"
        f"{'-' * 48}\n\n"
        f"{greeting}\n\n"
        f"{preheader}\n\n"
        f"{details_plain}\n"
        f"{cta_plain}\n"
        f"Security Notice: {brand_name} authenticates workforce accounts exclusively via "
        f"Microsoft Entra ID with MFA and never sends passwords by email.\n"
        f"Support: {support_address}\n"
    )

    return RenderedTemplateEmail(
        template_key=template_key,
        subject=subject,
        html_body=full_html,
        plain_body=plain_body,
        is_sample_preview=is_sample_preview,
    )
