"""Live SQL Server two-hospital tenant isolation integration tests.

Targets ONLY a disposable SQL Server database (``MediConnect_TwoHospital_ValTest``), NEVER
``MediConnectDev``. Runs the full Alembic migration chain to head and drops the disposable
database cleanly in module teardown.
"""

from __future__ import annotations

import os
from collections.abc import Generator
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import UTC, date, datetime
from urllib.parse import quote_plus

import pytest
from sqlalchemy import Engine, create_engine, pool, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, sessionmaker

import app.database.models  # noqa: F401
from app.core.config import Settings, get_settings
from app.core.exceptions import AuthorizationError
from app.database.bootstrap import initialize_database_on_startup
from app.database.connection import create_database_engine
from app.modules.doctor.models import Doctor
from app.modules.hospital.context import HospitalContextService, SqlHospitalTenantRepository
from app.modules.hospital.models import (
    Department,
    DepartmentSpecialization,
    Hospital,
    HospitalDoctor,
    HospitalMembership,
    HospitalPatient,
    HospitalSpecialization,
    Specialization,
)
from app.modules.hospital.repository import SqlHospitalRepository
from app.modules.hospital.schemas import (
    HospitalAddressPayload,
    HospitalConfigurationUpsertRequest,
    HospitalContactPayload,
    HospitalProfilePayload,
)
from app.modules.hospital.service import HospitalConfigurationService
from app.modules.identity.models import Role, UserAccount
from app.modules.identity.schemas import AuthenticatedPrincipal
from app.modules.patient.models import Patient
from app.modules.reporting.repository import SqlReportingRepository
from app.modules.reporting.service import ReportingService
from app.modules.scheduling.models import AppointmentSlot, HospitalHoliday
from app.shared.constants.roles import RoleName
from app.shared.constants.statuses import AccountStatus, HospitalStatus, IdentityProvider

DISPOSABLE_DB = "MediConnect_TwoHospital_ValTest"
PROTECTED_DB = "MediConnectDev"
EXPECTED_REVISION = "b3c4d5e6f7a8"

pytestmark = pytest.mark.skipif(
    os.getenv("RUN_DB_INTEGRATION_TESTS") != "1",
    reason="Set RUN_DB_INTEGRATION_TESTS=1 to run live SQL Server integration tests.",
)


@dataclass(frozen=True)
class TwoHospitalSqlEnv:
    engine: Engine
    hospital_a_id: int
    hospital_b_id: int
    admin_a_user_id: int
    admin_b_user_id: int
    doctor_a_user_id: int
    doctor_a_id: int
    doctor_b_user_id: int
    doctor_b_id: int
    patient_user_id: int
    patient_id: int
    dept_a_id: int


def _disposable_settings() -> Settings:
    base = get_settings()
    assert DISPOSABLE_DB != PROTECTED_DB
    return base.model_copy(
        update={
            "db_name": DISPOSABLE_DB,
            "environment": "local",
            "auth_mode": "dev_mock",
            "dev_auth_allow_insecure_local": True,
            "db_auto_create": True,
            "db_auto_migrate": True,
            "db_auto_seed": True,
            "mediconnect_bootstrap_admin_enabled": False,
        }
    )


def _drop_disposable_db(settings: Settings) -> None:
    assert settings.db_name == DISPOSABLE_DB
    assert settings.db_name != PROTECTED_DB
    odbc_str = settings.build_bootstrap_odbc_connection_string(database="master")
    engine = create_engine(
        f"mssql+pyodbc:///?odbc_connect={quote_plus(odbc_str)}",
        isolation_level="AUTOCOMMIT",
        poolclass=pool.NullPool,
        future=True,
    )
    try:
        safe = DISPOSABLE_DB.replace("]", "]]")
        with engine.connect() as conn:
            conn.execute(
                text(
                    f"IF DB_ID('{DISPOSABLE_DB}') IS NOT NULL "
                    f"BEGIN "
                    f"ALTER DATABASE [{safe}] SET SINGLE_USER WITH ROLLBACK IMMEDIATE; "
                    f"DROP DATABASE [{safe}]; "
                    f"END"
                )
            )
    finally:
        engine.dispose()


@pytest.fixture(scope="module")
def two_hospital_sql_env() -> Generator[TwoHospitalSqlEnv, None, None]:
    settings = _disposable_settings()
    _drop_disposable_db(settings)
    init_status = initialize_database_on_startup(settings)
    assert init_status.status == "ready"

    engine = create_database_engine(settings)
    sf = sessionmaker(bind=engine, autoflush=False, autocommit=False, future=True)

    try:
        with sf() as db:
            ha = Hospital(
                hospital_code="MEDICONNECT_TEST",
                hospital_name="Alpha Isolation Hospital",
                registration_number="ISO-REG-A",
                hospital_status=HospitalStatus.ACTIVE.value,
            )
            hb = Hospital(
                hospital_code="MEDICONNECT_TEST_B",
                hospital_name="Beta Isolation Hospital",
                registration_number="ISO-REG-B",
                hospital_status=HospitalStatus.ACTIVE.value,
            )
            db.add_all([ha, hb])
            db.flush()

            ua = UserAccount(
                identity_provider=IdentityProvider.ENTRA_ID.value,
                external_subject_id="iso-admin-a",
                email="iso-admin-a@mediconnect.invalid",
                display_name="Isolation Admin A",
                account_status=AccountStatus.ACTIVE.value,
            )
            ub = UserAccount(
                identity_provider=IdentityProvider.ENTRA_ID.value,
                external_subject_id="iso-admin-b",
                email="iso-admin-b@mediconnect.invalid",
                display_name="Isolation Admin B",
                account_status=AccountStatus.ACTIVE.value,
            )
            ud1 = UserAccount(
                identity_provider=IdentityProvider.ENTRA_ID.value,
                external_subject_id="iso-doc-a",
                email="iso-doc-a@mediconnect.invalid",
                display_name="Isolation Doctor A",
                account_status=AccountStatus.ACTIVE.value,
            )
            ud2 = UserAccount(
                identity_provider=IdentityProvider.ENTRA_ID.value,
                external_subject_id="iso-doc-b",
                email="iso-doc-b@mediconnect.invalid",
                display_name="Isolation Doctor B",
                account_status=AccountStatus.ACTIVE.value,
            )
            upat = UserAccount(
                identity_provider=IdentityProvider.ENTRA_EXTERNAL_ID.value,
                external_subject_id="iso-pat-1",
                email="iso-pat-1@mediconnect.invalid",
                display_name="Isolation Patient 1",
                account_status=AccountStatus.ACTIVE.value,
            )
            db.add_all([ua, ub, ud1, ud2, upat])
            db.flush()

            doc_a = Doctor(
                user_id=ud1.user_id,
                first_name="Asha",
                last_name="Menon",
                professional_registration_no="ISO-KMC-101",
            )
            doc_b = Doctor(
                user_id=ud2.user_id,
                first_name="Rohan",
                last_name="Das",
                professional_registration_no="ISO-KMC-202",
            )
            pat = Patient(
                user_id=upat.user_id,
                first_name="Neha",
                last_name="Paul",
            )
            dept_a1 = Department(
                hospital_id=ha.hospital_id,
                department_name="Cardiology",
                is_active=True,
            )
            dept_a2 = Department(
                hospital_id=ha.hospital_id,
                department_name="Neurology",
                is_active=True,
            )
            db.add_all([doc_a, doc_b, pat, dept_a1, dept_a2])
            db.commit()

            env = TwoHospitalSqlEnv(
                engine=engine,
                hospital_a_id=ha.hospital_id,
                hospital_b_id=hb.hospital_id,
                admin_a_user_id=ua.user_id,
                admin_b_user_id=ub.user_id,
                doctor_a_user_id=ud1.user_id,
                doctor_a_id=doc_a.doctor_id,
                doctor_b_user_id=ud2.user_id,
                doctor_b_id=doc_b.doctor_id,
                patient_user_id=upat.user_id,
                patient_id=pat.patient_id,
                dept_a_id=dept_a1.department_id,
            )
        yield env
    finally:
        engine.dispose()
        _drop_disposable_db(settings)


@contextmanager
def _isolated_sqlserver_session(env: TwoHospitalSqlEnv) -> Generator[Session, None, None]:
    """Open a disposable-DB session wrapped in an outer transaction that always rolls back."""
    conn = env.engine.connect()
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
                "SELECT DB_NAME(), "
                "CAST(DATABASEPROPERTYEX(DB_NAME(), 'Status') AS NVARCHAR(40))"
            )
        ).one()
        rev = str(session.execute(text("SELECT version_num FROM dbo.alembic_version")).scalar_one())
        assert str(row[0]) != PROTECTED_DB
        assert str(row[0]) == DISPOSABLE_DB
        assert str(row[1]) == "ONLINE"
        assert rev == EXPECTED_REVISION
        yield session
    finally:
        session.close()
        outer_tx.rollback()
        conn.close()


def _principal(
    *,
    user_id: int,
    role: RoleName,
    doctor_id: int | None = None,
    patient_id: int | None = None,
) -> AuthenticatedPrincipal:
    return AuthenticatedPrincipal(
        user_id=user_id,
        subject_id=f"synth-{user_id}",
        identity_provider=(
            IdentityProvider.ENTRA_EXTERNAL_ID
            if role == RoleName.PATIENT
            else IdentityProvider.ENTRA_ID
        ),
        email=f"synth-{user_id}@mediconnect.invalid",
        display_name=f"Synthetic {user_id}",
        account_status=AccountStatus.ACTIVE,
        roles=frozenset({role}),
        mfa_verified=True,
        doctor_id=doctor_id,
        patient_id=patient_id,
    )


def _config_req(name: str, reg: str, city: str = "Austin") -> HospitalConfigurationUpsertRequest:
    return HospitalConfigurationUpsertRequest(
        profile=HospitalProfilePayload(name=name, registration_number=reg),
        contact=HospitalContactPayload(email="admin@mediconnect.invalid", phone="+1 555 010 9999"),
        address=HospitalAddressPayload(
            line1="100 Test Way",
            line2=None,
            city=city,
            state="TX",
            country="United States",
            postal_code="78701",
        ),
    )


def test_sqlserver_hospital_identity_and_membership_isolation(
    two_hospital_sql_env: TwoHospitalSqlEnv,
) -> None:
    with _isolated_sqlserver_session(two_hospital_sql_env) as session:
        ha_id = two_hospital_sql_env.hospital_a_id
        hb_id = two_hospital_sql_env.hospital_b_id
        admin_role_id = session.execute(
            select(Role.role_id).where(Role.role_name == RoleName.HOSPITAL_ADMIN.value)
        ).scalar_one()
        doctor_role_id = session.execute(
            select(Role.role_id).where(Role.role_name == RoleName.DOCTOR.value)
        ).scalar_one()

        session.add_all(
            [
                HospitalMembership(
                    hospital_id=ha_id,
                    user_id=two_hospital_sql_env.admin_a_user_id,
                    role_id=admin_role_id,
                    is_active=True,
                ),
                HospitalMembership(
                    hospital_id=hb_id,
                    user_id=two_hospital_sql_env.admin_b_user_id,
                    role_id=admin_role_id,
                    is_active=True,
                ),
                HospitalMembership(
                    hospital_id=ha_id,
                    user_id=two_hospital_sql_env.doctor_a_user_id,
                    role_id=doctor_role_id,
                    is_active=True,
                ),
                HospitalDoctor(
                    hospital_id=ha_id,
                    doctor_id=two_hospital_sql_env.doctor_a_id,
                    doctor_status="Active",
                ),
                HospitalMembership(
                    hospital_id=hb_id,
                    user_id=two_hospital_sql_env.doctor_b_user_id,
                    role_id=doctor_role_id,
                    is_active=True,
                ),
                HospitalDoctor(
                    hospital_id=hb_id,
                    doctor_id=two_hospital_sql_env.doctor_b_id,
                    doctor_status="Active",
                ),
                HospitalPatient(
                    hospital_id=ha_id,
                    patient_id=two_hospital_sql_env.patient_id,
                    is_active=True,
                ),
            ]
        )
        session.flush()

        svc = HospitalContextService(SqlHospitalTenantRepository(session))
        adm_a = _principal(
            user_id=two_hospital_sql_env.admin_a_user_id, role=RoleName.HOSPITAL_ADMIN
        )
        adm_b = _principal(
            user_id=two_hospital_sql_env.admin_b_user_id, role=RoleName.HOSPITAL_ADMIN
        )

        ctx_a = svc.resolve_context(principal=adm_a, raw_hospital_id=str(ha_id))
        ctx_b = svc.resolve_context(principal=adm_b, raw_hospital_id=str(hb_id))
        assert ctx_a.hospital_id == ha_id and ctx_a.hospital_code == "MEDICONNECT_TEST"
        assert ctx_b.hospital_id == hb_id and ctx_b.hospital_code == "MEDICONNECT_TEST_B"

        # Cross-hospital and unknown-hospital return identical generic 403 hospital_access_denied
        with pytest.raises(AuthorizationError) as exc_cross:
            svc.resolve_context(principal=adm_a, raw_hospital_id=str(hb_id))
        with pytest.raises(AuthorizationError) as exc_unk:
            svc.resolve_context(principal=adm_a, raw_hospital_id="9999")
        assert exc_cross.value.error_code == exc_unk.value.error_code == "hospital_access_denied"
        assert exc_cross.value.message == exc_unk.value.message

        # Inactive membership cannot grant access
        session.add(
            HospitalMembership(
                hospital_id=hb_id,
                user_id=two_hospital_sql_env.admin_a_user_id,
                role_id=admin_role_id,
                is_active=False,
            )
        )
        session.flush()
        with pytest.raises(AuthorizationError) as exc_inact_mem:
            svc.resolve_context(principal=adm_a, raw_hospital_id=str(hb_id))
        assert exc_inact_mem.value.error_code == "hospital_access_denied"

        # Suspended hospital does not leak status to non-member, denies member with
        # hospital_not_active
        hosp_b = session.execute(select(Hospital).where(Hospital.hospital_id == hb_id)).scalar_one()
        hosp_b.hospital_status = HospitalStatus.SUSPENDED.value
        session.flush()
        with pytest.raises(AuthorizationError) as exc_non_member:
            svc.resolve_context(principal=adm_a, raw_hospital_id=str(hb_id))
        assert exc_non_member.value.error_code == "hospital_access_denied"
        with pytest.raises(AuthorizationError) as exc_member:
            svc.resolve_context(principal=adm_b, raw_hospital_id=str(hb_id))
        assert exc_member.value.error_code == "hospital_not_active"

        # SuperAdmin denied hospital-scoped context
        with pytest.raises(AuthorizationError) as exc_sa:
            svc.resolve_context(
                principal=_principal(
                    user_id=two_hospital_sql_env.admin_a_user_id, role=RoleName.SUPER_ADMIN
                ),
                raw_hospital_id=str(ha_id),
            )
        assert exc_sa.value.error_code == "superadmin_hospital_context_denied"


def test_sqlserver_hospital_configuration_and_reporting_isolation(
    two_hospital_sql_env: TwoHospitalSqlEnv,
) -> None:
    with _isolated_sqlserver_session(two_hospital_sql_env) as session:
        ha_id = two_hospital_sql_env.hospital_a_id
        hb_id = two_hospital_sql_env.hospital_b_id
        admin_role_id = session.execute(
            select(Role.role_id).where(Role.role_name == RoleName.HOSPITAL_ADMIN.value)
        ).scalar_one()
        session.add_all(
            [
                HospitalMembership(
                    hospital_id=ha_id,
                    user_id=two_hospital_sql_env.admin_a_user_id,
                    role_id=admin_role_id,
                    is_active=True,
                ),
                HospitalMembership(
                    hospital_id=hb_id,
                    user_id=two_hospital_sql_env.admin_b_user_id,
                    role_id=admin_role_id,
                    is_active=True,
                ),
            ]
        )
        session.flush()

        ctx_svc = HospitalContextService(SqlHospitalTenantRepository(session))
        cfg_svc = HospitalConfigurationService(SqlHospitalRepository(session))
        rep_svc = ReportingService(SqlReportingRepository(session))

        ctx_a = ctx_svc.resolve_context(
            principal=_principal(
                user_id=two_hospital_sql_env.admin_a_user_id, role=RoleName.HOSPITAL_ADMIN
            ),
            raw_hospital_id=str(ha_id),
        )
        ctx_b = ctx_svc.resolve_context(
            principal=_principal(
                user_id=two_hospital_sql_env.admin_b_user_id, role=RoleName.HOSPITAL_ADMIN
            ),
            raw_hospital_id=str(hb_id),
        )

        # Upsert Hospital A & Hospital B configurations independently on live SQL Server
        # (authoritative HospitalName remains locked to SuperAdmin-governed Hospital table)
        cfg_svc.upsert_configuration(
            ctx_a, _config_req("Alpha Isolation Hospital", "ISO-REG-A", city="Alpha City")
        )
        before_a = cfg_svc.get_configuration(ctx_a)
        assert before_a.is_configured is True
        assert before_a.address is not None and before_a.address.city == "Alpha City"

        updated_b = cfg_svc.upsert_configuration(
            ctx_b, _config_req("Beta Isolation Hospital", "ISO-REG-B", city="Beta City")
        )
        assert updated_b.profile is not None
        assert updated_b.profile.name == "Beta Isolation Hospital"
        assert updated_b.address is not None and updated_b.address.city == "Beta City"
        after_a = cfg_svc.get_configuration(ctx_a)
        assert after_a.address is not None and after_a.address.city == "Alpha City"

        # Reporting isolation: Hospital A has 2 seeded departments; Hospital B has 0
        dash_a = rep_svc.get_admin_dashboard(ctx_a)
        dash_b = rep_svc.get_admin_dashboard(ctx_b)
        assert dash_a.kpis.total_departments >= 2
        assert dash_b.kpis.total_departments == 0
        assert dash_b.kpis.upcoming_appointments == 0


def test_sqlserver_composite_unique_constraints_and_global_uniques(
    two_hospital_sql_env: TwoHospitalSqlEnv,
) -> None:
    with _isolated_sqlserver_session(two_hospital_sql_env) as session:
        ha_id = two_hospital_sql_env.hospital_a_id
        hb_id = two_hospital_sql_env.hospital_b_id

        # 1. Department(HospitalID, DepartmentName): same name allowed across A & B,
        # rejected within same hospital
        session.add(
            Department(department_name="Oncology-M22FC", is_active=True, hospital_id=ha_id)
        )
        session.add(
            Department(department_name="Oncology-M22FC", is_active=True, hospital_id=hb_id)
        )
        session.flush()

        sp = session.begin_nested()
        with pytest.raises(IntegrityError):
            session.add(
                Department(department_name="Oncology-M22FC", is_active=True, hospital_id=ha_id)
            )
            session.flush()
        sp.rollback()

        # 2. HospitalHoliday(HospitalID, HolidayDate): same date allowed across A & B,
        # rejected within same hospital
        d_day = date(2026, 12, 25)
        session.add(
            HospitalHoliday(
                holiday_date=d_day, holiday_name="Holiday A", is_active=True, hospital_id=ha_id
            )
        )
        session.add(
            HospitalHoliday(
                holiday_date=d_day, holiday_name="Holiday B", is_active=True, hospital_id=hb_id
            )
        )
        session.flush()

        sp2 = session.begin_nested()
        with pytest.raises(IntegrityError):
            session.add(
                HospitalHoliday(
                    holiday_date=d_day, holiday_name="Dup A", is_active=True, hospital_id=ha_id
                )
            )
            session.flush()
        sp2.rollback()

        # 3. Global Specialization.NormalizedName unique across Global entries, while
        # HospitalLocal specializations are independently unique per hospital
        session.add(
            Specialization(
                specialization_name="UniqueSpec-M22FC",
                source_type="Global",
                hospital_id=None,
                is_active=True,
            )
        )
        session.flush()
        sp3 = session.begin_nested()
        with pytest.raises(IntegrityError):
            session.add(
                Specialization(
                    specialization_name="uniquespec-m22fc",
                    source_type="Global",
                    hospital_id=None,
                    is_active=True,
                )
            )
            session.flush()
        sp3.rollback()

        local_a = Specialization(
            hospital_id=ha_id,
            specialization_name="Local Cardiac Rehab",
            source_type="HospitalLocal",
            is_active=True,
        )
        local_b = Specialization(
            hospital_id=hb_id,
            specialization_name="Local Cardiac Rehab",
            source_type="HospitalLocal",
            is_active=True,
        )
        session.add_all([local_a, local_b])
        session.flush()

        session.add(
            HospitalSpecialization(
                hospital_id=ha_id, specialization_id=local_a.specialization_id, is_active=True
            )
        )
        session.add(
            DepartmentSpecialization(
                hospital_id=ha_id,
                department_id=two_hospital_sql_env.dept_a_id,
                specialization_id=local_a.specialization_id,
                is_active=True,
            )
        )
        session.flush()

        sp_local_dup = session.begin_nested()
        with pytest.raises(IntegrityError):
            session.add(
                Specialization(
                    hospital_id=ha_id,
                    specialization_name="local cardiac rehab",
                    source_type="HospitalLocal",
                    is_active=True,
                )
            )
            session.flush()
        sp_local_dup.rollback()

        # 4. Global AppointmentSlot(DoctorID, StartAt) prevents cross-hospital double-booking
        t0 = datetime(2026, 12, 26, 9, 0, 0, tzinfo=UTC).replace(tzinfo=None)
        t1 = datetime(2026, 12, 26, 9, 30, 0, tzinfo=UTC).replace(tzinfo=None)
        session.add(
            AppointmentSlot(
                doctor_id=two_hospital_sql_env.doctor_a_id,
                start_at=t0,
                end_at=t1,
                hospital_id=ha_id,
            )
        )
        session.flush()
        sp4 = session.begin_nested()
        with pytest.raises(IntegrityError):
            session.add(
                AppointmentSlot(
                    doctor_id=two_hospital_sql_env.doctor_a_id,
                    start_at=t0,
                    end_at=t1,
                    hospital_id=hb_id,
                )
            )
            session.flush()
        sp4.rollback()


def test_sqlserver_rejects_orphan_hospital_id_and_inspects_fk_schema(
    two_hospital_sql_env: TwoHospitalSqlEnv,
) -> None:
    with _isolated_sqlserver_session(two_hospital_sql_env) as session:
        # Non-existent HospitalID=99999 rejected by FK_Department_HospitalID_Hospital
        sp = session.begin_nested()
        with pytest.raises(IntegrityError):
            session.add(
                Department(department_name="OrphanDept", is_active=True, hospital_id=99999)
            )
            session.flush()
        sp.rollback()

        # Verify all 20 FK_<Table>_HospitalID_Hospital constraints are enabled (is_disabled = 0)
        disabled_count = session.execute(
            text(
                "SELECT COUNT(*) FROM sys.foreign_keys "
                "WHERE name LIKE 'FK_%_HospitalID_Hospital' AND is_disabled = 1"
            )
        ).scalar_one()
        assert int(disabled_count or 0) == 0
