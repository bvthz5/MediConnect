# ruff: noqa: E501
"""Enterprise-grade MediConnect email templates (HTML + plain text + Graph B2B copy).

All dynamic inputs are strictly HTML-escaped to prevent injection, and CTA URLs are
validated to require HTTPS before rendering. Layouts follow an understated enterprise
transactional design with email-client-safe tables, Outlook VML bulletproof buttons,
and inline CSS verified for Gmail, Outlook, and Apple Mail.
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


def _render_bulletproof_cta_button(
    *,
    href: str,
    label: str,
    background_color: str = "#080F23",
    text_color: str = "#FFFFFF",
    width_px: int = 232,
    height_px: int = 44,
) -> str:
    """Render a crisp, understated cross-client CTA button with Outlook VML fallback."""
    safe_href = escape(href, quote=True)
    safe_label = escape(label)
    safe_bg = escape(background_color, quote=True)
    safe_fg = escape(text_color, quote=True)

    return f"""
              <table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" style="margin-top:24px;">
                <tr>
                  <td align="left">
                    <!--[if mso]>
                    <v:roundrect xmlns:v="urn:schemas-microsoft-com:vml" xmlns:w="urn:schemas-microsoft-com:office:word"
                      href="{safe_href}" style="height:{height_px}px;v-text-anchor:middle;width:{width_px}px;"
                      arcsize="14%" strokecolor="{safe_bg}" fillcolor="{safe_bg}">
                      <w:anchorlock/>
                      <center style="color:{safe_fg};font-family:'Segoe UI',Helvetica,Arial,sans-serif;font-size:14px;font-weight:bold;">
                        {safe_label}
                      </center>
                    </v:roundrect>
                    <![endif]-->
                    <!--[if !mso]><!-->
                    <table role="presentation" cellpadding="0" cellspacing="0" border="0">
                      <tr>
                        <td align="center" bgcolor="{safe_bg}" style="background-color:{safe_bg};border-radius:6px;">
                          <a href="{safe_href}" target="_blank" rel="noopener noreferrer" style="display:inline-block;padding:12px 24px;font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,Helvetica,Arial,sans-serif;font-size:14px;font-weight:600;line-height:1.2;color:{safe_fg};text-decoration:none;border-radius:6px;">
                            {safe_label}
                          </a>
                        </td>
                      </tr>
                    </table>
                    <!--<![endif]-->
                  </td>
                </tr>
              </table>"""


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
    header_context: str,
    heading: str,
    body_html: str,
    brand_name: str = "MediConnect",
    footer_note: str = (
        "This is an automated message from MediConnect. Please do not reply to this email. "
        "If you were not expecting this message, you may safely ignore it."
    ),
) -> str:
    """Wrap email content in MediConnect's restrained, high-trust enterprise HTML shell."""
    safe_preheader = escape(preheader)
    safe_context = escape(header_context)
    safe_heading = escape(heading)
    safe_brand = escape(brand_name)
    safe_footer = escape(footer_note)
    preheader_spacer = "&zwnj;&nbsp;" * 36

    return f"""<!DOCTYPE html>
<html lang="en" xmlns="http://www.w3.org/1999/xhtml" xmlns:v="urn:schemas-microsoft-com:vml" xmlns:o="urn:schemas-microsoft-com:office:office">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <meta http-equiv="X-UA-Compatible" content="IE=edge" />
  <meta name="x-apple-disable-message-reformatting" />
  <meta name="color-scheme" content="light" />
  <meta name="supported-color-schemes" content="light" />
  <title>{safe_heading}</title>
  <!--[if mso]>
  <noscript>
    <xml>
      <o:OfficeDocumentSettings>
        <o:PixelsPerInch>96</o:PixelsPerInch>
      </o:OfficeDocumentSettings>
    </xml>
  </noscript>
  <![endif]-->
</head>
<body style="margin:0;padding:0;background-color:#F6F8FA;font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,Helvetica,Arial,sans-serif;color:#1E293B;-webkit-font-smoothing:antialiased;-webkit-text-size-adjust:100%;-ms-text-size-adjust:100%;">
  <div style="display:none;max-height:0;overflow:hidden;opacity:0;mso-hide:all;font-size:1px;line-height:1px;color:#F6F8FA;">
    {safe_preheader}{preheader_spacer}
  </div>
  <table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" bgcolor="#F6F8FA" style="background-color:#F6F8FA;padding:40px 16px;">
    <tr>
      <td align="center">
        <table role="presentation" width="560" cellpadding="0" cellspacing="0" border="0" style="width:100%;max-width:560px;background-color:#FFFFFF;border:1px solid #E2E8F0;border-top:3px solid #0F766E;border-radius:8px;overflow:hidden;">
          <!-- Minimal Brand Header -->
          <tr>
            <td style="padding:24px 32px 20px 32px;border-bottom:1px solid #F1F5F9;">
              <table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0">
                <tr>
                  <td valign="middle">
                    <table role="presentation" cellpadding="0" cellspacing="0" border="0">
                      <tr>
                        <td width="28" height="28" align="center" valign="middle" bgcolor="#080F23" style="width:28px;height:28px;background-color:#080F23;border-radius:6px;color:#FFFFFF;font-size:16px;font-weight:700;line-height:28px;font-family:Helvetica,Arial,sans-serif;">
                          +
                        </td>
                        <td style="padding-left:10px;font-size:16px;font-weight:700;color:#080F23;letter-spacing:-0.015em;">
                          {safe_brand}
                        </td>
                      </tr>
                    </table>
                  </td>
                  <td align="right" valign="middle" style="font-size:12px;font-weight:500;color:#64748B;">
                    {safe_context}
                  </td>
                </tr>
              </table>
            </td>
          </tr>

          <!-- Main Content -->
          <tr>
            <td style="padding:28px 32px 32px 32px;background-color:#FFFFFF;">
              <h1 style="margin:0;font-size:20px;font-weight:600;line-height:1.35;letter-spacing:-0.015em;color:#080F23;">
                {safe_heading}
              </h1>
              {body_html}
            </td>
          </tr>
        </table>

        <!-- Quiet Outside Footer -->
        <table role="presentation" width="560" cellpadding="0" cellspacing="0" border="0" style="width:100%;max-width:560px;margin-top:20px;">
          <tr>
            <td style="padding:0 8px;font-size:12px;line-height:1.6;color:#64748B;">
              {safe_footer}
            </td>
          </tr>
          <tr>
            <td style="padding:8px 8px 0 8px;font-size:12px;color:#94A3B8;">
              &copy; 2026 {safe_brand} &middot; Protected by Microsoft Entra ID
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
    role_label: str = "HospitalAdmin",
) -> RenderedEmail:
    """Render MediConnect's clean, standard enterprise Entra B2B invitation email."""
    safe_cta_url = _safe_https_url(redeem_url)
    cleaned_role = _clean_inline(role_label) or "HospitalAdmin"
    is_hospital_admin = cleaned_role.lower() == "hospitaladmin"

    recipient = _clean_inline(display_name) or (
        "Hospital Administrator" if is_hospital_admin else "Clinician"
    )
    email_clean = _clean_inline(invited_email)
    hospital = _clean_inline(hospital_name)
    code = _clean_inline(hospital_code)
    brand = _clean_inline(from_name) or "MediConnect"
    expiry_str = _format_utc_datetime(expires_at)

    if is_hospital_admin:
        subject = f"Invitation to administer {hospital} on {brand}"
        preheader = (
            f"Accept your Microsoft Entra ID invitation to manage {hospital} ({code}) "
            f"as HospitalAdmin on {brand}."
        )
        header_context = "Admin Portal"
        heading = f"Invitation to administer {hospital}"
        role_display = "HospitalAdmin (Fixed)"
        intro_html = (
            f"{escape(brand)} Platform Administration has invited you to serve as a "
            f"<strong style=\"color:#080F23;\">Hospital Administrator</strong> for "
            f"<strong style=\"color:#080F23;\">{escape(hospital)}</strong>. "
            "Accept your invitation below and sign in with Microsoft Entra ID to activate your workspace."
        )
        intro_plain = (
            f"{brand} Platform Administration has invited you to serve as a "
            f"Hospital Administrator (HospitalAdmin) for {hospital} ({code})."
        )
        portal_name = f"{brand} Admin Portal"
    else:
        subject = f"Invitation to join {hospital} as {cleaned_role} on {brand}"
        preheader = (
            f"Accept your Microsoft Entra ID invitation to join {hospital} ({code}) "
            f"as {cleaned_role} on {brand}."
        )
        header_context = "Clinical Invitation"
        heading = f"Invitation to join {hospital}"
        role_display = cleaned_role
        intro_html = (
            f"<strong style=\"color:#080F23;\">{escape(hospital)}</strong> has invited you to join "
            f"{escape(brand)} as a <strong style=\"color:#080F23;\">{escape(cleaned_role)}</strong>. "
            "Accept your invitation below and sign in with Microsoft Entra ID to activate your access."
        )
        intro_plain = (
            f"{hospital} has invited you to join {brand} as {cleaned_role} "
            f"for {hospital} ({code})."
        )
        portal_name = f"{brand} Portal"

    expiry_row_html = ""
    if expiry_str:
        expiry_row_html = f"""
                      <tr>
                        <td style="padding:9px 0 2px 0;font-size:13px;color:#64748B;border-top:1px solid #E2E8F0;">Expires</td>
                        <td align="right" style="padding:9px 0 2px 0;font-size:13px;font-weight:500;color:#334155;border-top:1px solid #E2E8F0;">{escape(expiry_str)}</td>
                      </tr>"""

    cta_html = _render_bulletproof_cta_button(
        href=safe_cta_url,
        label="Accept Invitation & Sign In",
        background_color="#080F23",
        text_color="#FFFFFF",
    )

    body_html = f"""
              <p style="margin:16px 0 0 0;font-size:14px;line-height:1.6;color:#334155;">
                Hello {escape(recipient)},
              </p>
              <p style="margin:10px 0 0 0;font-size:14px;line-height:1.6;color:#334155;">
                {intro_html}
              </p>

              <!-- Clean Access Details Table -->
              <table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" style="margin-top:22px;background-color:#F8FAFC;border:1px solid #E2E8F0;border-radius:6px;">
                <tr>
                  <td style="padding:12px 18px;">
                    <table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0">
                      <tr>
                        <td style="padding:7px 0;font-size:13px;color:#64748B;">Hospital</td>
                        <td align="right" style="padding:7px 0;font-size:13px;font-weight:600;color:#080F23;">{escape(hospital)}</td>
                      </tr>
                      <tr>
                        <td style="padding:9px 0;font-size:13px;color:#64748B;border-top:1px solid #E2E8F0;">Hospital Code</td>
                        <td align="right" style="padding:9px 0;font-family:Consolas,Monaco,'Courier New',monospace;font-size:12px;font-weight:600;color:#0F172A;border-top:1px solid #E2E8F0;">{escape(code)}</td>
                      </tr>
                      <tr>
                        <td style="padding:9px 0;font-size:13px;color:#64748B;border-top:1px solid #E2E8F0;">Role</td>
                        <td align="right" style="padding:9px 0;font-size:13px;font-weight:600;color:#0F766E;border-top:1px solid #E2E8F0;">{escape(role_display)}</td>
                      </tr>
                      <tr>
                        <td style="padding:9px 0;font-size:13px;color:#64748B;border-top:1px solid #E2E8F0;">Account</td>
                        <td align="right" style="padding:9px 0;font-size:13px;color:#0F172A;border-top:1px solid #E2E8F0;">{escape(email_clean)}</td>
                      </tr>
                      <tr>
                        <td style="padding:9px 0;font-size:13px;color:#64748B;border-top:1px solid #E2E8F0;">Sign-in Method</td>
                        <td align="right" style="padding:9px 0;font-size:13px;color:#0F172A;border-top:1px solid #E2E8F0;">Microsoft Entra ID (MFA required)</td>
                      </tr>{expiry_row_html}
                    </table>
                  </td>
                </tr>
              </table>

              <!-- Primary CTA -->
              {cta_html}

              <!-- Concise Security & Activation Note -->
              <p style="margin:20px 0 0 0;font-size:13px;line-height:1.6;color:#475569;">
                After redeeming this invitation and completing multi-factor authentication (MFA), sign in to {escape(portal_name)} &mdash; your access activates automatically. Authentication is managed exclusively by Microsoft Entra ID; {escape(brand)} never generates, stores, or emails passwords.
              </p>

              <!-- Quiet Fallback Link -->
              <table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" style="margin-top:24px;border-top:1px solid #E2E8F0;">
                <tr>
                  <td style="padding-top:16px;font-size:12px;line-height:1.55;color:#64748B;word-break:break-all;">
                    If the button above doesn&apos;t work, copy and paste this link into your browser:<br />
                    <a href="{escape(safe_cta_url, quote=True)}" style="color:#0F766E;text-decoration:underline;">{escape(safe_cta_url)}</a>
                  </td>
                </tr>
              </table>"""

    html_body = _render_mediconnect_email_shell(
        preheader=preheader,
        header_context=header_context,
        heading=heading,
        body_html=body_html,
        brand_name=brand,
    )

    expiry_line = f"Expires: {expiry_str}\n" if expiry_str else ""
    plain_body = (
        f"{brand} — {heading}\n"
        f"{'-' * 44}\n\n"
        f"Hello {recipient},\n\n"
        f"{intro_plain}\n\n"
        f"Hospital: {hospital}\n"
        f"Hospital Code: {code}\n"
        f"Role: {role_display}\n"
        f"Account: {email_clean}\n"
        f"Sign-in Method: Microsoft Entra ID (MFA required)\n"
        f"{expiry_line}\n"
        f"Accept Invitation & Sign In:\n"
        f"{safe_cta_url}\n\n"
        f"After redeeming this invitation and completing MFA, sign in to {portal_name} — "
        f"your access activates automatically. Authentication is managed exclusively by "
        f"Microsoft Entra ID; {brand} never generates, stores, or emails passwords.\n"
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
        f'<p style="margin:10px 0 0 0;font-size:14px;line-height:1.6;color:#334155;">'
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
                f'<td style="padding:8px 0;font-size:13px;color:#64748B;{border}">{escape(label)}</td>'
                f'<td align="right" style="padding:8px 0;font-size:13px;font-weight:600;color:#080F23;{border}">{escape(val)}</td>'
                f"</tr>"
            )
            details_plain += f"{label}: {val}\n"
        details_html = (
            '<table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" '
            'style="margin-top:20px;background-color:#F8FAFC;border:1px solid #E2E8F0;border-radius:6px;">'
            f'<tr><td style="padding:12px 18px;"><table role="presentation" width="100%" '
            f'cellpadding="0" cellspacing="0" border="0">{"".join(rows)}</table></td></tr></table>'
        )

    cta_html = ""
    cta_plain = ""
    if cta_label and cta_url:
        safe_url = _safe_https_url(cta_url)
        cta_html = _render_bulletproof_cta_button(
            href=safe_url,
            label=cta_label,
            background_color="#080F23",
            text_color="#FFFFFF",
        )
        cta_plain = f"\n{cta_label}: {safe_url}\n"

    body_html = (
        f'<p style="margin:16px 0 0 0;font-size:14px;line-height:1.6;color:#334155;">'
        f"Hello {escape(recipient)},</p>"
        f"{paragraphs_html}{details_html}{cta_html}"
    )

    html_body = _render_mediconnect_email_shell(
        preheader=summary_lines[0] if summary_lines else subject,
        header_context=eyebrow,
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
