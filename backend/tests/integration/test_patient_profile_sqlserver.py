"""Live SQL Server integration tests for Phase 5 Patient Profile & Consent Management."""

import os
import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete, select

from app.core.config import get_settings
from app.database.session import get_session_factory
from app.main import create_app
from app.modules.audit.models import AuditEvent, PatientRecordAccessLog
from app.modules.identity.models import UserAccount, UserRole
from app.modules.identity.repository import SqlIdentityRepository
from app.modules.identity.seed import seed_canonical_roles
from app.modules.patient.models import Patient, PatientConsent
from app.modules.patient.repository import SqlPatientRepository
from app.shared.constants.statuses import IdentityProvider

pytestmark = pytest.mark.skipif(
    os.getenv("RUN_DB_INTEGRATION_TESTS") != "1",
    reason="Set RUN_DB_INTEGRATION_TESTS=1 with a running SQL Server / Azure SQL instance.",
)


def _cleanup_patient(subject_id: str) -> None:
    factory = get_session_factory()
    with factory() as session:
        user = session.execute(
            select(UserAccount).where(
                UserAccount.identity_provider == IdentityProvider.ENTRA_EXTERNAL_ID.value,
                UserAccount.external_subject_id == subject_id,
            )
        ).scalar_one_or_none()
        if user is None:
            return
        patient = session.execute(
            select(Patient).where(Patient.user_id == user.user_id)
        ).scalar_one_or_none()
        if patient is not None:
            session.execute(
                delete(PatientRecordAccessLog).where(
                    PatientRecordAccessLog.patient_id == patient.patient_id
                )
            )
            session.execute(
                delete(PatientConsent).where(PatientConsent.patient_id == patient.patient_id)
            )
            session.execute(delete(Patient).where(Patient.patient_id == patient.patient_id))
        session.execute(delete(AuditEvent).where(AuditEvent.actor_user_id == user.user_id))
        session.execute(delete(UserRole).where(UserRole.user_id == user.user_id))
        session.execute(delete(UserAccount).where(UserAccount.user_id == user.user_id))
        session.commit()


def test_sqlserver_patient_profile_consent_and_audit_logs() -> None:
    subject_id = f"synthetic-prof-{uuid.uuid4().hex[:12]}"
    factory = get_session_factory()

    with factory() as session:
        seed_canonical_roles(session)
        id_repo = SqlIdentityRepository(session)
        provisioned = id_repo.provision_patient_account(
            identity_provider=IdentityProvider.ENTRA_EXTERNAL_ID.value,
            external_subject_id=subject_id,
            email=f"{subject_id}@mediconnect.local",
            display_name="Synthetic Profile",
            first_name="Synthetic",
            last_name="Profile",
            sms_reminders_consent=False,
            email_reminders_consent=False,
        )
        patient_id = provisioned.principal.patient_id
        assert patient_id is not None

    try:
        base_settings = get_settings()
        local_dev_settings = base_settings.model_copy(
            update={
                "environment": "local",
                "auth_mode": "dev_mock",
                "dev_auth_allow_insecure_local": True,
            }
        )
        app = create_app(settings=local_dev_settings)
        app.dependency_overrides[get_settings] = lambda: local_dev_settings
        headers = {"Authorization": f"Bearer dev:patient:{subject_id}"}

        with TestClient(app) as client:
            # 1. GET profile
            g1 = client.get("/api/v1/patients/me", headers=headers)
            assert g1.status_code == 200
            assert g1.json()["first_name"] == "Synthetic"

            # 2. PATCH profile
            p1 = client.patch(
                "/api/v1/patients/me",
                headers=headers,
                json={"first_name": "UpdatedName", "date_of_birth": "1992-03-20"},
            )
            assert p1.status_code == 200
            assert p1.json()["first_name"] == "UpdatedName"
            assert p1.json()["date_of_birth"] == "1992-03-20"

            # 3. PUT consents (grant then withdraw SmsReminders)
            c1 = client.put(
                "/api/v1/patients/me/consents",
                headers=headers,
                json={"sms_reminders_consent": True},
            )
            assert c1.status_code == 200
            c2 = client.put(
                "/api/v1/patients/me/consents",
                headers=headers,
                json={"sms_reminders_consent": False},
            )
            assert c2.status_code == 200
            assert c2.json()["current_preferences"]["SmsReminders"] is False
            assert len(c2.json()["history"]) == 3  # PrivacyNotice + 2 SmsReminders

        # Verify SQL Server PatientRecordAccessLog & AuditEvent rows
        with factory() as verify_session:
            logs = (
                verify_session.execute(
                    select(PatientRecordAccessLog).where(
                        PatientRecordAccessLog.patient_id == patient_id
                    )
                )
                .scalars()
                .all()
            )
            actions = [(log.resource_type, log.access_action) for log in logs]
            assert ("PatientProfile", "View") in actions
            assert ("PatientProfile", "Update") in actions
            assert ("PatientConsent", "Update") in actions

            audits = (
                verify_session.execute(
                    select(AuditEvent).where(
                        AuditEvent.actor_user_id == provisioned.principal.user_id
                    )
                )
                .scalars()
                .all()
            )
            event_types = {a.event_type for a in audits}
            assert {"PatientSelfRegistered", "PatientProfileUpdated", "PatientConsentUpdated"} <= (
                event_types
            )
    finally:
        _cleanup_patient(subject_id)


def test_sqlserver_patient_update_rolls_back_on_commit_error(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    subject_id = f"synthetic-prof-rb-{uuid.uuid4().hex[:12]}"
    factory = get_session_factory()

    with factory() as session:
        seed_canonical_roles(session)
        provisioned = SqlIdentityRepository(session).provision_patient_account(
            identity_provider=IdentityProvider.ENTRA_EXTERNAL_ID.value,
            external_subject_id=subject_id,
            email=None,
            display_name="Rollback Patient",
            first_name="OriginalName",
            last_name="Patient",
            sms_reminders_consent=False,
            email_reminders_consent=False,
        )
        patient_id = provisioned.principal.patient_id
        assert patient_id is not None

    try:
        with factory() as session:
            pat_repo = SqlPatientRepository(session)
            monkeypatch.setattr(
                session,
                "commit",
                lambda: (_ for _ in ()).throw(RuntimeError("Simulated commit failure.")),
            )
            with pytest.raises(RuntimeError, match="Simulated commit failure"):
                pat_repo.update_profile_and_log(
                    patient_id=patient_id,
                    actor_user_id=provisioned.principal.user_id,
                    actor_role="Patient",
                    source_ip="127.0.0.1",
                    correlation_id=str(uuid.uuid4()),
                    fields_to_update={"first_name": "ShouldNotPersist"},
                )

        with factory() as verify_session:
            row = verify_session.execute(
                select(Patient).where(Patient.patient_id == patient_id)
            ).scalar_one()
            assert row.first_name == "OriginalName"
    finally:
        _cleanup_patient(subject_id)
