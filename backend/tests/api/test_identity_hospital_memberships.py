"""API contract and security tests for GET /api/v1/identity/me hospital_memberships (M2.2G-D)."""

from fastapi.testclient import TestClient

from app.modules.identity.schemas import HospitalMembershipRecord
from app.shared.constants.roles import RoleName
from app.shared.constants.statuses import HospitalStatus
from tests.conftest import InMemoryIdentityRepository


def test_identity_me_contract_and_superadmin_empty_memberships(
    client: TestClient,
    identity_repo: InMemoryIdentityRepository,
) -> None:
    identity_repo.hospital_memberships[4] = [
        HospitalMembershipRecord(
            hospital_id=1,
            hospital_code="HOSP_A",
            hospital_name="Hospital A",
            hospital_status=HospitalStatus.ACTIVE,
            role=RoleName.HOSPITAL_ADMIN,
            is_active=True,
        )
    ]

    resp = client.get(
        "/api/v1/identity/me",
        headers={"Authorization": "Bearer dev:superadmin:sup-001:mfa"},
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["roles"] == ["SuperAdmin"]
    assert body["hospital_memberships"] == []


def test_identity_me_returns_only_active_authorized_memberships_and_ignores_x_hospital_id(
    client: TestClient,
    identity_repo: InMemoryIdentityRepository,
) -> None:
    identity_repo.hospital_memberships[3] = [
        HospitalMembershipRecord(
            hospital_id=1,
            hospital_code="MEDICONNECT_TEST",
            hospital_name="MediConnect Test Hospital",
            hospital_status=HospitalStatus.ACTIVE,
            role=RoleName.HOSPITAL_ADMIN,
            is_active=True,
        ),
        HospitalMembershipRecord(
            hospital_id=2,
            hospital_code="MEDICONNECT_TEST_B",
            hospital_name="MediConnect Test Hospital B",
            hospital_status=HospitalStatus.ACTIVE,
            role=RoleName.HOSPITAL_ADMIN,
            is_active=True,
        ),
        HospitalMembershipRecord(
            hospital_id=3,
            hospital_code="INACTIVE_MEM",
            hospital_name="Inactive Membership",
            hospital_status=HospitalStatus.ACTIVE,
            role=RoleName.HOSPITAL_ADMIN,
            is_active=False,
        ),
    ]
    # Another user's membership must never leak
    identity_repo.hospital_memberships[99] = [
        HospitalMembershipRecord(
            hospital_id=4,
            hospital_code="OTHER_USER_HOSP",
            hospital_name="Other User Hospital",
            hospital_status=HospitalStatus.ACTIVE,
            role=RoleName.HOSPITAL_ADMIN,
            is_active=True,
        )
    ]

    headers = {"Authorization": "Bearer dev:hospitaladmin:adm-001:mfa"}
    resp_without_header = client.get("/api/v1/identity/me", headers=headers)
    assert resp_without_header.status_code == 200
    body = resp_without_header.json()
    assert len(body["hospital_memberships"]) == 2
    assert body["hospital_memberships"][0] == {
        "hospital_id": 1,
        "hospital_code": "MEDICONNECT_TEST",
        "hospital_name": "MediConnect Test Hospital",
        "hospital_status": "Active",
        "role": "HospitalAdmin",
        "is_active": True,
    }

    # Supplying arbitrary X-Hospital-ID must not alter returned memberships
    resp_with_arbitrary_header = client.get(
        "/api/v1/identity/me",
        headers={**headers, "X-Hospital-ID": "999"},
    )
    assert resp_with_arbitrary_header.status_code == 200
    assert resp_with_arbitrary_header.json()["hospital_memberships"] == body["hospital_memberships"]


def test_identity_me_doctor_and_patient_memberships_and_mfa_policy(
    client: TestClient,
    identity_repo: InMemoryIdentityRepository,
) -> None:
    identity_repo.hospital_memberships[1] = [
        HospitalMembershipRecord(
            hospital_id=1,
            hospital_code="MEDICONNECT_TEST",
            hospital_name="MediConnect Test Hospital",
            hospital_status=HospitalStatus.ACTIVE,
            role=RoleName.DOCTOR,
            is_active=True,
        )
    ]

    # Doctor without MFA remains rejected
    no_mfa_resp = client.get(
        "/api/v1/identity/me",
        headers={"Authorization": "Bearer dev:doctor:doc-001:nomfa"},
    )
    assert no_mfa_resp.status_code == 403

    doc_resp = client.get(
        "/api/v1/identity/me",
        headers={"Authorization": "Bearer dev:doctor:doc-001:mfa"},
    )
    assert doc_resp.status_code == 200
    assert doc_resp.json()["hospital_memberships"][0]["role"] == "Doctor"

    # Patient receives active Patient hospital memberships without workforce MFA
    identity_repo.hospital_memberships[2] = [
        HospitalMembershipRecord(
            hospital_id=2,
            hospital_code="MEDICONNECT_TEST_B",
            hospital_name="MediConnect Test Hospital B",
            hospital_status=HospitalStatus.ACTIVE,
            role=RoleName.PATIENT,
            is_active=True,
        )
    ]
    pat_resp = client.get(
        "/api/v1/identity/me",
        headers={"Authorization": "Bearer dev:patient:pat-001:nomfa"},
    )
    assert pat_resp.status_code == 200
    assert pat_resp.json()["hospital_memberships"][0]["role"] == "Patient"
