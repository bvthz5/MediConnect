"""API security, immutability, amendment, withdrawal, and audit tests for prescriptions."""

from __future__ import annotations

import json
from datetime import datetime

import pytest
from sqlalchemy import select, text
from sqlalchemy.orm import Session, sessionmaker

from app.modules.appointment.models import Appointment
from app.modules.audit.models import AuditEvent, PatientRecordAccessLog
from app.modules.consultation.models import Consultation
from app.modules.hospital.models import HospitalDoctor
from app.modules.prescription.models import Prescription, PrescriptionItem
from app.modules.scheduling.models import AppointmentSlot
from app.shared.constants.roles import RoleName
from tests.api.test_hospital_operations import FakeGraphProvider
from tests.api.test_hospital_operations import hospital_ops_world as _hospital_ops_world
from tests.tenant_support import HOSPITAL_A, HOSPITAL_B, TwoHospitalWorld, headers

hospital_ops_world = _hospital_ops_world


@pytest.fixture(autouse=True)
def _ensure_prescription_tables(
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
                AppointmentID INTEGER NOT NULL UNIQUE,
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
            CREATE TABLE IF NOT EXISTS Prescription (
                PrescriptionID INTEGER PRIMARY KEY AUTOINCREMENT,
                PrescriptionNumber VARCHAR(30) NOT NULL UNIQUE,
                ConsultationID INTEGER NOT NULL,
                PatientID INTEGER NOT NULL,
                DoctorID INTEGER NOT NULL,
                PrescribedAt DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
                PrescriptionStatus VARCHAR(20) NOT NULL,
                SupersedesPrescriptionID INTEGER NULL,
                PdfBlobKey VARCHAR(512) NULL,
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
                Duration VARCHAR(100) NULL,
                Instructions VARCHAR(500) NULL,
                DisplayOrder INTEGER NOT NULL,
                HospitalID INTEGER NOT NULL
            )
            """,
            """
            CREATE TABLE IF NOT EXISTS PatientAllergyAssessment (
                AssessmentID INTEGER PRIMARY KEY AUTOINCREMENT,
                PatientID INTEGER NOT NULL,
                HospitalID INTEGER NOT NULL,
                AllergyStatus VARCHAR(30) NOT NULL DEFAULT 'NotAssessed',
                ClinicalNotes VARCHAR(500) NULL,
                AssessedByDoctorID INTEGER NULL,
                AssessedAt DATETIME NULL,
                UpdatedAt DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
            )
            """,
            """
            CREATE TABLE IF NOT EXISTS PatientAllergy (
                AllergyID INTEGER PRIMARY KEY AUTOINCREMENT,
                PatientID INTEGER NOT NULL,
                HospitalID INTEGER NOT NULL,
                AllergenName VARCHAR(200) NOT NULL,
                NormalizedAllergenCode VARCHAR(100) NULL,
                AllergyCategory VARCHAR(30) NOT NULL,
                Reaction VARCHAR(300) NULL,
                Severity VARCHAR(20) NOT NULL,
                VerificationStatus VARCHAR(20) NOT NULL DEFAULT 'Unconfirmed',
                ClinicalNotes VARCHAR(1000) NULL,
                RecordedAt DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
                CreatedByDoctorID INTEGER NOT NULL,
                UpdatedAt DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
                IsActive INTEGER NOT NULL DEFAULT 1
            )
            """,
        ):
            db.execute(text(ddl))
        db.commit()


def test_prescription_issue_multi_items_amend_withdraw_immutability_and_audit(
    hospital_ops_world: tuple[TwoHospitalWorld, sessionmaker[Session], FakeGraphProvider],
) -> None:
    world, sf, _graph = hospital_ops_world

    with sf() as db:
        slot_open = AppointmentSlot(
            doctor_id=101,
            hospital_id=HOSPITAL_A,
            start_at=datetime(2027, 2, 1, 9, 0),
            end_at=datetime(2027, 2, 1, 9, 30),
            slot_status="Reserved",
        )
        slot_completed = AppointmentSlot(
            doctor_id=101,
            hospital_id=HOSPITAL_A,
            start_at=datetime(2027, 2, 1, 10, 0),
            end_at=datetime(2027, 2, 1, 10, 30),
            slot_status="Reserved",
        )
        db.add_all([slot_open, slot_completed])
        db.flush()

        appt_open = Appointment(
            patient_id=201,
            doctor_id=101,
            hospital_id=HOSPITAL_A,
            slot_id=slot_open.slot_id,
            appointment_mode="Online",
            appointment_status="Booked",
        )
        appt_completed = Appointment(
            patient_id=201,
            doctor_id=101,
            hospital_id=HOSPITAL_A,
            slot_id=slot_completed.slot_id,
            appointment_mode="InPerson",
            appointment_status="Completed",
        )
        db.add_all([appt_open, appt_completed])
        db.flush()

        consult_open = Consultation(
            appointment_id=appt_open.appointment_id,
            patient_id=201,
            doctor_id=101,
            started_at=datetime(2027, 2, 1, 9, 5),
            consultation_status="Open",
            hospital_id=HOSPITAL_A,
        )
        consult_completed = Consultation(
            appointment_id=appt_completed.appointment_id,
            patient_id=201,
            doctor_id=101,
            started_at=datetime(2027, 2, 1, 10, 5),
            completed_at=datetime(2027, 2, 1, 10, 25),
            consultation_status="Completed",
            hospital_id=HOSPITAL_A,
        )
        db.add_all([consult_open, consult_completed])
        db.commit()

        consult_open_id = int(consult_open.consultation_id)
        consult_completed_id = int(consult_completed.consultation_id)

    # 1. Both Open and Completed consultations appear in eligible-consultations
    elig_res = world.client.get(
        "/api/v1/prescriptions/me/eligible-consultations",
        headers=headers("doctor_a", HOSPITAL_A),
    )
    assert elig_res.status_code == 200
    elig_ids = {item["consultation_id"] for item in elig_res.json()}
    assert {consult_open_id, consult_completed_id}.issubset(elig_ids)

    # 2. Invalid payloads rejected -> 422
    assert (
        world.client.post(
            "/api/v1/prescriptions/me",
            headers=headers("doctor_a", HOSPITAL_A),
            json={"consultation_id": consult_open_id, "items": []},
        ).status_code
        == 422
    )
    assert (
        world.client.post(
            "/api/v1/prescriptions/me",
            headers=headers("doctor_a", HOSPITAL_A),
            json={
                "consultation_id": consult_open_id,
                "doctor_id": 102,
                "items": [{"medication_name": "Med", "dosage": "10mg", "frequency": "OD"}],
            },
        ).status_code
        == 422
    )

    # 3. Issue multi-item prescription for Open consultation
    issue_open = world.client.post(
        "/api/v1/prescriptions/me",
        headers=headers("doctor_a", HOSPITAL_A),
        json={
            "consultation_id": consult_open_id,
            "items": [
                {
                    "medication_name": "Amoxicillin",
                    "dosage": "500 mg",
                    "frequency": "TID",
                    "duration": "7 days",
                    "instructions": "Take after meals",
                },
                {
                    "medication_name": "Paracetamol",
                    "dosage": "650 mg",
                    "frequency": "PRN",
                    "duration": "3 days",
                    "instructions": "If fever > 100F",
                },
            ],
        },
    )
    assert issue_open.status_code == 201
    rx1 = issue_open.json()
    rx1_id = rx1["prescription_id"]
    rx1_num = rx1["prescription_number"]
    assert len(rx1_num) <= 30
    assert rx1["prescription_status"] == "Issued"
    assert [i["display_order"] for i in rx1["items"]] == [1, 2]
    assert rx1["items"][0]["medication_name"] == "Amoxicillin"
    assert rx1["items"][1]["medication_name"] == "Paracetamol"

    # 4. Issue prescription for Completed consultation (also permitted)
    issue_comp = world.client.post(
        "/api/v1/prescriptions/me",
        headers=headers("doctor_a", HOSPITAL_A),
        json={
            "consultation_id": consult_completed_id,
            "items": [
                {
                    "medication_name": "Atorvastatin",
                    "dosage": "20 mg",
                    "frequency": "Once nightly",
                }
            ],
        },
    )
    assert issue_comp.status_code == 201
    rx_comp = issue_comp.json()
    rx_comp_id = rx_comp["prescription_id"]
    assert rx_comp["prescription_number"] != rx1_num

    # 5. Amend rx1 atomically -> orig marked Amended, new Issued with SupersedesPrescriptionID
    amend_res = world.client.post(
        f"/api/v1/prescriptions/me/{rx1_id}/amend",
        headers=headers("doctor_a", HOSPITAL_A),
        json={
            "amendment_reason": "Updated antibiotic dose after renal review",
            "items": [
                {
                    "medication_name": "Amoxicillin",
                    "dosage": "250 mg",
                    "frequency": "BID",
                    "duration": "5 days",
                }
            ],
        },
    )
    assert amend_res.status_code == 201
    rx2 = amend_res.json()
    rx2_id = rx2["prescription_id"]
    assert rx2["prescription_status"] == "Issued"
    assert rx2["supersedes_prescription_id"] == rx1_id
    assert [link["prescription_id"] for link in rx2["amendment_history"]] == [rx1_id, rx2_id]

    # Amending an already Amended prescription or withdrawing it is rejected -> 422
    assert (
        world.client.post(
            f"/api/v1/prescriptions/me/{rx1_id}/amend",
            headers=headers("doctor_a", HOSPITAL_A),
            json={
                "items": [{"medication_name": "X", "dosage": "1mg", "frequency": "OD"}],
            },
        ).status_code
        == 422
    )
    assert (
        world.client.patch(
            f"/api/v1/prescriptions/me/{rx1_id}/withdraw",
            headers=headers("doctor_a", HOSPITAL_A),
        ).status_code
        == 422
    )

    # 6. Withdraw rx_comp -> status becomes Withdrawn, original medicine item preserved
    withdraw_res = world.client.patch(
        f"/api/v1/prescriptions/me/{rx_comp_id}/withdraw",
        headers=headers("doctor_a", HOSPITAL_A),
        json={"withdrawal_reason": "Patient reported prior statin intolerance"},
    )
    assert withdraw_res.status_code == 200
    assert withdraw_res.json()["prescription_status"] == "Withdrawn"
    assert len(withdraw_res.json()["items"]) == 1

    # Re-withdrawing a Withdrawn prescription -> 422
    assert (
        world.client.patch(
            f"/api/v1/prescriptions/me/{rx_comp_id}/withdraw",
            headers=headers("doctor_a", HOSPITAL_A),
        ).status_code
        == 422
    )

    # 7. Listing + search by PrescriptionNumber + MRN + filter by status + PII redaction
    list_res = world.client.get(
        f"/api/v1/prescriptions/me?search={rx2['prescription_number']}&prescription_status=Issued",
        headers=headers("doctor_a", HOSPITAL_A),
    )
    assert list_res.status_code == 200
    list_body = list_res.json()
    assert [r["prescription_id"] for r in list_body["items"]] == [rx2_id]
    assert list_body["status_counts"]["issued"] >= 1
    assert list_body["status_counts"]["amended"] >= 1
    assert list_body["status_counts"]["withdrawn"] >= 1

    detail_res = world.client.get(
        f"/api/v1/prescriptions/me/{rx1_id}",
        headers=headers("doctor_a", HOSPITAL_A),
    )
    assert detail_res.status_code == 200
    detail = detail_res.json()
    assert detail["prescription_status"] == "Amended"
    assert detail["superseded_by"]["prescription_id"] == rx2_id

    raw_json = json.dumps({"list": list_body, "detail": detail}).lower()
    for secret in ("+1-555-secret-a", "ssn-999-88-7777", "pat-a@hosp-a.org"):
        assert secret not in raw_json
    for forbidden_key in ("phone", "national_id", "email", "pdf_blob_key"):
        assert forbidden_key not in detail

    # 8. Database checks: original rx1 items untouched, PdfBlobKey NULL, AuditEvent & access logs
    with sf() as db:
        orig_rx = db.get(Prescription, rx1_id)
        new_rx = db.get(Prescription, rx2_id)
        assert orig_rx is not None and orig_rx.prescription_status == "Amended"
        assert orig_rx.pdf_blob_key is None
        assert new_rx is not None and new_rx.pdf_blob_key is None

        orig_items = (
            db.execute(
                select(PrescriptionItem)
                .where(PrescriptionItem.prescription_id == rx1_id)
                .order_by(PrescriptionItem.display_order.asc())
            )
            .scalars()
            .all()
        )
        assert [(i.medication_name, i.dosage, i.display_order) for i in orig_items] == [
            ("Amoxicillin", "500 mg", 1),
            ("Paracetamol", "650 mg", 2),
        ]

        audits = (
            db.execute(
                select(AuditEvent).where(
                    AuditEvent.hospital_id == HOSPITAL_A,
                    AuditEvent.event_type.in_(
                        ["PrescriptionIssued", "PrescriptionAmended", "PrescriptionWithdrawn"]
                    ),
                )
            )
            .scalars()
            .all()
        )
        assert len(audits) >= 4

        logs = (
            db.execute(
                select(PatientRecordAccessLog).where(
                    PatientRecordAccessLog.hospital_id == HOSPITAL_A,
                    PatientRecordAccessLog.patient_id == 201,
                    PatientRecordAccessLog.resource_type == "Prescription",
                )
            )
            .scalars()
            .all()
        )
        actions = {log.access_action for log in logs}
        assert {"Create", "View", "Update"}.issubset(actions)


def test_prescriptions_enforce_doctor_ownership_and_cross_hospital_isolation(
    hospital_ops_world: tuple[TwoHospitalWorld, sessionmaker[Session], FakeGraphProvider],
) -> None:
    world, sf, _graph = hospital_ops_world

    with sf() as db:
        slot_b = AppointmentSlot(
            doctor_id=102,
            hospital_id=HOSPITAL_B,
            start_at=datetime(2027, 2, 2, 14, 0),
            end_at=datetime(2027, 2, 2, 14, 30),
            slot_status="Reserved",
        )
        db.add(slot_b)
        db.flush()
        appt_b = Appointment(
            patient_id=202,
            doctor_id=102,
            hospital_id=HOSPITAL_B,
            slot_id=slot_b.slot_id,
            appointment_mode="InPerson",
            appointment_status="Booked",
        )
        db.add(appt_b)
        db.flush()
        consult_b = Consultation(
            appointment_id=appt_b.appointment_id,
            patient_id=202,
            doctor_id=102,
            started_at=datetime(2027, 2, 2, 14, 5),
            consultation_status="Open",
            hospital_id=HOSPITAL_B,
        )
        db.add(consult_b)
        db.flush()
        rx_b = Prescription(
            prescription_number="RX-20270202-BBBB1111",
            consultation_id=consult_b.consultation_id,
            patient_id=202,
            doctor_id=102,
            prescription_status="Issued",
            hospital_id=HOSPITAL_B,
        )
        db.add(rx_b)
        db.commit()
        consult_b_id = int(consult_b.consultation_id)
        rx_b_id = int(rx_b.prescription_id)

    # Unauthenticated, missing X-Hospital-ID, cross-hospital, and non-doctor roles
    assert world.client.get("/api/v1/prescriptions/me").status_code == 401
    assert (
        world.client.get("/api/v1/prescriptions/me", headers=headers("doctor_a")).status_code
        == 422
    )
    assert (
        world.client.get(
            "/api/v1/prescriptions/me", headers=headers("doctor_a", HOSPITAL_B)
        ).status_code
        == 403
    )
    for role in ("admin_a", "patient_a", "superadmin"):
        assert (
            world.client.get(
                "/api/v1/prescriptions/me", headers=headers(role, HOSPITAL_A)
            ).status_code
            == 403
        )

    # Doctor A added to Hospital B cannot read/issue/amend/withdraw Doctor B's records -> 404
    world.tenant_repo.memberships.add((HOSPITAL_B, 1, RoleName.DOCTOR))
    world.tenant_repo.active_doctors.add((HOSPITAL_B, 101))
    with sf() as db:
        db.add(HospitalDoctor(hospital_id=HOSPITAL_B, doctor_id=101, doctor_status="Active"))
        db.commit()

    assert (
        world.client.get(
            f"/api/v1/prescriptions/me/{rx_b_id}",
            headers=headers("doctor_a", HOSPITAL_B),
        ).status_code
        == 404
    )
    assert (
        world.client.post(
            "/api/v1/prescriptions/me",
            headers=headers("doctor_a", HOSPITAL_B),
            json={
                "consultation_id": consult_b_id,
                "items": [{"medication_name": "Unauthorized", "dosage": "5mg", "frequency": "OD"}],
            },
        ).status_code
        == 404
    )
    assert (
        world.client.post(
            f"/api/v1/prescriptions/me/{rx_b_id}/amend",
            headers=headers("doctor_a", HOSPITAL_B),
            json={
                "items": [{"medication_name": "Unauthorized", "dosage": "5mg", "frequency": "OD"}],
            },
        ).status_code
        == 404
    )
    assert (
        world.client.patch(
            f"/api/v1/prescriptions/me/{rx_b_id}/withdraw",
            headers=headers("doctor_a", HOSPITAL_B),
        ).status_code
        == 404
    )
    assert (
        world.client.get(
            f"/api/v1/prescriptions/me/{rx_b_id}/pdf",
            headers=headers("doctor_a", HOSPITAL_B),
        ).status_code
        == 404
    )

    with sf() as db:
        unauthorized_logs = (
            db.execute(
                select(PatientRecordAccessLog).where(
                    PatientRecordAccessLog.patient_id == 202,
                    PatientRecordAccessLog.resource_type == "Prescription",
                )
            )
            .scalars()
            .all()
        )
        assert unauthorized_logs == []


def test_prescription_pdf_generation_and_audit(
    hospital_ops_world: tuple[TwoHospitalWorld, sessionmaker[Session], FakeGraphProvider],
) -> None:
    world, sf, _graph = hospital_ops_world
    with sf() as db:
        slot = AppointmentSlot(
            hospital_id=HOSPITAL_A,
            doctor_id=101,
            start_at=datetime(2027, 2, 1, 9, 0),
            end_at=datetime(2027, 2, 1, 9, 30),
            slot_status="Booked",
        )
        db.add(slot)
        db.flush()
        appt = Appointment(
            hospital_id=HOSPITAL_A,
            patient_id=201,
            doctor_id=101,
            slot_id=slot.slot_id,
            appointment_mode="InPerson",
            appointment_status="Booked",
        )
        db.add(appt)
        db.flush()
        consult = Consultation(
            appointment_id=appt.appointment_id,
            patient_id=201,
            doctor_id=101,
            consultation_status="Open",
            hospital_id=HOSPITAL_A,
        )
        db.add(consult)
        db.commit()
        consult_id = int(consult.consultation_id)

    create_resp = world.client.post(
        "/api/v1/prescriptions/me",
        headers=headers("doctor_a", HOSPITAL_A),
        json={
            "consultation_id": consult_id,
            "items": [
                {
                    "medication_name": "Amoxicillin",
                    "dosage": "500mg",
                    "frequency": "TID",
                    "duration": "7 days",
                    "instructions": "Take after meals",
                }
            ],
        },
    )
    assert create_resp.status_code == 201
    rx_id = create_resp.json()["prescription_id"]
    rx_number = create_resp.json()["prescription_number"]

    pdf_resp = world.client.get(
        f"/api/v1/prescriptions/me/{rx_id}/pdf",
        headers=headers("doctor_a", HOSPITAL_A),
    )
    assert pdf_resp.status_code == 200
    assert pdf_resp.headers["content-type"] == "application/pdf"
    assert f'filename="{rx_number}.pdf"' in pdf_resp.headers["content-disposition"]
    assert pdf_resp.content.startswith(b"%PDF-1.4")
    assert b"Amoxicillin" in pdf_resp.content
    assert rx_number.encode("latin-1") in pdf_resp.content
