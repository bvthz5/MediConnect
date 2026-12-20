# ruff: noqa: E501
"""Enterprise-grade MediConnect email templates (HTML + plain text + Graph B2B copy).

All dynamic inputs are strictly HTML-escaped to prevent injection, and CTA URLs are
validated to require HTTPS before rendering. Layouts use email-client-safe tables and
inline CSS verified for Gmail, Outlook, and Apple Mail.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime
from html import escape
from urllib.parse import urlparse

_GRAPH_CUSTOM_MESSAGE_MAX_CHARS = 250


@dataclass(frozen=True, slots=True)
class RenderedEmail:
    """Rendered multi-part email content (subject, plain text, and branded HTML)."""

    subject: str
    plain_body: str
    html_body: str


def _clean_inline(value: str) -> str:
    return " ".join((value or "").strip().split())


def _safe_https_url(url: str) -> str:
    cleaned = (url or "").strip()
    parsed = urlparse(cleaned)
    if parsed.scheme.lower() != "https" or not parsed.netloc:
        raise ValueError("Invitation email CTA URL must be a valid https:// URL.")
    return cleaned


def _format_utc_datetime(value: datetime | None) -> str | None:
    if value is None:
        return None
    dt = value.astimezone(UTC) if value.tzinfo is not None else value.replace(tzinfo=UTC)
    return dt.strftime("%B %d, %Y at %H:%M UTC")


def render_graph_b2b_custom_message(
    *,
    display_name: str,
    hospital_name: str,
    hospital_code: str,
    from_name: str = "MediConnect",
    role_label: str = "HospitalAdmin",
) -> str:
    """Render a crisp, executive plain-text message for Microsoft Graph B2B invitations.

    Microsoft Graph strips HTML in `invitedUserMessageInfo.customizedMessageBody` and
    enforces a strict character limit (~250 characters). This formatter guarantees a
    polished, authoritative healthcare tone within that ceiling.
    """
    recipient = _clean_inline(display_name) or "User"
    hospital = _clean_inline(hospital_name)
    code = _clean_inline(hospital_code)
    brand = _clean_inline(from_name) or "MediConnect"
    role = _clean_inline(role_label) or "HospitalAdmin"

    candidates = [
        (
            f"Hello {recipient}, you have been invited to join {brand} as {role} "
            f"for {hospital} ({code}). Sign in securely with Microsoft Entra ID and MFA "
            f"— no {brand} password is ever issued."
        ),
        (
            f"Hello {recipient}, you are invited to {brand} as {role} for "
            f"{hospital} ({code}). Sign in via Microsoft Entra ID with MFA; no password "
            "is issued."
        ),
        (
            f"You are invited to {brand} as {role} for {hospital[:55]} ({code}). "
            "Sign in with Microsoft Entra ID and MFA; no password is issued."
        ),
    ]
    for candidate in candidates:
        if len(candidate) <= _GRAPH_CUSTOM_MESSAGE_MAX_CHARS:
            return candidate
    return candidates[-1][: _GRAPH_CUSTOM_MESSAGE_MAX_CHARS - 1].rstrip() + "."


def _render_mediconnect_email_shell(
    *,
    preheader: str,
    header_badge: str,
    eyebrow: str,
    heading: str,
    body_html: str,
    brand_name: str = "MediConnect",
    footer_note: str = (
        "This is an automated security notification from MediConnect Platform Administration. "
        "Please do not reply directly to this message."
    ),
) -> str:
    """Wrap email content in MediConnect's deep-navy & clinical-teal HTML shell."""
    safe_preheader = escape(preheader)
    safe_badge = escape(header_badge)
    safe_eyebrow = escape(eyebrow)
    safe_heading = escape(heading)
    safe_brand = escape(brand_name)
    safe_footer = escape(footer_note)

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <meta name="color-scheme" content="light" />
  <meta name="supported-color-schemes" content="light" />
  <title>{safe_heading}</title>
</head>
<body style="margin:0;padding:0;background-color:#F4F7FB;font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,Helvetica,Arial,sans-serif;color:#0F172A;-webkit-font-smoothing:antialiased;">
  <div style="display:none;max-height:0;overflow:hidden;opacity:0;mso-hide:all;">
    {safe_preheader}
  </div>
  <table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" style="background-color:#F4F7FB;padding:32px 16px;">
    <tr>
      <td align="center">
        <table role="presentation" width="600" cellpadding="0" cellspacing="0" border="0" style="width:100%;max-width:600px;background-color:#FFFFFF;border:1px solid #E2E8F0;border-radius:12px;overflow:hidden;box-shadow:0 8px 24px rgba(8,15,35,0.06);">
          <!-- Deep Navy Healthcare Brand Header -->
          <tr>
            <td style="background-color:#080F23;padding:24px 32px;border-bottom:3px solid #14B8A6;">
              <table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0">
                <tr>
                  <td valign="middle">
                    <table role="presentation" cellpadding="0" cellspacing="0" border="0">
                      <tr>
                        <td width="38" height="38" align="center" valign="middle" style="width:38px;height:38px;background-color:#0F1D3D;border:1px solid #2DD4BF;border-radius:9px;color:#2DD4BF;font-size:20px;font-weight:700;line-height:38px;">
                          +
                        </td>
                        <td style="padding-left:12px;">
                          <div style="font-size:17px;font-weight:700;color:#FFFFFF;letter-spacing:-0.01em;line-height:1.2;">
                            {safe_brand}
                          </div>
                          <div style="font-size:11px;font-weight:500;color:#94A3B8;letter-spacing:0.06em;text-transform:uppercase;margin-top:2px;">
                            Hospital Operations &amp; Governance
                          </div>
                        </td>
                      </tr>
                    </table>
                  </td>
                  <td align="right" valign="middle">
                    <span style="display:inline-block;background-color:#0F2438;border:1px solid #1E4E68;border-radius:999px;padding:5px 11px;font-size:10px;font-weight:700;letter-spacing:0.08em;text-transform:uppercase;color:#5EEAD4;">
                      {safe_badge}
                    </span>
                  </td>
                </tr>
              </table>
            </td>
          </tr>

          <!-- Main Content -->
          <tr>
            <td style="padding:32px 32px 28px 32px;">
              <div style="font-size:11px;font-weight:700;letter-spacing:0.12em;text-transform:uppercase;color:#0F766E;">
                {safe_eyebrow}
              </div>
              <h1 style="margin:8px 0 0 0;font-size:22px;font-weight:700;line-height:1.3;letter-spacing:-0.015em;color:#080F23;">
                {safe_heading}
              </h1>
              {body_html}
            </td>
          </tr>

          <!-- Enterprise Footer -->
          <tr>
            <td style="background-color:#F8FAFC;border-top:1px solid #E2E8F0;padding:18px 32px;">
              <div style="font-size:11px;line-height:1.6;color:#64748B;">
                {safe_footer}
              </div>
              <div style="margin-top:6px;font-size:11px;color:#94A3B8;">
                &copy; 2026 {safe_brand} &middot; Secure Hospital Administration Platform
              </div>
            </td>
          </tr>
        </table>
      </td>
    </tr>
  </table>
</body>
</html>"""


def render_hospital_admin_invitation_email(
    *,
    display_name: str,
    invited_email: str,
    hospital_name: str,
    hospital_code: str,
    redeem_url: str,
    expires_at: datetime | None = None,
    from_name: str = "MediConnect",
) -> RenderedEmail:
    """Render MediConnect's branded HTML + plain-text HospitalAdmin invitation email."""
    safe_cta_url = _safe_https_url(redeem_url)
    recipient = _clean_inline(display_name) or "Hospital Administrator"
    email_clean = _clean_inline(invited_email)
    hospital = _clean_inline(hospital_name)
    code = _clean_inline(hospital_code)
    brand = _clean_inline(from_name) or "MediConnect"
    expiry_str = _format_utc_datetime(expires_at)

    subject = f"Invitation to administer {hospital} on {brand}"
    preheader = (
        f"Accept your Microsoft Entra ID invitation to manage {hospital} ({code}) "
        f"as HospitalAdmin on {brand}."
    )

    expiry_row_html = ""
    if expiry_str:
        expiry_row_html = f"""
                <tr>
                  <td style="padding:9px 0;font-size:12px;color:#64748B;border-top:1px solid #E2E8F0;">Invitation Expires</td>
                  <td align="right" style="padding:9px 0;font-size:13px;font-weight:600;color:#0F172A;border-top:1px solid #E2E8F0;">{escape(expiry_str)}</td>
                </tr>"""

    body_html = f"""
              <p style="margin:14px 0 0 0;font-size:14px;line-height:1.65;color:#475569;">
                Hello <strong style="color:#0F172A;">{escape(recipient)}</strong>,
              </p>
              <p style="margin:10px 0 0 0;font-size:14px;line-height:1.65;color:#475569;">
                You have been invited by {escape(brand)} Platform Administration to serve as a
                <strong style="color:#0F172A;">Hospital Administrator</strong> for
                <strong style="color:#0F172A;">{escape(hospital)}</strong>. Your access is
                strictly scoped to this hospital tenant and activates automatically once your
                Microsoft Entra ID identity and multi-factor authentication (MFA) are verified.
              </p>

              <!-- Structured Access Summary -->
              <table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" style="margin-top:22px;background-color:#F8FAFC;border:1px solid #E2E8F0;border-radius:10px;">
                <tr>
                  <td style="padding:14px 18px;">
                    <table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0">
                      <tr>
                        <td style="padding:7px 0;font-size:12px;color:#64748B;">Hospital</td>
                        <td align="right" style="padding:7px 0;font-size:13px;font-weight:600;color:#0F172A;">{escape(hospital)}</td>
                      </tr>
                      <tr>
                        <td style="padding:9px 0;font-size:12px;color:#64748B;border-top:1px solid #E2E8F0;">Hospital Code</td>
                        <td align="right" style="padding:9px 0;border-top:1px solid #E2E8F0;">
                          <span style="display:inline-block;background-color:#EFF6FF;border:1px solid #BFDBFE;border-radius:5px;padding:2px 8px;font-family:Consolas,Monaco,'Courier New',monospace;font-size:12px;font-weight:600;color:#1E3A8A;">
                            {escape(code)}
                          </span>
                        </td>
                      </tr>
                      <tr>
                        <td style="padding:9px 0;font-size:12px;color:#64748B;border-top:1px solid #E2E8F0;">Assigned Role</td>
                        <td align="right" style="padding:9px 0;border-top:1px solid #E2E8F0;">
                          <span style="display:inline-block;background-color:#F0FDFA;border:1px solid #99F6E4;border-radius:5px;padding:2px 8px;font-size:12px;font-weight:700;color:#0F766E;">
                            HospitalAdmin (Fixed)
                          </span>
                        </td>
                      </tr>
                      <tr>
                        <td style="padding:9px 0;font-size:12px;color:#64748B;border-top:1px solid #E2E8F0;">Invited Email</td>
                        <td align="right" style="padding:9px 0;font-size:13px;font-weight:500;color:#0F172A;border-top:1px solid #E2E8F0;">{escape(email_clean)}</td>
                      </tr>
                      <tr>
                        <td style="padding:9px 0;font-size:12px;color:#64748B;border-top:1px solid #E2E8F0;">Authentication</td>
                        <td align="right" style="padding:9px 0;font-size:13px;font-weight:600;color:#0F766E;border-top:1px solid #E2E8F0;">Microsoft Entra ID (MFA Required)</td>
                      </tr>{expiry_row_html}
                    </table>
                  </td>
                </tr>
              </table>

              <!-- Primary CTA -->
              <table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" style="margin-top:26px;">
                <tr>
                  <td align="center">
                    <a href="{escape(safe_cta_url, quote=True)}" target="_blank" rel="noopener noreferrer" style="display:inline-block;background-color:#080F23;color:#FFFFFF;font-size:14px;font-weight:600;text-decoration:none;padding:13px 28px;border-radius:8px;letter-spacing:0.01em;">
                      Accept Invitation &amp; Sign In &rarr;
                    </a>
                  </td>
                </tr>
              </table>

              <!-- Onboarding Steps -->
              <table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" style="margin-top:24px;border-top:1px solid #E2E8F0;padding-top:18px;">
                <tr>
                  <td style="font-size:12px;font-weight:700;text-transform:uppercase;letter-spacing:0.08em;color:#334155;padding-bottom:8px;">
                    What Happens Next
                  </td>
                </tr>
                <tr>
                  <td style="font-size:13px;line-height:1.65;color:#475569;">
                    <strong style="color:#0F172A;">1. Accept in Microsoft Entra ID:</strong> Click the button above to redeem your guest invitation.<br />
                    <strong style="color:#0F172A;">2. Verify MFA:</strong> Complete multi-factor authentication as required for all healthcare administrators.<br />
                    <strong style="color:#0F172A;">3. Automatic Activation:</strong> Sign in to {escape(brand)} Admin Portal — your verified Entra Object ID activates your hospital workspace automatically.
                  </td>
                </tr>
              </table>

              <!-- Zero-Password Security Callout -->
              <table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" style="margin-top:22px;background-color:#F0FDFA;border:1px solid #99F6E4;border-left:4px solid #0D9488;border-radius:6px;">
                <tr>
                  <td style="padding:12px 14px;font-size:12px;line-height:1.6;color:#134E4A;">
                    <strong>Security Notice:</strong> Authentication is managed exclusively by Microsoft Entra ID. {escape(brand)} never generates, stores, or emails passwords. Only accept this invitation if you recognize this hospital and were expecting access.
                  </td>
                </tr>
              </table>

              <!-- Fallback URL -->
              <p style="margin:18px 0 0 0;font-size:11px;line-height:1.5;color:#64748B;word-break:break-all;">
                If the button above does not open, copy and paste this secure Microsoft Entra link into your browser:<br />
                <a href="{escape(safe_cta_url, quote=True)}" style="color:#0F766E;text-decoration:underline;">{escape(safe_cta_url)}</a>
              </p>"""

    html_body = _render_mediconnect_email_shell(
        preheader=preheader,
        header_badge="Official Invitation",
        eyebrow="Hospital Administrator Onboarding",
        heading=f"Welcome to {brand}",
        body_html=body_html,
        brand_name=brand,
    )

    expiry_line = f"Invitation Expires: {expiry_str}\n" if expiry_str else ""
    plain_body = (
        f"{brand} — Hospital Operations & Governance\n"
        f"{'=' * 46}\n\n"
        f"Hello {recipient},\n\n"
        f"You have been invited by {brand} Platform Administration to serve as a "
        f"Hospital Administrator (HospitalAdmin) for {hospital} ({code}).\n\n"
        f"Access Summary\n"
        f"--------------\n"
        f"Hospital: {hospital}\n"
        f"Hospital Code: {code}\n"
        f"Assigned Role: HospitalAdmin (Fixed)\n"
        f"Invited Email: {email_clean}\n"
        f"Authentication: Microsoft Entra ID (MFA Required)\n"
        f"{expiry_line}\n"
        f"Accept Invitation:\n"
        f"{safe_cta_url}\n\n"
        f"What Happens Next:\n"
        f"1. Open the link above and redeem your invitation with Microsoft Entra ID.\n"
        f"2. Complete multi-factor authentication (MFA).\n"
        f"3. Sign in to the {brand} Admin Portal — your HospitalAdmin workspace activates "
        f"automatically after Entra Object ID verification.\n\n"
        f"Security Notice: Authentication is handled exclusively by Microsoft Entra ID. "
        f"{brand} never generates or emails passwords.\n"
    )

    return RenderedEmail(subject=subject, plain_body=plain_body, html_body=html_body)


def render_transactional_notification_email(
    *,
    subject: str,
    eyebrow: str,
    heading: str,
    recipient_name: str,
    summary_lines: list[str],
    details: list[tuple[str, str]] | None = None,
    cta_label: str | None = None,
    cta_url: str | None = None,
    brand_name: str = "MediConnect",
) -> RenderedEmail:
    """Reusable branded HTML + plain-text template for future MediConnect notifications."""
    recipient = _clean_inline(recipient_name) or "User"
    brand = _clean_inline(brand_name) or "MediConnect"

    paragraphs_html = "".join(
        f'<p style="margin:10px 0 0 0;font-size:14px;line-height:1.65;color:#475569;">'
        f"{escape(line)}</p>"
        for line in summary_lines
    )

    details_html = ""
    details_plain = ""
    if details:
        rows = []
        for idx, (label, val) in enumerate(details):
            border = "border-top:1px solid #E2E8F0;" if idx > 0 else ""
            rows.append(
                f"<tr>"
                f'<td style="padding:8px 0;font-size:12px;color:#64748B;{border}">{escape(label)}</td>'
                f'<td align="right" style="padding:8px 0;font-size:13px;font-weight:600;color:#0F172A;{border}">{escape(val)}</td>'
                f"</tr>"
            )
            details_plain += f"{label}: {val}\n"
        details_html = (
            '<table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" '
            'style="margin-top:18px;background-color:#F8FAFC;border:1px solid #E2E8F0;border-radius:10px;">'
            f'<tr><td style="padding:12px 16px;"><table role="presentation" width="100%" '
            f'cellpadding="0" cellspacing="0" border="0">{"".join(rows)}</table></td></tr></table>'
        )

    cta_html = ""
    cta_plain = ""
    if cta_label and cta_url:
        safe_url = _safe_https_url(cta_url)
        cta_html = (
            '<table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" '
            'style="margin-top:22px;"><tr><td align="center">'
            f'<a href="{escape(safe_url, quote=True)}" target="_blank" rel="noopener noreferrer" '
            'style="display:inline-block;background-color:#080F23;color:#FFFFFF;font-size:14px;'
            'font-weight:600;text-decoration:none;padding:12px 24px;border-radius:8px;">'
            f"{escape(cta_label)}</a></td></tr></table>"
        )
        cta_plain = f"\n{cta_label}: {safe_url}\n"

    body_html = (
        f'<p style="margin:14px 0 0 0;font-size:14px;line-height:1.65;color:#475569;">'
        f'Hello <strong style="color:#0F172A;">{escape(recipient)}</strong>,</p>'
        f"{paragraphs_html}{details_html}{cta_html}"
    )

    html_body = _render_mediconnect_email_shell(
        preheader=summary_lines[0] if summary_lines else subject,
        header_badge="Notification",
        eyebrow=eyebrow,
        heading=heading,
        body_html=body_html,
        brand_name=brand,
    )
    plain_body = (
        f"{brand} — {heading}\n\n"
        f"Hello {recipient},\n\n"
        + "\n\n".join(summary_lines)
        + (f"\n\n{details_plain}" if details_plain else "")
        + cta_plain
    )
    return RenderedEmail(subject=subject, plain_body=plain_body, html_body=html_body)
