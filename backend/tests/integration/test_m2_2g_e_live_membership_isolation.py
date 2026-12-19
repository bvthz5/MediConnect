"""M2.2G-E: Live two-hospital membership contract & tenant isolation verification.

Targets ONLY MediConnectDev_PostM1_Test on Thaz\\MSSQLSERVER04 at revision d7e4b2a91c03.
Every test runs inside an outer SQL Server transaction that always rolls back in `finally`.
"""

import os
from collections.abc import Generator
from contextlib import contextmanager

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, select, text
from sqlalchemy.orm import Session

import app.database.models  # noqa: F401
from app.core.config import Settings, get_settings
from app.core.dependencies import get_current_user
from app.core.exceptions import AuthorizationError
from app.core.security import AuthenticatedUser
from app.database.connection import create_database_engine
from app.database.session import get_db_session
from app.main import create_app
from app.modules.doctor.models import Doctor
from app.modules.hospital.context import HospitalContextService, SqlHospitalTenantRepository
from app.modules.hospital.models import (
    Hospital,
    HospitalDoctor,
    HospitalMembership,
    HospitalPatient,
)
from app.modules.identity.models import Role, UserAccount, UserRole
from app.modules.patient.models import Patient
from app.shared.constants.roles import RoleName
from app.shared.constants.statuses import (
    AccountStatus,
    DoctorStatus,
    HospitalStatus,
    IdentityProvider,
)

EXPECTED_SERVER = r"Thaz\MSSQLSERVER04"
DISPOSABLE_DB = "MediConnectDev_PostM1_Test"
PROTECTED_DB = "MediConnectDev"
EXPECTED_REVISION = "d7e4b2a91c03"

pytestmark = pytest.mark.skipif(
    os.getenv("RUN_DB_INTEGRATION_TESTS") != "1",
    reason="Set RUN_DB_INTEGRATION_TESTS=1 to run live SQL Server integration tests.",
)


@contextmanager
def _isolated_sqlserver_session() -> Generator[Session, None, None]:
    settings = get_settings().model_copy(update={"db_name": DISPOSABLE_DB})
    engine: Engine = create_database_engine(settings)
    conn = engine.connect()
    outer_tx = conn.begin()
    session = Session(
        bind=conn,
        autoflush=False,
        autocommit=False,
        expire_on_commit=False,
        join_transaction_mode="create_savepoint",
    )
    try:
        row = session.execute(
            text(
                "SELECT @@SERVERNAME, DB_NAME(), "
                "CAST(DATABASEPROPERTYEX(DB_NAME(), 'Status') AS NVARCHAR(40))"
            )
        ).one()
        rev = str(session.execute(text("SELECT version_num FROM dbo.alembic_version")).scalar_one())
        assert str(row[0]) == EXPECTED_SERVER
        assert str(row[1]) != PROTECTED_DB
        assert str(row[1]) == DISPOSABLE_DB
        assert str(row[2]) == "ONLINE"
        assert rev == EXPECTED_REVISION
        yield session
    finally:
        session.close()
        outer_tx.rollback()
        conn.close()
        engine.dispose()


def _create_user_with_role(
    session: Session,
    *,
    subject_id: str,
    email: str,
    display_name: str,
    provider: IdentityProvider,
    role_name: RoleName,
) -> UserAccount:
    user = UserAccount(
        identity_provider=provider.value,
        external_subject_id=subject_id,
        email=email,
        display_name=display_name,
        account_status=AccountStatus.ACTIVE.value,
    )
    session.add(user)
    session.flush()
    role_id = session.execute(
        select(Role.role_id).where(Role.role_name == role_name.value)
    ).scalar_one()
    session.add(UserRole(user_id=user.user_id, role_id=role_id, is_active=True))
    session.flush()
    return user


def _make_api_client(session: Session, token_user: AuthenticatedUser) -> TestClient:
    settings = Settings(
        environment="local",
        auth_mode="dev_mock",
        dev_auth_allow_insecure_local=True,
        db_auth_mode="sql_password",
        db_host="localhost",
        db_port=1433,
        db_name=DISPOSABLE_DB,
        db_user="sa",
        db_password="UnusedInOverride!123",
        db_trust_server_certificate=True,
    )
    app = create_app(settings=settings)
    app.dependency_overrides[get_settings] = lambda: settings
    app.dependency_overrides[get_db_session] = lambda: session
    app.dependency_overrides[get_current_user] = lambda: token_user
    return TestClient(app)


def test_sqlserver_live_identity_me_hospital_memberships_all_roles() -> None:
    with _isolated_sqlserver_session() as session:
        role_ids = {
            name: session.execute(select(Role.role_id).where(Role.role_name == name)).scalar_one()
            for name in ("HospitalAdmin", "Doctor", "Patient", "SuperAdmin")
        }

        # Synthetic suspended hospital (rolled back at end of test)
        hosp_susp = Hospital(
            hospital_code="MEDICONNECT_SUSP_E",
            hospital_name="Suspended Test Hospital",
            registration_number="REG-SUSP-E-001",
            hospital_status=HospitalStatus.SUSPENDED.value,
        )
        session.add(hosp_susp)
        session.flush()

        # 1. HospitalAdmin A (Hospital 1 active + Suspended hospital -> only Hospital 1)
        adm_a = _create_user_with_role(
            session,
            subject_id="10000000-0000-4000-8000-000000000001",
            email="adm-a@m22ge.local",
            display_name="Admin A",
            provider=IdentityProvider.ENTRA_ID,
            role_name=RoleName.HOSPITAL_ADMIN,
        )
        session.add_all(
            [
                HospitalMembership(
                    hospital_id=1,
                    user_id=adm_a.user_id,
                    role_id=role_ids["HospitalAdmin"],
                    is_active=True,
                ),
                HospitalMembership(
                    hospital_id=2,
                    user_id=adm_a.user_id,
                    role_id=role_ids["HospitalAdmin"],
                    is_active=False,
                ),
                HospitalMembership(
                    hospital_id=hosp_susp.hospital_id,
                    user_id=adm_a.user_id,
                    role_id=role_ids["HospitalAdmin"],
                    is_active=True,
                ),
            ]
        )

        # 2. HospitalAdmin B (Hospital 2 only)
        adm_b = _create_user_with_role(
            session,
            subject_id="10000000-0000-4000-8000-000000000002",
            email="adm-b@m22ge.local",
            display_name="Admin B",
            provider=IdentityProvider.ENTRA_ID,
            role_name=RoleName.HOSPITAL_ADMIN,
        )
        session.add(
            HospitalMembership(
                hospital_id=2,
                user_id=adm_b.user_id,
                role_id=role_ids["HospitalAdmin"],
                is_active=True,
            )
        )

        # 3. Doctor AB (Hospital 1 & 2 active membership + active HospitalDoctor)
        doc_ab_user = _create_user_with_role(
            session,
            subject_id="10000000-0000-4000-8000-000000000003",
            email="doc-ab@m22ge.local",
            display_name="Doctor AB",
            provider=IdentityProvider.ENTRA_ID,
            role_name=RoleName.DOCTOR,
        )
        doc_ab = Doctor(
            user_id=doc_ab_user.user_id,
            first_name="Dr",
            last_name="AB",
            professional_registration_no="REG-M22GE-AB",
        )
        session.add(doc_ab)
        session.flush()
        session.add_all(
            [
                HospitalMembership(
                    hospital_id=1,
                    user_id=doc_ab_user.user_id,
                    role_id=role_ids["Doctor"],
                    is_active=True,
                ),
                HospitalMembership(
                    hospital_id=2,
                    user_id=doc_ab_user.user_id,
                    role_id=role_ids["Doctor"],
                    is_active=True,
                ),
                HospitalDoctor(
                    hospital_id=1,
                    doctor_id=doc_ab.doctor_id,
                    doctor_status=DoctorStatus.ACTIVE.value,
                ),
                HospitalDoctor(
                    hospital_id=2,
                    doctor_id=doc_ab.doctor_id,
                    doctor_status=DoctorStatus.ACTIVE.value,
                ),
            ]
        )

        # 4. Doctor Mismatch (Membership in 1, HospitalDoctor in 2 only -> [])
        doc_mis_user = _create_user_with_role(
            session,
            subject_id="10000000-0000-4000-8000-000000000004",
            email="doc-mis@m22ge.local",
            display_name="Doctor Mismatch",
            provider=IdentityProvider.ENTRA_ID,
            role_name=RoleName.DOCTOR,
        )
        doc_mis = Doctor(
            user_id=doc_mis_user.user_id,
            first_name="Dr",
            last_name="Mismatch",
            professional_registration_no="REG-M22GE-MIS",
        )
        session.add(doc_mis)
        session.flush()
        session.add_all(
            [
                HospitalMembership(
                    hospital_id=1,
                    user_id=doc_mis_user.user_id,
                    role_id=role_ids["Doctor"],
                    is_active=True,
                ),
                HospitalDoctor(
                    hospital_id=2,
                    doctor_id=doc_mis.doctor_id,
                    doctor_status=DoctorStatus.ACTIVE.value,
                ),
            ]
        )

        # 5. Patient A (Hospital 1 active, Hospital 2 inactive) & Patient B (Hospital 2 active)
        pat_a_user = _create_user_with_role(
            session,
            subject_id="20000000-0000-4000-8000-000000000001",
            email="pat-a@m22ge.local",
            display_name="Patient A",
            provider=IdentityProvider.ENTRA_EXTERNAL_ID,
            role_name=RoleName.PATIENT,
        )
        pat_a = Patient(
            user_id=pat_a_user.user_id,
            first_name="Pat",
            last_name="A",
        )
        session.add(pat_a)
        session.flush()
        session.add_all(
            [
                HospitalPatient(hospital_id=1, patient_id=pat_a.patient_id, is_active=True),
                HospitalPatient(hospital_id=2, patient_id=pat_a.patient_id, is_active=False),
            ]
        )

        # 6. SuperAdmin
        sup = _create_user_with_role(
            session,
            subject_id="10000000-0000-4000-8000-000000000099",
            email="sup@m22ge.local",
            display_name="Super Admin",
            provider=IdentityProvider.ENTRA_ID,
            role_name=RoleName.SUPER_ADMIN,
        )
        session.flush()

        # Verify /api/v1/identity/me for each identity
        client_adm_a = _make_api_client(
            session,
            AuthenticatedUser(
                subject_id=adm_a.external_subject_id,
                identity_provider=IdentityProvider.ENTRA_ID,
                email=adm_a.email,
                display_name=adm_a.display_name,
                roles=frozenset({RoleName.HOSPITAL_ADMIN}),
                mfa_verified=True,
            ),
        )
        r_adm_a = client_adm_a.get("/api/v1/identity/me", headers={"X-Hospital-ID": "999"})
        assert r_adm_a.status_code == 200
        assert [m["hospital_id"] for m in r_adm_a.json()["hospital_memberships"]] == [1]

        client_adm_b = _make_api_client(
            session,
            AuthenticatedUser(
                subject_id=adm_b.external_subject_id,
                identity_provider=IdentityProvider.ENTRA_ID,
                email=adm_b.email,
                display_name=adm_b.display_name,
                roles=frozenset({RoleName.HOSPITAL_ADMIN}),
                mfa_verified=True,
            ),
        )
        r_adm_b = client_adm_b.get("/api/v1/identity/me")
        assert r_adm_b.status_code == 200
        assert [m["hospital_id"] for m in r_adm_b.json()["hospital_memberships"]] == [2]

        client_doc_ab = _make_api_client(
            session,
            AuthenticatedUser(
                subject_id=doc_ab_user.external_subject_id,
                identity_provider=IdentityProvider.ENTRA_ID,
                email=doc_ab_user.email,
                display_name=doc_ab_user.display_name,
                roles=frozenset({RoleName.DOCTOR}),
                mfa_verified=True,
            ),
        )
        r_doc_ab = client_doc_ab.get("/api/v1/identity/me")
        assert r_doc_ab.status_code == 200
        assert [m["hospital_id"] for m in r_doc_ab.json()["hospital_memberships"]] == [1, 2]

        client_doc_mis = _make_api_client(
            session,
            AuthenticatedUser(
                subject_id=doc_mis_user.external_subject_id,
                identity_provider=IdentityProvider.ENTRA_ID,
                email=doc_mis_user.email,
                display_name=doc_mis_user.display_name,
                roles=frozenset({RoleName.DOCTOR}),
                mfa_verified=True,
            ),
        )
        r_doc_mis = client_doc_mis.get("/api/v1/identity/me")
        assert r_doc_mis.status_code == 200
        assert r_doc_mis.json()["hospital_memberships"] == []

        client_pat_a = _make_api_client(
            session,
            AuthenticatedUser(
                subject_id=pat_a_user.external_subject_id,
                identity_provider=IdentityProvider.ENTRA_EXTERNAL_ID,
                email=pat_a_user.email,
                display_name=pat_a_user.display_name,
                roles=frozenset({RoleName.PATIENT}),
                mfa_verified=False,
            ),
        )
        r_pat_a = client_pat_a.get("/api/v1/identity/me")
        assert r_pat_a.status_code == 200
        assert [m["hospital_id"] for m in r_pat_a.json()["hospital_memberships"]] == [1]

        client_sup = _make_api_client(
            session,
            AuthenticatedUser(
                subject_id=sup.external_subject_id,
                identity_provider=IdentityProvider.ENTRA_ID,
                email=sup.email,
                display_name=sup.display_name,
                roles=frozenset({RoleName.SUPER_ADMIN}),
                mfa_verified=True,
            ),
        )
        r_sup = client_sup.get("/api/v1/identity/me")
        assert r_sup.status_code == 200
        assert r_sup.json()["hospital_memberships"] == []

        # Hospital-context authorization checks on live SQL Server
        assert (
            client_adm_a.get(
                "/api/v1/reporting/admin-dashboard", headers={"X-Hospital-ID": "1"}
            ).status_code
            == 200
        )
        deny_foreign = client_adm_a.get(
            "/api/v1/reporting/admin-dashboard", headers={"X-Hospital-ID": "2"}
        )
        deny_unknown = client_adm_a.get(
            "/api/v1/reporting/admin-dashboard", headers={"X-Hospital-ID": "99999"}
        )
        assert deny_foreign.status_code == 403
        assert deny_unknown.status_code == 403
        assert (
            deny_foreign.json()["error"] == deny_unknown.json()["error"] == "hospital_access_denied"
        )
        assert (
            client_sup.get(
                "/api/v1/reporting/admin-dashboard", headers={"X-Hospital-ID": "1"}
            ).status_code
            == 403
        )

        # Doctor context & mid-session revocation
        ctx_svc = HospitalContextService(SqlHospitalTenantRepository(session))
        from app.modules.identity.repository import SqlIdentityRepository
        from app.modules.identity.service import IdentityService

        id_svc = IdentityService(SqlIdentityRepository(session))
        doc_ab_principal = id_svc.resolve_principal(
            AuthenticatedUser(
                subject_id=doc_ab_user.external_subject_id,
                identity_provider=IdentityProvider.ENTRA_ID,
                email=doc_ab_user.email,
                display_name=doc_ab_user.display_name,
                roles=frozenset({RoleName.DOCTOR}),
                mfa_verified=True,
            )
        )
        assert (
            ctx_svc.resolve_context(principal=doc_ab_principal, raw_hospital_id="1").hospital_id
            == 1
        )
        assert (
            ctx_svc.resolve_context(principal=doc_ab_principal, raw_hospital_id="2").hospital_id
            == 2
        )

        # Deactivate HospitalDoctor for Hospital 2 mid-session -> immediate denial
        hd2 = session.execute(
            select(HospitalDoctor).where(
                HospitalDoctor.hospital_id == 2, HospitalDoctor.doctor_id == doc_ab.doctor_id
            )
        ).scalar_one()
        hd2.doctor_status = DoctorStatus.INACTIVE.value
        session.flush()
        with pytest.raises(AuthorizationError) as rev_exc:
            ctx_svc.resolve_context(principal=doc_ab_principal, raw_hospital_id="2")
        assert rev_exc.value.error_code == "hospital_access_denied"


def test_sqlserver_m2_2g_h_missing_coverage_scenarios() -> None:
    """Cover Doctor A, Patient B, multi-HospitalAdmin, membership revocation, and MFA denial."""
    with _isolated_sqlserver_session() as session:
        from app.modules.identity.repository import SqlIdentityRepository
        from app.modules.identity.service import IdentityService

        role_ids = {
            name: session.execute(select(Role.role_id).where(Role.role_name == name)).scalar_one()
            for name in ("HospitalAdmin", "Doctor", "Patient")
        }

        # 1. Doctor A (single active Hospital 1 membership)
        doc_a_user = _create_user_with_role(
            session,
            subject_id="30000000-0000-4000-8000-000000000001",
            email="doc-a@m22gh.local",
            display_name="Doctor A",
            provider=IdentityProvider.ENTRA_ID,
            role_name=RoleName.DOCTOR,
        )
        doc_a = Doctor(
            user_id=doc_a_user.user_id,
            first_name="Doctor",
            last_name="A",
            professional_registration_no="REG-M22GH-DOC-A",
        )
        session.add(doc_a)
        session.flush()
        session.add_all(
            [
                HospitalMembership(
                    hospital_id=1,
                    user_id=doc_a_user.user_id,
                    role_id=role_ids["Doctor"],
                    is_active=True,
                ),
                HospitalDoctor(
                    hospital_id=1,
                    doctor_id=doc_a.doctor_id,
                    doctor_status=DoctorStatus.ACTIVE.value,
                ),
            ]
        )

        # 2. Patient B (single active Hospital 2 relationship)
        pat_b_user = _create_user_with_role(
            session,
            subject_id="40000000-0000-4000-8000-000000000002",
            email="pat-b@m22gh.local",
            display_name="Patient B",
            provider=IdentityProvider.ENTRA_EXTERNAL_ID,
            role_name=RoleName.PATIENT,
        )
        pat_b = Patient(user_id=pat_b_user.user_id, first_name="Patient", last_name="B")
        session.add(pat_b)
        session.flush()
        session.add(HospitalPatient(hospital_id=2, patient_id=pat_b.patient_id, is_active=True))

        # 3. HospitalAdmin Multi (active in BOTH Hospital 1 and Hospital 2)
        adm_multi = _create_user_with_role(
            session,
            subject_id="30000000-0000-4000-8000-000000000003",
            email="adm-multi@m22gh.local",
            display_name="Admin Multi",
            provider=IdentityProvider.ENTRA_ID,
            role_name=RoleName.HOSPITAL_ADMIN,
        )
        hm_multi_1 = HospitalMembership(
            hospital_id=1,
            user_id=adm_multi.user_id,
            role_id=role_ids["HospitalAdmin"],
            is_active=True,
        )
        hm_multi_2 = HospitalMembership(
            hospital_id=2,
            user_id=adm_multi.user_id,
            role_id=role_ids["HospitalAdmin"],
            is_active=True,
        )
        session.add_all([hm_multi_1, hm_multi_2])
        session.flush()

        ctx_svc = HospitalContextService(SqlHospitalTenantRepository(session))
        id_svc = IdentityService(SqlIdentityRepository(session))

        # Verify Doctor A single-hospital
        doc_a_token = AuthenticatedUser(
            subject_id=doc_a_user.external_subject_id,
            identity_provider=IdentityProvider.ENTRA_ID,
            email=doc_a_user.email,
            display_name=doc_a_user.display_name,
            roles=frozenset({RoleName.DOCTOR}),
            mfa_verified=True,
        )
        doc_a_client = _make_api_client(session, doc_a_token)
        assert [
            m["hospital_id"]
            for m in doc_a_client.get("/api/v1/identity/me").json()["hospital_memberships"]
        ] == [1]
        doc_a_principal = id_svc.resolve_principal(doc_a_token)
        assert (
            ctx_svc.resolve_context(principal=doc_a_principal, raw_hospital_id="1").hospital_id == 1
        )
        with pytest.raises(AuthorizationError):
            ctx_svc.resolve_context(principal=doc_a_principal, raw_hospital_id="2")

        # Verify Patient B single-hospital
        pat_b_token = AuthenticatedUser(
            subject_id=pat_b_user.external_subject_id,
            identity_provider=IdentityProvider.ENTRA_EXTERNAL_ID,
            email=pat_b_user.email,
            display_name=pat_b_user.display_name,
            roles=frozenset({RoleName.PATIENT}),
            mfa_verified=False,
        )
        pat_b_client = _make_api_client(session, pat_b_token)
        assert [
            m["hospital_id"]
            for m in pat_b_client.get("/api/v1/identity/me").json()["hospital_memberships"]
        ] == [2]
        pat_b_principal = id_svc.resolve_principal(pat_b_token)
        assert (
            ctx_svc.resolve_context(principal=pat_b_principal, raw_hospital_id="2").hospital_id == 2
        )
        with pytest.raises(AuthorizationError):
            ctx_svc.resolve_context(principal=pat_b_principal, raw_hospital_id="1")

        # Verify HospitalAdmin Multi -> [1, 2] and 200 on both reporting endpoints
        adm_multi_token = AuthenticatedUser(
            subject_id=adm_multi.external_subject_id,
            identity_provider=IdentityProvider.ENTRA_ID,
            email=adm_multi.email,
            display_name=adm_multi.display_name,
            roles=frozenset({RoleName.HOSPITAL_ADMIN}),
            mfa_verified=True,
        )
        adm_multi_client = _make_api_client(session, adm_multi_token)
        assert [
            m["hospital_id"]
            for m in adm_multi_client.get("/api/v1/identity/me").json()["hospital_memberships"]
        ] == [1, 2]
        assert (
            adm_multi_client.get(
                "/api/v1/reporting/admin-dashboard", headers={"X-Hospital-ID": "1"}
            ).status_code
            == 200
        )
        assert (
            adm_multi_client.get(
                "/api/v1/reporting/admin-dashboard", headers={"X-Hospital-ID": "2"}
            ).status_code
            == 200
        )

        # 4. Mid-session revocation of HospitalMembership.is_active for Hospital 2
        hm_multi_2.is_active = False
        session.flush()
        assert (
            adm_multi_client.get(
                "/api/v1/reporting/admin-dashboard", headers={"X-Hospital-ID": "2"}
            ).status_code
            == 403
        )
        assert (
            adm_multi_client.get(
                "/api/v1/reporting/admin-dashboard", headers={"X-Hospital-ID": "1"}
            ).status_code
            == 200
        )

        # 5. Live workforce MFA denial for HospitalAdmin and Doctor
        adm_no_mfa_token = AuthenticatedUser(
            subject_id=adm_multi.external_subject_id,
            identity_provider=IdentityProvider.ENTRA_ID,
            email=adm_multi.email,
            display_name=adm_multi.display_name,
            roles=frozenset({RoleName.HOSPITAL_ADMIN}),
            mfa_verified=False,
        )
        adm_no_mfa_client = _make_api_client(session, adm_no_mfa_token)
        assert adm_no_mfa_client.get("/api/v1/identity/me").status_code == 403
        assert (
            adm_no_mfa_client.get(
                "/api/v1/reporting/admin-dashboard", headers={"X-Hospital-ID": "1"}
            ).status_code
            == 403
        )

        doc_no_mfa_token = AuthenticatedUser(
            subject_id=doc_a_user.external_subject_id,
            identity_provider=IdentityProvider.ENTRA_ID,
            email=doc_a_user.email,
            display_name=doc_a_user.display_name,
            roles=frozenset({RoleName.DOCTOR}),
            mfa_verified=False,
        )
        doc_no_mfa_client = _make_api_client(session, doc_no_mfa_token)
        assert doc_no_mfa_client.get("/api/v1/identity/me").status_code == 403
        doc_no_mfa_principal = id_svc.resolve_principal(doc_no_mfa_token)
        with pytest.raises(AuthorizationError) as mfa_exc:
            ctx_svc.resolve_context(principal=doc_no_mfa_principal, raw_hospital_id="1")
        assert mfa_exc.value.error_code == "mfa_required"
