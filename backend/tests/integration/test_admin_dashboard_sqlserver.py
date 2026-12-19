"""Live SQL Server integration tests for GET /api/v1/reporting/admin-dashboard."""

import os
import uuid
from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete, select

from app.core.config import get_settings
from app.database.session import get_session_factory
from app.main import create_app
from app.modules.appointment.models import Appointment, WaitingListEntry
from app.modules.audit.models import AuditEvent
from app.modules.doctor.models import Doctor, DoctorDepartment, DoctorSpecialization
from app.modules.hospital.models import Department, Specialization
from app.modules.identity.models import Role, UserAccount, UserRole
from app.modules.identity.seed import seed_canonical_roles
from app.modules.patient.models import Patient
from app.modules.scheduling.models import AppointmentSlot
from app.shared.constants.roles import RoleName
from app.shared.constants.statuses import (
    AccountStatus,
    AppointmentMode,
    AppointmentStatus,
    DoctorStatus,
    IdentityProvider,
    SlotStatus,
    WaitingListStatus,
)

pytestmark = pytest.mark.skipif(
    os.getenv("RUN_DB_INTEGRATION_TESTS") != "1",
    reason="Set RUN_DB_INTEGRATION_TESTS=1 with a running SQL Server / Azure SQL instance.",
)


def test_sqlserver_admin_dashboard_aggregations_and_auth() -> None:
    suffix = uuid.uuid4().hex[:8]
    admin_sub = f"synth-adm-{suffix}"
    doc1_sub = f"synth-doc1-{suffix}"
    doc2_sub = f"synth-doc2-{suffix}"
    pat_sub = f"synth-pat-{suffix}"

    factory = get_session_factory()
    created_ids: dict[str, list[int]] = {
        "user_ids": [],
        "doctor_ids": [],
        "patient_ids": [],
        "department_ids": [],
        "specialization_ids": [],
        "slot_ids": [],
        "appointment_ids": [],
        "waiting_list_ids": [],
    }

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

    try:
        with factory() as session:
            seed_canonical_roles(session)
            admin_role = session.execute(
                select(Role).where(Role.role_name == RoleName.HOSPITAL_ADMIN.value)
            ).scalar_one()
            doctor_role = session.execute(
                select(Role).where(Role.role_name == RoleName.DOCTOR.value)
            ).scalar_one()
            patient_role = session.execute(
                select(Role).where(Role.role_name == RoleName.PATIENT.value)
            ).scalar_one()

            admin_user = UserAccount(
                identity_provider=IdentityProvider.ENTRA_ID.value,
                external_subject_id=admin_sub,
                email=f"{admin_sub}@mediconnect.local",
                display_name="Synthetic Admin",
                account_status=AccountStatus.ACTIVE.value,
            )
            doc1_user = UserAccount(
                identity_provider=IdentityProvider.ENTRA_ID.value,
                external_subject_id=doc1_sub,
                email=f"{doc1_sub}@mediconnect.local",
                display_name="Synthetic Doc 1",
                account_status=AccountStatus.ACTIVE.value,
            )
            doc2_user = UserAccount(
                identity_provider=IdentityProvider.ENTRA_ID.value,
                external_subject_id=doc2_sub,
                email=f"{doc2_sub}@mediconnect.local",
                display_name="Synthetic Doc 2",
                account_status=AccountStatus.ACTIVE.value,
            )
            pat_user = UserAccount(
                identity_provider=IdentityProvider.ENTRA_EXTERNAL_ID.value,
                external_subject_id=pat_sub,
                email=f"{pat_sub}@mediconnect.local",
                display_name="Synthetic Pat",
                account_status=AccountStatus.ACTIVE.value,
            )
            session.add_all([admin_user, doc1_user, doc2_user, pat_user])
            session.flush()
            created_ids["user_ids"].extend(
                [admin_user.user_id, doc1_user.user_id, doc2_user.user_id, pat_user.user_id]
            )

            session.add_all(
                [
                    UserRole(
                        user_id=admin_user.user_id, role_id=admin_role.role_id, is_active=True
                    ),
                    UserRole(
                        user_id=doc1_user.user_id, role_id=doctor_role.role_id, is_active=True
                    ),
                    UserRole(
                        user_id=doc2_user.user_id, role_id=doctor_role.role_id, is_active=True
                    ),
                    UserRole(
                        user_id=pat_user.user_id, role_id=patient_role.role_id, is_active=True
                    ),
                ]
            )
            session.commit()

        # Baseline snapshot before inserting domain records
        with TestClient(app) as client:
            baseline_resp = client.get(
                "/api/v1/reporting/admin-dashboard",
                headers={"Authorization": f"Bearer dev:hospitaladmin:{admin_sub}:mfa"},
            )
            assert baseline_resp.status_code == 200
            baseline = baseline_resp.json()

        now_utc = datetime.now(UTC).replace(tzinfo=None)
        future_today = now_utc + timedelta(minutes=30)
        if future_today.date() != now_utc.date():
            future_today = datetime(now_utc.year, now_utc.month, now_utc.day, 23, 30, 0)

        with factory() as session:
            dept_a = Department(department_name=f"SynthCardio-{suffix}", is_active=True)
            dept_b = Department(department_name=f"SynthNeuro-{suffix}", is_active=True)
            spec = Specialization(specialization_name=f"SynthSpec-{suffix}", is_active=True)
            session.add_all([dept_a, dept_b, spec])
            session.flush()
            created_ids["department_ids"].extend([dept_a.department_id, dept_b.department_id])
            created_ids["specialization_ids"].append(spec.specialization_id)

            doc1 = Doctor(
                user_id=created_ids["user_ids"][1],
                first_name="Synth",
                last_name="ActiveDoc",
                professional_registration_no=f"REG-A-{suffix}",
                doctor_status=DoctorStatus.ACTIVE.value,
            )
            doc2 = Doctor(
                user_id=created_ids["user_ids"][2],
                first_name="Synth",
                last_name="PendingDoc",
                professional_registration_no=f"REG-P-{suffix}",
                doctor_status=DoctorStatus.PENDING.value,
            )
            patient = Patient(
                user_id=created_ids["user_ids"][3],
                first_name="Synth",
                last_name="Patient",
                is_active=True,
            )
            session.add_all([doc1, doc2, patient])
            session.flush()
            created_ids["doctor_ids"].extend([doc1.doctor_id, doc2.doctor_id])
            created_ids["patient_ids"].append(patient.patient_id)

            # Link active doc1 to BOTH departments to verify no duplicate doctor KPI counts
            session.add_all(
                [
                    DoctorDepartment(doctor_id=doc1.doctor_id, department_id=dept_a.department_id),
                    DoctorDepartment(doctor_id=doc1.doctor_id, department_id=dept_b.department_id),
                    DoctorSpecialization(
                        doctor_id=doc1.doctor_id, specialization_id=spec.specialization_id
                    ),
                ]
            )

            slot_avail = AppointmentSlot(
                doctor_id=doc1.doctor_id,
                start_at=future_today + timedelta(hours=1),
                end_at=future_today + timedelta(hours=1, minutes=20),
                slot_status=SlotStatus.AVAILABLE.value,
            )
            slot_reserved = AppointmentSlot(
                doctor_id=doc1.doctor_id,
                start_at=future_today,
                end_at=future_today + timedelta(minutes=20),
                slot_status=SlotStatus.RESERVED.value,
            )
            slot_blocked = AppointmentSlot(
                doctor_id=doc1.doctor_id,
                start_at=future_today + timedelta(hours=2),
                end_at=future_today + timedelta(hours=2, minutes=20),
                slot_status=SlotStatus.BLOCKED.value,
            )
            session.add_all([slot_avail, slot_reserved, slot_blocked])
            session.flush()
            created_ids["slot_ids"].extend(
                [slot_avail.slot_id, slot_reserved.slot_id, slot_blocked.slot_id]
            )

            appt = Appointment(
                patient_id=patient.patient_id,
                doctor_id=doc1.doctor_id,
                slot_id=slot_reserved.slot_id,
                appointment_mode=AppointmentMode.IN_PERSON.value,
                appointment_status=AppointmentStatus.BOOKED.value,
            )
            wait = WaitingListEntry(
                patient_id=patient.patient_id,
                doctor_id=doc1.doctor_id,
                preferred_date=now_utc.date(),
                entry_status=WaitingListStatus.WAITING.value,
            )
            session.add_all([appt, wait])
            session.flush()
            created_ids["appointment_ids"].append(appt.appointment_id)
            created_ids["waiting_list_ids"].append(wait.waiting_list_id)
            session.commit()

        with TestClient(app) as client:
            resp = client.get(
                "/api/v1/reporting/admin-dashboard",
                headers={"Authorization": f"Bearer dev:hospitaladmin:{admin_sub}:mfa"},
            )
            assert resp.status_code == 200
            after = resp.json()

            assert after["kpis"]["total_doctors"] == baseline["kpis"]["total_doctors"] + 2
            assert after["kpis"]["active_doctors"] == baseline["kpis"]["active_doctors"] + 1
            assert after["kpis"]["total_departments"] == baseline["kpis"]["total_departments"] + 2
            assert (
                after["kpis"]["total_specializations"]
                == baseline["kpis"]["total_specializations"] + 1
            )
            assert (
                after["kpis"]["todays_appointments"] >= baseline["kpis"]["todays_appointments"] + 1
            )
            assert (
                after["kpis"]["upcoming_appointments"]
                >= baseline["kpis"]["upcoming_appointments"] + 1
            )

            dept_counts = {
                item["department_name"]: item["doctor_count"]
                for item in after["doctors_by_department"]
            }
            assert dept_counts[f"SynthCardio-{suffix}"] == 1
            assert dept_counts[f"SynthNeuro-{suffix}"] == 1

            assert (
                after["operational_overview"]["available_slots"]
                >= baseline["operational_overview"]["available_slots"] + 1
            )
            assert (
                after["operational_overview"]["reserved_slots"]
                >= baseline["operational_overview"]["reserved_slots"] + 1
            )
            assert (
                after["operational_overview"]["blocked_slots"]
                >= baseline["operational_overview"]["blocked_slots"] + 1
            )
            assert (
                after["operational_overview"]["waiting_list_entries"]
                == baseline["operational_overview"]["waiting_list_entries"] + 1
            )

            # Authorization checks against live SQL Server
            assert (
                client.get(
                    "/api/v1/reporting/admin-dashboard",
                    headers={"Authorization": f"Bearer dev:doctor:{doc1_sub}:mfa"},
                ).status_code
                == 403
            )
            assert (
                client.get(
                    "/api/v1/reporting/admin-dashboard",
                    headers={"Authorization": f"Bearer dev:patient:{pat_sub}"},
                ).status_code
                == 403
            )
            assert (
                client.get(
                    "/api/v1/reporting/admin-dashboard",
                    headers={"Authorization": f"Bearer dev:hospitaladmin:{admin_sub}"},
                ).status_code
                == 403
            )
    finally:
        app.dependency_overrides.clear()
        with factory() as session:
            if created_ids["appointment_ids"]:
                session.execute(
                    delete(Appointment).where(
                        Appointment.appointment_id.in_(created_ids["appointment_ids"])
                    )
                )
            if created_ids["waiting_list_ids"]:
                session.execute(
                    delete(WaitingListEntry).where(
                        WaitingListEntry.waiting_list_id.in_(created_ids["waiting_list_ids"])
                    )
                )
            if created_ids["slot_ids"]:
                session.execute(
                    delete(AppointmentSlot).where(
                        AppointmentSlot.slot_id.in_(created_ids["slot_ids"])
                    )
                )
            if created_ids["doctor_ids"]:
                session.execute(
                    delete(DoctorDepartment).where(
                        DoctorDepartment.doctor_id.in_(created_ids["doctor_ids"])
                    )
                )
                session.execute(
                    delete(DoctorSpecialization).where(
                        DoctorSpecialization.doctor_id.in_(created_ids["doctor_ids"])
                    )
                )
                session.execute(
                    delete(Doctor).where(Doctor.doctor_id.in_(created_ids["doctor_ids"]))
                )
            if created_ids["patient_ids"]:
                session.execute(
                    delete(Patient).where(Patient.patient_id.in_(created_ids["patient_ids"]))
                )
            if created_ids["department_ids"]:
                session.execute(
                    delete(Department).where(
                        Department.department_id.in_(created_ids["department_ids"])
                    )
                )
            if created_ids["specialization_ids"]:
                session.execute(
                    delete(Specialization).where(
                        Specialization.specialization_id.in_(created_ids["specialization_ids"])
                    )
                )
            if created_ids["user_ids"]:
                session.execute(
                    delete(AuditEvent).where(AuditEvent.actor_user_id.in_(created_ids["user_ids"]))
                )
                session.execute(
                    delete(UserRole).where(UserRole.user_id.in_(created_ids["user_ids"]))
                )
                session.execute(
                    delete(UserAccount).where(UserAccount.user_id.in_(created_ids["user_ids"]))
                )
            session.commit()
