"""Validation, tenant isolation, and security tests for hospital-local specializations."""

from __future__ import annotations

import pytest
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, sessionmaker

from app.modules.audit.models import AuditEvent
from app.modules.hospital.models import Department, Specialization
from tests.api.test_hospital_operations import FakeGraphProvider
from tests.api.test_hospital_operations import hospital_ops_world as _hospital_ops_world
from tests.tenant_support import HOSPITAL_A, HOSPITAL_B, TwoHospitalWorld, headers

hospital_ops_world = _hospital_ops_world


def test_hospital_local_specializations_lifecycle_and_security(
    hospital_ops_world: tuple[TwoHospitalWorld, sessionmaker[Session], FakeGraphProvider],
) -> None:
    world, sf, _graph = hospital_ops_world
    h_a = headers("admin_a", HOSPITAL_A)
    h_b = headers("admin_b", HOSPITAL_B)
    super_h = headers("superadmin")

    with sf() as db:
        dept_a2 = Department(
            hospital_id=HOSPITAL_A, department_name="General Medicine", is_active=True
        )
        dept_a_inactive = Department(
            hospital_id=HOSPITAL_A, department_name="Closed Unit", is_active=False
        )
        dept_b = Department(
            hospital_id=HOSPITAL_B, department_name="Hospital B Dept", is_active=True
        )
        db.add_all([dept_a2, dept_a_inactive, dept_b])
        db.commit()
        dept_a2_id = dept_a2.department_id
        dept_a_inactive_id = dept_a_inactive.department_id
        dept_b_id = dept_b.department_id

    # 1. Missing / empty / whitespace-only name rejected
    assert (
        world.client.post("/api/v1/hospital/specializations", headers=h_a, json={}).status_code
        == 422
    )
    assert (
        world.client.post(
            "/api/v1/hospital/specializations",
            headers=h_a,
            json={"specialization_name": ""},
        ).status_code
        == 422
    )
    assert (
        world.client.post(
            "/api/v1/hospital/specializations",
            headers=h_a,
            json={"specialization_name": "   "},
        ).status_code
        == 422
    )

    # 2. Invalid, cross-hospital, and inactive department IDs rejected
    assert (
        world.client.post(
            "/api/v1/hospital/specializations",
            headers=h_a,
            json={"specialization_name": "Pediatric Neuro-Cardiology", "department_ids": [999999]},
        ).status_code
        == 404
    )
    assert (
        world.client.post(
            "/api/v1/hospital/specializations",
            headers=h_a,
            json={
                "specialization_name": "Pediatric Neuro-Cardiology",
                "department_ids": [dept_b_id],
            },
        ).status_code
        == 404
    )
    assert (
        world.client.post(
            "/api/v1/hospital/specializations",
            headers=h_a,
            json={
                "specialization_name": "Pediatric Neuro-Cardiology",
                "department_ids": [dept_a_inactive_id],
            },
        ).status_code
        == 422
    )

    # 3. Create valid hospital-local specialization with multiple departments (deduped)
    created = world.client.post(
        "/api/v1/hospital/specializations",
        headers=h_a,
        json={
            "specialization_name": "Pediatric Neuro-Cardiology",
            "description": "Specialized congenital neuro-cardiac care",
            "department_ids": [10, dept_a2_id, 10],
        },
    )
    assert created.status_code == 201
    body = created.json()
    local_id = body["specialization_id"]
    assert body["source_type"] == "HospitalLocal"
    assert body["hospital_id"] == HOSPITAL_A
    assert body["description"] == "Specialized congenital neuro-cardiac care"
    assert {d["department_id"] for d in body["departments"]} == {10, dept_a2_id}

    # 4. Duplicate local name in same hospital (case-insensitive) -> 409
    dup_local = world.client.post(
        "/api/v1/hospital/specializations",
        headers=h_a,
        json={"specialization_name": "  pediatric   neuro-cardiology "},
    )
    assert dup_local.status_code == 409

    # 5. Same local name in a DIFFERENT hospital -> 201 (independent)
    other_hosp = world.client.post(
        "/api/v1/hospital/specializations",
        headers=h_b,
        json={"specialization_name": "Pediatric Neuro-Cardiology", "department_ids": [dept_b_id]},
    )
    assert other_hosp.status_code == 201
    assert other_hosp.json()["hospital_id"] == HOSPITAL_B
    assert other_hosp.json()["specialization_id"] != local_id

    # 6. Duplicate global/local name conflict -> 409 (global spec 100 is Interventional Cardiology)
    global_conflict = world.client.post(
        "/api/v1/hospital/specializations",
        headers=h_a,
        json={"specialization_name": "Interventional Cardiology"},
    )
    assert global_conflict.status_code == 409

    # 7. Remove a department association via PUT /departments
    updated_links = world.client.put(
        f"/api/v1/hospital/specializations/{local_id}/departments",
        headers=h_a,
        json={"department_ids": [10, 10]},
    )
    assert updated_links.status_code == 200
    assert [d["department_id"] for d in updated_links.json()["departments"]] == [10]

    # 8. Edit hospital-local specialization
    edited = world.client.patch(
        f"/api/v1/hospital/specializations/{local_id}",
        headers=h_a,
        json={
            "specialization_name": "Pediatric Neuro-Cardiology Unit",
            "description": "Updated scope",
        },
    )
    assert edited.status_code == 200
    assert edited.json()["specialization_name"] == "Pediatric Neuro-Cardiology Unit"
    assert edited.json()["description"] == "Updated scope"

    # 9. Cross-hospital access/modification rejected -> 404
    assert (
        world.client.get(f"/api/v1/hospital/specializations/{local_id}", headers=h_b).status_code
        == 404
    )
    assert (
        world.client.patch(
            f"/api/v1/hospital/specializations/{local_id}",
            headers=h_b,
            json={"specialization_name": "Hijacked"},
        ).status_code
        == 404
    )
    assert (
        world.client.put(
            f"/api/v1/hospital/specializations/{local_id}/departments",
            headers=h_b,
            json={"department_ids": [dept_b_id]},
        ).status_code
        == 404
    )

    # 10. Unauthorized user & HospitalAdmin attempting global catalog creation
    assert (
        world.client.post(
            "/api/v1/hospital/specializations",
            headers=headers("doctor_a", HOSPITAL_A),
            json={"specialization_name": "Blocked"},
        ).status_code
        == 403
    )
    assert (
        world.client.post(
            "/api/v1/platform/specializations",
            headers=h_a,
            json={"specialization_name": "Blocked Global"},
        ).status_code
        == 403
    )
    # Missing X-Hospital-ID -> 422
    assert (
        world.client.post(
            "/api/v1/hospital/specializations",
            headers=headers("admin_a"),
            json={"specialization_name": "Missing Tenant"},
        ).status_code
        == 422
    )

    # 11. Deactivate -> modifying departments rejected (422); Reactivate -> succeeds
    deact = world.client.post(
        f"/api/v1/hospital/specializations/{local_id}/deactivate",
        headers=h_a,
    )
    assert deact.status_code == 200
    assert deact.json()["is_active"] is False

    blocked_links = world.client.put(
        f"/api/v1/hospital/specializations/{local_id}/departments",
        headers=h_a,
        json={"department_ids": [10]},
    )
    assert blocked_links.status_code == 422

    react = world.client.post(
        f"/api/v1/hospital/specializations/{local_id}/activate",
        headers=h_a,
    )
    assert react.status_code == 200
    assert react.json()["is_active"] is True

    # 12. Doctor assignment to valid local specialization vs unrelated/cross-hospital
    doc_ok = world.client.post(
        "/api/v1/hospital/doctors",
        headers=h_a,
        json={
            "first_name": "Ananya",
            "last_name": "Rao",
            "professional_registration_no": "KMC-LOCAL-1",
            "email": "ananya.rao@example.com",
            "department_ids": [10],
            "specialization_ids": [local_id],
            "send_invitation": False,
        },
    )
    assert doc_ok.status_code == 201
    assert [s["specialization_id"] for s in doc_ok.json()["specializations"]] == [local_id]

    doc_wrong_dept = world.client.post(
        "/api/v1/hospital/doctors",
        headers=h_a,
        json={
            "first_name": "Vikram",
            "last_name": "Menon",
            "professional_registration_no": "KMC-LOCAL-2",
            "email": "vikram.menon@example.com",
            "department_ids": [dept_a2_id],
            "specialization_ids": [local_id],
            "send_invitation": False,
        },
    )
    assert doc_wrong_dept.status_code == 422

    doc_cross_hosp_spec = world.client.post(
        "/api/v1/hospital/doctors",
        headers=h_b,
        json={
            "first_name": "Meera",
            "last_name": "Nair",
            "professional_registration_no": "KMC-LOCAL-3",
            "email": "meera.nair@example.com",
            "department_ids": [dept_b_id],
            "specialization_ids": [local_id],
            "send_invitation": False,
        },
    )
    assert doc_cross_hosp_spec.status_code == 404

    # 13. SuperAdmin views Global vs HospitalLocal separately (no promote/edit local)
    plat_global = world.client.get(
        "/api/v1/platform/specializations?source_type=Global", headers=super_h
    )
    assert plat_global.status_code == 200
    assert not any(i["specialization_id"] == local_id for i in plat_global.json()["items"])

    plat_local = world.client.get(
        "/api/v1/platform/specializations?source_type=HospitalLocal", headers=super_h
    )
    assert plat_local.status_code == 200
    assert any(
        i["specialization_id"] == local_id and i["hospital_id"] == HOSPITAL_A
        for i in plat_local.json()["items"]
    )

    plat_edit_local = world.client.patch(
        f"/api/v1/platform/specializations/{local_id}",
        headers=super_h,
        json={"specialization_name": "PromoteAttempt"},
    )
    assert plat_edit_local.status_code == 422

    # 14. Audit log verification & DB uniqueness constraint verification
    with sf() as db:
        events = [
            e.event_type
            for e in db.query(AuditEvent)
            .filter(AuditEvent.hospital_id == HOSPITAL_A)
            .all()
        ]
        assert "HospitalLocalSpecializationCreated" in events
        assert "HospitalLocalSpecializationUpdated" in events
        assert "HospitalSpecializationDepartmentsUpdated" in events

        dup_row = Specialization(
            hospital_id=HOSPITAL_A,
            specialization_name="Pediatric Neuro-Cardiology Unit",
            source_type="HospitalLocal",
            is_active=True,
        )
        db.add(dup_row)
        with pytest.raises(IntegrityError):
            db.flush()
        db.rollback()
