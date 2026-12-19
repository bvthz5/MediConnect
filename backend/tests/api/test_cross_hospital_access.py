"""M2.2F-A: Cross-hospital access and identifier manipulation tests."""

from collections.abc import Generator

import pytest

from app.core.config import Settings
from app.core.exceptions import AuthorizationError
from app.modules.hospital.context import ensure_same_hospital_ownership
from tests.tenant_support import (
    HOSPITAL_A,
    HOSPITAL_B,
    NAME_A,
    NAME_B,
    TwoHospitalWorld,
    headers,
)


@pytest.fixture()
def world(test_settings: Settings) -> Generator[TwoHospitalWorld, None, None]:
    w = TwoHospitalWorld(test_settings)
    w.seed_both_configurations()
    yield w
    w.app.dependency_overrides.clear()


def test_hospital_a_and_b_admins_isolated_on_all_configuration_operations(
    world: TwoHospitalWorld,
) -> None:
    # Authorized own-hospital reads return distinct tenant data
    get_a = world.client.get(
        "/api/v1/hospital/configuration", headers=headers("admin_a", HOSPITAL_A)
    )
    get_b = world.client.get(
        "/api/v1/hospital/configuration", headers=headers("admin_b", HOSPITAL_B)
    )
    assert get_a.status_code == 200 and get_a.json()["profile"]["name"] == NAME_A
    assert get_b.status_code == 200 and get_b.json()["profile"]["name"] == NAME_B

    snapshot_before = world.snapshot_rows()

    # Cross-hospital read, update, validate, activate, deactivate must all fail with 403
    assert (
        world.client.get(
            "/api/v1/hospital/configuration", headers=headers("admin_a", HOSPITAL_B)
        ).status_code
        == 403
    )
    assert (
        world.client.put(
            "/api/v1/hospital/configuration",
            headers=headers("admin_a", HOSPITAL_B),
            json=world.config_payload("Overwrite Beta", "REG-OVERWRITE"),
        ).status_code
        == 403
    )
    assert (
        world.client.post(
            "/api/v1/hospital/configuration/validate",
            headers=headers("admin_a", HOSPITAL_B),
            json=world.config_payload("Validate Beta", "REG-VAL"),
        ).status_code
        == 403
    )
    assert (
        world.client.post(
            "/api/v1/hospital/configuration/activate",
            headers=headers("admin_a", HOSPITAL_B),
        ).status_code
        == 403
    )
    assert (
        world.client.post(
            "/api/v1/hospital/configuration/deactivate",
            headers=headers("admin_a", HOSPITAL_B),
        ).status_code
        == 403
    )

    # Confirm zero mutation to Hospital B rows
    assert world.snapshot_rows() == snapshot_before


@pytest.mark.parametrize(
    "persona", ["doctor_a", "doctor_b", "patient_a", "patient_b", "superadmin"]
)
@pytest.mark.parametrize("target_hospital", [HOSPITAL_A, HOSPITAL_B])
def test_non_admin_roles_denied_hospital_admin_endpoints(
    world: TwoHospitalWorld, persona: str, target_hospital: int
) -> None:
    assert (
        world.client.get(
            "/api/v1/hospital/configuration", headers=headers(persona, target_hospital)
        ).status_code
        == 403
    )
    assert (
        world.client.get(
            "/api/v1/reporting/admin-dashboard", headers=headers(persona, target_hospital)
        ).status_code
        == 403
    )


@pytest.mark.parametrize(
    "cross_hospital_ids",
    [
        {"appointment.hospital_id": HOSPITAL_A, "slot.hospital_id": HOSPITAL_B},
        {"consultation.hospital_id": HOSPITAL_A, "appointment.hospital_id": HOSPITAL_B},
        {"prescription.hospital_id": HOSPITAL_A, "consultation.hospital_id": HOSPITAL_B},
        {"prescription_item.hospital_id": HOSPITAL_A, "prescription.hospital_id": HOSPITAL_B},
        {"doctor_department.hospital_id": HOSPITAL_A, "department.hospital_id": HOSPITAL_B},
        {"notification.hospital_id": HOSPITAL_A, "appointment.hospital_id": HOSPITAL_B},
        {"notification_delivery.hospital_id": HOSPITAL_A, "notification.hospital_id": HOSPITAL_B},
        {"medical_document.hospital_id": HOSPITAL_B},
    ],
)
def test_identifier_manipulation_across_related_resources_rejected(
    cross_hospital_ids: dict[str, int | None],
) -> None:
    with pytest.raises(AuthorizationError):
        ensure_same_hospital_ownership(
            expected_hospital_id=HOSPITAL_A,
            related_hospital_ids=cross_hospital_ids,
            actor_user_id=3,
        )


def test_same_hospital_related_resources_succeed() -> None:
    ensure_same_hospital_ownership(
        expected_hospital_id=HOSPITAL_A,
        related_hospital_ids={
            "appointment.hospital_id": HOSPITAL_A,
            "slot.hospital_id": HOSPITAL_A,
            "consultation.hospital_id": HOSPITAL_A,
        },
        actor_user_id=3,
    )
