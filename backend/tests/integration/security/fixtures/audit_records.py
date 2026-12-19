"""Deterministic synthetic AuditEvent fixtures (Hospital A, Hospital B, and Global NULL)."""

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class AuditEventSpec:
    """Synthetic AuditEvent record for tenant and global audit isolation tests."""

    fixture_key: str
    hospital_key: str | None
    actor_identity_key: str
    event_type: str
    entity_name: str
    event_summary: str
    synthetic_tag: str = "M2.2H_C3_7B_SYNTHETIC"


def build_synthetic_audit_events() -> tuple[AuditEventSpec, ...]:
    """Return deterministic Hospital A, Hospital B, and global NULL-HospitalID audit events."""
    return (
        AuditEventSpec(
            fixture_key="AUDIT_HOSP_A",
            hospital_key="HOSP_A",
            actor_identity_key="HOSP_ADMIN_A",
            event_type="HospitalConfigurationUpdated",
            entity_name="HospitalConfiguration",
            event_summary="Synthetic Hospital A configuration audit event",
        ),
        AuditEventSpec(
            fixture_key="AUDIT_HOSP_B",
            hospital_key="HOSP_B",
            actor_identity_key="HOSP_ADMIN_B",
            event_type="HospitalConfigurationUpdated",
            entity_name="HospitalConfiguration",
            event_summary="Synthetic Hospital B configuration audit event",
        ),
        AuditEventSpec(
            fixture_key="AUDIT_GLOBAL_PLATFORM",
            hospital_key=None,
            actor_identity_key="SUPER_ADMIN",
            event_type="StaffAccountProvisioned",
            entity_name="UserAccount",
            event_summary="Synthetic platform global audit event (HospitalID NULL)",
        ),
    )
