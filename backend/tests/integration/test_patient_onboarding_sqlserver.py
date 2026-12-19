"""Live SQL Server integration tests for SDR-21 Patient Self-Service Onboarding."""

import os
import uuid
from concurrent.futures import ThreadPoolExecutor

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete, select

from app.core.config import get_settings
from app.database.session import get_session_factory
from app.main import create_app
from app.modules.audit.models import AuditEvent
from app.modules.identity.models import Role, UserAccount, UserRole
from app.modules.identity.repository import SqlIdentityRepository
from app.modules.identity.seed import seed_canonical_roles
from app.modules.patient.models import Patient, PatientConsent
from app.shared.constants.statuses import IdentityProvider

pytestmark = pytest.mark.skipif(
    os.getenv("RUN_DB_INTEGRATION_TESTS") != "1",
    reason="Set RUN_DB_INTEGRATION_TESTS=1 with a running SQL Server / Azure SQL instance.",
)


def _cleanup_synthetic_patient(subject_id: str) -> None:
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
                delete(PatientConsent).where(PatientConsent.patient_id == patient.patient_id)
            )
            session.execute(delete(Patient).where(Patient.patient_id == patient.patient_id))
        session.execute(delete(AuditEvent).where(AuditEvent.actor_user_id == user.user_id))
        session.execute(delete(UserRole).where(UserRole.user_id == user.user_id))
        session.execute(delete(UserAccount).where(UserAccount.user_id == user.user_id))
        session.commit()


def test_sqlserver_patient_onboarding_idempotency_concurrency_and_me() -> None:
    subject_id = f"synthetic-onboard-{uuid.uuid4().hex[:12]}"
    factory = get_session_factory()

    with factory() as session:
        seed_canonical_roles(session)
        roles = set(session.execute(select(Role.role_name)).scalars().all())
        assert {"SuperAdmin", "HospitalAdmin", "Doctor", "Patient"}.issubset(roles)

    try:
        # Concurrent provisioning from two independent SQL Server sessions
        def _provision() -> tuple[int, int, bool]:
            with factory() as thread_session:
                repo = SqlIdentityRepository(thread_session)
                res = repo.provision_patient_account(
                    identity_provider=IdentityProvider.ENTRA_EXTERNAL_ID.value,
                    external_subject_id=subject_id,
                    email=f"{subject_id}@mediconnect.local",
                    display_name="Synthetic Patient",
                    first_name="Synthetic",
                    last_name="Patient",
                    sms_reminders_consent=False,
                    email_reminders_consent=False,
                    correlation_id=str(uuid.uuid4()),
                )
                return (
                    res.principal.user_id,
                    res.principal.patient_id or 0,
                    res.already_registered,
                )

        with ThreadPoolExecutor(max_workers=2) as pool:
            f1 = pool.submit(_provision)
            f2 = pool.submit(_provision)
            r1 = f1.result()
            r2 = f2.result()

        assert r1[0] == r2[0]
        assert r1[1] == r2[1] and r1[1] > 0
        assert {r1[2], r2[2]} == {False, True}

        # Verify persisted rows and consents in MediConnectDev
        with factory() as verify_session:
            user = verify_session.execute(
                select(UserAccount).where(
                    UserAccount.identity_provider == IdentityProvider.ENTRA_EXTERNAL_ID.value,
                    UserAccount.external_subject_id == subject_id,
                )
            ).scalar_one()
            consents = (
                verify_session.execute(
                    select(PatientConsent).where(PatientConsent.patient_id == r1[1])
                )
                .scalars()
                .all()
            )
            assert len(consents) == 1
            assert consents[0].consent_type == "PrivacyNotice"
            assert consents[0].policy_version == "1.0"
            assert consents[0].is_granted is True

            audits = (
                verify_session.execute(
                    select(AuditEvent).where(AuditEvent.actor_user_id == user.user_id)
                )
                .scalars()
                .all()
            )
            assert any(a.event_type == "PatientRegistered" for a in audits)

        # Verify GET /api/v1/identity/me returns 200 OK against live SQL Server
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
        with TestClient(app) as client:
            me_resp = client.get(
                "/api/v1/identity/me",
                headers={"Authorization": f"Bearer dev:patient:{subject_id}"},
            )
            assert me_resp.status_code == 200
            assert me_resp.json()["patient_id"] == r1[1]
            assert me_resp.json()["roles"] == ["Patient"]
    finally:
        _cleanup_synthetic_patient(subject_id)


def test_sqlserver_patient_onboarding_rolls_back_on_error(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    subject_id = f"synthetic-rollback-{uuid.uuid4().hex[:12]}"
    factory = get_session_factory()

    with factory() as session:
        repo = SqlIdentityRepository(session)
        original_flush = session.flush
        flush_calls = 0

        def failing_second_flush(*args: object, **kwargs: object) -> None:
            nonlocal flush_calls
            flush_calls += 1
            if flush_calls >= 2:
                raise RuntimeError("Simulated failure after UserAccount flush.")
            original_flush(*args, **kwargs)

        monkeypatch.setattr(session, "flush", failing_second_flush)
        try:
            with pytest.raises(RuntimeError, match="Simulated failure"):
                repo.provision_patient_account(
                    identity_provider=IdentityProvider.ENTRA_EXTERNAL_ID.value,
                    external_subject_id=subject_id,
                    email=None,
                    display_name="Rollback Test",
                    first_name="Rollback",
                    last_name="Test",
                    sms_reminders_consent=False,
                    email_reminders_consent=False,
                )

            # Verify zero partial rows committed
            with factory() as check_session:
                leftover = check_session.execute(
                    select(UserAccount).where(
                        UserAccount.external_subject_id == subject_id,
                    )
                ).scalar_one_or_none()
                assert leftover is None
        finally:
            _cleanup_synthetic_patient(subject_id)
