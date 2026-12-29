"""Idempotent development seed script for Dr. Arjun Menon's entitled patients at MC_ABCD_KTM."""

from __future__ import annotations

import re
from datetime import date, datetime, timedelta

from sqlalchemy import select, text

from app.core.config import Settings, get_settings
from app.database.session import get_session_factory
from app.modules.appointment.models import Appointment
from app.modules.consultation.models import Consultation
from app.modules.doctor.models import Doctor
from app.modules.doctor.repository import SqlDoctorRepository
from app.modules.hospital.models import Hospital, HospitalDoctor, HospitalPatient
from app.modules.identity.models import UserAccount
from app.modules.patient.models import Patient
from app.modules.scheduling.models import AppointmentSlot

SYNTHETIC_PATIENTS: list[dict[str, object]] = [
    {
        "slug": "01",
        "first_name": "Aarav",
        "last_name": "Nair",
        "dob": date(1988, 3, 12),
        "mrn": "MRN-DEV-KTM-001",
        "status": "Booked",
        "mode": "InPerson",
        "day_offset": 2,
        "hour": 9,
    },
    {
        "slug": "02",
        "first_name": "Meera",
        "last_name": "Krishnan",
        "dob": date(1992, 7, 24),
        "mrn": "MRN-DEV-KTM-002",
        "status": "Booked",
        "mode": "Online",
        "day_offset": 3,
        "hour": 10,
    },
    {
        "slug": "03",
        "first_name": "Rohan",
        "last_name": "Deshmukh",
        "dob": date(1979, 11, 5),
        "mrn": "MRN-DEV-KTM-003",
        "status": "Booked",
        "mode": "InPerson",
        "day_offset": 4,
        "hour": 11,
    },
    {
        "slug": "04",
        "first_name": "Diya",
        "last_name": "Subramanian",
        "dob": date(1995, 1, 18),
        "mrn": "MRN-DEV-KTM-004",
        "status": "Booked",
        "mode": "Online",
        "day_offset": 5,
        "hour": 14,
    },
    {
        "slug": "05",
        "first_name": "Vikram",
        "last_name": "Kulkarni",
        "dob": date(1983, 6, 30),
        "mrn": "MRN-DEV-KTM-005",
        "status": "Completed",
        "mode": "InPerson",
        "day_offset": -5,
        "hour": 9,
    },
    {
        "slug": "06",
        "first_name": "Sneha",
        "last_name": "Pillai",
        "dob": date(1990, 9, 14),
        "mrn": "MRN-DEV-KTM-006",
        "status": "Completed",
        "mode": "Online",
        "day_offset": -4,
        "hour": 10,
    },
    {
        "slug": "07",
        "first_name": "Karthik",
        "last_name": "Rao",
        "dob": date(1975, 4, 2),
        "mrn": "MRN-DEV-KTM-007",
        "status": "Completed",
        "mode": "InPerson",
        "day_offset": -3,
        "hour": 11,
    },
    {
        "slug": "08",
        "first_name": "Nandini",
        "last_name": "Bhatt",
        "dob": date(1986, 12, 19),
        "mrn": "MRN-DEV-KTM-008",
        "status": "Completed",
        "mode": "InPerson",
        "day_offset": -2,
        "hour": 15,
    },
    {
        "slug": "09",
        "first_name": "Siddharth",
        "last_name": "Varma",
        "dob": date(1993, 5, 8),
        "mrn": "MRN-DEV-KTM-009",
        "status": "NoShow",
        "mode": "InPerson",
        "day_offset": -6,
        "hour": 16,
    },
    {
        "slug": "10",
        "first_name": "Priyanka",
        "last_name": "Chatterjee",
        "dob": date(1981, 8, 27),
        "mrn": "MRN-DEV-KTM-010",
        "status": "NoShow",
        "mode": "Online",
        "day_offset": -1,
        "hour": 16,
    },
]


ALLOWED_DEV_ENVIRONMENTS = frozenset({"local", "dev", "development"})
_FORBIDDEN_DB_TOKENS_RE = re.compile(
    r"(^|[-_.])(prod|production|prd|staging|stg|uat|live)([-_.]|$)",
    re.IGNORECASE,
)


def _assert_safe_dev_target(settings: Settings) -> None:
    """Block execution outside local/dev environments or against non-dev databases."""
    env = settings.environment.strip().lower()
    if env not in ALLOWED_DEV_ENVIRONMENTS:
        raise RuntimeError(
            f"Refusing to seed fictional patients in environment {settings.environment!r}; "
            "only local, dev, and development are permitted."
        )

    db_host = settings.db_host.strip().lower()
    db_name = settings.db_name.strip().lower()
    if not db_host or not db_name:
        raise RuntimeError(
            "Refusing to seed: database host and database name must be explicitly configured."
        )

    if _FORBIDDEN_DB_TOKENS_RE.search(db_host) or _FORBIDDEN_DB_TOKENS_RE.search(db_name):
        raise RuntimeError(
            f"Refusing to seed: target database ({db_host}/{db_name}) looks like a "
            "production or staging target."
        )

    if not any(marker in db_host for marker in ("dev", "ci", "local")):
        raise RuntimeError(
            f"Refusing to seed: database host {db_host!r} does not carry a dev/ci/local "
            "environment identifier."
        )


def main() -> None:
    settings = get_settings()
    _assert_safe_dev_target(settings)

    print(
        f"Environment: {settings.environment} | Provider: {settings.database_provider} | "
        f"Target: {settings.db_host}/{settings.db_name}"
    )

    sf = get_session_factory()
    base_date = date(2027, 1, 15)

    with sf() as db:
        hospital = db.execute(
            select(Hospital).where(Hospital.hospital_code == "MC_ABCD_KTM")
        ).scalar_one_or_none()
        if hospital is None:
            raise RuntimeError("Hospital MC_ABCD_KTM not found.")

        doctor_row = db.execute(
            select(Doctor, HospitalDoctor)
            .join(HospitalDoctor, HospitalDoctor.doctor_id == Doctor.doctor_id)
            .where(
                HospitalDoctor.hospital_id == hospital.hospital_id,
                Doctor.first_name == "Arjun",
                Doctor.last_name == "Menon",
            )
        ).first()
        if doctor_row is None:
            raise RuntimeError("Dr. Arjun Menon not found in MC_ABCD_KTM.")
        doctor, _hd = doctor_row

        # Set Azure SQL RLS session context if present
        if db.bind and db.bind.dialect.name == "mssql":
            db.execute(
                text(
                    "EXEC sp_set_session_context @key = N'HospitalID', @value = :hid"
                ),
                {"hid": int(hospital.hospital_id)},
            )

        print(
            f"Resolved Hospital: {hospital.hospital_name} (ID={hospital.hospital_id}) | "
            f"Doctor: Dr. {doctor.first_name} {doctor.last_name} "
            f"(DoctorID={doctor.doctor_id}, UserID={doctor.user_id})"
        )

        created_patients = 0
        created_appointments = 0

        for spec in SYNTHETIC_PATIENTS:
            slug = str(spec["slug"])
            ext_sub = f"seed-dev-ktm-patient-{slug}"
            email = f"dev.patient.{slug}@mediconnect.invalid"
            first_name = str(spec["first_name"])
            last_name = str(spec["last_name"])
            full_name = f"{first_name} {last_name}"

            user = db.execute(
                select(UserAccount).where(
                    UserAccount.identity_provider == "EntraExternalID",
                    UserAccount.external_subject_id == ext_sub,
                )
            ).scalar_one_or_none()
            if user is None:
                user = UserAccount(
                    identity_provider="EntraExternalID",
                    external_subject_id=ext_sub,
                    email=email,
                    display_name=full_name,
                    account_status="Active",
                )
                db.add(user)
                db.flush()

            patient = db.execute(
                select(Patient).where(Patient.user_id == user.user_id)
            ).scalar_one_or_none()
            if patient is None:
                patient = Patient(
                    user_id=user.user_id,
                    first_name=first_name,
                    last_name=last_name,
                    date_of_birth=spec["dob"],  # type: ignore[arg-type]
                    is_active=True,
                )
                db.add(patient)
                db.flush()
                created_patients += 1

            hp = db.execute(
                select(HospitalPatient).where(
                    HospitalPatient.hospital_id == hospital.hospital_id,
                    HospitalPatient.patient_id == patient.patient_id,
                )
            ).scalar_one_or_none()
            if hp is None:
                hp = HospitalPatient(
                    hospital_id=hospital.hospital_id,
                    patient_id=patient.patient_id,
                    medical_record_number=str(spec["mrn"]),
                    is_active=True,
                )
                db.add(hp)
                db.flush()

            slot_day = base_date + timedelta(days=int(spec["day_offset"]))  # type: ignore[arg-type]
            start_at = datetime(slot_day.year, slot_day.month, slot_day.day, int(spec["hour"]), 0)  # type: ignore[arg-type]
            end_at = start_at + timedelta(minutes=30)

            slot = db.execute(
                select(AppointmentSlot).where(
                    AppointmentSlot.doctor_id == doctor.doctor_id,
                    AppointmentSlot.start_at == start_at,
                )
            ).scalar_one_or_none()
            if slot is None:
                slot = AppointmentSlot(
                    hospital_id=hospital.hospital_id,
                    doctor_id=doctor.doctor_id,
                    start_at=start_at,
                    end_at=end_at,
                    slot_status="Reserved",
                )
                db.add(slot)
                db.flush()

            appt = db.execute(
                select(Appointment).where(
                    Appointment.slot_id == slot.slot_id,
                    Appointment.hospital_id == hospital.hospital_id,
                )
            ).scalar_one_or_none()
            if appt is None:
                appt = Appointment(
                    hospital_id=hospital.hospital_id,
                    patient_id=patient.patient_id,
                    doctor_id=doctor.doctor_id,
                    slot_id=slot.slot_id,
                    appointment_mode=str(spec["mode"]),
                    appointment_status=str(spec["status"]),
                )
                db.add(appt)
                db.flush()
                created_appointments += 1

            if str(spec["status"]) == "Completed":
                consult = db.execute(
                    select(Consultation).where(
                        Consultation.appointment_id == appt.appointment_id
                    )
                ).scalar_one_or_none()
                if consult is None:
                    db.add(
                        Consultation(
                            appointment_id=appt.appointment_id,
                            patient_id=patient.patient_id,
                            doctor_id=doctor.doctor_id,
                            started_at=start_at,
                            completed_at=end_at,
                            consultation_status="Completed",
                            hospital_id=hospital.hospital_id,
                        )
                    )

        db.commit()
        print(
            f"Seed complete: created_patients={created_patients}, "
            f"created_appointments={created_appointments}"
        )

        # Verify entitled patients API query
        repo = SqlDoctorRepository(session=db)
        page = repo.list_entitled_patients(
            user_id=int(doctor.user_id),
            hospital_id=int(hospital.hospital_id),
            expected_doctor_id=int(doctor.doctor_id),
            search=None,
            page=1,
            page_size=20,
        )
        if page is None:
            raise RuntimeError("Failed to query entitled patients for verification.")
        print(f"Entitled Patients Total: {page.total}")
        for item in page.items:
            print(
                f"  - {item.first_name} {item.last_name} | MRN={item.medical_record_number} | "
                f"appts={item.appointment_count} | upcoming={item.upcoming_appointments_count}"
            )

        # Verify search by name and MRN
        by_name = repo.list_entitled_patients(
            user_id=int(doctor.user_id),
            hospital_id=int(hospital.hospital_id),
            expected_doctor_id=int(doctor.doctor_id),
            search="Vikram",
            page=1,
            page_size=20,
        )
        by_mrn = repo.list_entitled_patients(
            user_id=int(doctor.user_id),
            hospital_id=int(hospital.hospital_id),
            expected_doctor_id=int(doctor.doctor_id),
            search="MRN-DEV-KTM-007",
            page=1,
            page_size=20,
        )
        if by_name is None or by_name.total < 1:
            raise RuntimeError(
                "Verification failed: search='Vikram' returned no entitled patients."
            )
        if by_mrn is None or by_mrn.total != 1:
            count = by_mrn.total if by_mrn else 0
            raise RuntimeError(
                f"Verification failed: search='MRN-DEV-KTM-007' returned {count}."
            )
        print(
            f"Search verification OK: search='Vikram' -> {by_name.total}, "
            f"search='MRN-DEV-KTM-007' -> {by_mrn.total}"
        )


if __name__ == "__main__":
    main()
