"""Centralized helper for RLS-compliant global AuditEvent writes."""

import uuid

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.exceptions import DomainValidationError
from app.modules.audit.models import AuditEvent

GLOBAL_AUDIT_EVENT_ALLOWLIST: frozenset[tuple[str, str]] = frozenset(
    {
        ("AuthIdentityNotFound", "UserAccount"),
        ("AuthzProviderBoundaryDenied", "UserAccount"),
        ("AuthAccountInactive", "UserAccount"),
        ("AuthNoActiveRoles", "UserRole"),
        ("AuthzRoleDenied", "UserRole"),
        ("AuthzMfaRequired", "UserAccount"),
        ("AuthzPatientOwnershipDenied", "Patient"),
        ("PatientRegistered", "Patient"),
        ("PatientProfileUpdated", "Patient"),
        ("PatientConsentUpdated", "PatientConsent"),
        ("StaffAccountProvisioned", "UserAccount"),
        ("UserSignedOut", "UserAccount"),
    }
)

_RECORD_GLOBAL_AUDIT_SQL = text(
    "EXEC sec.usp_record_global_audit_event "
    "@ActorUserID = :actor_user_id, "
    "@EventType = :event_type, "
    "@EntityName = :entity_name, "
    "@EntityID = :entity_id, "
    "@EventSummary = :event_summary, "
    "@CorrelationID = :correlation_id"
)


def _normalize_correlation_id(correlation_id: uuid.UUID | str | None) -> str | None:
    if correlation_id is None:
        return None
    if isinstance(correlation_id, uuid.UUID):
        return str(correlation_id)
    if isinstance(correlation_id, str):
        stripped = correlation_id.strip()
        if not stripped:
            return None
        try:
            return str(uuid.UUID(stripped))
        except ValueError:
            return None
    return None


def record_global_audit_event(
    session: Session,
    *,
    actor_user_id: int | None,
    event_type: str,
    entity_name: str,
    entity_id: str | None,
    event_summary: str,
    correlation_id: uuid.UUID | str | None = None,
) -> None:
    """Invoke sec.usp_record_global_audit_event for global (HospitalID IS NULL) audit records.

    Does not commit or catch exceptions; the caller owns the transaction boundary.
    """
    normalized_type = event_type.strip()[:60]
    normalized_entity = entity_name.strip()[:128]
    if (normalized_type, normalized_entity) not in GLOBAL_AUDIT_EVENT_ALLOWLIST:
        raise DomainValidationError(
            f"Unsupported global audit event ({normalized_type!r}, {normalized_entity!r}).",
            error_code="invalid_global_audit_event",
        )
    normalized_summary = event_summary.strip()[:500]
    if not normalized_summary:
        raise DomainValidationError(
            "Global audit event summary must not be empty.",
            error_code="invalid_global_audit_event",
        )
    normalized_entity_id = entity_id.strip()[:80] if entity_id and entity_id.strip() else None

    normalized_correlation = _normalize_correlation_id(correlation_id)
    bind = session.get_bind()
    if bind is not None and bind.dialect.name == "sqlite":
        session.add(
            AuditEvent(
                actor_user_id=actor_user_id,
                event_type=normalized_type,
                entity_name=normalized_entity,
                entity_id=normalized_entity_id,
                event_summary=normalized_summary,
                correlation_id=(
                    uuid.UUID(normalized_correlation) if normalized_correlation else None
                ),
            )
        )
        return

    session.execute(
        _RECORD_GLOBAL_AUDIT_SQL,
        {
            "actor_user_id": actor_user_id,
            "event_type": normalized_type,
            "entity_name": normalized_entity,
            "entity_id": normalized_entity_id,
            "event_summary": normalized_summary,
            "correlation_id": normalized_correlation,
        },
    )
