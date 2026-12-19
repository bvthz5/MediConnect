"""Live SQL Server integration tests for Hospital Configuration (Option A)."""

import os
import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete, select

from app.core.config import get_settings
from app.database.session import get_session_factory
from app.main import create_app
from app.modules.audit.models import AuditEvent
from app.modules.hospital.models import HospitalConfiguration
from app.modules.hospital.registry import ALLOWED_CONFIG_KEYS
from app.modules.hospital.repository import SqlHospitalRepository
from app.modules.identity.models import Role, UserAccount, UserRole
from app.modules.identity.seed import seed_canonical_roles
from app.shared.constants.roles import RoleName
from app.shared.constants.statuses import AccountStatus, IdentityProvider

pytestmark = pytest.mark.skipif(
    os.getenv("RUN_DB_INTEGRATION_TESTS") != "1",
    reason="Set RUN_DB_INTEGRATION_TESTS=1 with a running SQL Server / Azure SQL instance.",
)


def test_sqlserver_hospital_configuration_lifecycle_and_audit_events() -> None:
    suffix = uuid.uuid4().hex[:8]
    admin_sub = f"synth-hc-adm-{suffix}"
    factory = get_session_factory()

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

    admin_user_id: int | None = None
    unrelated_key = f"unrelated.hc4.{suffix}"
    snapshot: list[tuple[str, str, str | None]] = []

    try:
        with factory() as session:
            seed_canonical_roles(session)
            admin_role = session.execute(
                select(Role).where(Role.role_name == RoleName.HOSPITAL_ADMIN.value)
            ).scalar_one()

            # Snapshot any pre-existing rows so we restore cleanly on exit
            existing = (
                session.execute(
                    select(HospitalConfiguration).where(
                        HospitalConfiguration.config_key.in_(ALLOWED_CONFIG_KEYS)
                    )
                )
                .scalars()
                .all()
            )
            snapshot = [(row.config_key, row.config_value, row.description) for row in existing]
            session.execute(
                delete(HospitalConfiguration).where(
                    HospitalConfiguration.config_key.in_(ALLOWED_CONFIG_KEYS)
                )
            )

            admin_user = UserAccount(
                identity_provider=IdentityProvider.ENTRA_ID.value,
                external_subject_id=admin_sub,
                email=f"{admin_sub}@mediconnect.local",
                display_name="Synthetic HC Admin",
                account_status=AccountStatus.ACTIVE.value,
            )
            session.add(admin_user)
            session.flush()
            admin_user_id = admin_user.user_id
            session.add(
                UserRole(user_id=admin_user.user_id, role_id=admin_role.role_id, is_active=True)
            )
            session.add(
                HospitalConfiguration(
                    config_key=unrelated_key,
                    config_value="keep-untouched",
                    description="HC4 unrelated row test",
                )
            )
            session.commit()

        headers = {"Authorization": f"Bearer dev:hospitaladmin:{admin_sub}:mfa"}
        with TestClient(app) as client:
            # 0. Empty state + activate rejected + validate writes nothing
            empty_get = client.get("/api/v1/hospital/configuration", headers=headers)
            assert empty_get.status_code == 200
            assert empty_get.json()["is_configured"] is False
            assert (
                client.post("/api/v1/hospital/configuration/activate", headers=headers).status_code
                == 422
            )
            val_resp = client.post(
                "/api/v1/hospital/configuration/validate",
                headers=headers,
                json={
                    "profile": {
                        "name": f"MediConnect Test Hospital {suffix}",
                        "registration_number": f"REG-{suffix}",
                    },
                    "contact": {"email": "ops@mediconnect.test", "phone": "+1 555 019 9988"},
                    "address": {
                        "line1": "200 Care Blvd",
                        "line2": "Suite 400",
                        "city": "Seattle",
                        "state": "WA",
                        "country": "United States",
                        "postal_code": "98101",
                    },
                },
            )
            assert val_resp.status_code == 200
            assert (
                client.get("/api/v1/hospital/configuration", headers=headers).json()[
                    "is_configured"
                ]
                is False
            )

            # 1. Create
            base_payload = {
                "profile": {
                    "name": f"MediConnect Test Hospital {suffix}",
                    "registration_number": f"REG-{suffix}",
                },
                "contact": {
                    "email": "ops@mediconnect.test",
                    "phone": "+1 555 019 9988",
                },
                "address": {
                    "line1": "200 Care Blvd",
                    "line2": "Suite 400",
                    "city": "Seattle",
                    "state": "WA",
                    "country": "United States",
                    "postal_code": "98101",
                },
            }
            create_resp = client.put(
                "/api/v1/hospital/configuration",
                headers=headers,
                json=base_payload,
            )
            assert create_resp.status_code == 200
            assert create_resp.json()["is_active"] is False

            # 2. Activate
            act_resp = client.post("/api/v1/hospital/configuration/activate", headers=headers)
            assert act_resp.status_code == 200
            assert act_resp.json()["is_active"] is True

            # 3. Update contact info while active (preserves is_active=True)
            updated_payload = {
                **base_payload,
                "contact": {"email": "updated@mediconnect.test", "phone": "+1 555 019 1122"},
            }
            upd_resp = client.put(
                "/api/v1/hospital/configuration",
                headers=headers,
                json=updated_payload,
            )
            assert upd_resp.status_code == 200
            assert upd_resp.json()["contact"]["email"] == "updated@mediconnect.test"
            assert upd_resp.json()["is_active"] is True

            # 4. Excessively long field rejected (422) without mutating saved data
            too_long = {
                **updated_payload,
                "profile": {"name": "H" * 151, "registration_number": f"REG-{suffix}"},
            }
            assert (
                client.put(
                    "/api/v1/hospital/configuration", headers=headers, json=too_long
                ).status_code
                == 422
            )

            # 5. Deactivate (preserves data)
            deact_resp = client.post("/api/v1/hospital/configuration/deactivate", headers=headers)
            assert deact_resp.status_code == 200
            assert deact_resp.json()["is_active"] is False

            # 6. Read back from SQL Server
            get_resp = client.get("/api/v1/hospital/configuration", headers=headers)
            assert get_resp.status_code == 200
            assert get_resp.json()["profile"]["name"] == f"MediConnect Test Hospital {suffix}"
            assert get_resp.json()["contact"]["email"] == "updated@mediconnect.test"

        # Verify AuditEvent rows & unrelated row preservation in SQL Server
        with factory() as session:
            unrelated = session.execute(
                select(HospitalConfiguration).where(
                    HospitalConfiguration.config_key == unrelated_key
                )
            ).scalar_one_or_none()
            assert unrelated is not None
            assert unrelated.config_value == "keep-untouched"

            events = (
                session.execute(
                    select(AuditEvent.event_type)
                    .where(AuditEvent.actor_user_id == admin_user_id)
                    .order_by(AuditEvent.audit_event_id.asc())
                )
                .scalars()
                .all()
            )
            assert events == [
                "HospitalConfigurationCreated",
                "HospitalConfigurationActivated",
                "HospitalConfigurationUpdated",
                "HospitalConfigurationDeactivated",
            ]
    finally:
        app.dependency_overrides.clear()
        with factory() as session:
            session.execute(
                delete(HospitalConfiguration).where(
                    HospitalConfiguration.config_key == unrelated_key
                )
            )
            session.execute(
                delete(HospitalConfiguration).where(
                    HospitalConfiguration.config_key.in_(ALLOWED_CONFIG_KEYS)
                )
            )
            for key, value, desc in snapshot:
                session.add(
                    HospitalConfiguration(
                        config_key=key,
                        config_value=value,
                        description=desc,
                    )
                )
            if admin_user_id is not None:
                session.execute(delete(AuditEvent).where(AuditEvent.actor_user_id == admin_user_id))
                session.execute(delete(UserRole).where(UserRole.user_id == admin_user_id))
                session.execute(delete(UserAccount).where(UserAccount.user_id == admin_user_id))
            session.commit()


def test_sqlserver_hospital_configuration_rolls_back_on_commit_error(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    factory = get_session_factory()
    with factory() as session:
        before_count = len(
            session.execute(
                select(HospitalConfiguration).where(
                    HospitalConfiguration.config_key.in_(ALLOWED_CONFIG_KEYS)
                )
            )
            .scalars()
            .all()
        )
        repo = SqlHospitalRepository(session)

        def _boom() -> None:
            raise RuntimeError("Simulated commit failure")

        monkeypatch.setattr(session, "commit", _boom)
        with pytest.raises(RuntimeError, match="Simulated commit failure"):
            repo.upsert_canonical_entries(
                entries={"hospital.profile.name": "Should Rollback"},
                optional_keys_to_delete=(),
                actor_user_id=None,
                event_type="HospitalConfigurationCreated",
                event_summary="Rollback test",
            )

        after_count = len(
            session.execute(
                select(HospitalConfiguration).where(
                    HospitalConfiguration.config_key.in_(ALLOWED_CONFIG_KEYS)
                )
            )
            .scalars()
            .all()
        )
        assert after_count == before_count
