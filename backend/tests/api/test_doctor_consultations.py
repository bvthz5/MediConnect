"""API security, immutability, versioning, transaction, and audit tests for consultations."""

from __future__ import annotations

import json
from datetime import datetime

import pytest
from sqlalchemy import select, text
from sqlalchemy.orm import Session, sessionmaker

from app.modules.appointment.models import Appointment
from app.modules.audit.models import AuditEvent, PatientRecordAccessLog
from app.modules.consultation.models import Consultation, ConsultationNote
from app.modules.hospital.models import HospitalDoctor
from app.modules.scheduling.models import AppointmentSlot
from app.shared.constants.roles import RoleName
from tests.api.test_hospital_operations import FakeGraphProvider
from tests.api.test_hospital_operations import hospital_ops_world as _hospital_ops_world
from tests.tenant_support import HOSPITAL_A, HOSPITAL_B, TwoHospitalWorld, headers

hospital_ops_world = _hospital_ops_world


@pytest.fixture(autouse=True)
def _ensure_consultation_tables(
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
                HospitalID INTEGER NOT NULL,
                UNIQUE (ConsultationID, VersionNo)
            )
            """,
        ):
            db.execute(text(ddl))
        db.commit()


def test_consultation_lifecycle_versioned_notes_atomic_completion_and_audit(
    hospital_ops_world: tuple[TwoHospitalWorld, sessionmaker[Session], FakeGraphProvider],
) -> None:
    world, sf, _graph = hospital_ops_world

    with sf() as db:
        slot_prev = AppointmentSlot(
            doctor_id=101,
            hospital_id=HOSPITAL_A,
            start_at=datetime(2027, 1, 9, 9, 0),
            end_at=datetime(2027, 1, 9, 9, 30),
            slot_status="Reserved",
        )
        slot_current = AppointmentSlot(
            doctor_id=101,
            hospital_id=HOSPITAL_A,
            start_at=datetime(2027, 1, 10, 10, 0),
            end_at=datetime(2027, 1, 10, 10, 30),
            slot_status="Reserved",
        )
        slot_cancelled = AppointmentSlot(
            doctor_id=101,
            hospital_id=HOSPITAL_A,
            start_at=datetime(2027, 1, 10, 11, 0),
            end_at=datetime(2027, 1, 10, 11, 30),
            slot_status="Available",
        )
        db.add_all([slot_prev, slot_current, slot_cancelled])
        db.flush()

        appt_prev = Appointment(
            patient_id=201,
            doctor_id=101,
            hospital_id=HOSPITAL_A,
            slot_id=slot_prev.slot_id,
            appointment_mode="InPerson",
            appointment_status="Completed",
        )
        appt_current = Appointment(
            patient_id=201,
            doctor_id=101,
            hospital_id=HOSPITAL_A,
            slot_id=slot_current.slot_id,
            appointment_mode="Online",
            appointment_status="Booked",
        )
        appt_cancelled = Appointment(
            patient_id=201,
            doctor_id=101,
            hospital_id=HOSPITAL_A,
            slot_id=slot_cancelled.slot_id,
            appointment_mode="InPerson",
            appointment_status="Cancelled",
        )
        db.add_all([appt_prev, appt_current, appt_cancelled])
        db.flush()

        prior_consult = Consultation(
            appointment_id=appt_prev.appointment_id,
            patient_id=201,
            doctor_id=101,
            started_at=datetime(2026, 12, 20, 9, 5),
            completed_at=datetime(2026, 12, 20, 9, 25),
            consultation_status="Completed",
            hospital_id=HOSPITAL_A,
        )
        db.add(prior_consult)
        db.commit()

        appt_current_id = int(appt_current.appointment_id)
        appt_cancelled_id = int(appt_cancelled.appointment_id)
        prior_consult_id = int(prior_consult.consultation_id)

    # 1. Eligible appointments list includes Booked appointment without consultation
    elig_res = world.client.get(
        "/api/v1/consultations/me/eligible-appointments",
        headers=headers("doctor_a", HOSPITAL_A),
    )
    assert elig_res.status_code == 200
    elig_ids = [item["appointment_id"] for item in elig_res.json()]
    assert appt_current_id in elig_ids
    assert appt_cancelled_id not in elig_ids

    # 2. Cannot start consultation on Cancelled appointment -> 422
    cancelled_start = world.client.post(
        "/api/v1/consultations/me",
        headers=headers("doctor_a", HOSPITAL_A),
        json={"appointment_id": appt_cancelled_id},
    )
    assert cancelled_start.status_code == 422

    # 3. Start Open consultation with structured sections -> creates v1 note
    start_res = world.client.post(
        "/api/v1/consultations/me",
        headers=headers("doctor_a", HOSPITAL_A),
        json={
            "appointment_id": appt_current_id,
            "symptoms": "Persistent dry cough for 5 days",
            "clinical_observations": "Afebrile, SpO2 98%, clear chest",
            "assessment_notes": "Viral upper respiratory tract infection; supportive care",
        },
    )
    assert start_res.status_code == 201
    started = start_res.json()
    consult_id = started["consultation_id"]
    assert started["consultation_status"] == "Open"
    assert started["appointment_id"] == appt_current_id
    assert len(started["notes"]) == 1
    assert started["notes"][0]["version_no"] == 1
    assert "Symptoms:\nPersistent dry cough for 5 days" in started["notes"][0]["note_text"]
    assert started["notes"][0]["symptoms"] == "Persistent dry cough for 5 days"
    assert started["notes"][0]["clinical_observations"] == "Afebrile, SpO2 98%, clear chest"
    assert len(started["previous_consultations"]) == 1
    assert started["previous_consultations"][0]["consultation_id"] == prior_consult_id

    # Duplicate start on same appointment -> 409 Conflict
    dup_res = world.client.post(
        "/api/v1/consultations/me",
        headers=headers("doctor_a", HOSPITAL_A),
        json={"appointment_id": appt_current_id},
    )
    assert dup_res.status_code == 409

    # Eligible appointments no longer includes started appointment
    elig_after = world.client.get(
        "/api/v1/consultations/me/eligible-appointments",
        headers=headers("doctor_a", HOSPITAL_A),
    )
    assert appt_current_id not in [item["appointment_id"] for item in elig_after.json()]

    # 4. Empty note payload rejected -> 422
    empty_note_res = world.client.post(
        f"/api/v1/consultations/me/{consult_id}/notes",
        headers=headers("doctor_a", HOSPITAL_A),
        json={"symptoms": "   ", "clinical_observations": "", "assessment_notes": ""},
    )
    assert empty_note_res.status_code == 422

    # 5. Append version 2 note -> v1 remains immutable in DB
    note_v2_res = world.client.post(
        f"/api/v1/consultations/me/{consult_id}/notes",
        headers=headers("doctor_a", HOSPITAL_A),
        json={
            "symptoms": "Persistent dry cough + mild throat soreness",
            "clinical_observations": "Afebrile, SpO2 99%",
            "assessment_notes": "Prescribed saline gargles and hydration",
        },
    )
    assert note_v2_res.status_code == 201
    assert note_v2_res.json()["version_no"] == 2

    # 6. View detail returns both versions + logs View access + redacts PII
    detail_res = world.client.get(
        f"/api/v1/consultations/me/{consult_id}",
        headers=headers("doctor_a", HOSPITAL_A),
    )
    assert detail_res.status_code == 200
    detail = detail_res.json()
    assert [n["version_no"] for n in detail["notes"]] == [1, 2]
    assert detail["notes"][0]["symptoms"] == "Persistent dry cough for 5 days"
    assert detail["notes"][1]["symptoms"] == "Persistent dry cough + mild throat soreness"

    list_res = world.client.get(
        "/api/v1/consultations/me?search=Maya",
        headers=headers("doctor_a", HOSPITAL_A),
    )
    assert list_res.status_code == 200
    assert list_res.json()["status_counts"]["open"] >= 1
    assert list_res.json()["status_counts"]["completed"] >= 1

    raw_payload = json.dumps({"detail": detail, "list": list_res.json()}).lower()
    for secret in ("+1-555-secret-a", "ssn-999-88-7777", "pat-a@hosp-a.org"):
        assert secret not in raw_payload
    for forbidden_key in ("phone", "national_id", "email"):
        assert forbidden_key not in detail

    # 7. Complete consultation -> transitions consultation & linked Booked appointment atomically
    complete_res = world.client.patch(
        f"/api/v1/consultations/me/{consult_id}/complete",
        headers=headers("doctor_a", HOSPITAL_A),
        json={"completion_summary": "Routine follow-up if symptoms persist >7 days"},
    )
    assert complete_res.status_code == 200
    completed = complete_res.json()
    assert completed["consultation_status"] == "Completed"
    assert completed["completed_at"] is not None
    assert completed["appointment_status"] == "Completed"

    # Cannot add note or re-complete after completion -> 422
    assert (
        world.client.post(
            f"/api/v1/consultations/me/{consult_id}/notes",
            headers=headers("doctor_a", HOSPITAL_A),
            json={"assessment_notes": "Late addendum"},
        ).status_code
        == 422
    )
    assert (
        world.client.patch(
            f"/api/v1/consultations/me/{consult_id}/complete",
            headers=headers("doctor_a", HOSPITAL_A),
        ).status_code
        == 422
    )

    with sf() as db:
        appt_row = db.get(Appointment, appt_current_id)
        assert appt_row is not None and appt_row.appointment_status == "Completed"

        notes = (
            db.execute(
                select(ConsultationNote)
                .where(ConsultationNote.consultation_id == consult_id)
                .order_by(ConsultationNote.version_no.asc())
            )
            .scalars()
            .all()
        )
        assert len(notes) == 2
        assert "Persistent dry cough for 5 days" in notes[0].note_text
        assert "mild throat soreness" in notes[1].note_text

        audits = (
            db.execute(
                select(AuditEvent).where(
                    AuditEvent.hospital_id == HOSPITAL_A,
                    AuditEvent.event_type.in_(
                        [
                            "ConsultationStarted",
                            "ConsultationNoteVersionAdded",
                            "ConsultationCompleted",
                        ]
                    ),
                )
            )
            .scalars()
            .all()
        )
        assert len(audits) >= 3

        access_logs = (
            db.execute(
                select(PatientRecordAccessLog).where(
                    PatientRecordAccessLog.hospital_id == HOSPITAL_A,
                    PatientRecordAccessLog.patient_id == 201,
                    PatientRecordAccessLog.resource_type.in_(
                        ["Consultation", "ConsultationNote", "Appointment"]
                    ),
                )
            )
            .scalars()
            .all()
        )
        actions = {(log.resource_type, log.access_action) for log in access_logs}
        assert ("Consultation", "Create") in actions
        assert ("Consultation", "View") in actions
        assert ("Consultation", "Update") in actions
        assert ("ConsultationNote", "Update") in actions
        assert ("Appointment", "Update") in actions


def test_consultations_enforce_doctor_ownership_and_hospital_isolation(
    hospital_ops_world: tuple[TwoHospitalWorld, sessionmaker[Session], FakeGraphProvider],
) -> None:
    world, sf, _graph = hospital_ops_world

    with sf() as db:
        slot_b = AppointmentSlot(
            doctor_id=102,
            hospital_id=HOSPITAL_B,
            start_at=datetime(2026, 12, 31, 14, 0),
            end_at=datetime(2026, 12, 31, 14, 30),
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
            started_at=datetime(2026, 12, 31, 14, 5),
            consultation_status="Open",
            hospital_id=HOSPITAL_B,
        )
        db.add(consult_b)
        db.commit()
        appt_b_id = int(appt_b.appointment_id)
        consult_b_id = int(consult_b.consultation_id)

    # Unauthenticated, missing header, cross-hospital, and non-doctor roles
    assert world.client.get("/api/v1/consultations/me").status_code == 401
    assert (
        world.client.get("/api/v1/consultations/me", headers=headers("doctor_a")).status_code
        == 422
    )
    assert (
        world.client.get(
            "/api/v1/consultations/me", headers=headers("doctor_a", HOSPITAL_B)
        ).status_code
        == 403
    )
    for role in ("admin_a", "patient_a", "superadmin"):
        assert (
            world.client.get(
                "/api/v1/consultations/me", headers=headers(role, HOSPITAL_A)
            ).status_code
            == 403
        )

    # Doctor A added to Hospital B still cannot view/edit/complete Doctor B's consultation -> 404
    world.tenant_repo.memberships.add((HOSPITAL_B, 1, RoleName.DOCTOR))
    world.tenant_repo.active_doctors.add((HOSPITAL_B, 101))
    with sf() as db:
        db.add(HospitalDoctor(hospital_id=HOSPITAL_B, doctor_id=101, doctor_status="Active"))
        db.commit()

    assert (
        world.client.get(
            f"/api/v1/consultations/me/{consult_b_id}",
            headers=headers("doctor_a", HOSPITAL_B),
        ).status_code
        == 404
    )
    assert (
        world.client.post(
            f"/api/v1/consultations/me/{consult_b_id}/notes",
            headers=headers("doctor_a", HOSPITAL_B),
            json={"assessment_notes": "Unauthorized note"},
        ).status_code
        == 404
    )
    assert (
        world.client.patch(
            f"/api/v1/consultations/me/{consult_b_id}/complete",
            headers=headers("doctor_a", HOSPITAL_B),
        ).status_code
        == 404
    )
    assert (
        world.client.post(
            "/api/v1/consultations/me",
            headers=headers("doctor_a", HOSPITAL_B),
            json={"appointment_id": appt_b_id},
        ).status_code
        == 404
    )


def test_soap_note_and_digital_attestation_finalization(
    hospital_ops_world: tuple[TwoHospitalWorld, sessionmaker[Session], FakeGraphProvider],
) -> None:
    world, sf, _graph = hospital_ops_world
    with sf() as db:
        slot = AppointmentSlot(
            hospital_id=HOSPITAL_A,
            doctor_id=101,
            start_at=datetime(2027, 8, 15, 10, 0),
            end_at=datetime(2027, 8, 15, 10, 30),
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
        db.commit()
        appt_id = appt.appointment_id

    doc_headers = headers("doctor_a", HOSPITAL_A)
    start_resp = world.client.post(
        "/api/v1/consultations/me",
        headers=doc_headers,
        json={
            "appointment_id": appt_id,
            "subjective": "Persistent dry cough for 5 days.",
            "objective": "Afebrile, SpO2 98%, lungs clear.",
            "assessment": "Mild viral bronchitis.",
            "plan": "Hydration, rest, and CBC if fever develops.",
        },
    )
    assert start_resp.status_code == 201
    cid = start_resp.json()["consultation_id"]
    note1 = start_resp.json()["notes"][0]
    assert note1["subjective"] == "Persistent dry cough for 5 days."
    assert note1["objective"] == "Afebrile, SpO2 98%, lungs clear."
    assert note1["assessment"] == "Mild viral bronchitis."
    assert note1["plan"] == "Hydration, rest, and CBC if fever develops."

    complete_resp = world.client.patch(
        f"/api/v1/consultations/me/{cid}/complete",
        headers=doc_headers,
        json={
            "completion_summary": "Cleared for home care",
            "digital_attestation": True,
            "attestation_statement": "Attested by attending physician",
        },
    )
    assert complete_resp.status_code == 200
    assert complete_resp.json()["consultation_status"] == "Completed"
    with sf() as db:
        from app.modules.audit.models import AuditEvent

        events = db.execute(
            select(AuditEvent).where(AuditEvent.entity_name == "Consultation")
        ).scalars().all()
        assert any(
            e.event_summary and "Attested by attending physician" in e.event_summary
            for e in events
        )

    # Silent modification of finalized consultation is blocked
    locked_resp = world.client.post(
        f"/api/v1/consultations/me/{cid}/notes",
        headers=doc_headers,
        json={"plan": "Attempted silent edit"},
    )
    assert locked_resp.status_code in (400, 409, 422)


def test_consultation_note_draft_lifecycle_and_controlled_post_finalization_amendment(
    hospital_ops_world: tuple[TwoHospitalWorld, sessionmaker[Session], FakeGraphProvider],
) -> None:
    world, sf, _graph = hospital_ops_world
    with sf() as db:
        slot = AppointmentSlot(
            hospital_id=HOSPITAL_A,
            doctor_id=101,
            start_at=datetime(2027, 2, 16, 11, 0),
            end_at=datetime(2027, 2, 16, 11, 30),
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
        db.commit()
        appt_id = appt.appointment_id

    doc_headers = headers("doctor_a", HOSPITAL_A)
    start_resp = world.client.post(
        "/api/v1/consultations/me",
        headers=doc_headers,
        json={"appointment_id": appt_id},
    )
    assert start_resp.status_code == 201
    cid = start_resp.json()["consultation_id"]

    # 1. Save Draft note
    draft_resp = world.client.post(
        f"/api/v1/consultations/me/{cid}/notes",
        headers=doc_headers,
        json={
            "subjective": "Initial draft: mild headache.",
            "objective": "BP 120/80.",
            "note_status": "Draft",
        },
    )
    assert draft_resp.status_code == 201
    draft = draft_resp.json()
    assert draft["note_status"] == "Draft"
    draft_id = draft["note_id"]

    # 2. Cannot complete consultation while a Draft note remains unfinalized
    blocked_complete = world.client.patch(
        f"/api/v1/consultations/me/{cid}/complete",
        headers=doc_headers,
        json={"completion_summary": "Trying to complete with draft"},
    )
    assert blocked_complete.status_code == 422

    # 3. Edit Draft note with optimistic concurrency check
    stale_resp = world.client.patch(
        f"/api/v1/consultations/me/{cid}/notes/{draft_id}",
        headers=doc_headers,
        json={
            "subjective": "Should conflict",
            "expected_updated_at": "2020-01-01T00:00:00",
        },
    )
    assert stale_resp.status_code == 409

    edit_resp = world.client.patch(
        f"/api/v1/consultations/me/{cid}/notes/{draft_id}",
        headers=doc_headers,
        json={
            "subjective": "Updated draft: tension headache for 2 days.",
            "objective": "BP 120/80, afebrile.",
            "assessment": "Tension-type headache.",
            "plan": "Analgesics and hydration.",
            "expected_updated_at": draft["updated_at"],
        },
    )
    assert edit_resp.status_code == 200
    assert edit_resp.json()["note_status"] == "Draft"
    assert "tension headache" in edit_resp.json()["subjective"]

    # 4. Finalize Draft note
    fin_resp = world.client.post(
        f"/api/v1/consultations/me/{cid}/notes/{draft_id}/finalize",
        headers=doc_headers,
    )
    assert fin_resp.status_code == 200
    assert fin_resp.json()["note_status"] == "Finalized"

    # 5. Finalized note cannot be silently overwritten via PATCH
    overwrite_resp = world.client.patch(
        f"/api/v1/consultations/me/{cid}/notes/{draft_id}",
        headers=doc_headers,
        json={"subjective": "Silent overwrite attempt"},
    )
    assert overwrite_resp.status_code == 409

    # 6. Complete consultation
    complete_resp = world.client.patch(
        f"/api/v1/consultations/me/{cid}/complete",
        headers=doc_headers,
        json={"completion_summary": "Finalized cleanly", "digital_attestation": True},
    )
    assert complete_resp.status_code == 200
    assert complete_resp.json()["consultation_status"] == "Completed"

    # 7. Controlled post-finalization amendment (requires reason, preserves original note)
    bad_amend = world.client.post(
        f"/api/v1/consultations/me/{cid}/notes/{draft_id}/amend",
        headers=doc_headers,
        json={"subjective": "Amended", "amendment_reason": "no"},
    )
    assert bad_amend.status_code == 422

    amend_resp = world.client.post(
        f"/api/v1/consultations/me/{cid}/notes/{draft_id}/amend",
        headers=doc_headers,
        json={
            "subjective": "Tension headache with mild photophobia reported on follow-up call.",
            "assessment": "Tension-type headache vs migraine without aura.",
            "plan": "Add migraine precautions.",
            "amendment_reason": "Patient reported additional symptom during post-visit call.",
        },
    )
    assert amend_resp.status_code == 201
    amended = amend_resp.json()
    assert amended["note_status"] == "Amended"
    assert amended["amended_from_note_id"] == draft_id
    assert "post-visit call" in amended["amendment_reason"]
    assert amended["version_no"] == 2

    # 8. Cross-hospital / wrong doctor cannot amend
    cross_resp = world.client.post(
        f"/api/v1/consultations/me/{cid}/notes/{draft_id}/amend",
        headers=headers("doctor_b", HOSPITAL_B),
        json={
            "subjective": "Unauthorized",
            "amendment_reason": "Cross hospital attempt",
        },
    )
    assert cross_resp.status_code == 404

    # 9. Verify original note untouched and audit event recorded
    detail_resp = world.client.get(f"/api/v1/consultations/me/{cid}", headers=doc_headers)
    assert detail_resp.status_code == 200
    notes = detail_resp.json()["notes"]
    assert len(notes) == 2
    assert notes[0]["note_status"] == "Finalized"
    assert "tension headache" in notes[0]["subjective"]
    assert notes[1]["note_status"] == "Amended"
    assert notes[1]["amended_from_note_id"] == draft_id

    with sf() as db:
        amend_events = db.execute(
            select(AuditEvent).where(AuditEvent.event_type == "ConsultationNoteAmended")
        ).scalars().all()
        assert len(amend_events) >= 1
