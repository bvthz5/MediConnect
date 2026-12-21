"""Authoritative validation for MEDICONNECT_INVITATION_REDIRECT_URL.

Shared between application startup (`Settings.validate_security_invariants`) and
runtime invitation dispatch (`MicrosoftGraphInvitationProvider.send_invitation`) so
temporary tunnel domains, local/private URLs, open redirects, and missing production
domains are rejected consistently.
"""

from __future__ import annotations

import ipaddress
from collections.abc import Sequence
from urllib.parse import parse_qs, urlparse

_LOCAL_OR_INVALID_HOSTS = frozenset({"localhost", "localhost.localdomain"})
_PRIVATE_TLDS = (".localhost", ".local", ".internal", ".home.arpa")
_TEMPORARY_TUNNEL_DOMAINS = (
    "trycloudflare.com",
    "ngrok.io",
    "ngrok-free.app",
    "ngrok-free.dev",
    "ngrok.app",
    "loca.lt",
    "localtunnel.me",
    "serveo.net",
    "tunnelmole.net",
    "pinggy.link",
    "bore.pub",
)
_OPEN_REDIRECT_QUERY_KEYS = frozenset(
    {
        "next",
        "redirect",
        "redirect_to",
        "redirect_uri",
        "redirecturl",
        "return_url",
        "returnurl",
        "target",
        "url",
        "continue",
    }
)
_MICROSOFT_FALLBACK_HOST = "myapplications.microsoft.com"


def _is_ip_address(hostname: str) -> bool:
    try:
        ipaddress.ip_address(hostname)
        return True
    except ValueError:
        return False


def _matches_domain_suffix(hostname: str, domain: str) -> bool:
    return hostname == domain or hostname.endswith(f".{domain}")


def validate_invitation_redirect_url(
    redirect_url: str,
    *,
    environment: str = "local",
    cors_origins: Sequence[str] = (),
    require_configured_domain: bool = False,
) -> str | None:
    """Return a clear validation error string if invalid, or None when valid."""
    cleaned = (redirect_url or "").strip()
    if not cleaned:
        return (
            "MEDICONNECT_INVITATION_REDIRECT_URL is empty. Configure a valid https:// URL "
            "(for example your production Admin Portal URL ending in /onboarding/invitation, "
            "or https://myapplications.microsoft.com for local Graph B2B testing)."
        )

    parsed = urlparse(cleaned)
    if parsed.username is not None or parsed.password is not None:
        return (
            "Invalid MEDICONNECT_INVITATION_REDIRECT_URL: embedded credentials or '@' "
            "userinfo are not permitted."
        )

    hostname = (parsed.hostname or "").strip().lower()
    if parsed.scheme.lower() != "https" or not hostname:
        return (
            f"Invalid Graph inviteRedirectUrl '{cleaned}': Microsoft Graph B2B Invitations "
            "requires an https:// URL with a fully qualified domain name (plain http:// is "
            "rejected). Configure MEDICONNECT_INVITATION_REDIRECT_URL to an https:// URL."
        )

    if (
        hostname in _LOCAL_OR_INVALID_HOSTS
        or any(hostname.endswith(tld) for tld in _PRIVATE_TLDS)
        or _is_ip_address(hostname)
        or "." not in hostname
    ):
        return (
            f"Invalid Graph inviteRedirectUrl '{cleaned}': Microsoft Graph B2B Invitations "
            "rejects localhost, loopback, private, and raw IP hostnames. Configure "
            "MEDICONNECT_INVITATION_REDIRECT_URL to an https:// fully qualified domain."
        )

    query_keys = {k.lower() for k in parse_qs(parsed.query, keep_blank_values=True)}
    if query_keys & _OPEN_REDIRECT_QUERY_KEYS:
        return (
            "Invalid MEDICONNECT_INVITATION_REDIRECT_URL: redirect query parameters are not "
            "permitted in the invitation redirect URL."
        )

    is_non_local = environment in ("staging", "production")
    if is_non_local:
        for tunnel_domain in _TEMPORARY_TUNNEL_DOMAINS:
            if _matches_domain_suffix(hostname, tunnel_domain):
                return (
                    f"MEDICONNECT_INVITATION_REDIRECT_URL '{cleaned}' uses temporary tunnel "
                    f"domain '{tunnel_domain}', which is strictly prohibited in {environment}. "
                    "Configure the permanent MediConnect HTTPS application domain."
                )

        if require_configured_domain and hostname == _MICROSOFT_FALLBACK_HOST:
            return (
                f"MEDICONNECT_INVITATION_REDIRECT_URL must be configured to the permanent "
                f"MediConnect HTTPS application domain in {environment} "
                f"(the generic '{_MICROSOFT_FALLBACK_HOST}' fallback is not permitted)."
            )

        approved_https_origins = {
            f"{urlparse(origin.strip()).scheme.lower()}://{urlparse(origin.strip()).netloc.lower()}"
            for origin in cors_origins
            if origin.strip().lower().startswith("https://") and urlparse(origin.strip()).netloc
        }
        redirect_origin = f"{parsed.scheme.lower()}://{parsed.netloc.lower()}"
        if (
            approved_https_origins
            and hostname != _MICROSOFT_FALLBACK_HOST
            and redirect_origin not in approved_https_origins
        ):
            return (
                f"MEDICONNECT_INVITATION_REDIRECT_URL origin '{redirect_origin}' is not in "
                "approved HTTPS CORS_ORIGINS for this environment."
            )

    return None
