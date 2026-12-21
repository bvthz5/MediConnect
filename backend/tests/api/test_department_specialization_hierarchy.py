"""API tests for the Hospital Department <-> Specialization clinical hierarchy."""

from __future__ import annotations

from sqlalchemy.orm import Session, sessionmaker

from app.modules.hospital.models import Department, Specialization
from tests.api.test_hospital_operations import FakeGraphProvider
from tests.api.test_hospital_operations import hospital_ops_world as _hospital_ops_world
from tests.tenant_support import HOSPITAL_A, HOSPITAL_B, TwoHospitalWorld, headers

hospital_ops_world = _hospital_ops_world


def test_department_specialization_hierarchy_and_doctor_validation(
    hospital_ops_world: tuple[TwoHospitalWorld, sessionmaker[Session], FakeGraphProvider],
) -> None:
    world, sf, _graph = hospital_ops_world
    h_a = headers("admin_a", HOSPITAL_A)
    h_b = headers("admin_b", HOSPITAL_B)

    with sf() as db:
        neuro_spec = Specialization(specialization_name="Clinical Neurology", is_active=True)
        inactive_spec = Specialization(specialization_name="Deprecated Spec", is_active=False)
        dept_gen = Department(
            hospital_id=HOSPITAL_A, department_name="General Medicine", is_active=True
        )
        dept_inactive = Department(
            hospital_id=HOSPITAL_A, department_name="Archived Ward", is_active=False
        )
        db.add_all([neuro_spec, inactive_spec, dept_gen, dept_inactive])
        db.commit()
        neuro_id = neuro_spec.specialization_id
        inactive_spec_id = inactive_spec.specialization_id
        dept_gen_id = dept_gen.department_id
        dept_inactive_id = dept_inactive.department_id

    # 1. Global catalogue listing is available; creating a hospital-local specialization
    #    stays scoped to Hospital A and never enters the global catalogue
    cat = world.client.get("/api/v1/hospital/specializations/catalog", headers=h_a)
    assert cat.status_code == 200
    assert any(i["specialization_name"] == "Clinical Neurology" for i in cat.json()["items"])

    local_custom = world.client.post(
        "/api/v1/hospital/specializations",
        headers=h_a,
        json={"specialization_name": "Hospital A Custom Spec"},
    )
    assert local_custom.status_code == 201
    assert local_custom.json()["source_type"] == "HospitalLocal"
    cat_after = world.client.get("/api/v1/hospital/specializations/catalog", headers=h_a)
    assert not any(
        i["specialization_name"] == "Hospital A Custom Spec" for i in cat_after.json()["items"]
    )

    inactive_adopt = world.client.post(
        "/api/v1/hospital/specializations",
        headers=h_a,
        json={"specialization_id": inactive_spec_id},
    )
    assert inactive_adopt.status_code == 422

    # 2. Adopt Interventional Cardiology (100) for Dept 10 and Clinical Neurology
    #    for Dept 10 + General Medicine (many-to-many)
    adopt_cardio = world.client.post(
        "/api/v1/hospital/specializations",
        headers=h_a,
        json={"specialization_id": 100, "department_ids": [10]},
    )
    assert adopt_cardio.status_code == 201
    assert [d["department_id"] for d in adopt_cardio.json()["departments"]] == [10]

    # Duplicate adoption -> 409
    dup = world.client.post(
        "/api/v1/hospital/specializations",
        headers=h_a,
        json={"specialization_id": 100, "department_ids": [10]},
    )
    assert dup.status_code == 409

    # Inactive department association rejected -> 422
    bad_dept = world.client.post(
        "/api/v1/hospital/specializations",
        headers=h_a,
        json={"specialization_id": neuro_id, "department_ids": [dept_inactive_id]},
    )
    assert bad_dept.status_code == 422

    # Valid multi-department association for Clinical Neurology -> Dept 10 & General Medicine
    adopt_neuro = world.client.post(
        "/api/v1/hospital/specializations",
        headers=h_a,
        json={"specialization_id": neuro_id, "department_ids": [10, dept_gen_id]},
    )
    assert adopt_neuro.status_code == 201
    assert {d["department_id"] for d in adopt_neuro.json()["departments"]} == {10, dept_gen_id}

    # 3. Filter specializations by department_id
    filtered = world.client.get(
        f"/api/v1/hospital/specializations?department_id={dept_gen_id}",
        headers=h_a,
    )
    assert filtered.status_code == 200
    assert [i["specialization_id"] for i in filtered.json()["items"]] == [neuro_id]

    # 4. Department detail shows associated_specializations & doctor_count
    dept_resp = world.client.get("/api/v1/hospital/departments/10", headers=h_a)
    assert dept_resp.status_code == 200
    assert dept_resp.json()["doctor_count"] >= 1
    assert {s["specialization_id"] for s in dept_resp.json()["associated_specializations"]} == {
        100,
        neuro_id,
    }

    # Cannot deactivate department 10 while active doctor 101 is assigned -> 409
    deact_busy = world.client.post("/api/v1/hospital/departments/10/deactivate", headers=h_a)
    assert deact_busy.status_code == 409

    # 5. Doctor assignment validation: General Medicine only has Clinical Neurology (not 100)
    bad_doc = world.client.post(
        "/api/v1/hospital/doctors",
        headers=h_a,
        json={
            "first_name": "Clara",
            "last_name": "Mismatch",
            "professional_registration_no": "REG-MISMATCH-1",
            "email": "clara@hospital-a.org",
            "department_ids": [dept_gen_id],
            "specialization_ids": [100],
            "send_invitation": False,
        },
    )
    assert bad_doc.status_code == 422

    # Valid multi-department + multi-specialization doctor
    good_doc = world.client.post(
        "/api/v1/hospital/doctors",
        headers=h_a,
        json={
            "first_name": "David",
            "last_name": "Multi",
            "professional_registration_no": "REG-MULTI-1",
            "email": "david@hospital-a.org",
            "department_ids": [10, dept_gen_id],
            "specialization_ids": [100, neuro_id],
            "send_invitation": False,
        },
    )
    assert good_doc.status_code == 201

    # Cross-hospital admin B cannot associate Hospital A's department or specialization
    cross = world.client.put(
        "/api/v1/hospital/departments/10/specializations",
        headers=h_b,
        json={"specialization_ids": [100]},
    )
    assert cross.status_code == 404
