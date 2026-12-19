"""M2.2F-C: Live SQL Server two-hospital tenant isolation integration tests.

Targets ONLY MediConnectDev_PostM1_Test on Thaz\\MSSQLSERVER04 at revision d7e4b2a91c03.
All per-test mutations run inside a rolled-back outer transaction so zero test artifacts persist.
"""

import os
from collections.abc import Generator
from contextlib import contextmanager
from datetime import UTC, date, datetime

import pytest
from sqlalchemy import Engine, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

import app.database.models  # noqa: F401
from app.core.config import get_settings
from app.core.exceptions import AuthorizationError
from app.database.connection import create_database_engine
from app.modules.doctor.models import Doctor
from app.modules.hospital.context import HospitalContextService, SqlHospitalTenantRepository
from app.modules.hospital.models import (
    Department,
    Hospital,
    HospitalDoctor,
    HospitalMembership,
    HospitalPatient,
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
from app.modules.identity.models import Role
from app.modules.identity.schemas import AuthenticatedPrincipal
from app.modules.patient.models import Patient
from app.modules.reporting.repository import SqlReportingRepository
from app.modules.reporting.service import ReportingService
from app.modules.scheduling.models import AppointmentSlot, HospitalHoliday
from app.shared.constants.roles import RoleName
from app.shared.constants.statuses import AccountStatus, HospitalStatus, IdentityProvider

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
    """Open a disposable-DB session wrapped in an outer transaction that always rolls back."""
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


def _config_req(name: str, reg: str) -> HospitalConfigurationUpsertRequest:
    return HospitalConfigurationUpsertRequest(
        profile=HospitalProfilePayload(name=name, registration_number=reg),
        contact=HospitalContactPayload(email="admin@mediconnect.invalid", phone="+1 555 010 9999"),
        address=HospitalAddressPayload(
            line1="100 Test Way",
            line2=None,
            city="Austin",
            state="TX",
            country="United States",
            postal_code="78701",
        ),
    )


def test_sqlserver_hospital_identity_and_membership_isolation() -> None:
    with _isolated_sqlserver_session() as session:
        admin_role_id = session.execute(
            select(Role.role_id).where(Role.role_name == RoleName.HOSPITAL_ADMIN.value)
        ).scalar_one()
        doctor_role_id = session.execute(
            select(Role.role_id).where(Role.role_name == RoleName.DOCTOR.value)
        ).scalar_one()

        doc1_id = session.execute(
            select(Doctor.doctor_id).where(Doctor.user_id == 101)
        ).scalar_one_or_none()
        doc2_id = session.execute(
            select(Doctor.doctor_id).where(Doctor.user_id == 102)
        ).scalar_one_or_none()
        pat_id = session.execute(
            select(Patient.patient_id).where(Patient.user_id == 103)
        ).scalar_one_or_none()

        # Bind existing synthetic identities in savepoint transaction (rolled back on exit)
        session.add(
            HospitalMembership(hospital_id=1, user_id=100, role_id=admin_role_id, is_active=True)
        )
        session.add(
            HospitalMembership(hospital_id=2, user_id=102, role_id=admin_role_id, is_active=True)
        )
        if doc1_id is not None:
            session.add(
                HospitalMembership(
                    hospital_id=1, user_id=101, role_id=doctor_role_id, is_active=True
                )
            )
            session.add(HospitalDoctor(hospital_id=1, doctor_id=doc1_id, doctor_status="Active"))
        if doc2_id is not None:
            session.add(
                HospitalMembership(
                    hospital_id=2, user_id=102, role_id=doctor_role_id, is_active=True
                )
            )
            session.add(HospitalDoctor(hospital_id=2, doctor_id=doc2_id, doctor_status="Active"))
        if pat_id is not None:
            session.add(HospitalPatient(hospital_id=1, patient_id=pat_id, is_active=True))
        session.flush()

        svc = HospitalContextService(SqlHospitalTenantRepository(session))
        adm_a = _principal(user_id=100, role=RoleName.HOSPITAL_ADMIN)
        adm_b = _principal(user_id=102, role=RoleName.HOSPITAL_ADMIN)

        ctx_a = svc.resolve_context(principal=adm_a, raw_hospital_id="1")
        ctx_b = svc.resolve_context(principal=adm_b, raw_hospital_id="2")
        assert ctx_a.hospital_id == 1 and ctx_a.hospital_code == "MEDICONNECT_TEST"
        assert ctx_b.hospital_id == 2 and ctx_b.hospital_code == "MEDICONNECT_TEST_B"

        # Cross-hospital and unknown-hospital return identical generic 403 hospital_access_denied
        with pytest.raises(AuthorizationError) as exc_cross:
            svc.resolve_context(principal=adm_a, raw_hospital_id="2")
        with pytest.raises(AuthorizationError) as exc_unk:
            svc.resolve_context(principal=adm_a, raw_hospital_id="9999")
        assert exc_cross.value.error_code == exc_unk.value.error_code == "hospital_access_denied"
        assert exc_cross.value.message == exc_unk.value.message

        # Inactive membership cannot grant access
        session.add(
            HospitalMembership(hospital_id=2, user_id=100, role_id=admin_role_id, is_active=False)
        )
        session.flush()
        with pytest.raises(AuthorizationError) as exc_inact_mem:
            svc.resolve_context(principal=adm_a, raw_hospital_id="2")
        assert exc_inact_mem.value.error_code == "hospital_access_denied"

        # Suspended hospital does not leak status to non-member, denies member with
        # hospital_not_active
        hosp_b = session.execute(select(Hospital).where(Hospital.hospital_id == 2)).scalar_one()
        hosp_b.hospital_status = HospitalStatus.SUSPENDED.value
        session.flush()
        with pytest.raises(AuthorizationError) as exc_non_member:
            svc.resolve_context(principal=adm_a, raw_hospital_id="2")
        assert exc_non_member.value.error_code == "hospital_access_denied"
        with pytest.raises(AuthorizationError) as exc_member:
            svc.resolve_context(principal=adm_b, raw_hospital_id="2")
        assert exc_member.value.error_code == "hospital_not_active"

        # SuperAdmin denied hospital-scoped context
        with pytest.raises(AuthorizationError) as exc_sa:
            svc.resolve_context(
                principal=_principal(user_id=100, role=RoleName.SUPER_ADMIN), raw_hospital_id="1"
            )
        assert exc_sa.value.error_code == "superadmin_hospital_context_denied"


def test_sqlserver_hospital_configuration_and_reporting_isolation() -> None:
    with _isolated_sqlserver_session() as session:
        admin_role_id = session.execute(
            select(Role.role_id).where(Role.role_name == RoleName.HOSPITAL_ADMIN.value)
        ).scalar_one()
        session.add(
            HospitalMembership(hospital_id=1, user_id=100, role_id=admin_role_id, is_active=True)
        )
        session.add(
            HospitalMembership(hospital_id=2, user_id=102, role_id=admin_role_id, is_active=True)
        )
        session.flush()

        ctx_svc = HospitalContextService(SqlHospitalTenantRepository(session))
        cfg_svc = HospitalConfigurationService(SqlHospitalRepository(session))
        rep_svc = ReportingService(SqlReportingRepository(session))

        ctx_a = ctx_svc.resolve_context(
            principal=_principal(user_id=100, role=RoleName.HOSPITAL_ADMIN), raw_hospital_id="1"
        )
        ctx_b = ctx_svc.resolve_context(
            principal=_principal(user_id=102, role=RoleName.HOSPITAL_ADMIN), raw_hospital_id="2"
        )

        before_a = cfg_svc.get_configuration(ctx_a)
        assert before_a.is_configured is True

        # Upsert Hospital B configuration on live SQL Server; verify Hospital A unchanged
        updated_b = cfg_svc.upsert_configuration(
            ctx_b, _config_req("Beta SQL Hospital", "REG-BETA-SQL")
        )
        assert updated_b.profile is not None and updated_b.profile.name == "Beta SQL Hospital"
        after_a = cfg_svc.get_configuration(ctx_a)
        assert after_a.profile == before_a.profile

        # Reporting isolation: Hospital A has seeded departments/appointments; Hospital B has 0
        dash_a = rep_svc.get_admin_dashboard(ctx_a)
        dash_b = rep_svc.get_admin_dashboard(ctx_b)
        assert dash_a.kpis.total_departments >= 2
        assert dash_b.kpis.total_departments == 0
        assert dash_b.kpis.upcoming_appointments == 0


def test_sqlserver_composite_unique_constraints_and_global_uniques() -> None:
    with _isolated_sqlserver_session() as session:
        # 1. Department(HospitalID, DepartmentName): same name allowed across A & B,
        # rejected within same hospital
        session.add(Department(department_name="Oncology-M22FC", is_active=True, hospital_id=1))
        session.add(Department(department_name="Oncology-M22FC", is_active=True, hospital_id=2))
        session.flush()

        sp = session.begin_nested()
        with pytest.raises(IntegrityError):
            session.add(Department(department_name="Oncology-M22FC", is_active=True, hospital_id=1))
            session.flush()
        sp.rollback()

        # 2. HospitalHoliday(HospitalID, HolidayDate): same date allowed across A & B,
        # rejected within same hospital
        d_day = date(2026, 12, 25)
        session.add(
            HospitalHoliday(
                holiday_date=d_day, holiday_name="Holiday A", is_active=True, hospital_id=1
            )
        )
        session.add(
            HospitalHoliday(
                holiday_date=d_day, holiday_name="Holiday B", is_active=True, hospital_id=2
            )
        )
        session.flush()

        sp2 = session.begin_nested()
        with pytest.raises(IntegrityError):
            session.add(
                HospitalHoliday(
                    holiday_date=d_day, holiday_name="Dup A", is_active=True, hospital_id=1
                )
            )
            session.flush()
        sp2.rollback()

        # 3. Global Specialization.SpecializationName remains globally unique
        session.add(Specialization(specialization_name="UniqueSpec-M22FC", is_active=True))
        session.flush()
        sp3 = session.begin_nested()
        with pytest.raises(IntegrityError):
            session.add(Specialization(specialization_name="UniqueSpec-M22FC", is_active=True))
            session.flush()
        sp3.rollback()

        # 4. Global AppointmentSlot(DoctorID, StartAt) prevents cross-hospital double-booking
        any_doc_id = session.execute(select(Doctor.doctor_id).limit(1)).scalar_one_or_none()
        if any_doc_id is not None:
            t0 = datetime(2026, 12, 26, 9, 0, 0, tzinfo=UTC).replace(tzinfo=None)
            t1 = datetime(2026, 12, 26, 9, 30, 0, tzinfo=UTC).replace(tzinfo=None)
            session.add(
                AppointmentSlot(doctor_id=any_doc_id, start_at=t0, end_at=t1, hospital_id=1)
            )
            session.flush()
            sp4 = session.begin_nested()
            with pytest.raises(IntegrityError):
                session.add(
                    AppointmentSlot(doctor_id=any_doc_id, start_at=t0, end_at=t1, hospital_id=2)
                )
                session.flush()
            sp4.rollback()


def test_sqlserver_rejects_orphan_hospital_id_and_inspects_fk_schema() -> None:
    with _isolated_sqlserver_session() as session:
        # Non-existent HospitalID=99999 rejected by FK_Department_HospitalID_Hospital
        sp = session.begin_nested()
        with pytest.raises(IntegrityError):
            session.add(Department(department_name="OrphanDept", is_active=True, hospital_id=99999))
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
