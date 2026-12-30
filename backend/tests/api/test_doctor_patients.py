"""API security, isolation, audit-logging, and clinical chart tests for doctor patients."""

from __future__ import annotations

import json
from datetime import date, datetime

import pytest
from sqlalchemy import select, text
from sqlalchemy.orm import Session, sessionmaker

from app.modules.appointment.models import Appointment
from app.modules.audit.models import PatientRecordAccessLog
from app.modules.consultation.models import Consultation, ConsultationNote
from app.modules.documents.models import MedicalDocument
from app.modules.hospital.models import HospitalDoctor, HospitalPatient
from app.modules.identity.models import UserAccount
from app.modules.patient.models import Patient
from app.modules.prescription.models import Prescription, PrescriptionItem
from app.modules.scheduling.models import AppointmentSlot
from app.shared.constants.roles import RoleName
from tests.api.test_hospital_operations import FakeGraphProvider
from tests.api.test_hospital_operations import hospital_ops_world as _hospital_ops_world
from tests.tenant_support import HOSPITAL_A, HOSPITAL_B, TwoHospitalWorld, headers

hospital_ops_world = _hospital_ops_world


@pytest.fixture(autouse=True)
def _ensure_clinical_tables(
    hospital_ops_world: tuple[TwoHospitalWorld, sessionmaker[Session], FakeGraphProvider],
) -> None:
    _world, sf, _graph = hospital_ops_world
    with sf() as db:
        for ddl in (
            """
            CREATE TABLE IF NOT EXISTS PatientRecordAccessLog (
                AccessLogID INTEGER PRIMARY KEY AUTOINCREMENT,
                PatientID INTEGER NOT NULL,
                ActorUserID INTEGER NOT NULL,
                ActorRole VARCHAR(40) NOT NULL,
                ResourceType VARCHAR(50) NOT NULL,
                ResourceID VARCHAR(80) NOT NULL,
                AccessAction VARCHAR(30) NOT NULL,
                SourceIPAddress VARCHAR(45) NOT NULL,
                AccessedAt DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
                HospitalID INTEGER NULL
            )
            """,
            """
            CREATE TABLE IF NOT EXISTS Consultation (
                ConsultationID INTEGER PRIMARY KEY AUTOINCREMENT,
                AppointmentID INTEGER NOT NULL,
                PatientID INTEGER NOT NULL,
                DoctorID INTEGER NOT NULL,
                StartedAt DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
                CompletedAt DATETIME NULL,
                ConsultationStatus VARCHAR(20) NOT NULL,
                CreatedAt DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
                HospitalID INTEGER NOT NULL
            )
            """,
            """
            CREATE TABLE IF NOT EXISTS ConsultationNote (
                NoteID INTEGER PRIMARY KEY AUTOINCREMENT,
                ConsultationID INTEGER NOT NULL,
                AuthorDoctorID INTEGER NOT NULL,
                NoteText TEXT NOT NULL,
                VersionNo INTEGER NOT NULL,
                NoteStatus VARCHAR(20) NOT NULL DEFAULT 'Finalized',
                AmendedFromNoteID INTEGER NULL,
                AmendmentReason VARCHAR(500) NULL,
                UpdatedAt DATETIME NULL,
                CreatedAt DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
                HospitalID INTEGER NOT NULL
            )
            """,
            """
            CREATE TABLE IF NOT EXISTS Prescription (
                PrescriptionID INTEGER PRIMARY KEY AUTOINCREMENT,
                PrescriptionNumber VARCHAR(60) NOT NULL,
                ConsultationID INTEGER NOT NULL,
                PatientID INTEGER NOT NULL,
                DoctorID INTEGER NOT NULL,
                PrescribedAt DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
                PrescriptionStatus VARCHAR(20) NOT NULL,
                SupersedesPrescriptionID INTEGER NULL,
                PdfBlobKey VARCHAR(300) NOT NULL,
                HospitalID INTEGER NOT NULL
            )
            """,
            """
            CREATE TABLE IF NOT EXISTS PrescriptionItem (
                PrescriptionItemID INTEGER PRIMARY KEY AUTOINCREMENT,
                PrescriptionID INTEGER NOT NULL,
                MedicationName VARCHAR(200) NOT NULL,
                Dosage VARCHAR(100) NOT NULL,
                Frequency VARCHAR(100) NOT NULL,
                Duration VARCHAR(100) NOT NULL,
                Instructions TEXT NULL,
                DisplayOrder INTEGER NOT NULL,
                HospitalID INTEGER NOT NULL
            )
            """,
            """
            CREATE TABLE IF NOT EXISTS MedicalDocument (
                MedicalDocumentID INTEGER PRIMARY KEY AUTOINCREMENT,
                PatientID INTEGER NOT NULL,
                ConsultationID INTEGER NULL,
                UploadedByUserID INTEGER NOT NULL,
                DocumentType VARCHAR(80) NOT NULL,
                OriginalFileName VARCHAR(260) NOT NULL,
                BlobObjectKey VARCHAR(300) NOT NULL,
                ContentType VARCHAR(120) NOT NULL,
                UploadedAt DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
                IsReleased BOOLEAN NOT NULL DEFAULT 0,
                HospitalID INTEGER NOT NULL
            )
            """,
        ):
            db.execute(text(ddl))
        db.commit()


def test_doctor_can_list_search_paginate_and_view_entitled_patient_chart(
    hospital_ops_world: tuple[TwoHospitalWorld, sessionmaker[Session], FakeGraphProvider],
) -> None:
    world, sf, _graph = hospital_ops_world

    with sf() as db:
        # Second entitled patient in Hospital A for search & pagination
        user_pat2 = UserAccount(
            user_id=203,
            identity_provider="EntraExternalID",
            external_subject_id="pat-a2-oid",
            email="pat-a2-secret@hosp-a.org",
            display_name="Liam Rivera",
            account_status="Active",
        )
        pat2 = Patient(
            patient_id=203,
            user_id=203,
            first_name="Liam",
            last_name="Rivera",
            date_of_birth=date(1985, 3, 14),
            phone="+1-555-SECRET-203",
            national_id="SSN-SECRET-203",
            is_active=True,
        )
        hp2 = HospitalPatient(
            hospital_id=HOSPITAL_A,
            patient_id=203,
            medical_record_number="MRN-A-203",
            is_active=True,
        )

        # Third patient enrolled in Hospital A with ONLY a Cancelled appointment -> not entitled
        user_pat_cancel = UserAccount(
            user_id=204,
            identity_provider="EntraExternalID",
            external_subject_id="pat-a-cancel-oid",
            email="pat-cancel@hosp-a.org",
            display_name="Cancelled Only",
            account_status="Active",
        )
        pat_cancel = Patient(
            patient_id=204,
            user_id=204,
            first_name="Cancelled",
            last_name="Only",
            is_active=True,
        )
        hp_cancel = HospitalPatient(
            hospital_id=HOSPITAL_A,
            patient_id=204,
            medical_record_number="MRN-A-204",
            is_active=True,
        )
        db.add_all([user_pat2, pat2, hp2, user_pat_cancel, pat_cancel, hp_cancel])
        db.flush()

        # Slots & appointments for Doctor A (101)
        slot_past = AppointmentSlot(
            doctor_id=101,
            hospital_id=HOSPITAL_A,
            start_at=datetime(2026, 12, 20, 9, 0),
            end_at=datetime(2026, 12, 20, 9, 30),
            slot_status="Reserved",
        )
        slot_future = AppointmentSlot(
            doctor_id=101,
            hospital_id=HOSPITAL_A,
            start_at=datetime(2027, 1, 15, 10, 0),
            end_at=datetime(2027, 1, 15, 10, 30),
            slot_status="Reserved",
        )
        slot_pat2 = AppointmentSlot(
            doctor_id=101,
            hospital_id=HOSPITAL_A,
            start_at=datetime(2026, 12, 29, 11, 0),
            end_at=datetime(2026, 12, 29, 11, 30),
            slot_status="Reserved",
        )
        slot_cancelled = AppointmentSlot(
            doctor_id=101,
            hospital_id=HOSPITAL_A,
            start_at=datetime(2026, 12, 21, 14, 0),
            end_at=datetime(2026, 12, 21, 14, 30),
            slot_status="Available",
        )
        db.add_all([slot_past, slot_future, slot_pat2, slot_cancelled])
        db.flush()

        appt_past = Appointment(
            patient_id=201,
            doctor_id=101,
            hospital_id=HOSPITAL_A,
            slot_id=slot_past.slot_id,
            appointment_mode="InPerson",
            appointment_status="Completed",
        )
        appt_future = Appointment(
            patient_id=201,
            doctor_id=101,
            hospital_id=HOSPITAL_A,
            slot_id=slot_future.slot_id,
            appointment_mode="Online",
            appointment_status="Booked",
        )
        appt_pat2 = Appointment(
            patient_id=203,
            doctor_id=101,
            hospital_id=HOSPITAL_A,
            slot_id=slot_pat2.slot_id,
            appointment_mode="InPerson",
            appointment_status="Booked",
        )
        appt_cancelled = Appointment(
            patient_id=204,
            doctor_id=101,
            hospital_id=HOSPITAL_A,
            slot_id=slot_cancelled.slot_id,
            appointment_mode="InPerson",
            appointment_status="Cancelled",
        )
        db.add_all([appt_past, appt_future, appt_pat2, appt_cancelled])
        db.flush()

        consult = Consultation(
            appointment_id=appt_past.appointment_id,
            patient_id=201,
            doctor_id=101,
            started_at=datetime(2026, 12, 20, 9, 5),
            completed_at=datetime(2026, 12, 20, 9, 25),
            consultation_status="Completed",
            hospital_id=HOSPITAL_A,
        )
        db.add(consult)
        db.flush()

        note1 = ConsultationNote(
            consultation_id=consult.consultation_id,
            author_doctor_id=101,
            note_text="Initial assessment: mild chest discomfort.",
            version_no=1,
            created_at=datetime(2026, 12, 20, 9, 20),
            hospital_id=HOSPITAL_A,
        )
        note2 = ConsultationNote(
            consultation_id=consult.consultation_id,
            author_doctor_id=101,
            note_text="Follow-up ECG normal; continue observation.",
            version_no=2,
            created_at=datetime(2026, 12, 20, 9, 24),
            hospital_id=HOSPITAL_A,
        )
        db.add_all([note1, note2])

        rx = Prescription(
            prescription_number="RX-2026-0001",
            consultation_id=consult.consultation_id,
            patient_id=201,
            doctor_id=101,
            prescribed_at=datetime(2026, 12, 20, 9, 25),
            prescription_status="Issued",
            pdf_blob_key="secret-rx-container/rx-2026-0001.pdf",
            hospital_id=HOSPITAL_A,
        )
        db.add(rx)
        db.flush()

        rx_item = PrescriptionItem(
            prescription_id=rx.prescription_id,
            medication_name="Atorvastatin 20mg",
            dosage="20 mg",
            frequency="Once daily",
            duration="30 days",
            instructions="Take in the evening",
            display_order=1,
            hospital_id=HOSPITAL_A,
        )
        doc_released = MedicalDocument(
            patient_id=201,
            consultation_id=consult.consultation_id,
            uploaded_by_user_id=1,
            document_type="LabReport",
            original_file_name="lipid_panel_dec2026.pdf",
            blob_object_key="secret-docs-container/lipid_panel_dec2026.pdf",
            content_type="application/pdf",
            uploaded_at=datetime(2026, 12, 20, 10, 0),
            is_released=True,
            hospital_id=HOSPITAL_A,
        )
        doc_unreleased = MedicalDocument(
            patient_id=201,
            consultation_id=consult.consultation_id,
            uploaded_by_user_id=1,
            document_type="InternalDraft",
            original_file_name="unreleased_draft.pdf",
            blob_object_key="secret-docs-container/unreleased_draft.pdf",
            content_type="application/pdf",
            uploaded_at=datetime(2026, 12, 20, 10, 5),
            is_released=False,
            hospital_id=HOSPITAL_A,
        )
        db.add_all([rx_item, doc_released, doc_unreleased])
        db.commit()

    # List entitled patients (page_size=1 tests pagination)
    page1_res = world.client.get(
        "/api/v1/doctors/me/patients?page=1&page_size=1",
        headers=headers("doctor_a", HOSPITAL_A),
    )
    assert page1_res.status_code == 200
    page1 = page1_res.json()
    assert page1["total"] == 2
    assert page1["total_pages"] == 2
    assert len(page1["items"]) == 1

    # Search by MRN matches Liam Rivera (203) and excludes Cancelled-only (204)
    search_mrn = world.client.get(
        "/api/v1/doctors/me/patients?search=MRN-A-203",
        headers=headers("doctor_a", HOSPITAL_A),
    )
    assert search_mrn.status_code == 200
    assert [item["patient_id"] for item in search_mrn.json()["items"]] == [203]

    # Search by name matches Maya Alpha (201)
    search_name = world.client.get(
        "/api/v1/doctors/me/patients?search=Maya",
        headers=headers("doctor_a", HOSPITAL_A),
    )
    assert search_name.status_code == 200
    assert [item["patient_id"] for item in search_name.json()["items"]] == [201]

    # Detail chart for entitled patient 201
    detail_res = world.client.get(
        "/api/v1/doctors/me/patients/201",
        headers=headers("doctor_a", HOSPITAL_A),
    )
    assert detail_res.status_code == 200
    detail = detail_res.json()
    assert detail["patient_id"] == 201
    assert detail["full_name"] == "Maya Alpha"
    assert detail["medical_record_number"] == "MRN-A-100"
    assert detail["appointment_count"] >= 3
    assert detail["upcoming_appointments_count"] >= 1
    assert len(detail["appointments"]) >= 3
    assert any(a["is_upcoming"] is True for a in detail["appointments"])
    assert any(a["is_upcoming"] is False for a in detail["appointments"])

    # Consultations + versioned clinical notes
    assert len(detail["consultations"]) == 1
    assert [n["version_no"] for n in detail["consultations"][0]["notes"]] == [1, 2]
    assert detail["consultations"][0]["doctor_name"].startswith("Dr. ")
    assert not detail["consultations"][0]["doctor_name"].startswith("Dr. Dr.")

    # Prescriptions + items
    assert len(detail["prescriptions"]) == 1
    assert detail["prescriptions"][0]["prescription_number"] == "RX-2026-0001"
    assert detail["prescriptions"][0]["items"][0]["medication_name"] == "Atorvastatin 20mg"

    # Only released documents, never unreleased drafts or blob keys
    assert len(detail["released_documents"]) == 1
    assert detail["released_documents"][0]["original_file_name"] == "lipid_panel_dec2026.pdf"
    assert "allergy" in detail["clinical_schema_notes"].lower()

    # Restricted PII & blob keys must never appear anywhere in list or detail responses
    raw_list = json.dumps(page1).lower()
    raw_detail = json.dumps(detail).lower()
    for secret in (
        "+1-555-secret-a",
        "ssn-999-88-7777",
        "pat-a@hosp-a.org",
        "secret-rx-container",
        "secret-docs-container",
        "unreleased_draft.pdf",
    ):
        assert secret not in raw_list
        assert secret not in raw_detail
    for forbidden_key in ("phone", "national_id", "email", "blob_object_key", "pdf_blob_key"):
        assert forbidden_key not in detail

    # PatientRecordAccessLog recorded for View
    with sf() as db:
        logs = (
            db.execute(
                select(PatientRecordAccessLog).where(
                    PatientRecordAccessLog.patient_id == 201,
                    PatientRecordAccessLog.actor_user_id == 1,
                    PatientRecordAccessLog.resource_type == "PatientRecord",
                    PatientRecordAccessLog.resource_id == "201",
                    PatientRecordAccessLog.access_action == "View",
                    PatientRecordAccessLog.hospital_id == HOSPITAL_A,
                )
            )
            .scalars()
            .all()
        )
        assert len(logs) == 1

    # Cancelled-only appointment does not grant access -> 403
    cancelled_denied = world.client.get(
        "/api/v1/doctors/me/patients/204",
        headers=headers("doctor_a", HOSPITAL_A),
    )
    assert cancelled_denied.status_code == 403


def test_doctor_patients_enforce_care_relationship_and_hospital_isolation(
    hospital_ops_world: tuple[TwoHospitalWorld, sessionmaker[Session], FakeGraphProvider],
) -> None:
    world, sf, _graph = hospital_ops_world

    with sf() as db:
        # Enrolled patient in Hospital A with zero appointments/consultations
        user_unlinked = UserAccount(
            user_id=205,
            identity_provider="EntraExternalID",
            external_subject_id="pat-a-unlinked-oid",
            email="pat-unlinked@hosp-a.org",
            display_name="Unlinked Patient",
            account_status="Active",
        )
        pat_unlinked = Patient(
            patient_id=205,
            user_id=205,
            first_name="Unlinked",
            last_name="Patient",
            is_active=True,
        )
        hp_unlinked = HospitalPatient(
            hospital_id=HOSPITAL_A,
            patient_id=205,
            medical_record_number="MRN-A-205",
            is_active=True,
        )
        db.add_all([user_unlinked, pat_unlinked, hp_unlinked])
        db.commit()

    # Unauthenticated, missing X-Hospital-ID, cross-hospital, and non-doctor roles
    assert world.client.get("/api/v1/doctors/me/patients").status_code == 401
    assert (
        world.client.get("/api/v1/doctors/me/patients", headers=headers("doctor_a")).status_code
        == 422
    )
    assert (
        world.client.get(
            "/api/v1/doctors/me/patients", headers=headers("doctor_a", HOSPITAL_B)
        ).status_code
        == 403
    )
    for role in ("admin_a", "patient_a", "superadmin"):
        assert (
            world.client.get(
                "/api/v1/doctors/me/patients", headers=headers(role, HOSPITAL_A)
            ).status_code
            == 403
        )

    # Unrelated patient enrolled in same hospital -> 403 and no access log created
    assert (
        world.client.get(
            "/api/v1/doctors/me/patients/205",
            headers=headers("doctor_a", HOSPITAL_A),
        ).status_code
        == 403
    )

    # Cross-hospital patient (202 in Hospital B) cannot be viewed in Hospital A -> 404
    assert (
        world.client.get(
            "/api/v1/doctors/me/patients/202",
            headers=headers("doctor_a", HOSPITAL_A),
        ).status_code
        == 404
    )

    # Even if Doctor A joins Hospital B, Doctor B's patient (202) has no relationship -> 403
    world.tenant_repo.memberships.add((HOSPITAL_B, 1, RoleName.DOCTOR))
    world.tenant_repo.active_doctors.add((HOSPITAL_B, 101))
    with sf() as db:
        db.add(HospitalDoctor(hospital_id=HOSPITAL_B, doctor_id=101, doctor_status="Active"))
        db.commit()

    assert (
        world.client.get(
            "/api/v1/doctors/me/patients/202",
            headers=headers("doctor_a", HOSPITAL_B),
        ).status_code
        == 403
    )

    with sf() as db:
        denied_logs = (
            db.execute(
                select(PatientRecordAccessLog).where(
                    PatientRecordAccessLog.patient_id.in_([202, 205]),
                    PatientRecordAccessLog.resource_type == "PatientRecord",
                )
            )
            .scalars()
            .all()
        )
        assert denied_logs == []
