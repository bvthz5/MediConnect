"""Live SQL Server 2022 integration acceptance tests for HospitalAdmin Operations Workspace.

Targets ONLY a disposable SQL Server database (``MediConnect_HospitalAdmin_ValTest``), NEVER
``MediConnectDev``. Drops the disposable database cleanly in module teardown.
"""

from __future__ import annotations

import os
from collections.abc import Generator
from datetime import UTC, date, datetime, timedelta
from urllib.parse import quote_plus

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, pool, select, text
from sqlalchemy.orm import Session, sessionmaker

import app.database.models  # noqa: F401
from app.core.config import Settings, get_settings
from app.database.bootstrap import initialize_database_on_startup
from app.database.connection import create_database_engine
from app.database.session import get_db_session
from app.main import create_app
from app.modules.appointment.models import Appointment
from app.modules.audit.models import AuditEvent
from app.modules.hospital.models import Hospital, HospitalMembership, HospitalPatient
from app.modules.identity.models import Role, UserAccount, UserRole
from app.modules.patient.models import Patient, PatientConsent
from app.modules.scheduling.models import AppointmentSlot
from app.shared.constants.roles import RoleName
from app.shared.constants.statuses import AccountStatus, IdentityProvider

DISPOSABLE_DB = "MediConnect_HospitalAdmin_ValTest"
PROTECTED_DB = "MediConnectDev"

pytestmark = pytest.mark.skipif(
    os.getenv("RUN_DB_INTEGRATION_TESTS") != "1",
    reason="Set RUN_DB_INTEGRATION_TESTS=1 to run live SQL Server integration tests.",
)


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
def sqlserver_hospital_env() -> Generator[
    tuple[TestClient, sessionmaker[Session], int, int], None, None
]:
    settings = _disposable_settings()
    _drop_disposable_db(settings)
    init_status = initialize_database_on_startup(settings)
    assert init_status.status == "ready"

    engine = create_database_engine(settings)
    sf = sessionmaker(bind=engine, autoflush=False, autocommit=False, future=True)

    with sf() as db:
        role_ha = db.execute(
            select(Role).where(Role.role_name == RoleName.HOSPITAL_ADMIN.value)
        ).scalar_one()
        role_pat = db.execute(
            select(Role).where(Role.role_name == RoleName.PATIENT.value)
        ).scalar_one()

        h1 = Hospital(
            hospital_code="VAL_HOSP_1",
            hospital_name="Validation Hospital One",
            registration_number="VAL-REG-101",
            hospital_status="Active",
        )
        h2 = Hospital(
            hospital_code="VAL_HOSP_2",
            hospital_name="Validation Hospital Two",
            registration_number="VAL-REG-202",
            hospital_status="Active",
        )
        db.add_all([h1, h2])
        db.flush()

        u1 = UserAccount(
            identity_provider=IdentityProvider.ENTRA_ID.value,
            external_subject_id="sql-ha-1",
            email="ha1@val-hosp1.org",
            display_name="SQL Admin One",
            account_status=AccountStatus.ACTIVE.value,
        )
        u2 = UserAccount(
            identity_provider=IdentityProvider.ENTRA_ID.value,
            external_subject_id="sql-ha-2",
            email="ha2@val-hosp2.org",
            display_name="SQL Admin Two",
            account_status=AccountStatus.ACTIVE.value,
        )
        p1_user = UserAccount(
            identity_provider=IdentityProvider.ENTRA_EXTERNAL_ID.value,
            external_subject_id="sql-pat-1",
            email="pat1@example.org",
            display_name="SQL Patient One",
            account_status=AccountStatus.ACTIVE.value,
        )
        db.add_all([u1, u2, p1_user])
        db.flush()

        db.add_all(
            [
                UserRole(user_id=u1.user_id, role_id=role_ha.role_id, is_active=True),
                UserRole(user_id=u2.user_id, role_id=role_ha.role_id, is_active=True),
                UserRole(user_id=p1_user.user_id, role_id=role_pat.role_id, is_active=True),
                HospitalMembership(
                    hospital_id=h1.hospital_id,
                    user_id=u1.user_id,
                    role_id=role_ha.role_id,
                    is_active=True,
                ),
                HospitalMembership(
                    hospital_id=h2.hospital_id,
                    user_id=u2.user_id,
                    role_id=role_ha.role_id,
                    is_active=True,
                ),
            ]
        )

        pat1 = Patient(
            user_id=p1_user.user_id,
            first_name="Elena",
            last_name="SqlTest",
            date_of_birth=date(1992, 8, 14),
            phone="+1-555-0199-SECRET",
            national_id="NAT-SECRET-SQL-01",
        )
        db.add(pat1)
        db.flush()
        db.add_all(
            [
                HospitalPatient(
                    hospital_id=h1.hospital_id,
                    patient_id=pat1.patient_id,
                    medical_record_number="MRN-SQL-1",
                    is_active=True,
                ),
                PatientConsent(
                    patient_id=pat1.patient_id,
                    consent_type="PrivacyNotice",
                    policy_version="v1.0",
                    is_granted=True,
                    hospital_id=h1.hospital_id,
                ),
            ]
        )
        db.commit()
        h1_id, h2_id = h1.hospital_id, h2.hospital_id

    app = create_app(settings)

    def _override_db() -> Generator[Session, None, None]:
        session = sf()
        try:
            yield session
        finally:
            session.close()

    app.dependency_overrides[get_db_session] = _override_db
    app.dependency_overrides[get_settings] = lambda: settings

    try:
        with TestClient(app) as client:
            yield client, sf, h1_id, h2_id
    finally:
        engine.dispose()
        _drop_disposable_db(settings)


def test_sqlserver_hospital_admin_e2e_and_tenant_isolation(
    sqlserver_hospital_env: tuple[TestClient, sessionmaker[Session], int, int],
) -> None:
    client, sf, h1_id, h2_id = sqlserver_hospital_env
    h1_headers = {
        "Authorization": "Bearer dev:hospitaladmin:sql-ha-1:mfa",
        "X-Hospital-ID": str(h1_id),
    }
    h2_headers = {
        "Authorization": "Bearer dev:hospitaladmin:sql-ha-2:mfa",
        "X-Hospital-ID": str(h2_id),
    }

    # 1. Create Department & Doctor in Hospital 1
    dept_res = client.post(
        "/api/v1/hospital/departments",
        json={"department_name": "SQL Cardiology", "description": "Heart care"},
        headers=h1_headers,
    )
    assert dept_res.status_code == 201
    dept_id = dept_res.json()["department_id"]

    doc_res = client.post(
        "/api/v1/hospital/doctors",
        json={
            "first_name": "Asha",
            "last_name": "Kulkarni",
            "professional_registration_no": "SQL-DOC-1001",
            "email": "asha.k@val-hosp1.org",
            "is_online_enabled": True,
            "doctor_status": "Active",
            "department_ids": [dept_id],
        },
        headers=h1_headers,
    )
    assert doc_res.status_code == 201
    doctor_id = doc_res.json()["doctor_id"]

    # 2. Hospital 2 CANNOT inspect Hospital 1's doctor or pass Hospital 1's header
    cross_doc = client.get(f"/api/v1/hospital/doctors/{doctor_id}", headers=h2_headers)
    assert cross_doc.status_code == 404
    assert (
        client.get(
            "/api/v1/hospital/doctors",
            headers={
                "Authorization": "Bearer dev:hospitaladmin:sql-ha-2:mfa",
                "X-Hospital-ID": str(h1_id),
            },
        ).status_code
        == 403
    )

    # 3. Working hours + overlap 409 + ROWVERSION AppointmentSlot generation on live SQL Server
    wh = client.post(
        "/api/v1/hospital/schedules/working-hours",
        json={
            "doctor_id": doctor_id,
            "day_of_week": 2,
            "start_time": "09:00:00",
            "end_time": "10:00:00",
            "is_active": True,
        },
        headers=h1_headers,
    )
    assert wh.status_code == 201

    overlap = client.post(
        "/api/v1/hospital/schedules/working-hours",
        json={
            "doctor_id": doctor_id,
            "day_of_week": 2,
            "start_time": "09:30:00",
            "end_time": "11:00:00",
            "is_active": True,
        },
        headers=h1_headers,
    )
    assert overlap.status_code == 409

    today = datetime.now(UTC).date()
    days_until_tue = (1 - today.weekday()) % 7 or 7
    next_tue = today + timedelta(days=days_until_tue)
    gen = client.post(
        "/api/v1/hospital/schedules/slots/generate",
        json={
            "doctor_id": doctor_id,
            "start_date": next_tue.isoformat(),
            "end_date": next_tue.isoformat(),
            "slot_duration_minutes": 30,
        },
        headers=h1_headers,
    )
    assert gen.status_code == 201
    assert gen.json()["created_count"] == 2

    # 4. Book appointment directly & cancel via API, confirming slot released + PHI redacted
    with sf() as db:
        slot = db.execute(
            select(AppointmentSlot).where(
                AppointmentSlot.hospital_id == h1_id,
                AppointmentSlot.doctor_id == doctor_id,
            )
        ).scalars().first()
        assert slot is not None
        slot.slot_status = "Reserved"
        pat = db.execute(select(Patient)).scalars().first()
        assert pat is not None
        appt = Appointment(
            patient_id=pat.patient_id,
            doctor_id=doctor_id,
            slot_id=slot.slot_id,
            appointment_mode="Online",
            appointment_status="Booked",
            hospital_id=h1_id,
        )
        db.add(appt)
        db.commit()
        appt_id, pat_id, slot_id = appt.appointment_id, pat.patient_id, slot.slot_id

    pat_detail = client.get(f"/api/v1/hospital/patients/{pat_id}", headers=h1_headers)
    assert pat_detail.status_code == 200
    assert pat_detail.json()["restricted_clinical_phi_redacted"] is True
    assert "NAT-SECRET-SQL-01" not in pat_detail.text
    assert "+1-555-0199-SECRET" not in pat_detail.text

    cancel_res = client.patch(
        f"/api/v1/hospital/appointments/{appt_id}/status",
        json={"appointment_status": "Cancelled", "reason": "SQL Server test"},
        headers=h1_headers,
    )
    assert cancel_res.status_code == 200
    with sf() as db:
        slot_after = db.execute(
            select(AppointmentSlot).where(AppointmentSlot.slot_id == slot_id)
        ).scalar_one()
        assert slot_after.slot_status == "Available"

    # 5. Overview, Reports, and Hospital-Scoped Audit Logs on live SQL Server
    assert client.get("/api/v1/hospital/overview", headers=h1_headers).status_code == 200
    rep = client.get("/api/v1/hospital/reports?days=30", headers=h1_headers)
    assert rep.status_code == 200
    assert rep.json()["cancelled_appointments"] == 1

    aud1 = client.get("/api/v1/hospital/audit-logs", headers=h1_headers)
    aud2 = client.get("/api/v1/hospital/audit-logs", headers=h2_headers)
    assert aud1.status_code == 200 and aud2.status_code == 200
    assert aud1.json()["total"] >= 4
    assert aud2.json()["total"] == 0
    with sf() as db:
        persisted = db.execute(
            select(AuditEvent).where(AuditEvent.hospital_id == h1_id)
        ).scalars().all()
        assert len(persisted) >= 4
