"""Centralized structured security telemetry contract and best-effort emitter.

Emits JSON-compatible security events via structlog without synchronous network calls
or Azure SDK dependencies. Failures in telemetry emission never alter authorization or
provisioning outcomes and remain strictly separate from SQL `AuditEvent` persistence.
"""

from __future__ import annotations

import re
import uuid
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from datetime import UTC, datetime
from enum import Enum, StrEnum
from typing import Any, Literal

from app.core.config import get_settings
from app.core.logging import REDACTED_KEYS, get_logger

_telemetry_logger = get_logger("app.security.telemetry")

_EXTRA_REDACTED_KEYS: frozenset[str] = REDACTED_KEYS | frozenset(
    {
        "raw_claims",
        "private_key",
        "bearer",
        "patient_name",
        "patient_id",
        "dob",
        "date_of_birth",
        "ssn",
        "email",
        "entra_oid",
        "external_subject_id",
        "clinical_note",
        "diagnosis",
    }
)
_SENSITIVE_KEY_SUBSTRINGS: tuple[str, ...] = (
    "password",
    "passwd",
    "secret",
    "token",
    "authorization",
    "credential",
    "private_key",
    "patient_",
    "clinical_",
)
_BEARER_RE = re.compile(r"(?i)\bBearer\s+[A-Za-z0-9\-._~+/]+=*")
_JWT_RE = re.compile(r"\beyJ[A-Za-z0-9_-]*\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]*\b")
_UUID_RE = re.compile(
    r"\b[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}\b"
)
_EMAIL_RE = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")
_CORRELATION_ID_RE = re.compile(r"^[A-Za-z0-9._-]{1,128}$")


class SecurityEventName(StrEnum):
    """Canonical MediConnect security telemetry event names."""

    STAFF_ACCOUNT_PROVISIONED = "StaffAccountProvisioned"
    AUTHZ_SUPERADMIN_CLINICAL_DENIED = "AuthzSuperAdminClinicalDenied"
    AUTHZ_HOSPITAL_ADMIN_ACCESS_DENIED = "AuthzHospitalAdminAccessDenied"
    AUTHENTICATION_MFA_DENIED = "AuthenticationMfaDenied"
    AUTHENTICATION_TOKEN_REJECTED = "AuthenticationTokenRejected"  # noqa: S105
    STAFF_PROVISIONING_AUTHORIZATION_DENIED = "StaffProvisioningAuthorizationDenied"
    STAFF_PROVISIONING_APPROVAL_REJECTED = "StaffProvisioningApprovalRejected"
    SESSION_SIGNED_OUT = "SessionSignedOut"
    RATE_LIMIT_EXCEEDED = "RateLimitExceeded"
    SUSPICIOUS_REQUEST_BLOCKED = "SuspiciousRequestBlocked"


SecurityEventSeverity = Literal["INFO", "WARNING", "HIGH", "CRITICAL"]
SecurityEventOutcome = Literal["SUCCESS", "DENIED", "FAILED"]


def _is_sensitive_key(key: str) -> bool:
    normalized = key.strip().lower()
    if normalized in _EXTRA_REDACTED_KEYS:
        return True
    return any(sub in normalized for sub in _SENSITIVE_KEY_SUBSTRINGS)


def _sanitize_string(value: str) -> str:
    scrubbed = _BEARER_RE.sub("Bearer [REDACTED]", value)
    scrubbed = _JWT_RE.sub("[REDACTED_JWT]", scrubbed)
    scrubbed = _UUID_RE.sub("[REDACTED_UUID]", scrubbed)
    scrubbed = _EMAIL_RE.sub("[REDACTED_EMAIL]", scrubbed)
    return scrubbed


def _normalize_key(key: Any) -> tuple[str, str | None]:
    """Return `(sanitized_key, logical_key_for_sensitivity_check)` without unsafe repr()."""
    if isinstance(key, Enum):
        enum_val = key.value
        if isinstance(enum_val, str):
            return (_sanitize_string(enum_val), enum_val)
        if isinstance(enum_val, uuid.UUID):
            return ("[REDACTED_UUID]", None)
        if isinstance(enum_val, (bool, int, float)):
            return (str(enum_val), None)
        return (f"<unserializable_key:{type(key).__name__}>", None)
    if isinstance(key, uuid.UUID):
        return ("[REDACTED_UUID]", None)
    if isinstance(key, str):
        return (_sanitize_string(key), key)
    if isinstance(key, (bool, int, float)):
        return (str(key), None)
    return (f"<unserializable_key:{type(key).__name__}>", None)


def _sanitize_correlation_id(correlation_id: Any) -> str | None:
    """Preserve valid UUID/safe correlation IDs; reject tokens, emails, or malformed strings."""
    if not isinstance(correlation_id, str):
        return None
    stripped = correlation_id.strip()
    if not stripped:
        return None
    if _JWT_RE.search(stripped) or not _CORRELATION_ID_RE.fullmatch(stripped):
        return "[INVALID_CORRELATION_ID]"
    return stripped


def _sanitize_value(value: Any, *, key: str | None = None) -> Any:
    if key is not None and _is_sensitive_key(key):
        return "[REDACTED]"
    if value is None or isinstance(value, (bool, int, float)):
        return value
    if isinstance(value, Enum):
        return _sanitize_value(value.value)
    if isinstance(value, uuid.UUID):
        return "[REDACTED_UUID]"
    if isinstance(value, datetime):
        return value.isoformat()
    if isinstance(value, str):
        return _sanitize_string(value)
    if isinstance(value, Mapping):
        sanitized_map: dict[str, Any] = {}
        for raw_k, raw_v in value.items():
            safe_k, logical_key = _normalize_key(raw_k)
            if logical_key is not None and _is_sensitive_key(logical_key):
                sanitized_map[safe_k] = "[REDACTED]"
            else:
                sanitized_map[safe_k] = _sanitize_value(raw_v, key=logical_key)
        return sanitized_map
    if isinstance(value, (list, tuple, set, frozenset)):
        return [_sanitize_value(item) for item in value]
    return f"<unserializable:{type(value).__name__}>"


def sanitize_telemetry_metadata(metadata: Mapping[Any, Any] | None) -> dict[str, Any]:
    """Return a JSON-safe copy of metadata with credentials, tokens, PII, and UUIDs scrubbed."""
    if not metadata:
        return {}
    sanitized = _sanitize_value(metadata)
    return sanitized if isinstance(sanitized, dict) else {}


@dataclass(frozen=True, slots=True)
class SecurityEvent:
    """Versioned structured security telemetry event."""

    event_name: SecurityEventName
    severity: SecurityEventSeverity
    outcome: SecurityEventOutcome
    reason_code: str
    event_version: str = "1.0"
    timestamp_utc: str = field(default_factory=lambda: datetime.now(UTC).isoformat())
    environment: str = field(default_factory=lambda: get_settings().environment)
    correlation_id: str | None = None
    actor_user_id: int | None = None
    target_identity_ref: str | None = None
    ticket_id: str | None = None
    approval_reference: str | None = None
    metadata: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        object.__setattr__(self, "correlation_id", _sanitize_correlation_id(self.correlation_id))

    def to_log_payload(self) -> dict[str, Any]:
        """Serialize to a flat, JSON-compatible dictionary with all fields scrubbed."""
        payload: dict[str, Any] = {
            "security_event": self.event_name.value,
            "event_name": self.event_name.value,
            "event_version": self.event_version,
            "timestamp_utc": self.timestamp_utc,
            "severity": self.severity,
            "outcome": self.outcome,
            "reason_code": _sanitize_string(self.reason_code),
            "environment": _sanitize_string(self.environment),
            "correlation_id": self.correlation_id,
            "actor_user_id": (
                self.actor_user_id
                if isinstance(self.actor_user_id, int) and not isinstance(self.actor_user_id, bool)
                else None
            ),
            "target_identity_ref": (
                _sanitize_string(self.target_identity_ref)
                if isinstance(self.target_identity_ref, str)
                else None
            ),
            "ticket_id": (
                _sanitize_string(self.ticket_id) if isinstance(self.ticket_id, str) else None
            ),
            "approval_reference": (
                _sanitize_string(self.approval_reference)
                if isinstance(self.approval_reference, str)
                else None
            ),
        }
        sanitized_meta = sanitize_telemetry_metadata(self.metadata)
        if sanitized_meta:
            payload["metadata"] = sanitized_meta
        return payload


SecurityTelemetrySink = Callable[[SecurityEvent], None]


def _default_log_sink(event: SecurityEvent) -> None:
    payload = event.to_log_payload()
    log_method = (
        _telemetry_logger.error
        if event.severity in ("HIGH", "CRITICAL")
        else _telemetry_logger.warning
        if event.severity == "WARNING"
        else _telemetry_logger.info
    )
    log_method("security_telemetry_event", **payload)


def emit_security_event(
    event_name: SecurityEventName,
    *,
    severity: SecurityEventSeverity,
    outcome: SecurityEventOutcome,
    reason_code: str,
    correlation_id: str | None = None,
    actor_user_id: int | None = None,
    target_identity_ref: str | None = None,
    ticket_id: str | None = None,
    approval_reference: str | None = None,
    metadata: Mapping[Any, Any] | None = None,
    environment: str | None = None,
    sink: SecurityTelemetrySink | None = None,
) -> SecurityEvent | None:
    """Build and emit a structured security event on a best-effort basis.

    Never raises: telemetry failures must never block or alter authorization decisions.
    """
    try:
        resolved_env = environment if environment is not None else get_settings().environment
        event = SecurityEvent(
            event_name=event_name,
            severity=severity,
            outcome=outcome,
            reason_code=reason_code,
            environment=resolved_env,
            correlation_id=_sanitize_correlation_id(correlation_id),
            actor_user_id=actor_user_id,
            target_identity_ref=target_identity_ref,
            ticket_id=ticket_id,
            approval_reference=approval_reference,
            metadata=sanitize_telemetry_metadata(metadata),
        )
        (sink or _default_log_sink)(event)
        return event
    except Exception:
        return None
