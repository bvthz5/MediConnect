"""API security, validation, upload, and audit tests for Doctor Investigations & Documents."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path

import pytest
from sqlalchemy import select, text
from sqlalchemy.orm import Session, sessionmaker

from app.modules.appointment.models import Appointment
from app.modules.audit.models import AuditEvent, PatientRecordAccessLog
from app.modules.consultation.models import Consultation
from app.modules.hospital.models import HospitalDoctor, HospitalPatient
from app.modules.identity.models import UserAccount
from app.modules.patient.models import Patient
from app.modules.scheduling.models import AppointmentSlot
from tests.api.test_hospital_operations import FakeGraphProvider
from tests.api.test_hospital_operations import hospital_ops_world as _hospital_ops_world
from tests.tenant_support import HOSPITAL_A, HOSPITAL_B, TwoHospitalWorld, headers

hospital_ops_world = _hospital_ops_world


@pytest.fixture(autouse=True)
def _ensure_investigation_tables(
    hospital_ops_world: tuple[TwoHospitalWorld, sessionmaker[Session], FakeGraphProvider],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("MEDICONNECT_LOCAL_DOCUMENTS_DIR", str(tmp_path / "docs"))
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
            CREATE TABLE IF NOT EXISTS MedicalDocument (
                MedicalDocumentID INTEGER PRIMARY KEY AUTOINCREMENT,
                PatientID INTEGER NOT NULL,
                ConsultationID INTEGER NULL,
                UploadedByUserID INTEGER NOT NULL,
                DocumentType VARCHAR(50) NOT NULL,
                OriginalFileName VARCHAR(255) NOT NULL,
                BlobObjectKey VARCHAR(512) NOT NULL,
                ContentType VARCHAR(100) NOT NULL,
                UploadedAt DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
                IsReleased INTEGER NOT NULL DEFAULT 0,
                HospitalID INTEGER NOT NULL
            )
            """,
            """
            CREATE TABLE IF NOT EXISTS InvestigationRequest (
                InvestigationRequestID INTEGER PRIMARY KEY AUTOINCREMENT,
                HospitalID INTEGER NOT NULL,
                PatientID INTEGER NOT NULL,
                DoctorID INTEGER NOT NULL,
                ConsultationID INTEGER NULL,
                MedicalDocumentID INTEGER NULL,
                InvestigationCategory VARCHAR(20) NOT NULL,
                TestName VARCHAR(160) NOT NULL,
                ClinicalIndication VARCHAR(1000) NULL,
                Priority VARCHAR(20) NOT NULL DEFAULT 'Routine',
                InvestigationStatus VARCHAR(20) NOT NULL DEFAULT 'Requested',
                FindingsSummary VARCHAR(2000) NULL,
                ClinicalInterpretation VARCHAR(2000) NULL,
                RequestedAt DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
                CompletedAt DATETIME NULL,
                UpdatedAt DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
            )
            """,
        ):
            db.execute(text(ddl))
        db.commit()


def _seed_doctor_and_patients(sf: sessionmaker[Session]) -> dict[str, int]:
    with sf() as db:
        doc_user = db.execute(
            select(UserAccount).where(UserAccount.external_subject_id == "doc-001")
        ).scalar_one()
        hd = db.execute(
            select(HospitalDoctor).where(HospitalDoctor.hospital_id == HOSPITAL_A)
        ).scalar_one()
        doctor_id = hd.doctor_id

        entitled_user = UserAccount(
            identity_provider="EntraExternalID",
            external_subject_id="pat-inv-entitled",
            email="entitled.inv@example.com",
            display_name="Entitled Patient",
            account_status="Active",
        )
        other_user = UserAccount(
            identity_provider="EntraExternalID",
            external_subject_id="pat-inv-other",
            email="other.inv@example.com",
            display_name="Unrelated Patient",
            account_status="Active",
        )
        db.add_all([entitled_user, other_user])
        db.flush()

        p_entitled = Patient(
            user_id=entitled_user.user_id,
            first_name="Aarav",
            last_name="Menon",
        )
        p_other = Patient(
            user_id=other_user.user_id,
            first_name="Neha",
            last_name="Kapoor",
        )
        db.add_all([p_entitled, p_other])
        db.flush()

        db.add_all(
            [
                HospitalPatient(
                    hospital_id=HOSPITAL_A,
                    patient_id=p_entitled.patient_id,
                    medical_record_number="MRN-INV-001",
                    is_active=True,
                ),
                HospitalPatient(
                    hospital_id=HOSPITAL_A,
                    patient_id=p_other.patient_id,
                    medical_record_number="MRN-INV-002",
                    is_active=True,
                ),
            ]
        )

        slot = AppointmentSlot(
            hospital_id=HOSPITAL_A,
            doctor_id=doctor_id,
            start_at=datetime(2026, 12, 30, 9, 0),
            end_at=datetime(2026, 12, 30, 9, 30),
            slot_status="Booked",
        )
        db.add(slot)
        db.flush()

        appt = Appointment(
            hospital_id=HOSPITAL_A,
            patient_id=p_entitled.patient_id,
            doctor_id=doctor_id,
            slot_id=slot.slot_id,
            appointment_mode="InPerson",
            appointment_status="Booked",
        )
        db.add(appt)
        db.flush()

        consult = Consultation(
            hospital_id=HOSPITAL_A,
            appointment_id=appt.appointment_id,
            patient_id=p_entitled.patient_id,
            doctor_id=doctor_id,
            consultation_status="InProgress",
        )
        db.add(consult)
        db.commit()
        return {
            "doctor_user_id": doc_user.user_id,
            "doctor_id": doctor_id,
            "entitled_patient_id": p_entitled.patient_id,
            "other_patient_id": p_other.patient_id,
            "consultation_id": consult.consultation_id,
        }


def test_doctor_investigation_lifecycle_upload_download_and_audit(
    hospital_ops_world: tuple[TwoHospitalWorld, sessionmaker[Session], FakeGraphProvider],
) -> None:
    world, sf, _graph = hospital_ops_world
    ids = _seed_doctor_and_patients(sf)
    doc_headers = headers("doctor_a", hospital_id=HOSPITAL_A)

    # 1. Create Lab investigation request
    create_resp = world.client.post(
        "/api/v1/documents/me/investigations",
        headers=doc_headers,
        json={
            "patient_id": ids["entitled_patient_id"],
            "consultation_id": ids["consultation_id"],
            "investigation_category": "Lab",
            "test_name": "Complete Blood Count (CBC)",
            "clinical_indication": "Evaluate fatigue and hemoglobin baseline",
            "priority": "Urgent",
        },
    )
    assert create_resp.status_code == 201, create_resp.text
    inv = create_resp.json()
    inv_id = inv["investigation_request_id"]
    assert inv["investigation_status"] == "Requested"
    assert inv["patient_name"] == "Aarav Menon"

    # 2. List & filter investigations
    list_resp = world.client.get(
        "/api/v1/documents/me/investigations?category=Lab&search=CBC",
        headers=doc_headers,
    )
    assert list_resp.status_code == 200
    assert list_resp.json()["total"] == 1

    # 3. Upload valid PDF medical report linked to investigation & consultation
    upload_resp = world.client.post(
        "/api/v1/documents/me/reports/upload",
        headers=doc_headers,
        data={
            "patient_id": str(ids["entitled_patient_id"]),
            "document_type": "LabReport",
            "consultation_id": str(ids["consultation_id"]),
            "investigation_id": str(inv_id),
        },
        files={"file": ("cbc_report.pdf", b"%PDF-1.4\n1 0 obj\n<<>>\nendobj\n", "application/pdf")},
    )
    assert upload_resp.status_code == 201, upload_resp.text
    doc = upload_resp.json()
    doc_id = doc["medical_document_id"]
    assert doc["original_file_name"] == "cbc_report.pdf"

    # 4. Update findings & clinical interpretation
    patch_resp = world.client.patch(
        f"/api/v1/documents/me/investigations/{inv_id}",
        headers=doc_headers,
        json={
            "investigation_status": "Completed",
            "findings_summary": "Hemoglobin 13.8 g/dL; WBC 6.4 x10^9/L.",
            "clinical_interpretation": "Within normal reference limits.",
        },
    )
    assert patch_resp.status_code == 200
    patched = patch_resp.json()
    assert patched["investigation_status"] == "Completed"
    assert patched["medical_document_id"] == doc_id
    assert patched["clinical_interpretation"] == "Within normal reference limits."

    # 5. Retrieve detail & patient history
    detail_resp = world.client.get(
        f"/api/v1/documents/me/investigations/{inv_id}",
        headers=doc_headers,
    )
    assert detail_resp.status_code == 200
    assert detail_resp.json()["document"]["medical_document_id"] == doc_id

    hist_resp = world.client.get(
        f"/api/v1/documents/me/patients/{ids['entitled_patient_id']}/investigations",
        headers=doc_headers,
    )
    assert hist_resp.status_code == 200
    assert len(hist_resp.json()["investigations"]) == 1
    assert len(hist_resp.json()["documents"]) == 1

    # 6. Download report with strict headers
    dl_resp = world.client.get(
        f"/api/v1/documents/me/reports/{doc_id}/download",
        headers=doc_headers,
    )
    assert dl_resp.status_code == 200
    assert dl_resp.headers["x-content-type-options"] == "nosniff"
    assert b"%PDF-1.4" in dl_resp.content

    # 7. Verify audit & access logs
    with sf() as db:
        access_logs = db.execute(
            select(PatientRecordAccessLog).where(
                PatientRecordAccessLog.patient_id == ids["entitled_patient_id"]
            )
        ).scalars().all()
        assert len(access_logs) >= 3
        audit_events = (
            db.execute(
                select(AuditEvent).where(
                    AuditEvent.entity_name.in_(["InvestigationRequest", "MedicalDocument"])
                )
            )
            .scalars()
            .all()
        )
        assert len(audit_events) >= 3


def test_investigation_security_entitlement_upload_validation_and_role_boundaries(
    hospital_ops_world: tuple[TwoHospitalWorld, sessionmaker[Session], FakeGraphProvider],
) -> None:
    world, sf, _graph = hospital_ops_world
    ids = _seed_doctor_and_patients(sf)
    doc_headers = headers("doctor_a", hospital_id=HOSPITAL_A)
    admin_headers = headers("admin_a", hospital_id=HOSPITAL_A)
    hosp_b_headers = headers("doctor_a", hospital_id=HOSPITAL_B)

    # Non-doctor role blocked
    r_admin = world.client.get("/api/v1/documents/me/investigations", headers=admin_headers)
    assert r_admin.status_code == 403

    # Cross-hospital isolation blocked
    r_hosp_b = world.client.get("/api/v1/documents/me/investigations", headers=hosp_b_headers)
    assert r_hosp_b.status_code == 403

    # Non-entitled patient blocked
    r_unentitled = world.client.post(
        "/api/v1/documents/me/investigations",
        headers=doc_headers,
        json={
            "patient_id": ids["other_patient_id"],
            "investigation_category": "Imaging",
            "test_name": "Chest X-Ray PA",
        },
    )
    assert r_unentitled.status_code == 403

    # Disallowed executable upload rejected
    r_bad_file = world.client.post(
        "/api/v1/documents/me/reports/upload",
        headers=doc_headers,
        data={"patient_id": str(ids["entitled_patient_id"]), "document_type": "LabReport"},
        files={"file": ("malware.exe", b"MZ...", "application/octet-stream")},
    )
    assert r_bad_file.status_code == 422

    # Mismatched extension vs MIME rejected
    r_mismatch = world.client.post(
        "/api/v1/documents/me/reports/upload",
        headers=doc_headers,
        data={"patient_id": str(ids["entitled_patient_id"]), "document_type": "LabReport"},
        files={"file": ("fake.exe", b"%PDF-1.4", "application/pdf")},
    )
    assert r_mismatch.status_code == 422
