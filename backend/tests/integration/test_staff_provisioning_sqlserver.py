"""Live SQL Server integration tests for Workforce (EntraID) staff provisioning."""

import os
import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete, select

from app.core.config import get_settings
from app.core.exceptions import ConflictError
from app.database.session import get_session_factory
from app.main import create_app
from app.modules.audit.models import AuditEvent
from app.modules.identity.models import UserAccount, UserRole
from app.modules.identity.seed import seed_canonical_roles
from app.modules.identity.staff_cli import provision_staff_account, validate_staff_input
from app.modules.patient.models import Patient, PatientConsent
from app.shared.constants.statuses import AccountStatus, IdentityProvider

pytestmark = pytest.mark.skipif(
    os.getenv("RUN_DB_INTEGRATION_TESTS") != "1",
    reason="Set RUN_DB_INTEGRATION_TESTS=1 with a running SQL Server / Azure SQL instance.",
)


def _cleanup_staff_oid(entra_oid: str) -> None:
    factory = get_session_factory()
    with factory() as session:
        user = session.execute(
            select(UserAccount).where(
                UserAccount.identity_provider == IdentityProvider.ENTRA_ID.value,
                UserAccount.external_subject_id == entra_oid,
            )
        ).scalar_one_or_none()
        if user is None:
            return
        session.execute(
            delete(AuditEvent).where(
                AuditEvent.entity_name == "UserAccount",
                AuditEvent.entity_id == str(user.user_id),
            )
        )
        session.execute(delete(UserRole).where(UserRole.user_id == user.user_id))
        session.execute(delete(UserAccount).where(UserAccount.user_id == user.user_id))
        session.commit()


def test_sqlserver_staff_provisioning_dry_run_idempotency_conflicts_and_me() -> None:
    doc_oid = f"synthetic-doc-{uuid.uuid4().hex[:12]}"
    adm_oid = f"synthetic-adm-{uuid.uuid4().hex[:12]}"
    other_oid = f"synthetic-other-{uuid.uuid4().hex[:12]}"
    factory = get_session_factory()

    with factory() as session:
        seed_canonical_roles(session)

    try:
        doc_input = validate_staff_input(
            entra_oid=doc_oid,
            display_name="Dr. Synthetic Test",
            email=f"{doc_oid}@hospital.local",
            role="Doctor",
        )
        adm_input = validate_staff_input(
            entra_oid=adm_oid,
            display_name="Admin Synthetic Test",
            email=f"{adm_oid}@hospital.local",
            role="Admin",
        )

        # 1. Dry-run makes zero DB writes
        with factory() as session:
            dry_res = provision_staff_account(session, doc_input, dry_run=True)
            assert dry_res.dry_run is True
            assert dry_res.user_id is None
            assert dry_res.already_provisioned is False

        with factory() as session:
            assert (
                session.execute(
                    select(UserAccount).where(UserAccount.external_subject_id == doc_oid)
                ).scalar_one_or_none()
                is None
            )

        # 2. Provision Doctor & Admin atomically
        with factory() as session:
            doc_res = provision_staff_account(session, doc_input)
            assert doc_res.already_provisioned is False
            assert doc_res.user_id is not None

            adm_res = provision_staff_account(session, adm_input)
            assert adm_res.already_provisioned is False
            assert adm_res.user_id is not None

            # Verify zero Patient or PatientConsent rows created for staff
            assert (
                session.execute(
                    select(Patient).where(Patient.user_id.in_([doc_res.user_id, adm_res.user_id]))
                ).scalar_one_or_none()
                is None
            )
            assert (
                session.execute(
                    select(PatientConsent)
                    .join(Patient, Patient.patient_id == PatientConsent.patient_id)
                    .where(Patient.user_id.in_([doc_res.user_id, adm_res.user_id]))
                ).scalar_one_or_none()
                is None
            )

        # 3. Idempotent repeat call
        with factory() as session:
            repeat_res = provision_staff_account(session, doc_input)
            assert repeat_res.already_provisioned is True
            assert repeat_res.user_id == doc_res.user_id

        # 4. Conflict rejections: role change, metadata conflict, email collision
        with factory() as session:
            with pytest.raises(ConflictError, match="refusing to silently change roles"):
                provision_staff_account(
                    session,
                    validate_staff_input(
                        entra_oid=doc_oid,
                        display_name="Dr. Synthetic Test",
                        email=f"{doc_oid}@hospital.local",
                        role="Admin",
                    ),
                )

            with pytest.raises(ConflictError, match="metadata conflicts"):
                provision_staff_account(
                    session,
                    validate_staff_input(
                        entra_oid=doc_oid,
                        display_name="Different Name",
                        email=f"{doc_oid}@hospital.local",
                        role="Doctor",
                    ),
                )

            with pytest.raises(ConflictError, match="different Object ID"):
                provision_staff_account(
                    session,
                    validate_staff_input(
                        entra_oid=other_oid,
                        display_name="Other Person",
                        email=f"{doc_oid}@hospital.local",
                        role="Doctor",
                    ),
                )

        # 5. Inactive account rejection
        with factory() as session:
            adm_row = session.execute(
                select(UserAccount).where(UserAccount.external_subject_id == adm_oid)
            ).scalar_one()
            adm_row.account_status = AccountStatus.DISABLED.value
            session.commit()

            with pytest.raises(ConflictError, match="Disabled"):
                provision_staff_account(session, adm_input)

            adm_row.account_status = AccountStatus.ACTIVE.value
            session.commit()

        # 6. Verify /api/v1/identity/me returns 200 for both Doctor and Admin with MFA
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
            doc_me = client.get(
                "/api/v1/identity/me",
                headers={"Authorization": f"Bearer dev:doctor:{doc_oid}:mfa"},
            )
            assert doc_me.status_code == 200
            assert doc_me.json()["roles"] == ["Doctor"]

            adm_me = client.get(
                "/api/v1/identity/me",
                headers={"Authorization": f"Bearer dev:admin:{adm_oid}:mfa"},
            )
            assert adm_me.status_code == 200
            assert adm_me.json()["roles"] == ["Admin"]
    finally:
        _cleanup_staff_oid(doc_oid)
        _cleanup_staff_oid(adm_oid)
        _cleanup_staff_oid(other_oid)


def test_sqlserver_staff_provisioning_rolls_back_on_error(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    oid = f"synthetic-staff-rb-{uuid.uuid4().hex[:12]}"
    factory = get_session_factory()

    with factory() as session:
        staff_input = validate_staff_input(
            entra_oid=oid,
            display_name="Rollback Staff",
            email=f"{oid}@hospital.local",
            role="Doctor",
        )
        original_commit = session.commit

        def failing_commit() -> None:
            raise RuntimeError("Simulated commit failure.")

        monkeypatch.setattr(session, "commit", failing_commit)
        try:
            with pytest.raises(RuntimeError, match="Simulated commit failure"):
                provision_staff_account(session, staff_input)
        finally:
            monkeypatch.setattr(session, "commit", original_commit)

        with factory() as verify_session:
            leftover = verify_session.execute(
                select(UserAccount).where(UserAccount.external_subject_id == oid)
            ).scalar_one_or_none()
            assert leftover is None
