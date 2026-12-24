"""Regression tests for duplicate email normalization, concurrency, and Doctor resend."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor

from app.core.config import get_settings
from app.modules.hospital.models import HospitalAdminInvitation, HospitalMembership
from app.modules.hospital.operations_service import HospitalOperationsService
from app.modules.identity.doctor_auth_service import DoctorAuthService
from app.modules.identity.models import AuthActionToken, UserAccount
from app.modules.notifications.email_service import MediConnectEmailService
from tests.api.test_doctor_dual_auth import FakeTransactionalEmailProvider
from tests.api.test_hospital_operations import hospital_ops_world as _hospital_ops_world
from tests.tenant_support import HOSPITAL_A, HOSPITAL_B, TwoHospitalWorld, headers

hospital_ops_world = _hospital_ops_world


def _doctor_payload(email: str, reg_no: str) -> dict[str, object]:
    return {
        "first_name": "Thaz",
        "last_name": "Thomas",
        "professional_registration_no": reg_no,
        "email": email,
        "doctor_status": "Pending",
        "send_invitation": True,
        "auth_method": "local_password",
    }


def test_duplicate_email_case_and_whitespace_normalization_blocked(
    hospital_ops_world: tuple[TwoHospitalWorld, object, object],
    monkeypatch,
) -> None:
    world, sf, _fg = hospital_ops_world
    fake_email = FakeTransactionalEmailProvider()
    email_svc = MediConnectEmailService(get_settings(), provider=fake_email)
    monkeypatch.setattr(
        "app.modules.identity.doctor_auth_service.MediConnectEmailService",
        lambda settings=None: email_svc,
    )

    resp1 = world.client.post(
        "/api/v1/hospital/doctors",
        headers=headers("admin_a", HOSPITAL_A),
        json=_doctor_payload("  thazthomas1@gmail.com  ", "REG-NORM-01"),
    )
    assert resp1.status_code == 201, resp1.text
    assert resp1.json()["email"] == "thazthomas1@gmail.com"
    assert len(fake_email.sent) == 1

    # Case-insensitive + whitespace duplicate with different registration number is rejected
    resp2 = world.client.post(
        "/api/v1/hospital/doctors",
        headers=headers("admin_a", HOSPITAL_A),
        json=_doctor_payload("  THAZTHOMAS1@GMAIL.COM ", "REG-NORM-02"),
    )
    assert resp2.status_code == 409
    assert len(fake_email.sent) == 1

    # Verify only 1 UserAccount and 1 AuthActionToken were created
    with sf() as db:  # type: ignore[operator]
        users = db.query(UserAccount).filter(UserAccount.email == "thazthomas1@gmail.com").all()
        assert len(users) == 1
        tokens = db.query(AuthActionToken).filter(AuthActionToken.user_id == users[0].user_id).all()
        assert len(tokens) == 1


def test_concurrent_duplicate_doctor_invitations_only_send_once(
    hospital_ops_world: tuple[TwoHospitalWorld, object, object],
    monkeypatch,
) -> None:
    world, sf, _fg = hospital_ops_world
    fake_email = FakeTransactionalEmailProvider()
    email_svc = MediConnectEmailService(get_settings(), provider=fake_email)
    monkeypatch.setattr(
        "app.modules.identity.doctor_auth_service.MediConnectEmailService",
        lambda settings=None: email_svc,
    )

    def submit_invite(idx: int) -> int:
        r = world.client.post(
            "/api/v1/hospital/doctors",
            headers=headers("admin_a", HOSPITAL_A),
            json=_doctor_payload("THAZTHOMAS1@GMAIL.COM", f"REG-CONC-{idx}"),
        )
        return r.status_code

    with ThreadPoolExecutor(max_workers=2) as pool:
        statuses = list(pool.map(submit_invite, [1, 2]))

    assert sorted(statuses) == [201, 409]
    assert len(fake_email.sent) == 1

    with sf() as db:  # type: ignore[operator]
        users = db.query(UserAccount).filter(UserAccount.email == "thazthomas1@gmail.com").all()
        assert len(users) == 1


def test_local_password_doctor_resend_uses_branded_email_and_enforces_cooldown(
    hospital_ops_world: tuple[TwoHospitalWorld, object, object],
    monkeypatch,
) -> None:
    world, sf, fg = hospital_ops_world
    fake_email = FakeTransactionalEmailProvider()
    email_svc = MediConnectEmailService(get_settings(), provider=fake_email)
    monkeypatch.setattr(
        "app.modules.identity.doctor_auth_service.MediConnectEmailService",
        lambda settings=None: email_svc,
    )

    resp = world.client.post(
        "/api/v1/hospital/doctors",
        headers=headers("admin_a", HOSPITAL_A),
        json=_doctor_payload("thazthomas1@gmail.com", "REG-RESEND-01"),
    )
    assert resp.status_code == 201, resp.text
    membership_id = resp.json()["membership_id"]
    assert len(fake_email.sent) == 1
    assert len(fg.requests) == 0

    # Immediate resend is blocked by cooldown
    resend_blocked = world.client.post(
        f"/api/v1/hospital/staff/{membership_id}/resend-invitation",
        headers=headers("admin_a", HOSPITAL_A),
    )
    assert resend_blocked.status_code == 422
    assert "wait" in resend_blocked.text.lower()
    assert len(fake_email.sent) == 1

    # Bypass cooldown by setting invitation_resend_cooldown_seconds=0 and resend
    settings = get_settings()
    orig_cooldown = settings.invitation_resend_cooldown_seconds
    settings.invitation_resend_cooldown_seconds = 0
    try:
        resend_ok = world.client.post(
            f"/api/v1/hospital/staff/{membership_id}/resend-invitation",
            headers=headers("admin_a", HOSPITAL_A),
        )
        assert resend_ok.status_code == 200, resend_ok.text
        assert len(fake_email.sent) == 2
        assert len(fg.requests) == 0  # Must NOT call Graph for local_password doctor!
    finally:
        settings.invitation_resend_cooldown_seconds = orig_cooldown

    with sf() as db:  # type: ignore[operator]
        tokens = (
            db.query(AuthActionToken)
            .filter(AuthActionToken.membership_id == membership_id)
            .order_by(AuthActionToken.token_id.asc())
            .all()
        )
        assert len(tokens) == 2
        assert tokens[0].status == "Revoked"
        assert tokens[1].status == "Pending"
        inv = (
            db.query(HospitalAdminInvitation)
            .filter(HospitalAdminInvitation.membership_id == membership_id)
            .one()
        )
        assert inv.send_count == 2
        assert inv.delivery_status == "local_activation_sent"


def test_doctor_cannot_be_created_for_superadmin_and_multi_hospital_stays_isolated(
    hospital_ops_world: tuple[TwoHospitalWorld, object, object],
    monkeypatch,
) -> None:
    world, sf, _fg = hospital_ops_world
    fake_email = FakeTransactionalEmailProvider()
    email_svc = MediConnectEmailService(get_settings(), provider=fake_email)
    monkeypatch.setattr(
        "app.modules.identity.doctor_auth_service.MediConnectEmailService",
        lambda settings=None: email_svc,
    )

    # Seed a SuperAdmin user in DB and verify they cannot be onboarded as Doctor
    from app.modules.identity.models import Role, UserRole
    from app.shared.constants.roles import RoleName
    from app.shared.constants.statuses import AccountStatus, IdentityProvider

    with sf() as db:  # type: ignore[operator]
        sa_role = db.query(Role).filter(Role.role_name == RoleName.SUPER_ADMIN.value).one()
        sa_user = UserAccount(
            identity_provider=IdentityProvider.ENTRA_ID.value,
            external_subject_id="sup-seed-001",
            email="superadmin@mediconnect.org",
            display_name="Platform SuperAdmin",
            account_status=AccountStatus.ACTIVE.value,
        )
        db.add(sa_user)
        db.flush()
        db.add(UserRole(user_id=sa_user.user_id, role_id=sa_role.role_id, is_active=True))
        db.commit()

    sa_resp = world.client.post(
        "/api/v1/hospital/doctors",
        headers=headers("admin_a", HOSPITAL_A),
        json=_doctor_payload("superadmin@mediconnect.org", "REG-SA-01"),
    )
    assert sa_resp.status_code == 422

    # Hospital A creates Doctor
    doc_a = world.client.post(
        "/api/v1/hospital/doctors",
        headers=headers("admin_a", HOSPITAL_A),
        json=_doctor_payload("thazthomas1@gmail.com", "REG-MULTI-01"),
    )
    assert doc_a.status_code == 201
    doc_id = doc_a.json()["doctor_id"]

    # Hospital B cannot access Hospital A's doctor detail before affiliation
    get_b = world.client.get(
        f"/api/v1/hospital/doctors/{doc_id}",
        headers=headers("admin_b", HOSPITAL_B),
    )
    assert get_b.status_code in (403, 404)

    # Hospital B adds the same doctor by registration number + matching email -> reuses UserAccount
    doc_b = world.client.post(
        "/api/v1/hospital/doctors",
        headers=headers("admin_b", HOSPITAL_B),
        json=_doctor_payload("thazthomas1@gmail.com", "REG-MULTI-01"),
    )
    assert doc_b.status_code == 201
    assert doc_b.json()["doctor_id"] == doc_id

    with sf() as db:  # type: ignore[operator]
        users = db.query(UserAccount).filter(UserAccount.email == "thazthomas1@gmail.com").all()
        assert len(users) == 1
        memberships = (
            db.query(HospitalMembership)
            .filter(HospitalMembership.user_id == users[0].user_id)
            .all()
        )
        assert {m.hospital_id for m in memberships} == {HOSPITAL_A, HOSPITAL_B}
        # Keep unused imports referenced for linters
        assert HospitalOperationsService is not None
        assert DoctorAuthService is not None
