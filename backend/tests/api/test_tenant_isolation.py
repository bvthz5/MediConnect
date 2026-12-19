"""M2.2F-A: API-level tenant context enforcement and request-isolation tests."""

from collections.abc import Generator

import pytest

from app.core.config import Settings
from app.shared.constants.statuses import HospitalStatus
from tests.tenant_support import HOSPITAL_A, HOSPITAL_B, NAME_A, NAME_B, TwoHospitalWorld, headers


@pytest.fixture()
def world(test_settings: Settings) -> Generator[TwoHospitalWorld, None, None]:
    w = TwoHospitalWorld(test_settings)
    w.seed_both_configurations()
    yield w
    w.app.dependency_overrides.clear()


@pytest.mark.parametrize(
    ("method", "path"),
    [
        ("GET", "/api/v1/hospital/configuration"),
        ("PUT", "/api/v1/hospital/configuration"),
        ("POST", "/api/v1/hospital/configuration/validate"),
        ("POST", "/api/v1/hospital/configuration/activate"),
        ("POST", "/api/v1/hospital/configuration/deactivate"),
        ("GET", "/api/v1/reporting/admin-dashboard"),
    ],
)
def test_missing_or_invalid_hospital_header_fails_closed(
    world: TwoHospitalWorld, method: str, path: str
) -> None:
    kwargs = (
        {"json": world.config_payload("X", "REG-X")}
        if method in ("PUT", "POST") and "configuration" in path and "activate" not in path
        else {}
    )
    for bad_header in (None, "", "   ", "abc", "0", "-1", "1.5"):
        resp = world.client.request(method, path, headers=headers("admin_a", bad_header), **kwargs)
        assert resp.status_code == 422, f"{method} {path} with {bad_header!r} -> {resp.status_code}"


def test_body_hospital_id_spoofing_is_rejected(world: TwoHospitalWorld) -> None:
    before = world.snapshot_rows()
    spoofed = world.config_payload("Spoofed", "REG-SPOOF")
    spoofed["hospital_id"] = HOSPITAL_B

    resp = world.client.put(
        "/api/v1/hospital/configuration",
        headers=headers("admin_a", HOSPITAL_A),
        json=spoofed,
    )
    assert resp.status_code == 422
    assert world.snapshot_rows() == before


def test_sequential_requests_do_not_leak_hospital_context(world: TwoHospitalWorld) -> None:
    resp_a = world.client.get(
        "/api/v1/hospital/configuration", headers=headers("admin_a", HOSPITAL_A)
    )
    resp_b = world.client.get(
        "/api/v1/hospital/configuration", headers=headers("admin_b", HOSPITAL_B)
    )
    resp_a_cross = world.client.get(
        "/api/v1/hospital/configuration", headers=headers("admin_a", HOSPITAL_B)
    )

    assert resp_a.status_code == 200
    assert resp_a.json()["profile"]["name"] == NAME_A
    assert resp_b.status_code == 200
    assert resp_b.json()["profile"]["name"] == NAME_B
    assert resp_a_cross.status_code == 403


def test_inactive_hospital_denies_its_own_admin_via_api(test_settings: Settings) -> None:
    w = TwoHospitalWorld(test_settings, hospital_b_status=HospitalStatus.SUSPENDED)
    try:
        resp = w.client.get(
            "/api/v1/hospital/configuration", headers=headers("admin_b", HOSPITAL_B)
        )
        assert resp.status_code == 403
        dash = w.client.get(
            "/api/v1/reporting/admin-dashboard", headers=headers("admin_b", HOSPITAL_B)
        )
        assert dash.status_code == 403
    finally:
        w.app.dependency_overrides.clear()


def test_mfa_and_superadmin_isolation_on_all_hospital_endpoints(world: TwoHospitalWorld) -> None:
    assert (
        world.client.get(
            "/api/v1/hospital/configuration", headers=headers("admin_a_no_mfa", HOSPITAL_A)
        ).status_code
        == 403
    )
    assert (
        world.client.get(
            "/api/v1/reporting/admin-dashboard", headers=headers("admin_a_no_mfa", HOSPITAL_A)
        ).status_code
        == 403
    )
    for path in ("/api/v1/hospital/configuration", "/api/v1/reporting/admin-dashboard"):
        assert world.client.get(path, headers=headers("superadmin", HOSPITAL_A)).status_code == 403


def test_self_scoped_identity_endpoint_remains_global(world: TwoHospitalWorld) -> None:
    me_a = world.client.get("/api/v1/identity/me", headers=headers("patient_a"))
    me_b = world.client.get("/api/v1/identity/me", headers=headers("patient_b"))
    assert me_a.status_code == 200
    assert me_b.status_code == 200
    assert me_a.json()["user_id"] != me_b.json()["user_id"]


def test_api_unknown_and_foreign_hospital_responses_are_identical(
    test_settings: Settings,
) -> None:
    def _body(resp: object) -> dict[str, object]:
        data = resp.json()  # type: ignore[attr-defined]
        data.pop("correlation_id", None)
        return data  # type: ignore[no-any-return]

    w_active = TwoHospitalWorld(test_settings, hospital_b_status=HospitalStatus.ACTIVE)
    w_suspended = TwoHospitalWorld(test_settings, hospital_b_status=HospitalStatus.SUSPENDED)
    try:
        r_unknown = w_active.client.get(
            "/api/v1/hospital/configuration", headers=headers("admin_a", "999")
        )
        r_foreign_active = w_active.client.get(
            "/api/v1/hospital/configuration", headers=headers("admin_a", HOSPITAL_B)
        )
        r_foreign_suspended = w_suspended.client.get(
            "/api/v1/hospital/configuration", headers=headers("admin_a", HOSPITAL_B)
        )
        assert r_unknown.status_code == 403
        assert _body(r_unknown) == _body(r_foreign_active) == _body(r_foreign_suspended)
        assert _body(r_unknown)["error"] == "hospital_access_denied"
    finally:
        w_active.app.dependency_overrides.clear()
        w_suspended.app.dependency_overrides.clear()
