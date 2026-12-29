"""API security, allergy CRUD, and medication safety screening tests (synthetic data only)."""

from __future__ import annotations

from datetime import datetime

import pytest
from sqlalchemy import select, text
from sqlalchemy.orm import Session, sessionmaker

from app.modules.appointment.models import Appointment
from app.modules.audit.models import AuditEvent, PatientRecordAccessLog
from app.modules.consultation.models import Consultation
from app.modules.patient.models import PatientAllergy
from app.modules.prescription.safety import (
    KnowledgeBaseWarning,
    get_medication_knowledge_provider,
)
from app.modules.scheduling.models import AppointmentSlot
from tests.api.test_hospital_operations import FakeGraphProvider
from tests.api.test_hospital_operations import hospital_ops_world as _hospital_ops_world
from tests.tenant_support import HOSPITAL_A, HOSPITAL_B, TwoHospitalWorld, headers

hospital_ops_world = _hospital_ops_world


class SyntheticKnowledgeProvider:
    """Synthetic test-only medication knowledge provider for DDI and allergy tests."""

    is_configured = True
    source_name = "SyntheticTestFormulary"
    source_version = "test-2026.12"

    def normalize_ingredients(self, medication_name: str) -> list[str]:
        lowered = medication_name.lower()
        if "synthbrand-a" in lowered or "synthdrug-a" in lowered:
            return ["synthingredient-alpha"]
        if "synthdrug-b" in lowered:
            return ["synthingredient-beta"]
        if "synthcombo" in lowered:
            return ["synthingredient-alpha", "synthingredient-gamma"]
        return []

    def check_interactions(
        self, ingredients_by_med: dict[str, list[str]]
    ) -> list[KnowledgeBaseWarning]:
        all_ings = {ing for ings in ingredients_by_med.values() for ing in ings}
        if "synthingredient-alpha" in all_ings and "synthingredient-beta" in all_ings:
            return [
                KnowledgeBaseWarning(
                    warning_category="DrugInteraction",
                    severity="Major",
                    affected_medications=tuple(
                        m
                        for m, ings in ingredients_by_med.items()
                        if "synthingredient-alpha" in ings or "synthingredient-beta" in ings
                    ),
                    explanation=(
                        "Synthetic Major DDI between synthingredient-alpha "
                        "and synthingredient-beta."
                    ),
                    requires_acknowledgement=True,
                )
            ]
        return []

    def check_allergy_cross_reactivity(
        self,
        ingredients_by_med: dict[str, list[str]],
        allergies: list[PatientAllergy],
    ) -> list[KnowledgeBaseWarning]:
        allergen_names = {a.allergen_name.lower() for a in allergies}
        if "synthallergen-class" in allergen_names:
            matching = [
                m for m, ings in ingredients_by_med.items() if "synthingredient-gamma" in ings
            ]
            if matching:
                return [
                    KnowledgeBaseWarning(
                        warning_category="AllergyCrossReactivity",
                        severity="Severe",
                        affected_medications=tuple(matching),
                        explanation="Synthetic cross-reactivity with synthallergen-class.",
                        requires_acknowledgement=True,
                    )
                ]
        return []

    def check_contraindications(
        self, ingredients_by_med: dict[str, list[str]]
    ) -> list[KnowledgeBaseWarning]:
        return []


@pytest.fixture(autouse=True)
def _ensure_allergy_and_rx_tables(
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


def _seed_entitled_consultation(sf: sessionmaker[Session]) -> int:
    with sf() as db:
        slot = AppointmentSlot(
            hospital_id=HOSPITAL_A,
            doctor_id=101,
            start_at=datetime(2027, 6, 1, 9, 0),
            end_at=datetime(2027, 6, 1, 9, 30),
            slot_status="Reserved",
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
        return int(consult.consultation_id)


def test_allergy_crud_status_and_isolation(
    hospital_ops_world: tuple[TwoHospitalWorld, sessionmaker[Session], FakeGraphProvider],
) -> None:
    world, sf, _graph = hospital_ops_world
    _seed_entitled_consultation(sf)

    # Unauthorized patient 202 -> 403
    assert (
        world.client.get(
            "/api/v1/doctors/me/patients/202/allergies",
            headers=headers("doctor_a", HOSPITAL_A),
        ).status_code
        == 403
    )
    # Cross-hospital -> 403
    assert (
        world.client.get(
            "/api/v1/doctors/me/patients/201/allergies",
            headers=headers("doctor_a", HOSPITAL_B),
        ).status_code
        == 403
    )

    # Default allergy status is NotAssessed (never NoKnownAllergies)
    initial = world.client.get(
        "/api/v1/doctors/me/patients/201/allergies",
        headers=headers("doctor_a", HOSPITAL_A),
    )
    assert initial.status_code == 200
    assert initial.json()["allergy_status"] == "NotAssessed"

    # Explicit Unknown status
    unknown_res = world.client.put(
        "/api/v1/doctors/me/patients/201/allergies/status",
        headers=headers("doctor_a", HOSPITAL_A),
        json={"allergy_status": "Unknown", "clinical_notes": "Patient unable to confirm"},
    )
    assert unknown_res.status_code == 200
    assert unknown_res.json()["allergy_status"] == "Unknown"

    # Add Severe allergy -> status flips to KnownAllergies
    add_res = world.client.post(
        "/api/v1/doctors/me/patients/201/allergies",
        headers=headers("doctor_a", HOSPITAL_A),
        json={
            "allergen_name": "SynthAllergen-Alpha",
            "allergy_category": "Medication",
            "reaction": "Urticaria",
            "severity": "Severe",
            "verification_status": "Confirmed",
        },
    )
    assert add_res.status_code == 201
    allergy_id = add_res.json()["allergy_id"]

    # Cannot mark NoKnownAllergies while active allergy exists -> 409
    assert (
        world.client.put(
            "/api/v1/doctors/me/patients/201/allergies/status",
            headers=headers("doctor_a", HOSPITAL_A),
            json={"allergy_status": "NoKnownAllergies"},
        ).status_code
        == 409
    )

    # Update allergy
    upd_res = world.client.patch(
        f"/api/v1/doctors/me/patients/201/allergies/{allergy_id}",
        headers=headers("doctor_a", HOSPITAL_A),
        json={"reaction": "Anaphylaxis", "severity": "LifeThreatening"},
    )
    assert upd_res.status_code == 200
    assert upd_res.json()["severity"] == "LifeThreatening"

    with sf() as db:
        logs = (
            db.execute(
                select(PatientRecordAccessLog).where(
                    PatientRecordAccessLog.resource_type == "PatientAllergy",
                    PatientRecordAccessLog.patient_id == 201,
                )
            )
            .scalars()
            .all()
        )
        assert len(logs) >= 1


def test_prescription_safety_screening_unconfigured_and_configured_provider(
    hospital_ops_world: tuple[TwoHospitalWorld, sessionmaker[Session], FakeGraphProvider],
) -> None:
    world, sf, _graph = hospital_ops_world
    consult_id = _seed_entitled_consultation(sf)

    # 1. Unconfigured knowledge base -> screening_complete=False + NotAssessed allergy warning
    screen_unconf = world.client.post(
        "/api/v1/prescriptions/me/safety-screen",
        headers=headers("doctor_a", HOSPITAL_A),
        json={
            "consultation_id": consult_id,
            "items": [{"medication_name": "SynthDrug-A", "dosage": "10mg", "frequency": "OD"}],
        },
    )
    assert screen_unconf.status_code == 200
    body_unconf = screen_unconf.json()
    assert body_unconf["screening_complete"] is False
    assert body_unconf["knowledge_base_status"] == "UNCONFIGURED"
    assert body_unconf["allergy_status"] == "NotAssessed"
    assert any(w["warning_category"] == "AllergyStatus" for w in body_unconf["warnings"])

    # Issuance still succeeds when KB is unconfigured and no severe allergy blocks it
    issue_unconf = world.client.post(
        "/api/v1/prescriptions/me",
        headers=headers("doctor_a", HOSPITAL_A),
        json={
            "consultation_id": consult_id,
            "items": [{"medication_name": "SynthDrug-A", "dosage": "10mg", "frequency": "OD"}],
        },
    )
    assert issue_unconf.status_code == 201

    # 2. Record severe allergy + inject SyntheticKnowledgeProvider -> DDI & Cross-Allergy
    world.client.post(
        "/api/v1/doctors/me/patients/201/allergies",
        headers=headers("doctor_a", HOSPITAL_A),
        json={
            "allergen_name": "SynthAllergen-Class",
            "allergy_category": "Medication",
            "reaction": "Rash",
            "severity": "Severe",
            "verification_status": "Confirmed",
        },
    )

    world.app.dependency_overrides[get_medication_knowledge_provider] = (
        lambda: SyntheticKnowledgeProvider()
    )
    try:
        screen_conf = world.client.post(
            "/api/v1/prescriptions/me/safety-screen",
            headers=headers("doctor_a", HOSPITAL_A),
            json={
                "consultation_id": consult_id,
                "items": [
                    {"medication_name": "SynthBrand-A", "dosage": "10mg", "frequency": "OD"},
                    {"medication_name": "SynthDrug-B", "dosage": "20mg", "frequency": "OD"},
                    {"medication_name": "SynthCombo", "dosage": "5mg", "frequency": "OD"},
                ],
            },
        )
        assert screen_conf.status_code == 200
        body_conf = screen_conf.json()
        assert body_conf["screening_complete"] is True
        assert body_conf["knowledge_base_source"] == "SyntheticTestFormulary"
        categories = {w["warning_category"] for w in body_conf["warnings"]}
        assert "DuplicateIngredient" in categories
        assert "DrugInteraction" in categories
        assert "AllergyCrossReactivity" in categories

        # Issuing without safety_acknowledgement -> 409 Conflict
        blocked_issue = world.client.post(
            "/api/v1/prescriptions/me",
            headers=headers("doctor_a", HOSPITAL_A),
            json={
                "consultation_id": consult_id,
                "items": [
                    {"medication_name": "SynthDrug-B", "dosage": "20mg", "frequency": "OD"},
                ],
            },
        )
        assert blocked_issue.status_code == 409

        # Issuing WITH explicit safety_acknowledgement -> 201 Created + AuditEvent
        acked_issue = world.client.post(
            "/api/v1/prescriptions/me",
            headers=headers("doctor_a", HOSPITAL_A),
            json={
                "consultation_id": consult_id,
                "items": [
                    {"medication_name": "SynthDrug-B", "dosage": "20mg", "frequency": "OD"},
                ],
                "safety_acknowledgement": "Clinical benefit outweighs risk; monitoring patient.",
            },
        )
        assert acked_issue.status_code == 201

        with sf() as db:
            ack_events = (
                db.execute(
                    select(AuditEvent).where(
                        AuditEvent.event_type == "PrescriptionSafetyAcknowledged"
                    )
                )
                .scalars()
                .all()
            )
            assert len(ack_events) >= 1
    finally:
        world.app.dependency_overrides.pop(get_medication_knowledge_provider, None)


def test_mssql_active_allergy_predicate_and_prescription_issuance_pdf_retrieval(
    hospital_ops_world: tuple[TwoHospitalWorld, sessionmaker[Session], FakeGraphProvider],
) -> None:
    """Verify MSSQL active-allergy predicate (= 1) and prescription issuance + PDF retrieval."""
    from sqlalchemy import select, true
    from sqlalchemy.dialects import mssql

    from app.modules.patient.models import PatientAllergy

    stmt = select(PatientAllergy.allergy_id).where(
        PatientAllergy.hospital_id == 2,
        PatientAllergy.patient_id == 1,
        PatientAllergy.is_active == true(),
        PatientAllergy.verification_status != "Refuted",
    )
    compiled_sql = str(stmt.compile(dialect=mssql.dialect()))
    assert "IS 1" not in compiled_sql
    assert "= 1" in compiled_sql

    world, sf, _graph = hospital_ops_world
    consult_id = _seed_entitled_consultation(sf)

    # Issue prescription with Paracetamol and Amoxicillin
    issue_resp = world.client.post(
        "/api/v1/prescriptions/me",
        headers=headers("doctor_a", HOSPITAL_A),
        json={
            "consultation_id": consult_id,
            "items": [
                {"medication_name": "Paracetamol", "dosage": "500mg", "frequency": "TID"},
                {"medication_name": "Amoxicillin", "dosage": "500mg", "frequency": "TID"},
            ],
        },
    )
    assert issue_resp.status_code == 201
    rx_id = issue_resp.json()["prescription_id"]

    # Retrieve issued prescription detail
    detail_resp = world.client.get(
        f"/api/v1/prescriptions/me/{rx_id}",
        headers=headers("doctor_a", HOSPITAL_A),
    )
    assert detail_resp.status_code == 200
    assert len(detail_resp.json()["items"]) == 2

    # Download prescription PDF
    pdf_resp = world.client.get(
        f"/api/v1/prescriptions/me/{rx_id}/pdf",
        headers=headers("doctor_a", HOSPITAL_A),
    )
    assert pdf_resp.status_code == 200
    assert pdf_resp.headers["content-type"].startswith("application/pdf")
    assert pdf_resp.content.startswith(b"%PDF")

    # Failure scenario: non-existent consultation returns 404, not 500
    missing_resp = world.client.post(
        "/api/v1/prescriptions/me",
        headers=headers("doctor_a", HOSPITAL_A),
        json={
            "consultation_id": 999999,
            "items": [
                {"medication_name": "Paracetamol", "dosage": "500mg", "frequency": "TID"},
            ],
        },
    )
    assert missing_resp.status_code == 404

    # Failure scenario: empty items returns 422 validation error, not 500
    empty_resp = world.client.post(
        "/api/v1/prescriptions/me",
        headers=headers("doctor_a", HOSPITAL_A),
        json={
            "consultation_id": consult_id,
            "items": [],
        },
    )
    assert empty_resp.status_code == 422
