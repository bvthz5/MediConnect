"""M2.2F-A: HospitalContext security matrix (no database).

Covers header parsing, role x hospital membership, inactive/unknown hospitals,
account/assignment preconditions, response-oracle behaviour and concurrency.
"""

from concurrent.futures import ThreadPoolExecutor
from dataclasses import FrozenInstanceError

import pytest

from app.core.exceptions import AuthorizationError, DomainValidationError
from app.modules.hospital.context import HospitalContext, HospitalContextService
from app.modules.identity.schemas import AuthenticatedPrincipal
from app.shared.constants.roles import RoleName
from app.shared.constants.statuses import AccountStatus, HospitalStatus, IdentityProvider
from tests.tenant_support import HOSPITAL_A, HOSPITAL_B, build_two_hospital_tenant_repo


def _principal(
    persona: str,
    *,
    status: AccountStatus = AccountStatus.ACTIVE,
    doctor_id: int | None = None,
) -> AuthenticatedPrincipal:
    table: dict[str, tuple[int, RoleName, int | None, int | None]] = {
        "admin_a": (3, RoleName.HOSPITAL_ADMIN, None, None),
        "admin_b": (7, RoleName.HOSPITAL_ADMIN, None, None),
        "doctor_a": (1, RoleName.DOCTOR, 101, None),
        "doctor_b": (5, RoleName.DOCTOR, 102, None),
        "patient_a": (2, RoleName.PATIENT, None, 201),
        "patient_b": (6, RoleName.PATIENT, None, 202),
        "superadmin": (4, RoleName.SUPER_ADMIN, None, None),
    }
    user_id, role, d_id, p_id = table[persona]
    return AuthenticatedPrincipal(
        user_id=user_id,
        subject_id=f"subject-{persona}",
        identity_provider=(
            IdentityProvider.ENTRA_EXTERNAL_ID
            if role == RoleName.PATIENT
            else IdentityProvider.ENTRA_ID
        ),
        email=f"{persona}@mediconnect.invalid",
        display_name=persona,
        account_status=status,
        roles=frozenset({role}),
        mfa_verified=True,
        doctor_id=doctor_id if doctor_id is not None else d_id,
        patient_id=p_id,
    )


ALLOWED = [
    ("admin_a", HOSPITAL_A, RoleName.HOSPITAL_ADMIN),
    ("admin_b", HOSPITAL_B, RoleName.HOSPITAL_ADMIN),
    ("doctor_a", HOSPITAL_A, RoleName.DOCTOR),
    ("doctor_b", HOSPITAL_B, RoleName.DOCTOR),
    ("patient_a", HOSPITAL_A, RoleName.PATIENT),
    ("patient_b", HOSPITAL_B, RoleName.PATIENT),
]


@pytest.mark.parametrize(("persona", "hospital_id", "role"), ALLOWED)
def test_own_hospital_resolves_exact_context(
    persona: str, hospital_id: int, role: RoleName
) -> None:
    service = HospitalContextService(build_two_hospital_tenant_repo())
    principal = _principal(persona)

    ctx = service.resolve_context(principal=principal, raw_hospital_id=str(hospital_id))

    assert ctx.hospital_id == hospital_id
    assert ctx.hospital_code == ("MEDICONNECT_A" if hospital_id == HOSPITAL_A else "MEDICONNECT_B")
    assert ctx.user_id == principal.user_id
    assert ctx.effective_role == role


DENIED_CROSS = [
    ("admin_a", HOSPITAL_B),
    ("admin_b", HOSPITAL_A),
    ("doctor_a", HOSPITAL_B),
    ("doctor_b", HOSPITAL_A),
    ("patient_a", HOSPITAL_B),
    ("patient_b", HOSPITAL_A),
    ("superadmin", HOSPITAL_A),
    ("superadmin", HOSPITAL_B),
]


@pytest.mark.parametrize(("persona", "hospital_id"), DENIED_CROSS)
def test_cross_hospital_and_superadmin_selection_is_denied(persona: str, hospital_id: int) -> None:
    service = HospitalContextService(build_two_hospital_tenant_repo())

    with pytest.raises(AuthorizationError):
        service.resolve_context(principal=_principal(persona), raw_hospital_id=str(hospital_id))


@pytest.mark.parametrize(
    "raw",
    [
        None,
        "",
        " ",
        "\t",
        " 1",
        "1 ",
        "\t1",
        "1\t",
        "1\n",
        "\n1",
        "abc",
        "1.5",
        "+1",
        "-1",
        "-42",
        "0",
        "00",
        "1e1",
        "0x1",
        "1 2",
        "1;2",
        "1,2",
        "\uff11",
        "NaN",
        "null",
    ],
)
def test_malformed_hospital_header_rejected_before_any_lookup(raw: str | None) -> None:
    repo = build_two_hospital_tenant_repo()
    service = HospitalContextService(repo)

    with pytest.raises(DomainValidationError):
        service.resolve_context(principal=_principal("admin_a"), raw_hospital_id=raw)
    assert repo.lookup_calls == []


def test_leading_zero_header_normalises_but_never_widens_access() -> None:
    service = HospitalContextService(build_two_hospital_tenant_repo())

    assert (
        service.resolve_context(principal=_principal("admin_a"), raw_hospital_id="01").hospital_id
        == HOSPITAL_A
    )
    with pytest.raises(AuthorizationError):
        service.resolve_context(principal=_principal("admin_a"), raw_hospital_id="002")


def test_unknown_hospital_returns_uniform_access_denied() -> None:
    service = HospitalContextService(build_two_hospital_tenant_repo())

    with pytest.raises(AuthorizationError) as exc1:
        service.resolve_context(principal=_principal("admin_a"), raw_hospital_id="999")
    with pytest.raises(AuthorizationError) as exc2:
        service.resolve_context(principal=_principal("admin_a"), raw_hospital_id="9" * 30)
    assert exc1.value.error_code == "hospital_access_denied"
    assert exc2.value.error_code == "hospital_access_denied"


@pytest.mark.parametrize(
    "status", [HospitalStatus.PENDING, HospitalStatus.SUSPENDED, HospitalStatus.INACTIVE]
)
def test_inactive_hospital_denies_even_its_own_members(status: HospitalStatus) -> None:
    service = HospitalContextService(build_two_hospital_tenant_repo(hospital_b_status=status))

    for persona in ("admin_b", "doctor_b", "patient_b"):
        with pytest.raises(AuthorizationError):
            service.resolve_context(principal=_principal(persona), raw_hospital_id=str(HOSPITAL_B))


def test_disabled_account_is_denied_everywhere() -> None:
    service = HospitalContextService(build_two_hospital_tenant_repo())

    for hospital_id in (HOSPITAL_A, HOSPITAL_B):
        with pytest.raises(AuthorizationError):
            service.resolve_context(
                principal=_principal("admin_a", status=AccountStatus.DISABLED),
                raw_hospital_id=str(hospital_id),
            )


def test_doctor_requires_both_membership_and_active_assignment() -> None:
    repo = build_two_hospital_tenant_repo()
    service = HospitalContextService(repo)

    # Assignment removed -> deny although membership remains.
    repo.active_doctors.discard((HOSPITAL_A, 101))
    with pytest.raises(AuthorizationError):
        service.resolve_context(principal=_principal("doctor_a"), raw_hospital_id="1")

    # Assignment restored but membership removed -> deny.
    repo.active_doctors.add((HOSPITAL_A, 101))
    repo.memberships.discard((HOSPITAL_A, 1, RoleName.DOCTOR))
    with pytest.raises(AuthorizationError):
        service.resolve_context(principal=_principal("doctor_a"), raw_hospital_id="1")

    # Doctor role without a doctor profile id -> deny.
    repo.memberships.add((HOSPITAL_A, 1, RoleName.DOCTOR))
    no_profile = AuthenticatedPrincipal(
        user_id=1,
        subject_id="s",
        identity_provider=IdentityProvider.ENTRA_ID,
        email=None,
        display_name="d",
        account_status=AccountStatus.ACTIVE,
        roles=frozenset({RoleName.DOCTOR}),
        mfa_verified=True,
        doctor_id=None,
    )
    with pytest.raises(AuthorizationError):
        service.resolve_context(principal=no_profile, raw_hospital_id="1")


def test_patient_requires_active_enrollment_in_requested_hospital() -> None:
    repo = build_two_hospital_tenant_repo()
    service = HospitalContextService(repo)

    repo.active_patients.discard((HOSPITAL_A, 201))
    with pytest.raises(AuthorizationError):
        service.resolve_context(principal=_principal("patient_a"), raw_hospital_id="1")


def test_role_filter_blocks_role_not_permitted_for_endpoint() -> None:
    service = HospitalContextService(build_two_hospital_tenant_repo())

    with pytest.raises(AuthorizationError):
        service.resolve_context(
            principal=_principal("doctor_a"),
            raw_hospital_id="1",
            allowed_roles=frozenset({RoleName.HOSPITAL_ADMIN}),
        )


def test_hospital_context_is_immutable() -> None:
    ctx = HospitalContext(
        hospital_id=1,
        hospital_code="MEDICONNECT_A",
        user_id=3,
        effective_role=RoleName.HOSPITAL_ADMIN,
    )
    with pytest.raises(FrozenInstanceError):
        ctx.hospital_id = 2  # type: ignore[misc]


def test_error_text_never_names_the_other_hospital() -> None:
    service = HospitalContextService(build_two_hospital_tenant_repo())

    with pytest.raises(AuthorizationError) as exc:
        service.resolve_context(principal=_principal("admin_a"), raw_hospital_id="2")

    text = f"{exc.value.message} {exc.value.error_code}"
    for leaked in ("MEDICONNECT_B", "Hospital B", "Beta"):
        assert leaked not in text


def _outcome(persona: str, raw: str, repo_status: HospitalStatus = HospitalStatus.ACTIVE) -> tuple:
    service = HospitalContextService(build_two_hospital_tenant_repo(hospital_b_status=repo_status))
    try:
        service.resolve_context(principal=_principal(persona), raw_hospital_id=raw)
    except AuthorizationError as exc:
        return (type(exc).__name__, exc.error_code, exc.message, exc.status_code)
    return ("OK",)


@pytest.mark.parametrize("persona", ["admin_a", "doctor_a", "patient_a"])
def test_unknown_and_unauthorised_hospital_are_indistinguishable(persona: str) -> None:
    unknown = _outcome(persona, "999")
    large_unknown = _outcome(persona, "9" * 20)
    unauthorised = _outcome(persona, "2")
    assert unknown == large_unknown == unauthorised
    assert unknown == (
        "AuthorizationError",
        "hospital_access_denied",
        "Access to the requested hospital is denied.",
        403,
    )


@pytest.mark.parametrize(
    "foreign_status",
    [
        HospitalStatus.ACTIVE,
        HospitalStatus.PENDING,
        HospitalStatus.SUSPENDED,
        HospitalStatus.INACTIVE,
    ],
)
def test_inactive_hospital_status_not_disclosed_to_non_members(
    foreign_status: HospitalStatus,
) -> None:
    active_but_foreign = _outcome("admin_a", "2", HospitalStatus.ACTIVE)
    other_foreign = _outcome("admin_a", "2", foreign_status)
    assert active_but_foreign == other_foreign
    assert other_foreign[1] == "hospital_access_denied"
    assert other_foreign[3] == 403


def test_concurrent_resolution_never_leaks_context_between_callers() -> None:
    service = HospitalContextService(build_two_hospital_tenant_repo())
    jobs = [(p, h) for _ in range(60) for p, h, _ in ALLOWED]

    def run(job: tuple[str, int]) -> tuple[str, int, int]:
        persona, hospital_id = job
        ctx = service.resolve_context(
            principal=_principal(persona), raw_hospital_id=str(hospital_id)
        )
        return persona, hospital_id, ctx.hospital_id

    with ThreadPoolExecutor(max_workers=16) as pool:
        results = list(pool.map(run, jobs))

    assert len(results) == len(jobs)
    assert all(requested == resolved for _, requested, resolved in results)
    assert set(vars(service)) == {"_repository"}  # no per-request mutable state on the service
