"""Unit tests for M2.2H-C3.9D PatientService & SqlPatientRepository transaction boundaries."""

from datetime import UTC, datetime
from unittest.mock import MagicMock

import pytest
from sqlalchemy.exc import SQLAlchemyError

from app.core.exceptions import AuthorizationError
from app.modules.identity.schemas import AuthenticatedPrincipal
from app.modules.patient.models import Patient, PatientConsent
from app.modules.patient.repository import SqlPatientRepository
from app.modules.patient.schemas import PatientConsentUpdateRequest, PatientProfileUpdateRequest
from app.modules.patient.service import PatientService
from app.shared.constants.roles import RoleName
from app.shared.constants.statuses import AccountStatus, IdentityProvider


def _patient_principal(*, patient_id: int = 85, user_id: int = 267) -> AuthenticatedPrincipal:
    return AuthenticatedPrincipal(
        user_id=user_id,
        subject_id=f"synth-pat-{patient_id}",
        identity_provider=IdentityProvider.ENTRA_EXTERNAL_ID,
        email=None,
        display_name="Synth Patient",
        account_status=AccountStatus.ACTIVE,
        roles=frozenset({RoleName.PATIENT}),
        mfa_verified=False,
        patient_id=patient_id,
        doctor_id=None,
    )


def _mock_patient_session(events: list[str], *, patient_id: int = 85) -> MagicMock:
    session = MagicMock()
    now = datetime(2026, 12, 19, tzinfo=UTC)
    patient_obj = Patient(
        patient_id=patient_id,
        user_id=267,
        first_name="Pat",
        last_name="A",
        is_active=True,
        created_at=now,
        updated_at=now,
    )
    consent_obj = PatientConsent(
        consent_id=1,
        patient_id=patient_id,
        consent_type="SmsReminders",
        policy_version="1.0",
        is_granted=True,
        recorded_at=now,
    )

    def _exec(stmt: object, params: object = None) -> MagicMock:
        sql = str(stmt)
        if "usp_record_global_audit_event" in sql:
            events.append(f"GLOBAL_AUDIT:{params}")
        res = MagicMock()
        res.scalar_one_or_none.return_value = patient_obj
        res.scalars.return_value.all.return_value = [consent_obj]
        return res

    session.execute.side_effect = _exec
    session.add.side_effect = lambda obj: events.append(f"ADD:{type(obj).__name__}")
    session.flush.side_effect = lambda: events.append("FLUSH")
    session.refresh.side_effect = lambda _obj: events.append("REFRESH")
    session.commit.side_effect = lambda: events.append("COMMIT")
    session.rollback.side_effect = lambda: events.append("ROLLBACK")
    return session


def test_patient_repository_methods_never_commit_internally() -> None:
    events: list[str] = []
    session = _mock_patient_session(events)
    repo = SqlPatientRepository(session)

    repo.get_profile_and_log_view(
        patient_id=85, actor_user_id=267, actor_role="Patient", source_ip="127.0.0.1"
    )
    repo.update_profile_and_log(
        patient_id=85,
        actor_user_id=267,
        actor_role="Patient",
        source_ip="127.0.0.1",
        correlation_id=None,
        fields_to_update={"first_name": "Updated"},
    )
    repo.get_consents_and_log_view(
        patient_id=85, actor_user_id=267, actor_role="Patient", source_ip="127.0.0.1"
    )
    repo.append_consents_and_log(
        patient_id=85,
        actor_user_id=267,
        actor_role="Patient",
        source_ip="127.0.0.1",
        correlation_id=None,
        policy_version="1.0",
        consent_updates=[("SmsReminders", True)],
    )

    assert "COMMIT" not in events
    assert "ROLLBACK" not in events
    assert events.count("FLUSH") == 4


def test_patient_service_owns_commit_and_rollback_on_failure() -> None:
    events: list[str] = []
    session = _mock_patient_session(events)
    repo = SqlPatientRepository(session)
    service = PatientService(repo, session=session)
    principal = _patient_principal()

    service.update_my_profile(
        principal,
        PatientProfileUpdateRequest(first_name="NewName"),
        source_ip="127.0.0.1",
        correlation_id=None,
    )
    assert events[-2:] == ["REFRESH", "COMMIT"]

    # Inject audit failure on consent update -> service must rollback without commit
    events.clear()
    orig_exec = session.execute.side_effect

    def _fail_audit(stmt: object, params: object = None) -> MagicMock:
        if "usp_record_global_audit_event" in str(stmt):
            raise SQLAlchemyError("Simulated audit failure")
        return orig_exec(stmt, params)

    session.execute.side_effect = _fail_audit
    with pytest.raises(SQLAlchemyError, match="Simulated audit failure"):
        service.update_my_consents(
            principal,
            PatientConsentUpdateRequest(sms_reminders_consent=False, policy_version="1.0"),
            source_ip="127.0.0.1",
            correlation_id=None,
        )
    assert "ROLLBACK" in events
    assert "COMMIT" not in events


def test_patient_service_external_transaction_mode_skips_commit_and_rollback() -> None:
    events: list[str] = []
    session = _mock_patient_session(events)
    repo = SqlPatientRepository(session)
    service = PatientService(repo, session=session, manage_transactions=False)
    principal = _patient_principal()

    service.update_my_consents(
        principal,
        PatientConsentUpdateRequest(email_reminders_consent=True, policy_version="1.0"),
        source_ip="127.0.0.1",
        correlation_id=None,
    )
    assert "COMMIT" not in events
    assert "ROLLBACK" not in events


def test_patient_service_rejects_non_patient_principal() -> None:
    events: list[str] = []
    session = _mock_patient_session(events)
    repo = SqlPatientRepository(session)
    service = PatientService(repo, session=session)
    staff_principal = AuthenticatedPrincipal(
        user_id=263,
        subject_id="synth-admin",
        identity_provider=IdentityProvider.ENTRA_ID,
        email=None,
        display_name="Admin",
        account_status=AccountStatus.ACTIVE,
        roles=frozenset({RoleName.HOSPITAL_ADMIN}),
        mfa_verified=True,
        patient_id=None,
        doctor_id=None,
    )
    with pytest.raises(AuthorizationError):
        service.update_my_profile(
            staff_principal,
            PatientProfileUpdateRequest(first_name="Hack"),
            source_ip="127.0.0.1",
            correlation_id=None,
        )
    assert events == []
