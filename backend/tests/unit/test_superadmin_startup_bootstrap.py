"""Tests for optional startup SuperAdmin bootstrap configuration and lifecycle."""

from __future__ import annotations

from unittest.mock import MagicMock, patch

import pytest
from pydantic import ValidationError
from sqlalchemy import create_engine, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, sessionmaker

import app.database.models  # noqa: F401
from app.core.config import Settings
from app.database import bootstrap
from app.modules.audit.models import AuditEvent
from app.modules.identity.bootstrap_superadmin import bootstrap_initial_superadmin
from app.modules.identity.models import Role, UserAccount, UserRole
from app.shared.constants.roles import RoleName
from app.shared.constants.statuses import AccountStatus, IdentityProvider

STAFF_TENANT = "0fce2308-ea37-48d6-9489-e2f6db9686ca"
ADMIN_OID = "c1b5d4f5-4193-4abb-9d90-5dab9eb12dc9"
ADMIN_EMAIL = "lead.admin@mediconnect.invalid"
ADMIN_NAME = "Lead Platform Admin"


def _base_local_settings(**overrides: object) -> Settings:
    base: dict[str, object] = {
        "environment": "local",
        "auth_mode": "entra",
        "entra_staff_tenant_id": STAFF_TENANT,
        "database_provider": "azure_sql",
        "database_url": (
            "mssql+pyodbc://mediconnect_app:app-secret-value@"
            "sql-mediconnect-dev.database.windows.net:1433/MediConnectBootstrapUnit"
            "?driver=ODBC+Driver+18+for+SQL+Server&Encrypt=yes&TrustServerCertificate=no"
        ),
        "db_auth_mode": "sql_password",
        "db_encrypt": True,
        "db_trust_server_certificate": False,
        "mediconnect_bootstrap_admin_enabled": True,
        "mediconnect_bootstrap_admin_oid": ADMIN_OID,
        "mediconnect_bootstrap_admin_email": ADMIN_EMAIL,
        "mediconnect_bootstrap_admin_name": ADMIN_NAME,
    }
    base.update(overrides)
    return Settings(_env_file=None, **base)  # type: ignore[arg-type]


def _in_memory_session_factory() -> sessionmaker[Session]:
    engine = create_engine("sqlite:///:memory:", future=True)
    with engine.begin() as conn:
        for ddl in (
            """
            CREATE TABLE Role (
                RoleID INTEGER PRIMARY KEY AUTOINCREMENT,
                RoleName TEXT NOT NULL UNIQUE,
                Description TEXT NULL
            )
            """,
            """
            CREATE TABLE UserAccount (
                UserID INTEGER PRIMARY KEY AUTOINCREMENT,
                IdentityProvider TEXT NOT NULL DEFAULT 'EntraID',
                ExternalSubjectID TEXT NOT NULL,
                Email TEXT NULL,
                DisplayName TEXT NOT NULL,
                AccountStatus TEXT NOT NULL DEFAULT 'Active',
                CreatedAt DATETIME DEFAULT CURRENT_TIMESTAMP,
                UpdatedAt DATETIME DEFAULT CURRENT_TIMESTAMP
            )
            """,
            """
            CREATE TABLE UserRole (
                UserRoleID INTEGER PRIMARY KEY AUTOINCREMENT,
                UserID INTEGER NOT NULL,
                RoleID INTEGER NOT NULL,
                IsActive INTEGER NOT NULL DEFAULT 1,
                AssignedAt DATETIME DEFAULT CURRENT_TIMESTAMP
            )
            """,
            """
            CREATE TABLE HospitalMembership (
                MembershipID INTEGER PRIMARY KEY AUTOINCREMENT,
                HospitalID INTEGER NOT NULL,
                UserID INTEGER NOT NULL,
                RoleID INTEGER NOT NULL,
                IsActive INTEGER NOT NULL DEFAULT 1,
                CreatedAt DATETIME DEFAULT CURRENT_TIMESTAMP
            )
            """,
            """
            CREATE TABLE AuditEvent (
                AuditEventID INTEGER PRIMARY KEY AUTOINCREMENT,
                HospitalID INTEGER NULL,
                ActorUserID INTEGER NULL,
                EventType TEXT NOT NULL,
                EntityName TEXT NOT NULL,
                EntityID TEXT NULL,
                EventSummary TEXT NOT NULL,
                CorrelationID TEXT NULL,
                OccurredAt DATETIME DEFAULT CURRENT_TIMESTAMP
            )
            """,
        ):
            conn.execute(text(ddl))
    factory = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)
    with factory() as db:
        for role_name in ("SuperAdmin", "HospitalAdmin", "Doctor", "Patient"):
            db.add(Role(role_name=role_name))
        db.commit()
    return factory


def test_1_disabled_bootstrap_does_nothing() -> None:
    cfg = _base_local_settings(
        mediconnect_bootstrap_admin_enabled=False,
        mediconnect_bootstrap_admin_oid="",
        mediconnect_bootstrap_admin_email="",
        mediconnect_bootstrap_admin_name="",
    )
    with patch.object(bootstrap, "create_database_engine") as eng_mock:
        assert bootstrap.ensure_initial_superadmin_on_startup(cfg) is False
    eng_mock.assert_not_called()


def test_2_missing_configuration_rejected() -> None:
    with pytest.raises(ValidationError, match="MEDICONNECT_BOOTSTRAP_ADMIN_OID"):
        _base_local_settings(mediconnect_bootstrap_admin_oid="")

    with pytest.raises(ValidationError, match="MEDICONNECT_BOOTSTRAP_ADMIN_OID"):
        _base_local_settings(mediconnect_bootstrap_admin_email="")

    with pytest.raises(ValidationError, match="MEDICONNECT_BOOTSTRAP_ADMIN_OID"):
        _base_local_settings(mediconnect_bootstrap_admin_name="")

    with pytest.raises(ValidationError, match="ENTRA_STAFF_TENANT_ID"):
        _base_local_settings(entra_staff_tenant_id="")


def test_3_invalid_object_id_rejected() -> None:
    with pytest.raises(ValidationError, match="valid Entra Object ID UUID"):
        _base_local_settings(mediconnect_bootstrap_admin_oid="not-a-valid-guid")


def test_4_and_5_first_time_provisioning_and_repeated_startup_idempotent() -> None:
    factory = _in_memory_session_factory()

    with factory() as db:
        first = bootstrap_initial_superadmin(
            db,
            external_subject_id=ADMIN_OID,
            email=ADMIN_EMAIL,
            display_name=ADMIN_NAME,
            deactivate_hospital_admin_role=False,
            preserve_existing_account=True,
        )
        assert first.changed is True
        assert first.current_roles == ("SuperAdmin",)
        assert first.active_hospital_memberships == 0

    with factory() as db:
        second = bootstrap_initial_superadmin(
            db,
            external_subject_id=ADMIN_OID,
            email=ADMIN_EMAIL,
            display_name=ADMIN_NAME,
            deactivate_hospital_admin_role=False,
            preserve_existing_account=True,
        )
        assert second.changed is False
        assert second.current_roles == ("SuperAdmin",)

        users = list(db.execute(select(UserAccount)).scalars())
        assert len(users) == 1
        audits = list(db.execute(select(AuditEvent)).scalars())
        assert len(audits) == 1
        assert audits[0].event_type == "StaffAccountProvisioned"


def test_6_duplicate_identity_does_not_create_second_user() -> None:
    factory = _in_memory_session_factory()
    with factory() as db:
        r1 = bootstrap_initial_superadmin(
            db,
            external_subject_id=ADMIN_OID,
            email=ADMIN_EMAIL,
            display_name=ADMIN_NAME,
            preserve_existing_account=True,
        )
        r2 = bootstrap_initial_superadmin(
            db,
            external_subject_id=ADMIN_OID.upper(),
            email=ADMIN_EMAIL,
            display_name="Different Name Ignored",
            preserve_existing_account=True,
        )
        assert r1.user_id == r2.user_id
        assert r2.changed is False
        assert db.execute(select(UserAccount)).scalars().all()[0].display_name == ADMIN_NAME


def test_7_duplicate_email_conflict_rejected() -> None:
    factory = _in_memory_session_factory()
    with factory() as db:
        bootstrap_initial_superadmin(
            db,
            external_subject_id=ADMIN_OID,
            email=ADMIN_EMAIL,
            display_name=ADMIN_NAME,
            preserve_existing_account=True,
        )
        with pytest.raises(ValueError, match="already uses this email"):
            bootstrap_initial_superadmin(
                db,
                external_subject_id="99999999-9999-4999-8999-999999999999",
                email=ADMIN_EMAIL.upper(),
                display_name="Hijack Attempt",
                preserve_existing_account=True,
            )


def test_8_concurrent_startup_applock_and_integrity_error_handled_safely() -> None:
    cfg = _base_local_settings()
    conn = MagicMock()
    conn.execute.side_effect = [
        MagicMock(scalar_one=MagicMock(return_value=0)),  # sp_getapplock acquired
        MagicMock(),  # sp_releaseapplock
    ]
    cm = MagicMock()
    cm.__enter__.return_value = conn
    cm.__exit__.return_value = False
    engine = MagicMock()
    engine.connect.return_value = cm

    with (
        patch.object(bootstrap, "create_database_engine", return_value=engine),
        patch.object(
            bootstrap,
            "bootstrap_initial_superadmin",
            side_effect=IntegrityError("INSERT", {}, Exception("UQ_UserAccount_ExternalIdentity")),
        ),
    ):
        assert bootstrap.ensure_initial_superadmin_on_startup(cfg) is False

    engine.dispose.assert_called_once()


def test_9_production_environment_rejects_bootstrap_admin() -> None:
    with pytest.raises(ValidationError, match="MEDICONNECT_BOOTSTRAP_ADMIN_ENABLED"):
        Settings(
            _env_file=None,
            environment="production",
            database_provider="azure_sql",
            database_url=(
                "mssql+pyodbc://@sql-mc-prod.database.windows.net:1433/MediConnectProd"
                "?driver=ODBC+Driver+18+for+SQL+Server&Encrypt=yes&TrustServerCertificate=no"
            ),
            db_auth_mode="entra_managed_identity",
            db_trust_server_certificate=False,
            debug=False,
            entra_staff_tenant_id=STAFF_TENANT,
            entra_staff_issuer=f"https://login.microsoftonline.com/{STAFF_TENANT}/v2.0",
            entra_staff_audience="api://staff",
            entra_patient_issuer="https://22222222-2222-2222-2222-222222222222.ciamlogin.com/22222222-2222-2222-2222-222222222222/v2.0",
            entra_patient_audience="api://patient",
            mediconnect_bootstrap_admin_enabled=True,
            mediconnect_bootstrap_admin_oid=ADMIN_OID,
            mediconnect_bootstrap_admin_email=ADMIN_EMAIL,
            mediconnect_bootstrap_admin_name=ADMIN_NAME,
        )


def test_10_existing_account_preserved_without_overwriting_roles_or_status() -> None:
    factory = _in_memory_session_factory()
    with factory() as db:
        doc_role = db.execute(
            select(Role).where(Role.role_name == RoleName.DOCTOR.value)
        ).scalar_one()
        existing = UserAccount(
            identity_provider=IdentityProvider.ENTRA_ID.value,
            external_subject_id=ADMIN_OID,
            email="existing.doctor@mediconnect.invalid",
            display_name="Existing Doctor",
            account_status=AccountStatus.DISABLED.value,
        )
        db.add(existing)
        db.flush()
        db.add(UserRole(user_id=existing.user_id, role_id=doc_role.role_id, is_active=True))
        db.commit()

        res = bootstrap_initial_superadmin(
            db,
            external_subject_id=ADMIN_OID,
            email=ADMIN_EMAIL,
            display_name=ADMIN_NAME,
            deactivate_hospital_admin_role=False,
            preserve_existing_account=True,
        )
        assert res.changed is False
        assert res.current_roles == ("Doctor",)
        reloaded = db.execute(
            select(UserAccount).where(UserAccount.user_id == existing.user_id)
        ).scalar_one()
        assert reloaded.account_status == AccountStatus.DISABLED.value
        assert reloaded.email == "existing.doctor@mediconnect.invalid"


def test_bootstrap_secrets_never_appear_in_settings_repr() -> None:
    cfg = _base_local_settings()
    text_repr = repr(cfg)
    assert ADMIN_OID not in text_repr
    assert ADMIN_EMAIL not in text_repr
    assert ADMIN_NAME not in text_repr
