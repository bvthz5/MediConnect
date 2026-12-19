"""Unit tests for Workforce staff provisioning CLI validation, redaction, and confirmation."""

from contextlib import nullcontext
from dataclasses import replace
from unittest.mock import MagicMock

import pytest

from app.core.exceptions import AuthorizationError, ConflictError, DomainValidationError
from app.modules.identity.models import Role, UserAccount
from app.modules.identity.staff_cli import (
    ApprovalProvider,
    OperatorIdentityResolver,
    ProvisioningApprovalRequest,
    VerifiedOperator,
    VerifiedProvisioningApproval,
    _execute_staff_provisioning,
    authorize_live_provisioning,
    main,
    preview_staff_provisioning,
    provision_staff_account,
    validate_change_ticket,
    validate_staff_input,
)
from app.shared.constants.roles import RoleName
from app.shared.constants.statuses import AccountStatus, IdentityProvider

VALID_DOC_OID = "00000000-0000-0000-0000-000000000101"
VALID_ADM_OID = "00000000-0000-0000-0000-000000000102"
VALID_SUP_OID = "00000000-0000-0000-0000-000000000103"


def test_validate_staff_input_accepts_three_staff_roles_and_normalizes_uuid() -> None:
    doc = validate_staff_input(
        entra_oid=f"  {VALID_DOC_OID.upper()}  ",
        display_name="  Dr.   Kavya   Menon ",
        email="  Kavya.Menon@Hospital.Example ",
        role="doctor",
    )
    assert doc.entra_oid == VALID_DOC_OID
    assert doc.display_name == "Dr. Kavya Menon"
    assert doc.email == "kavya.menon@hospital.example"
    assert doc.role == RoleName.DOCTOR

    mixed_guid = "A1b2C3d4-E5f6-4789-A0b1-C2d3E4f56789"
    adm = validate_staff_input(
        entra_oid=mixed_guid,
        display_name="Hospital Admin",
        email="admin@hospital.example",
        role="HospitalAdmin",
    )
    assert adm.entra_oid == mixed_guid.lower()
    assert adm.role == RoleName.HOSPITAL_ADMIN

    sup = validate_staff_input(
        entra_oid=VALID_SUP_OID,
        display_name="Platform Super Admin",
        email="superadmin@mediconnect.example",
        role="SuperAdmin",
    )
    assert sup.entra_oid == VALID_SUP_OID
    assert sup.role == RoleName.SUPER_ADMIN


@pytest.mark.parametrize(
    "bad_oid",
    [
        "",
        "   ",
        "not-a-uuid",
        "oid-1",
        "00000000-0000-0000-0000-00000000010",  # truncated
        "00000000-0000-0000-0000-000000000101-extra",  # extra chars
        "zzzzzzzz-0000-0000-0000-000000000101",  # invalid hex
    ],
)
def test_validate_staff_input_rejects_malformed_oids_without_leaking_oid(bad_oid: str) -> None:
    with pytest.raises(DomainValidationError, match="Entra Object ID") as exc_info:
        validate_staff_input(
            entra_oid=bad_oid,
            display_name="Test User",
            email="user@hospital.example",
            role="Doctor",
        )
    if bad_oid.strip():
        assert bad_oid.strip() not in exc_info.value.message


def test_validate_staff_input_rejects_legacy_admin_patient_and_invalid_inputs() -> None:
    for disallowed_role in ("Patient", "Admin", "PlatformSupportAdmin"):
        with pytest.raises(DomainValidationError, match=r"SuperAdmin.*HospitalAdmin.*Doctor"):
            validate_staff_input(
                entra_oid=VALID_DOC_OID,
                display_name="Test User",
                email="user@hospital.example",
                role=disallowed_role,
            )

    with pytest.raises(DomainValidationError, match="email"):
        validate_staff_input(
            entra_oid=VALID_DOC_OID,
            display_name="Test User",
            email="not-an-email",
            role="Doctor",
        )

    with pytest.raises(DomainValidationError, match="Display name"):
        validate_staff_input(
            entra_oid=VALID_DOC_OID,
            display_name="   ",
            email="user@hospital.example",
            role="Doctor",
        )


def test_cli_validates_before_db_session_and_redacts_oid_in_prompt_and_dry_run(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    factory_spy = MagicMock()
    monkeypatch.setattr("app.modules.identity.staff_cli.get_session_factory", factory_spy)

    # Invalid OID must fail before opening any DB session and without leaking OID
    bad_code = main(
        [
            "--oid",
            "arbitrary-bad-oid-secret",
            "--display-name",
            "Test",
            "--email",
            "test@hospital.example",
            "--role",
            "Doctor",
        ]
    )
    assert bad_code == 2
    factory_spy.assert_not_called()
    err_out = capsys.readouterr().err
    assert "arbitrary-bad-oid-secret" not in err_out

    # Prompt redacts OID
    captured_prompts: list[str] = []

    def _decline(prompt: str) -> str:
        captured_prompts.append(prompt)
        return "n"

    monkeypatch.setattr("builtins.input", _decline)
    exit_code = main(
        [
            "--oid",
            VALID_DOC_OID,
            "--display-name",
            "Test",
            "--email",
            "test@hospital.example",
            "--role",
            "Doctor",
        ]
    )
    assert exit_code == 1
    out = capsys.readouterr().out
    assert "oid=[REDACTED]" in out
    assert VALID_DOC_OID not in out
    factory_spy.assert_not_called()

    # Dry-run redacts OID and never commits
    mock_session = MagicMock()
    role_row = Role(role_id=4, role_name="SuperAdmin")
    mock_session.execute.return_value.scalar_one_or_none.side_effect = [
        role_row,  # target_role_row
        None,  # email_conflict
        None,  # existing_user
    ]
    ctx = MagicMock()
    ctx.__enter__.return_value = mock_session
    ctx.__exit__.return_value = False
    factory_spy.return_value = MagicMock(return_value=ctx)

    dry_code = main(
        [
            "--oid",
            VALID_SUP_OID,
            "--display-name",
            "Platform SuperAdmin",
            "--email",
            "superadmin@hospital.example",
            "--role",
            "SuperAdmin",
            "--dry-run",
        ]
    )
    assert dry_code == 0
    dry_out = capsys.readouterr().out
    assert "[DRY-RUN] WOULD_CREATE" in dry_out
    assert "oid=[REDACTED]" in dry_out
    assert VALID_SUP_OID not in dry_out
    mock_session.commit.assert_not_called()


def _make_test_providers() -> tuple[OperatorIdentityResolver, ApprovalProvider]:
    class _OpResolver:
        def resolve_operator(self) -> VerifiedOperator:
            return VerifiedOperator(
                user_id=55,
                external_subject_id="00000000-0000-0000-0000-000000000055",
                display_name="Unit Operator",
            )

    class _AppProvider:
        def verify_approval(
            self, request: ProvisioningApprovalRequest
        ) -> VerifiedProvisioningApproval:
            return VerifiedProvisioningApproval(
                approval_reference="APR-UNIT-1",
                approver_id="unit-approver",
                approver_user_id=66,
                ticket_id=request.ticket_id,
                target_oid=request.target_oid,
                target_role=request.target_role,
            )

    return _OpResolver(), _AppProvider()


def test_provision_staff_account_enforces_conflicts_and_idempotency() -> None:
    data = validate_staff_input(
        entra_oid=VALID_SUP_OID,
        display_name="Platform SuperAdmin",
        email="superadmin@hospital.example",
        role="SuperAdmin",
    )
    op_res, app_prov = _make_test_providers()
    role_row = Role(role_id=4, role_name="SuperAdmin")

    # 1. Email conflict with different OID
    s_email_conflict = MagicMock()
    s_email_conflict.execute.return_value.scalar_one_or_none.side_effect = [
        role_row,
        UserAccount(
            user_id=9,
            identity_provider=IdentityProvider.ENTRA_ID.value,
            external_subject_id=VALID_ADM_OID,
            email=data.email,
            display_name="Other",
            account_status=AccountStatus.ACTIVE.value,
        ),
    ]
    with pytest.raises(ConflictError, match="different Object ID"):
        provision_staff_account(
            lambda: nullcontext(s_email_conflict),
            data,
            ticket="CHG-1001",
            operator_resolver=op_res,
            approval_provider=app_prov,
        )

    # 2. Disabled account cannot be reactivated
    s_disabled = MagicMock()
    s_disabled.execute.return_value.scalar_one_or_none.side_effect = [
        role_row,
        None,
        UserAccount(
            user_id=10,
            identity_provider=IdentityProvider.ENTRA_ID.value,
            external_subject_id=VALID_SUP_OID,
            email=data.email,
            display_name=data.display_name,
            account_status=AccountStatus.DISABLED.value,
        ),
    ]
    with pytest.raises(ConflictError, match="Disabled"):
        provision_staff_account(
            lambda: nullcontext(s_disabled),
            data,
            ticket="CHG-1001",
            operator_resolver=op_res,
            approval_provider=app_prov,
        )

    # 3. Existing different role cannot be silently changed
    s_role_conflict = MagicMock()
    s_role_conflict.execute.return_value.scalar_one_or_none.side_effect = [
        role_row,
        None,
        UserAccount(
            user_id=11,
            identity_provider=IdentityProvider.ENTRA_ID.value,
            external_subject_id=VALID_SUP_OID,
            email=data.email,
            display_name=data.display_name,
            account_status=AccountStatus.ACTIVE.value,
        ),
    ]
    s_role_conflict.execute.return_value.all.return_value = [("HospitalAdmin", True)]
    with pytest.raises(ConflictError, match="refusing to silently change roles"):
        provision_staff_account(
            lambda: nullcontext(s_role_conflict),
            data,
            ticket="CHG-1001",
            operator_resolver=op_res,
            approval_provider=app_prov,
        )

    # 4. Idempotent repeat provisioning returns already_provisioned=True without writes
    s_idempotent = MagicMock()
    s_idempotent.execute.return_value.scalar_one_or_none.side_effect = [
        role_row,
        None,
        UserAccount(
            user_id=12,
            identity_provider=IdentityProvider.ENTRA_ID.value,
            external_subject_id=VALID_SUP_OID,
            email=data.email,
            display_name=data.display_name,
            account_status=AccountStatus.ACTIVE.value,
        ),
    ]
    s_idempotent.execute.return_value.all.return_value = [("SuperAdmin", True)]
    res = provision_staff_account(
        lambda: nullcontext(s_idempotent),
        data,
        ticket="CHG-1001",
        operator_resolver=op_res,
        approval_provider=app_prov,
    )
    assert res.already_provisioned is True
    assert res.user_id == 12
    s_idempotent.commit.assert_not_called()


def test_cli_live_provisioning_fails_closed_for_missing_ticket_operator_and_approval(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    factory_spy = MagicMock()
    monkeypatch.setattr("app.modules.identity.staff_cli.get_session_factory", factory_spy)

    class _ValidOperatorResolver:
        def resolve_operator(self) -> VerifiedOperator:
            return VerifiedOperator(
                user_id=55,
                external_subject_id="00000000-0000-0000-0000-000000000055",
                display_name="Ops Lead",
            )

    class _UntrustedOperatorResolver:
        def resolve_operator(self) -> VerifiedOperator:
            return VerifiedOperator(user_id=0, external_subject_id="", display_name="Bad")

    class _ValidApprovalProvider:
        def __init__(self, approver_id: str, approver_uid: int | None = 66) -> None:
            self._approver_id = approver_id
            self._approver_uid = approver_uid

        def verify_approval(
            self, request: ProvisioningApprovalRequest
        ) -> VerifiedProvisioningApproval:
            return VerifiedProvisioningApproval(
                approval_reference="APR-9001",
                approver_id=self._approver_id,
                approver_user_id=self._approver_uid,
                ticket_id=request.ticket_id,
                target_oid=request.target_oid,
                target_role=request.target_role,
            )

    base_args = [
        "--oid",
        VALID_SUP_OID,
        "--display-name",
        "Platform SuperAdmin",
        "--email",
        "superadmin@hospital.example",
        "--role",
        "SuperAdmin",
        "--yes",
    ]

    # 1. --yes without --ticket fails closed before DB session
    assert main(base_args) == 2
    assert "ticket" in capsys.readouterr().err.lower()

    # 2. Invalid --ticket fails closed
    with pytest.raises(DomainValidationError):
        validate_change_ticket("bad ticket")
    assert main([*base_args, "--ticket", "invalid!"]) == 2
    capsys.readouterr()

    # 3. Missing operator resolver fails closed (even with --yes and valid --ticket)
    assert main([*base_args, "--ticket", "CHG-1042"]) == 1
    assert "operator identity provider" in capsys.readouterr().err

    # 4. Untrusted operator identity fails closed
    assert (
        main([*base_args, "--ticket", "CHG-1042"], operator_resolver=_UntrustedOperatorResolver())
        == 1
    )
    assert "incomplete or untrusted" in capsys.readouterr().err

    # 5. Missing approval provider fails closed
    assert (
        main([*base_args, "--ticket", "CHG-1042"], operator_resolver=_ValidOperatorResolver()) == 1
    )
    assert "approval provider" in capsys.readouterr().err

    # 6. Self-approval (matching external_subject_id or user_id) is rejected
    assert (
        main(
            [*base_args, "--ticket", "CHG-1042"],
            operator_resolver=_ValidOperatorResolver(),
            approval_provider=_ValidApprovalProvider(
                "00000000-0000-0000-0000-000000000055", approver_uid=99
            ),
        )
        == 1
    )
    assert "Self-approval" in capsys.readouterr().err
    assert (
        main(
            [*base_args, "--ticket", "CHG-1042"],
            operator_resolver=_ValidOperatorResolver(),
            approval_provider=_ValidApprovalProvider("approver-other", approver_uid=55),
        )
        == 1
    )
    assert "Self-approval" in capsys.readouterr().err

    # 7. Approval-provider mismatch / failure is rejected
    class _MismatchedApprovalProvider:
        def verify_approval(
            self, request: ProvisioningApprovalRequest
        ) -> VerifiedProvisioningApproval:
            return VerifiedProvisioningApproval(
                approval_reference="APR-9002",
                approver_id="sec-approver",
                approver_user_id=77,
                ticket_id="CHG-9999",
                target_oid=request.target_oid,
                target_role=request.target_role,
            )

    assert (
        main(
            [*base_args, "--ticket", "CHG-1042"],
            operator_resolver=_ValidOperatorResolver(),
            approval_provider=_MismatchedApprovalProvider(),
        )
        == 1
    )
    assert "does not match" in capsys.readouterr().err
    factory_spy.assert_not_called()


def test_cli_live_provisioning_with_verified_dual_control_records_audit_and_rolls_back(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    class _ValidOperatorResolver:
        def resolve_operator(self) -> VerifiedOperator:
            return VerifiedOperator(
                user_id=55,
                external_subject_id="00000000-0000-0000-0000-000000000055",
                display_name="Ops Lead",
            )

    class _ValidApprovalProvider:
        def verify_approval(
            self, request: ProvisioningApprovalRequest
        ) -> VerifiedProvisioningApproval:
            return VerifiedProvisioningApproval(
                approval_reference="APR-2026-01",
                approver_id="sec-approver-oid",
                approver_user_id=66,
                ticket_id=request.ticket_id,
                target_oid=request.target_oid,
                target_role=request.target_role,
            )

    added_objects: list[object] = []
    mock_session = MagicMock()
    role_row = Role(role_id=4, role_name="SuperAdmin")
    mock_session.execute.return_value.scalar_one_or_none.side_effect = [role_row, None, None]
    mock_session.add.side_effect = added_objects.append

    def _assign_user_id() -> None:
        for obj in added_objects:
            if isinstance(obj, UserAccount) and obj.user_id is None:
                obj.user_id = 301

    mock_session.flush.side_effect = _assign_user_id
    ctx = MagicMock()
    ctx.__enter__.return_value = mock_session
    ctx.__exit__.return_value = False
    monkeypatch.setattr(
        "app.modules.identity.staff_cli.get_session_factory",
        MagicMock(return_value=MagicMock(return_value=ctx)),
    )

    code = main(
        [
            "--oid",
            VALID_SUP_OID,
            "--display-name",
            "Platform SuperAdmin",
            "--email",
            "superadmin@hospital.example",
            "--role",
            "SuperAdmin",
            "--ticket",
            "chg-2048",
            "--yes",
        ],
        operator_resolver=_ValidOperatorResolver(),
        approval_provider=_ValidApprovalProvider(),
    )
    assert code == 0
    out = capsys.readouterr().out
    assert "[CREATED] user_id=301" in out
    assert VALID_SUP_OID not in out

    proc_calls = [
        call.args
        for call in mock_session.execute.call_args_list
        if "sec.usp_record_global_audit_event" in str(call.args[0])
    ]
    assert len(proc_calls) == 1
    audit_params = proc_calls[0][1]
    assert audit_params["actor_user_id"] == 55
    assert "ticket=CHG-2048" in audit_params["event_summary"]
    assert "approver=sec-approver-oid" in audit_params["event_summary"]
    assert "approval_ref=APR-2026-01" in audit_params["event_summary"]
    assert audit_params["correlation_id"] is not None

    # Rollback behavior with verified authorization when commit fails
    mock_session_fail = MagicMock()
    mock_session_fail.execute.return_value.scalar_one_or_none.side_effect = [role_row, None, None]
    mock_session_fail.commit.side_effect = RuntimeError("DB commit failed")
    data = validate_staff_input(
        entra_oid=VALID_SUP_OID,
        display_name="Platform SuperAdmin",
        email="superadmin@hospital.example",
        role="SuperAdmin",
    )
    op_res, app_prov = _make_test_providers()
    with pytest.raises(RuntimeError, match="DB commit failed"):
        provision_staff_account(
            lambda: nullcontext(mock_session_fail),
            data,
            ticket="CHG-2048",
            operator_resolver=op_res,
            approval_provider=app_prov,
        )
    mock_session_fail.rollback.assert_called_once()
    # Ensure AuthorizationError is raised directly by default fail-closed orchestrator
    with pytest.raises(AuthorizationError):
        provision_staff_account(lambda: nullcontext(mock_session_fail), data, ticket="CHG-2048")


def test_provision_staff_account_rejects_missing_forged_replaced_mismatched_and_self_approved() -> (
    None
):
    data = validate_staff_input(
        entra_oid=VALID_SUP_OID,
        display_name="Platform SuperAdmin",
        email="superadmin@hospital.example",
        role="SuperAdmin",
    )
    other_oid_data = validate_staff_input(
        entra_oid=VALID_DOC_OID,
        display_name="Platform SuperAdmin",
        email="superadmin@hospital.example",
        role="SuperAdmin",
    )
    other_role_data = validate_staff_input(
        entra_oid=VALID_SUP_OID,
        display_name="Platform SuperAdmin",
        email="superadmin@hospital.example",
        role="Doctor",
    )
    factory_spy = MagicMock()

    # 1. Default fail-closed providers reject before opening any DB session
    with pytest.raises(AuthorizationError, match="operator identity provider"):
        provision_staff_account(factory_spy, data, ticket="CHG-3000")
    factory_spy.assert_not_called()

    # 2. Private _execute_staff_provisioning rejects missing authorization before DB queries
    mock_session = MagicMock()
    with pytest.raises(AuthorizationError, match="requires verified dual-control authorization"):
        _execute_staff_provisioning(mock_session, data, dry_run=False, authorization=None)
    mock_session.execute.assert_not_called()

    # 3. dataclasses.replace() cannot reuse an authorization for a different OID, role, or ticket
    op_res, app_prov = _make_test_providers()
    valid_auth = authorize_live_provisioning(
        data=data,
        ticket="CHG-3001",
        operator_resolver=op_res,
        approval_provider=app_prov,
    )

    with pytest.raises(AuthorizationError, match="target does not match"):
        _execute_staff_provisioning(
            mock_session, other_oid_data, dry_run=False, authorization=valid_auth
        )
    with pytest.raises(AuthorizationError, match="target does not match"):
        _execute_staff_provisioning(
            mock_session, other_role_data, dry_run=False, authorization=valid_auth
        )

    replaced_ticket_auth = replace(valid_auth, ticket_id="CHG-9999")
    with pytest.raises(AuthorizationError, match="does not match ticket_id"):
        _execute_staff_provisioning(
            mock_session, data, dry_run=False, authorization=replaced_ticket_auth
        )

    replaced_self_auth = replace(
        valid_auth,
        approval=replace(valid_auth.approval, approver_user_id=valid_auth.operator.user_id),
    )
    with pytest.raises(AuthorizationError, match="Self-approval"):
        _execute_staff_provisioning(
            mock_session, data, dry_run=False, authorization=replaced_self_auth
        )
    mock_session.execute.assert_not_called()

    # 4. preview_staff_provisioning (dry-run) remains read-only without authorization
    mock_session.execute.return_value.scalar_one_or_none.side_effect = [
        Role(role_id=4, role_name="SuperAdmin"),
        None,
        None,
    ]
    dry_res = preview_staff_provisioning(mock_session, data)
    assert dry_res.dry_run is True
    mock_session.commit.assert_not_called()


@pytest.mark.parametrize(
    ("approver_id", "approver_uid", "approval_ref", "should_succeed"),
    [
        ("ext-approver-1", 66, "APR-100", True),
        ("ext-approver-2", None, "APR-101", True),
        ("ext-approver-3", 0, "APR-102", False),
        ("ext-approver-4", -5, "APR-103", False),
        ("   ", 66, "APR-104", False),
        ("ext-approver-5", 66, "   ", False),
        ("00000000-0000-0000-0000-000000000055", 66, "APR-105", False),
        ("ext-approver-6", 55, "APR-106", False),
    ],
)
def test_approver_validation_enforces_positive_uid_nonempty_fields_and_no_self_approval(
    approver_id: str,
    approver_uid: int | None,
    approval_ref: str,
    should_succeed: bool,
) -> None:
    data = validate_staff_input(
        entra_oid=VALID_SUP_OID,
        display_name="Platform SuperAdmin",
        email="superadmin@hospital.example",
        role="SuperAdmin",
    )

    class _OpResolver:
        def resolve_operator(self) -> VerifiedOperator:
            return VerifiedOperator(
                user_id=55,
                external_subject_id="00000000-0000-0000-0000-000000000055",
                display_name="Unit Operator",
            )

    class _ParamApprovalProvider:
        def verify_approval(
            self, request: ProvisioningApprovalRequest
        ) -> VerifiedProvisioningApproval:
            return VerifiedProvisioningApproval(
                approval_reference=approval_ref,
                approver_id=approver_id,
                approver_user_id=approver_uid,
                ticket_id=request.ticket_id,
                target_oid=request.target_oid,
                target_role=request.target_role,
            )

    factory_spy = MagicMock()
    if should_succeed:
        auth = authorize_live_provisioning(
            data=data,
            ticket="CHG-4001",
            operator_resolver=_OpResolver(),
            approval_provider=_ParamApprovalProvider(),
        )
        assert auth.approval.approver_user_id == approver_uid
    else:
        with pytest.raises(AuthorizationError):
            provision_staff_account(
                factory_spy,
                data,
                ticket="CHG-4001",
                operator_resolver=_OpResolver(),
                approval_provider=_ParamApprovalProvider(),
            )
        factory_spy.assert_not_called()


@pytest.mark.parametrize(
    ("op_uid", "op_sub", "app_id", "app_uid", "app_ref"),
    [
        (True, "00000000-0000-0000-0000-000000000055", "ext-approver", 66, "APR-200"),
        (False, "00000000-0000-0000-0000-000000000055", "ext-approver", 66, "APR-201"),
        (55, None, "ext-approver", 66, "APR-202"),
        (55, 123, "ext-approver", 66, "APR-203"),
        (55, "00000000-0000-0000-0000-000000000055", "ext-approver", "66", "APR-204"),
        (55, "00000000-0000-0000-0000-000000000055", "ext-approver", True, "APR-205"),
        (55, "00000000-0000-0000-0000-000000000055", "ext-approver", False, "APR-206"),
        (55, "00000000-0000-0000-0000-000000000055", None, 66, "APR-207"),
        (55, "00000000-0000-0000-0000-000000000055", 999, 66, "APR-208"),
        (55, "00000000-0000-0000-0000-000000000055", "ext-approver", 66, None),
        (55, "00000000-0000-0000-0000-000000000055", "ext-approver", 66, 456),
    ],
)
def test_runtime_type_validation_rejects_bool_str_and_nonstring_fields_fail_closed(
    op_uid: object,
    op_sub: object,
    app_id: object,
    app_uid: object,
    app_ref: object,
) -> None:
    data = validate_staff_input(
        entra_oid=VALID_SUP_OID,
        display_name="Platform SuperAdmin",
        email="superadmin@hospital.example",
        role="SuperAdmin",
    )

    class _MalformedOpResolver:
        def resolve_operator(self) -> VerifiedOperator:
            return VerifiedOperator(
                user_id=op_uid,  # type: ignore[arg-type]
                external_subject_id=op_sub,  # type: ignore[arg-type]
                display_name="Malformed Operator",
            )

    class _MalformedApprovalProvider:
        def verify_approval(
            self, request: ProvisioningApprovalRequest
        ) -> VerifiedProvisioningApproval:
            return VerifiedProvisioningApproval(
                approval_reference=app_ref,  # type: ignore[arg-type]
                approver_id=app_id,  # type: ignore[arg-type]
                approver_user_id=app_uid,  # type: ignore[arg-type]
                ticket_id=request.ticket_id,
                target_oid=request.target_oid,
                target_role=request.target_role,
            )

    factory_spy = MagicMock()
    with pytest.raises(AuthorizationError):
        provision_staff_account(
            factory_spy,
            data,
            ticket="CHG-5001",
            operator_resolver=_MalformedOpResolver(),
            approval_provider=_MalformedApprovalProvider(),
        )
    factory_spy.assert_not_called()


@pytest.mark.parametrize(
    "bad_ticket",
    [123, True, False, ["CHG-1042"], {"ticket": "CHG-1042"}, None, "", "   "],
)
def test_ticket_runtime_validation_rejects_nonstring_none_and_empty_before_providers_or_db(
    bad_ticket: object,
) -> None:
    data = validate_staff_input(
        entra_oid=VALID_SUP_OID,
        display_name="Platform SuperAdmin",
        email="superadmin@hospital.example",
        role="SuperAdmin",
    )
    op_spy = MagicMock()
    app_spy = MagicMock()
    factory_spy = MagicMock()

    with pytest.raises(DomainValidationError):
        validate_change_ticket(bad_ticket)  # type: ignore[arg-type]

    with pytest.raises(DomainValidationError):
        provision_staff_account(
            factory_spy,
            data,
            ticket=bad_ticket,  # type: ignore[arg-type]
            operator_resolver=op_spy,
            approval_provider=app_spy,
        )
    op_spy.resolve_operator.assert_not_called()
    app_spy.verify_approval.assert_not_called()
    factory_spy.assert_not_called()


def test_ticket_runtime_validation_normalizes_valid_ticket() -> None:
    assert validate_change_ticket("  chg-1042  ") == "CHG-1042"
