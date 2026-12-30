"""API security and functional tests for GET & PATCH /api/v1/doctors/me."""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from app.modules.audit.models import AuditEvent
from app.modules.doctor.models import Doctor, DoctorDepartment, DoctorSpecialization
from app.modules.hospital.models import (
    Department,
    HospitalDoctor,
    HospitalSpecialization,
    Specialization,
)
from app.shared.constants.roles import RoleName
from tests.api.test_hospital_operations import (
    FakeGraphProvider,
)
from tests.api.test_hospital_operations import (
    hospital_ops_world as _hospital_ops_world,
)
from tests.tenant_support import HOSPITAL_A, HOSPITAL_B, TwoHospitalWorld, headers

hospital_ops_world = _hospital_ops_world


def test_doctor_can_fetch_own_profile_with_departments_and_specializations(
    hospital_ops_world: tuple[TwoHospitalWorld, sessionmaker[Session], FakeGraphProvider],
) -> None:
    world, _sf, _graph = hospital_ops_world

    res = world.client.get("/api/v1/doctors/me", headers=headers("doctor_a", HOSPITAL_A))
    assert res.status_code == 200
    body = res.json()

    assert body["doctor_id"] == 101
    assert body["user_id"] == 1
    assert body["first_name"] == "Alice"
    assert body["last_name"] == "Cardio"
    assert body["full_name"] == "Dr. Alice Cardio"
    assert body["email"] == "doc-a@hosp-a.org"
    assert body["professional_registration_no"] == "REG-DOC-A"
    assert body["hospital_id"] == HOSPITAL_A
    assert body["hospital_code"] == "MEDICONNECT_A"
    assert body["hospital_name"] == "MediConnect Test Hospital A"
    assert body["is_online_enabled"] is True
    assert body["account_status"] == "Active"
    assert body["doctor_status"] == "Active"
    assert body["hospital_doctor_status"] == "Active"
    assert body["departments"] == [
        {
            "department_id": 10,
            "department_name": "Cardiology",
            "is_active": True,
        }
    ]
    assert body["specializations"] == [
        {
            "specialization_id": 100,
            "specialization_name": "Interventional Cardiology",
            "source_type": "Global",
            "is_active": True,
        }
    ]


def test_doctor_with_empty_specializations_and_disabled_telehealth_returns_real_values(
    hospital_ops_world: tuple[TwoHospitalWorld, sessionmaker[Session], FakeGraphProvider],
) -> None:
    world, _sf, _graph = hospital_ops_world

    res = world.client.get("/api/v1/doctors/me", headers=headers("doctor_b", HOSPITAL_B))
    assert res.status_code == 200
    body = res.json()

    assert body["doctor_id"] == 102
    assert body["user_id"] == 5
    assert body["full_name"] == "Dr. Bob Neuro"
    assert body["email"] == "doc-b@hosp-b.org"
    assert body["professional_registration_no"] == "REG-DOC-B"
    assert body["hospital_name"] == "MediConnect Test Hospital B"
    assert body["is_online_enabled"] is False
    assert body["departments"] == [
        {
            "department_id": 20,
            "department_name": "Neurology",
            "is_active": True,
        }
    ]
    assert body["specializations"] == []


def test_doctor_full_name_does_not_duplicate_existing_dr_prefix(
    hospital_ops_world: tuple[TwoHospitalWorld, sessionmaker[Session], FakeGraphProvider],
) -> None:
    world, sf, _graph = hospital_ops_world
    with sf() as db:
        doc = db.get(Doctor, 101)
        assert doc is not None
        doc.first_name = "Dr. Emerin"
        doc.last_name = "John"
        db.commit()

    res = world.client.get("/api/v1/doctors/me", headers=headers("doctor_a", HOSPITAL_A))
    assert res.status_code == 200
    assert res.json()["full_name"] == "Dr. Emerin John"


def test_doctor_profile_enforces_hospital_isolation_and_local_specialization_scope(
    hospital_ops_world: tuple[TwoHospitalWorld, sessionmaker[Session], FakeGraphProvider],
) -> None:
    world, sf, _graph = hospital_ops_world

    # Give Doctor A a Hospital B local specialization and a Hospital B assignment;
    # Hospital A context must never leak Hospital B's department or local specialization.
    with sf() as db:
        local_b = Specialization(
            specialization_id=201,
            hospital_id=HOSPITAL_B,
            specialization_name="Hospital B Robotic Surgery",
            normalized_name="hospital b robotic surgery",
            source_type="HospitalLocal",
            is_active=True,
        )
        local_a = Specialization(
            specialization_id=202,
            hospital_id=HOSPITAL_A,
            specialization_name="Hospital A Heart Failure Clinic",
            normalized_name="hospital a heart failure clinic",
            source_type="HospitalLocal",
            is_active=True,
        )
        dept_a2 = Department(
            department_id=11,
            hospital_id=HOSPITAL_A,
            department_name="Critical Care",
            is_active=False,
        )
        db.add_all(
            [
                local_b,
                local_a,
                dept_a2,
                DoctorDepartment(doctor_id=101, department_id=11, hospital_id=HOSPITAL_A),
                DoctorDepartment(doctor_id=101, department_id=20, hospital_id=HOSPITAL_B),
                DoctorSpecialization(doctor_id=101, specialization_id=201),
                DoctorSpecialization(doctor_id=101, specialization_id=202),
                HospitalSpecialization(
                    hospital_id=HOSPITAL_A,
                    specialization_id=100,
                    is_active=False,
                ),
            ]
        )
        db.commit()

    res = world.client.get("/api/v1/doctors/me", headers=headers("doctor_a", HOSPITAL_A))
    assert res.status_code == 200
    body = res.json()

    dept_names = [d["department_name"] for d in body["departments"]]
    assert dept_names == ["Cardiology", "Critical Care"]
    assert body["departments"][1]["is_active"] is False

    spec_names = [s["specialization_name"] for s in body["specializations"]]
    assert "Hospital B Robotic Surgery" not in spec_names
    assert spec_names == ["Hospital A Heart Failure Clinic", "Interventional Cardiology"]
    # Global spec 100 was disabled at Hospital A via HospitalSpecialization.is_active=False.
    by_name = {s["specialization_name"]: s for s in body["specializations"]}
    assert by_name["Hospital A Heart Failure Clinic"]["source_type"] == "HospitalLocal"
    assert by_name["Hospital A Heart Failure Clinic"]["is_active"] is True
    assert by_name["Interventional Cardiology"]["is_active"] is False


def test_doctor_profile_rejects_cross_hospital_wrong_roles_and_missing_auth(
    hospital_ops_world: tuple[TwoHospitalWorld, sessionmaker[Session], FakeGraphProvider],
) -> None:
    world, _sf, _graph = hospital_ops_world

    # Unauthenticated request -> 401
    unauth = world.client.get("/api/v1/doctors/me")
    assert unauth.status_code == 401

    # Missing X-Hospital-ID -> 422
    missing_header = world.client.get("/api/v1/doctors/me", headers=headers("doctor_a"))
    assert missing_header.status_code == 422

    # Doctor A requesting Hospital B context -> 403
    cross_hospital = world.client.get(
        "/api/v1/doctors/me", headers=headers("doctor_a", HOSPITAL_B)
    )
    assert cross_hospital.status_code == 403

    # Non-doctor roles -> 403
    assert (
        world.client.get("/api/v1/doctors/me", headers=headers("admin_a", HOSPITAL_A)).status_code
        == 403
    )
    assert (
        world.client.get("/api/v1/doctors/me", headers=headers("patient_a", HOSPITAL_A)).status_code
        == 403
    )
    assert (
        world.client.get(
            "/api/v1/doctors/me", headers=headers("superadmin", HOSPITAL_A)
        ).status_code
        == 403
    )


def test_doctor_profile_returns_404_when_hospital_doctor_missing_and_scopes_multi_hospital(
    hospital_ops_world: tuple[TwoHospitalWorld, sessionmaker[Session], FakeGraphProvider],
) -> None:
    world, sf, _graph = hospital_ops_world

    # Grant tenant-level membership & active status for Doctor A at Hospital B without a SQL row:
    # must fail safely with 404 rather than leaking another doctor's profile.
    world.tenant_repo.memberships.add((HOSPITAL_B, 1, RoleName.DOCTOR))
    world.tenant_repo.active_doctors.add((HOSPITAL_B, 101))

    missing_res = world.client.get("/api/v1/doctors/me", headers=headers("doctor_a", HOSPITAL_B))
    assert missing_res.status_code == 404

    with sf() as db:
        db.add(HospitalDoctor(hospital_id=HOSPITAL_B, doctor_id=101, doctor_status="Active"))
        db.commit()

    # Now Doctor A has a valid Hospital B link and sees their own Hospital B context
    # (never Doctor B's doctor_id=102).
    res_b = world.client.get("/api/v1/doctors/me", headers=headers("doctor_a", HOSPITAL_B))
    assert res_b.status_code == 200
    assert res_b.json()["doctor_id"] == 101
    assert res_b.json()["hospital_id"] == HOSPITAL_B
    assert res_b.json()["hospital_name"] == "MediConnect Test Hospital B"
    assert res_b.json()["departments"] == []


def test_doctor_can_update_and_clear_own_profile_summary_with_audit_log(
    hospital_ops_world: tuple[TwoHospitalWorld, sessionmaker[Session], FakeGraphProvider],
) -> None:
    world, sf, _graph = hospital_ops_world

    patch_res = world.client.patch(
        "/api/v1/doctors/me",
        headers=headers("doctor_a", HOSPITAL_A),
        json={"profile_summary": "  Interventional cardiologist with 12 years experience.  "},
    )
    assert patch_res.status_code == 200
    body = patch_res.json()
    assert body["doctor_id"] == 101
    assert body["profile_summary"] == "Interventional cardiologist with 12 years experience."
    # Read-only fields remain intact
    assert body["email"] == "doc-a@hosp-a.org"
    assert body["professional_registration_no"] == "REG-DOC-A"
    assert body["hospital_name"] == "MediConnect Test Hospital A"

    get_res = world.client.get("/api/v1/doctors/me", headers=headers("doctor_a", HOSPITAL_A))
    assert get_res.status_code == 200
    assert get_res.json()["profile_summary"] == (
        "Interventional cardiologist with 12 years experience."
    )

    with sf() as db:
        audit_events = (
            db.execute(
                select(AuditEvent).where(
                    AuditEvent.event_type == "DoctorProfileUpdated",
                    AuditEvent.entity_id == "101",
                )
            )
            .scalars()
            .all()
        )
        assert len(audit_events) == 1
        assert audit_events[0].actor_user_id == 1
        assert audit_events[0].hospital_id == HOSPITAL_A
        doc_b = db.get(Doctor, 102)
        assert doc_b is not None
        assert doc_b.profile_summary is None

    # Clearing clinical summary via whitespace normalizes to None
    clear_res = world.client.patch(
        "/api/v1/doctors/me",
        headers=headers("doctor_a", HOSPITAL_A),
        json={"profile_summary": "   "},
    )
    assert clear_res.status_code == 200
    assert clear_res.json()["profile_summary"] is None


def test_doctor_profile_update_rejects_readonly_fields_and_invalid_payloads(
    hospital_ops_world: tuple[TwoHospitalWorld, sessionmaker[Session], FakeGraphProvider],
) -> None:
    world, _sf, _graph = hospital_ops_world

    # Extra / read-only fields must be rejected with 422
    forbidden_payloads = [
        {"doctor_id": 102, "profile_summary": "Hijack"},
        {"user_id": 5, "profile_summary": "Hijack"},
        {"email": "new@hospital.org", "profile_summary": "Valid"},
        {"professional_registration_no": "NEW-REG", "profile_summary": "Valid"},
        {"first_name": "Changed", "profile_summary": "Valid"},
        {"is_online_enabled": False, "profile_summary": "Valid"},
        {"hospital_id": HOSPITAL_B, "profile_summary": "Valid"},
        {},
        {"profile_summary": "X" * 1001},
    ]
    for payload in forbidden_payloads:
        res = world.client.patch(
            "/api/v1/doctors/me",
            headers=headers("doctor_a", HOSPITAL_A),
            json=payload,
        )
        assert res.status_code == 422


def test_doctor_profile_update_enforces_auth_and_hospital_isolation(
    hospital_ops_world: tuple[TwoHospitalWorld, sessionmaker[Session], FakeGraphProvider],
) -> None:
    world, sf, _graph = hospital_ops_world
    payload = {"profile_summary": "Unauthorized edit attempt"}

    assert world.client.patch("/api/v1/doctors/me", json=payload).status_code == 401
    assert (
        world.client.patch(
            "/api/v1/doctors/me", headers=headers("doctor_a"), json=payload
        ).status_code
        == 422
    )
    assert (
        world.client.patch(
            "/api/v1/doctors/me", headers=headers("doctor_a", HOSPITAL_B), json=payload
        ).status_code
        == 403
    )
    assert (
        world.client.patch(
            "/api/v1/doctors/me", headers=headers("admin_a", HOSPITAL_A), json=payload
        ).status_code
        == 403
    )
    assert (
        world.client.patch(
            "/api/v1/doctors/me", headers=headers("patient_a", HOSPITAL_A), json=payload
        ).status_code
        == 403
    )
    assert (
        world.client.patch(
            "/api/v1/doctors/me", headers=headers("superadmin", HOSPITAL_A), json=payload
        ).status_code
        == 403
    )

    with sf() as db:
        doc_a = db.get(Doctor, 101)
        doc_b = db.get(Doctor, 102)
        assert doc_a is not None and doc_a.profile_summary is None
        assert doc_b is not None and doc_b.profile_summary is None


def test_doctor_profile_extended_fields_photo_persistence_and_login_activity(
    hospital_ops_world: tuple[TwoHospitalWorld, sessionmaker[Session], FakeGraphProvider],
) -> None:
    world, sf, _graph = hospital_ops_world
    doc_a = headers("doctor_a", HOSPITAL_A)

    # 1. Update extended professional fields (persisted in DB, not localStorage)
    upd = world.client.patch(
        "/api/v1/doctors/me",
        headers=doc_a,
        json={
            "profile_summary": "Senior cardiologist.",
            "qualifications": "MBBS, MD (Cardiology)",
            "experience_years": 14,
            "languages_spoken": "English, Malayalam, Hindi",
        },
    )
    assert upd.status_code == 200
    body = upd.json()
    assert body["qualifications"] == "MBBS, MD (Cardiology)"
    assert body["experience_years"] == 14
    assert body["languages_spoken"] == "English, Malayalam, Hindi"
    assert body["has_profile_photo"] is False

    # 2. Upload, download, and delete profile photo
    png_bytes = b"\x89PNG\r\n\x1a\n" + b"\x00" * 32
    up_photo = world.client.post(
        "/api/v1/doctors/me/photo",
        headers=doc_a,
        files={"file": ("avatar.png", png_bytes, "image/png")},
    )
    assert up_photo.status_code == 200
    assert up_photo.json()["has_profile_photo"] is True

    get_photo = world.client.get("/api/v1/doctors/me/photo", headers=doc_a)
    assert get_photo.status_code == 200
    assert get_photo.content == png_bytes

    # Invalid file type rejected
    bad_photo = world.client.post(
        "/api/v1/doctors/me/photo",
        headers=doc_a,
        files={"file": ("doc.pdf", b"%PDF-1.4", "application/pdf")},
    )
    assert bad_photo.status_code == 422

    del_photo = world.client.delete("/api/v1/doctors/me/photo", headers=doc_a)
    assert del_photo.status_code == 204
    assert world.client.get("/api/v1/doctors/me/photo", headers=doc_a).status_code == 404

    # 3. Real audit-backed login activity
    with sf() as db:
        db.add(
            AuditEvent(
                actor_user_id=1,
                event_type="DoctorLocalLoginSucceeded",
                entity_name="UserAccount",
                entity_id="1",
                event_summary="Doctor signed in with local credentials.",
                hospital_id=HOSPITAL_A,
            )
        )
        db.commit()

    act = world.client.get("/api/v1/doctors/me/login-activity", headers=doc_a)
    assert act.status_code == 200
    assert act.json()["total"] >= 1
    assert any(
        item["event_type"] == "DoctorLocalLoginSucceeded" for item in act.json()["items"]
    )
