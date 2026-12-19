"""Unit tests for M2.2H-C3.8A global AuditEvent remediation (C3.8-01)."""

import uuid
from pathlib import Path
from unittest.mock import MagicMock

import pytest
from sqlalchemy.exc import SQLAlchemyError

from app.core.exceptions import DomainValidationError
from app.modules.audit.global_audit import (
    GLOBAL_AUDIT_EVENT_ALLOWLIST,
    record_global_audit_event,
)
from app.modules.audit.models import AuditEvent
from app.modules.identity.repository import SqlIdentityRepository
from app.modules.identity.schemas import AuthenticatedPrincipal
from app.modules.patient.repository import SqlPatientRepository
from app.modules.patient.schemas import PatientProfileUpdateRequest
from app.modules.patient.service import PatientService
from app.shared.constants.roles import RoleName
from app.shared.constants.statuses import AccountStatus, IdentityProvider


def test_record_global_audit_event_executes_approved_procedure_with_params() -> None:
    session = MagicMock()
    cid = uuid.UUID("11111111-1111-4111-8111-111111111111")

    record_global_audit_event(
        session,
        actor_user_id=42,
        event_type="StaffAccountProvisioned",
        entity_name="UserAccount",
        entity_id="99",
        event_summary="Provisioned staff account",
        correlation_id=cid,
    )

    session.execute.assert_called_once()
    stmt, params = session.execute.call_args.args
    assert "EXEC sec.usp_record_global_audit_event" in str(stmt)
    assert params == {
        "actor_user_id": 42,
        "event_type": "StaffAccountProvisioned",
        "entity_name": "UserAccount",
        "entity_id": "99",
        "event_summary": "Provisioned staff account",
        "correlation_id": str(cid),
    }
    session.add.assert_not_called()
    session.commit.assert_not_called()


def test_record_global_audit_event_rejects_unallowlisted_events() -> None:
    session = MagicMock()
    with pytest.raises(DomainValidationError) as exc_info:
        record_global_audit_event(
            session,
            actor_user_id=1,
            event_type="PatientSelfRegistered",
            entity_name="Patient",
            entity_id="1",
            event_summary="Old event name must be rejected",
        )
    assert exc_info.value.error_code == "invalid_global_audit_event"
    session.execute.assert_not_called()
    assert ("PatientRegistered", "Patient") in GLOBAL_AUDIT_EVENT_ALLOWLIST


def test_identity_repository_record_audit_event_branches_global_vs_hospital() -> None:
    # Global (hospital_id=None) -> stored procedure
    global_session = MagicMock()
    repo_global = SqlIdentityRepository(global_session)
    repo_global.record_audit_event(
        actor_user_id=7,
        event_type="AuthzMfaRequired",
        entity_name="UserAccount",
        entity_id="7",
        event_summary="MFA required",
        hospital_id=None,
    )
    global_session.execute.assert_called_once()
    assert "sec.usp_record_global_audit_event" in str(global_session.execute.call_args.args[0])
    global_session.add.assert_not_called()
    global_session.commit.assert_called_once()

    # Hospital-scoped (hospital_id=1) -> ORM AuditEvent preserved
    hosp_session = MagicMock()
    repo_hosp = SqlIdentityRepository(hosp_session)
    repo_hosp.record_audit_event(
        actor_user_id=7,
        event_type="HospitalConfigUpdated",
        entity_name="HospitalConfiguration",
        entity_id="1",
        event_summary="Hospital config updated",
        hospital_id=1,
    )
    hosp_session.add.assert_called_once()
    added_obj = hosp_session.add.call_args.args[0]
    assert isinstance(added_obj, AuditEvent)
    assert added_obj.hospital_id == 1
    hosp_session.commit.assert_called_once()


def test_identity_repository_patient_self_registration_uses_patient_registered_proc() -> None:
    session = MagicMock()
    repo = SqlIdentityRepository(session)
    repo.get_user_by_external_identity = MagicMock(return_value=None)  # type: ignore[method-assign]

    def _fake_scalar_one() -> int:
        return 3

    session.execute.return_value.scalar_one = _fake_scalar_one

    def _fake_add(obj: object) -> None:
        if hasattr(obj, "user_id") and getattr(obj, "user_id", None) is None:
            obj.user_id = 55  # type: ignore[attr-defined]
        if hasattr(obj, "patient_id") and getattr(obj, "patient_id", None) is None:
            obj.patient_id = 88  # type: ignore[attr-defined]

    session.add.side_effect = _fake_add

    repo.provision_patient_account(
        identity_provider="EntraExternalID",
        external_subject_id="sub-123",
        email="pat@example.org",
        display_name="Pat Test",
        first_name="Pat",
        last_name="Test",
        sms_reminders_consent=False,
        email_reminders_consent=True,
    )

    # Confirm no AuditEvent was added via session.add
    for call in session.add.call_args_list:
        assert not isinstance(call.args[0], AuditEvent)

    proc_calls = [
        c.args
        for c in session.execute.call_args_list
        if "sec.usp_record_global_audit_event" in str(c.args[0])
    ]
    assert len(proc_calls) == 1
    _, params = proc_calls[0]
    assert params["event_type"] == "PatientRegistered"
    assert params["entity_name"] == "Patient"
    assert params["actor_user_id"] == 55
    assert params["entity_id"] == "88"


def test_patient_repository_profile_and_consent_use_global_proc_and_rollback_on_error() -> None:
    session = MagicMock()
    patient_obj = MagicMock()
    patient_obj.patient_id = 12
    patient_obj.first_name = "Alice"
    patient_obj.last_name = "Smith"
    patient_obj.date_of_birth = None
    patient_obj.phone = "555-0100"
    patient_obj.national_id = None
    patient_obj.is_active = True

    repo = SqlPatientRepository(session)
    repo._get_active_patient = MagicMock(return_value=patient_obj)  # type: ignore[method-assign]
    session.execute.side_effect = SQLAlchemyError("Simulated proc failure")

    with pytest.raises(SQLAlchemyError, match="Simulated proc failure"):
        repo.update_profile_and_log(
            patient_id=12,
            actor_user_id=77,
            actor_role="Patient",
            source_ip="127.0.0.1",
            fields_to_update={"phone": "555-0101"},
            correlation_id=None,
        )
    # C3.9D: repository does not commit or rollback internally; PatientService owns rollback.
    session.commit.assert_not_called()
    session.rollback.assert_not_called()

    service = PatientService(repo, session=session)
    pat_principal = AuthenticatedPrincipal(
        user_id=77,
        subject_id="pat-audit-test",
        identity_provider=IdentityProvider.ENTRA_EXTERNAL_ID,
        email=None,
        display_name="Alice Smith",
        account_status=AccountStatus.ACTIVE,
        roles=frozenset({RoleName.PATIENT}),
        mfa_verified=False,
        patient_id=12,
        doctor_id=None,
    )
    with pytest.raises(SQLAlchemyError, match="Simulated proc failure"):
        service.update_my_profile(
            pat_principal,
            PatientProfileUpdateRequest(phone="555-0101"),
            source_ip="127.0.0.1",
            correlation_id=None,
        )
    session.rollback.assert_called_once()
    for call in session.add.call_args_list:
        assert not isinstance(call.args[0], AuditEvent)

    # Also test append_consents_and_log uses global proc when execute succeeds
    session2 = MagicMock()
    repo2 = SqlPatientRepository(session2)
    repo2._get_active_patient = MagicMock(return_value=patient_obj)  # type: ignore[method-assign]
    session2.execute.return_value.scalars.return_value.all.return_value = []

    repo2.append_consents_and_log(
        patient_id=12,
        actor_user_id=77,
        actor_role="Patient",
        source_ip="127.0.0.1",
        policy_version="1.0",
        consent_updates=[("EmailReminders", True)],
        correlation_id=None,
    )
    proc_calls = [
        c.args
        for c in session2.execute.call_args_list
        if "sec.usp_record_global_audit_event" in str(c.args[0])
    ]
    assert len(proc_calls) == 1
    assert proc_calls[0][1]["event_type"] == "PatientConsentUpdated"
    assert proc_calls[0][1]["entity_name"] == "PatientConsent"
    for call in session2.add.call_args_list:
        assert not isinstance(call.args[0], AuditEvent)


def test_no_direct_global_audit_orm_inserts_in_remediated_files() -> None:
    root = Path(__file__).resolve().parents[2]
    for rel in (
        "app/modules/identity/staff_cli.py",
        "app/modules/patient/repository.py",
    ):
        src = (root / rel).read_text(encoding="utf-8")
        assert "AuditEvent(" not in src, f"Direct AuditEvent( remains in {rel}"

    id_repo_src = (root / "app/modules/identity/repository.py").read_text(encoding="utf-8")
    assert id_repo_src.count("AuditEvent(") == 1
    assert "if hospital_id is None:" in id_repo_src
    assert "PatientSelfRegistered" not in id_repo_src
