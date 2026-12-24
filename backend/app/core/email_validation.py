"""Authoritative email normalization, syntax validation, and non-routable domain policy."""

from __future__ import annotations

from app.core.exceptions import DomainValidationError

NON_ROUTABLE_DOMAIN_SUFFIXES: tuple[str, ...] = (
    ".local",
    ".localhost",
    ".invalid",
    ".internal",
    ".lan",
    ".home.arpa",
)


def normalize_email_address(email: str | None) -> str:
    """Trim surrounding whitespace and lowercase without stripping dots or '+' aliases."""
    return (email or "").strip().lower()


def is_non_routable_email_domain(email: str | None) -> bool:
    """Return True if the email uses localhost or a reserved non-routable development suffix."""
    cleaned = normalize_email_address(email)
    if "@" not in cleaned:
        return False
    _, domain = cleaned.rsplit("@", 1)
    return domain in ("localhost", "home.arpa") or any(
        domain.endswith(suffix) for suffix in NON_ROUTABLE_DOMAIN_SUFFIXES
    )


def is_valid_email_address(email: str | None) -> bool:
    """Validate basic RFC-style email format and block control/CRLF header injection."""
    cleaned = (email or "").strip()
    if not cleaned or len(cleaned) > 254:
        return False
    if any(ord(ch) < 32 or ord(ch) == 127 or ch in (" ", "\t") for ch in cleaned):
        return False
    if cleaned.count("@") != 1:
        return False
    local, domain = cleaned.split("@", 1)
    if not local or not domain or "." not in domain:
        return False
    return not (domain.startswith(".") or domain.endswith(".") or ".." in domain)


def validate_email_address(
    email: str | None,
    *,
    block_non_routable: bool = False,
) -> str:
    """Normalize and validate an email address, raising DomainValidationError on failure."""
    normalized = normalize_email_address(email)
    if not is_valid_email_address(normalized):
        raise DomainValidationError(
            "Enter a valid email address.",
            error_code="EMAIL_INVALID",
        )
    if block_non_routable and is_non_routable_email_domain(normalized):
        raise DomainValidationError(
            "Synthetic or non-routable local email domains are not permitted for external "
            "delivery.",
            error_code="EMAIL_NON_ROUTABLE",
        )
    return normalized
