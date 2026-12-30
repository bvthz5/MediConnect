"""Non-database unit tests for _cleanup_staff_oid missing-account orphan detection."""

import uuid
from datetime import UTC, datetime
from typing import Any

import pytest
from sqlalchemy.sql.dml import Delete

from app.modules.audit.models import AuditEvent
from app.modules.identity.models import Role, UserAccount, UserRole
from app.modules.identity.staff_cli import (
    ProvisioningApprovalRequest,
    VerifiedOperator,
    VerifiedProvisioningApproval,
    provision_staff_account,
    validate_staff_input,
)
from tests.integration.test_staff_provisioning_sqlserver import (
    DISPOSABLE_DB_NAME,
    EXPECTED_ALEMBIC_REVISION,
    EXPECTED_SERVER_NAME,
    PROTECTED_MAIN_DB_NAME,
    CleanupOutcome,
    CleanupTarget,
    IdentityBaselineSnapshot,
    _assert_disposable_sqlserver_target,
    _capture_identity_baseline,
    _cleanup_staff_oid,
    _execute_independent_cleanups,
    _validate_cleanup_outcome,
)


class _FakeResult:
    def __init__(
        self,
        *,
        one_val: Any = None,
        scalar_one_or_none_val: Any = None,
        scalars_all: list[Any] | None = None,
    ):
        self._one = one_val
        self._scalar = scalar_one_or_none_val
        self._scalars = scalars_all if scalars_all is not None else []

    def one(self) -> Any:
        return self._one

    def scalar_one(self) -> Any:
        return self._scalar

    def scalar_one_or_none(self) -> Any:
        return self._scalar

    def scalars(self) -> "_FakeResult":
        return self

    def all(self) -> list[Any]:
        return list(self._scalars)


class _FakeSession:
    def __init__(self, results: list[_FakeResult]) -> None:
        self._results = list(results)
        self.executed: list[Any] = []
        self.committed = False
        self.rolled_back = False

    def __enter__(self) -> "_FakeSession":
        return self

    def __exit__(self, *_args: Any) -> bool:
        return False

    def execute(self, stmt: Any, params: Any = None) -> _FakeResult:
        self.executed.append((stmt, params) if params is not None else stmt)
        if isinstance(stmt, Delete):
            raise AssertionError("No DELETE may execute on missing-account or remainder paths.")
        if "sec.usp_record_global_audit_event" in str(stmt):
            return _FakeResult()
        return self._results.pop(0)

    def commit(self) -> None:
        self.committed = True

    def rollback(self) -> None:
        self.rolled_back = True


def _make_factory(session: _FakeSession) -> Any:
    return lambda: session


def test_cleanup_missing_account_with_known_uid_and_zero_remnants_returns_already_absent(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        "tests.integration.test_staff_provisioning_sqlserver._assert_disposable_sqlserver_target",
        lambda _s: None,
    )
    oid = str(uuid.uuid4())
    session = _FakeSession(
        [
            _FakeResult(scalar_one_or_none_val=None),  # EntraID UserAccount lookup
            _FakeResult(scalars_all=[]),  # UserAccount remnants
            _FakeResult(scalars_all=[]),  # UserRole remnants for known_user_id
            _FakeResult(scalars_all=[]),  # AuditEvent remnants for known_user_id
        ]
    )
    outcome = _cleanup_staff_oid(
        _make_factory(session),
        oid,
        expected_email=f"synth-sup-{oid}@mediconnect.invalid",
        known_user_id=999,
    )
    assert outcome == CleanupOutcome(
        status="ALREADY_ABSENT",
        user_id_checked=999,
        user_role_check_executed=True,
        audit_event_check_executed=True,
    )
    assert len(session.executed) == 4
    assert not session.committed


def test_cleanup_missing_account_detects_oid_user_account_remnant(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        "tests.integration.test_staff_provisioning_sqlserver._assert_disposable_sqlserver_target",
        lambda _s: None,
    )
    oid = str(uuid.uuid4())
    session = _FakeSession(
        [
            _FakeResult(scalar_one_or_none_val=None),
            _FakeResult(scalars_all=[501]),  # cross-provider OID remnant
        ]
    )
    with pytest.raises(RuntimeError, match=r"UNEXPECTED_REMAINDER.*UserAccount"):
        _cleanup_staff_oid(_make_factory(session), oid, known_user_id=501)


def test_cleanup_missing_account_detects_email_user_account_remnant(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        "tests.integration.test_staff_provisioning_sqlserver._assert_disposable_sqlserver_target",
        lambda _s: None,
    )
    oid = str(uuid.uuid4())
    session = _FakeSession(
        [
            _FakeResult(scalar_one_or_none_val=None),
            _FakeResult(scalars_all=[502]),  # expected_email remnant
        ]
    )
    with pytest.raises(RuntimeError, match=r"UNEXPECTED_REMAINDER.*UserAccount"):
        _cleanup_staff_oid(
            _make_factory(session),
            oid,
            expected_email=f"synth-sup-{oid}@mediconnect.invalid",
        )


def test_cleanup_missing_account_detects_user_role_remnant_for_known_uid(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        "tests.integration.test_staff_provisioning_sqlserver._assert_disposable_sqlserver_target",
        lambda _s: None,
    )
    oid = str(uuid.uuid4())
    session = _FakeSession(
        [
            _FakeResult(scalar_one_or_none_val=None),
            _FakeResult(scalars_all=[]),
            _FakeResult(scalars_all=[77]),  # UserRole remnant
        ]
    )
    with pytest.raises(RuntimeError, match=r"UNEXPECTED_REMAINDER.*UserRole"):
        _cleanup_staff_oid(_make_factory(session), oid, known_user_id=503)


def test_cleanup_missing_account_detects_audit_event_remnant_for_known_uid(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        "tests.integration.test_staff_provisioning_sqlserver._assert_disposable_sqlserver_target",
        lambda _s: None,
    )
    oid = str(uuid.uuid4())
    session = _FakeSession(
        [
            _FakeResult(scalar_one_or_none_val=None),
            _FakeResult(scalars_all=[]),
            _FakeResult(scalars_all=[]),
            _FakeResult(scalars_all=[888]),  # AuditEvent remnant
        ]
    )
    with pytest.raises(RuntimeError, match=r"UNEXPECTED_REMAINDER.*AuditEvent"):
        _cleanup_staff_oid(_make_factory(session), oid, known_user_id=504)


def test_cleanup_missing_account_with_unknown_uid_records_unexecuted_dependent_checks(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        "tests.integration.test_staff_provisioning_sqlserver._assert_disposable_sqlserver_target",
        lambda _s: None,
    )
    oid = str(uuid.uuid4())
    session = _FakeSession(
        [
            _FakeResult(scalar_one_or_none_val=None),
            _FakeResult(scalars_all=[]),
        ]
    )
    outcome = _cleanup_staff_oid(_make_factory(session), oid, known_user_id=None)
    assert outcome == CleanupOutcome(
        status="INDETERMINATE",
        user_id_checked=None,
        user_role_check_executed=False,
        audit_event_check_executed=False,
    )
    # Only UserAccount lookup + UserAccount remnant check ran; never reports ALREADY_ABSENT
    assert len(session.executed) == 2


def test_cleanup_preserves_unrelated_audit_events_when_only_unrelated_exist(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        "tests.integration.test_staff_provisioning_sqlserver._assert_disposable_sqlserver_target",
        lambda _s: None,
    )
    oid = str(uuid.uuid4())
    known_uid = 505
    unrelated_audit = AuditEvent(
        audit_event_id=73,
        actor_user_id=101,
        event_type="AuthzRoleDenied",
        entity_name="UserRole",
        entity_id="101",
        event_summary="Unrelated audit event that must remain untouched.",
    )
    audit_store = [unrelated_audit]

    class _AuditAwareFakeSession(_FakeSession):
        def execute(self, stmt: Any) -> _FakeResult:
            self.executed.append(stmt)
            if isinstance(stmt, Delete):
                raise AssertionError("No DELETE may execute on missing-account path.")
            if len(self.executed) == 4:
                matched = [
                    a.audit_event_id
                    for a in audit_store
                    if a.actor_user_id == known_uid
                    or (a.entity_name == "UserAccount" and a.entity_id == str(known_uid))
                ]
                return _FakeResult(scalars_all=matched)
            return self._results.pop(0)

    session = _AuditAwareFakeSession(
        [
            _FakeResult(scalar_one_or_none_val=None),  # EntraID UserAccount lookup
            _FakeResult(scalars_all=[]),  # UserAccount remnants
            _FakeResult(scalars_all=[]),  # UserRole remnants
        ]
    )
    outcome = _cleanup_staff_oid(_make_factory(session), oid, known_user_id=known_uid)
    assert outcome == CleanupOutcome(
        status="ALREADY_ABSENT",
        user_id_checked=known_uid,
        user_role_check_executed=True,
        audit_event_check_executed=True,
    )
    assert not any(isinstance(s, Delete) for s in session.executed)
    assert len(audit_store) == 1
    assert audit_store[0].audit_event_id == 73


def test_cleanup_aborts_before_inspection_when_target_guard_fails(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def _fail_guard(_s: Any) -> None:
        raise RuntimeError("SAFETY ABORT: Connected to protected MediConnectDev.")

    monkeypatch.setattr(
        "tests.integration.test_staff_provisioning_sqlserver._assert_disposable_sqlserver_target",
        _fail_guard,
    )
    oid = str(uuid.uuid4())
    session = _FakeSession([])
    with pytest.raises(RuntimeError, match="SAFETY ABORT"):
        _cleanup_staff_oid(_make_factory(session), oid, known_user_id=506)
    assert session.executed == []


@pytest.mark.parametrize(
    ("server", "db", "status", "rev", "msg"),
    [
        (r"OTHER\SRV", DISPOSABLE_DB_NAME, "ONLINE", EXPECTED_ALEMBIC_REVISION, "SQL Server"),
        (
            EXPECTED_SERVER_NAME,
            PROTECTED_MAIN_DB_NAME,
            "ONLINE",
            EXPECTED_ALEMBIC_REVISION,
            "protected",
        ),
        (EXPECTED_SERVER_NAME, "OtherDB", "ONLINE", EXPECTED_ALEMBIC_REVISION, "target database"),
        (EXPECTED_SERVER_NAME, DISPOSABLE_DB_NAME, "OFFLINE", EXPECTED_ALEMBIC_REVISION, "status"),
        (EXPECTED_SERVER_NAME, DISPOSABLE_DB_NAME, "ONLINE", "874789f78b30", "Alembic"),
    ],
)
def test_target_guard_raises_runtime_error_fail_closed(
    server: str,
    db: str,
    status: str,
    rev: str,
    msg: str,
) -> None:
    session = _FakeSession(
        [
            _FakeResult(one_val=(server, db, status)),
            _FakeResult(scalar_one_or_none_val=rev),
        ]
    )
    with pytest.raises(RuntimeError, match=msg):
        _assert_disposable_sqlserver_target(session)  # type: ignore[arg-type]


@pytest.mark.parametrize("role_label", ["Doctor", "HospitalAdmin", "SuperAdmin"])
def test_validate_cleanup_outcome_known_and_unknown_userid_paths(role_label: str) -> None:
    # Known ID: CLEANED + matching UserID + both flags true -> accepted
    _validate_cleanup_outcome(
        role_label,
        CleanupOutcome(
            status="CLEANED",
            user_id_checked=42,
            user_role_check_executed=True,
            audit_event_check_executed=True,
            deleted_audit_events=1,
            deleted_user_roles=1,
            deleted_user_accounts=1,
        ),
        known_user_id=42,
    )
    # Known ID: ALREADY_ABSENT + matching UserID + both flags true -> accepted
    _validate_cleanup_outcome(
        role_label,
        CleanupOutcome(
            status="ALREADY_ABSENT",
            user_id_checked=42,
            user_role_check_executed=True,
            audit_event_check_executed=True,
        ),
        known_user_id=42,
    )
    # Known ID: INDETERMINATE -> rejected
    with pytest.raises(RuntimeError, match="unexpected status 'INDETERMINATE'"):
        _validate_cleanup_outcome(
            role_label,
            CleanupOutcome(
                status="INDETERMINATE",
                user_id_checked=None,
                user_role_check_executed=False,
                audit_event_check_executed=False,
            ),
            known_user_id=42,
        )
    # Known ID: mismatching user_id_checked -> rejected
    with pytest.raises(RuntimeError, match="instead of expected 42"):
        _validate_cleanup_outcome(
            role_label,
            CleanupOutcome(
                status="CLEANED",
                user_id_checked=99,
                user_role_check_executed=True,
                audit_event_check_executed=True,
            ),
            known_user_id=42,
        )
    # Known ID: missing dependent-check flag -> rejected
    for role_chk, audit_chk in ((False, True), (True, False)):
        with pytest.raises(RuntimeError, match="skipped required dependent checks"):
            _validate_cleanup_outcome(
                role_label,
                CleanupOutcome(
                    status="ALREADY_ABSENT",
                    user_id_checked=42,
                    user_role_check_executed=role_chk,
                    audit_event_check_executed=audit_chk,
                ),
                known_user_id=42,
            )

    # Unknown ID: CLEANED + populated user_id_checked + both flags true -> accepted
    _validate_cleanup_outcome(
        role_label,
        CleanupOutcome(
            status="CLEANED",
            user_id_checked=99,
            user_role_check_executed=True,
            audit_event_check_executed=True,
            deleted_audit_events=1,
            deleted_user_roles=1,
            deleted_user_accounts=1,
        ),
        known_user_id=None,
    )
    # Unknown ID: ALREADY_ABSENT + populated user_id_checked + both flags true -> accepted
    _validate_cleanup_outcome(
        role_label,
        CleanupOutcome(
            status="ALREADY_ABSENT",
            user_id_checked=99,
            user_role_check_executed=True,
            audit_event_check_executed=True,
        ),
        known_user_id=None,
    )
    # Unknown ID: ALREADY_ABSENT with None user_id_checked or False flags -> rejected
    for bad_uid, r_chk, a_chk in ((None, True, True), (99, False, True), (99, True, False)):
        with pytest.raises(RuntimeError, match="ALREADY_ABSENT with incomplete"):
            _validate_cleanup_outcome(
                role_label,
                CleanupOutcome(
                    status="ALREADY_ABSENT",
                    user_id_checked=bad_uid,
                    user_role_check_executed=r_chk,
                    audit_event_check_executed=a_chk,
                ),
                known_user_id=None,
            )
    # Unknown ID: INDETERMINATE + None user_id_checked + both flags false -> accepted
    _validate_cleanup_outcome(
        role_label,
        CleanupOutcome(
            status="INDETERMINATE",
            user_id_checked=None,
            user_role_check_executed=False,
            audit_event_check_executed=False,
        ),
        known_user_id=None,
    )
    # Unknown ID: INDETERMINATE with populated user_id_checked or True flags -> rejected
    for bad_uid, r_chk, a_chk in ((99, False, False), (None, True, False), (None, False, True)):
        with pytest.raises(RuntimeError, match="INDETERMINATE with inconsistent"):
            _validate_cleanup_outcome(
                role_label,
                CleanupOutcome(
                    status="INDETERMINATE",
                    user_id_checked=bad_uid,
                    user_role_check_executed=r_chk,
                    audit_event_check_executed=a_chk,
                ),
                known_user_id=None,
            )


def test_independent_cleanups_continue_after_failure_and_preserve_primary_exception() -> None:
    attempted: list[tuple[str, int | None]] = []
    doc_oid = str(uuid.uuid4())
    adm_oid = str(uuid.uuid4())
    other_oid = str(uuid.uuid4())

    def _fake_cleanup(
        _factory: Any,
        entra_oid: str,
        *,
        expected_email: str | None = None,
        known_user_id: int | None = None,
    ) -> CleanupOutcome:
        del expected_email
        attempted.append((entra_oid, known_user_id))
        if entra_oid == doc_oid:
            raise RuntimeError("Doctor cleanup failed")
        if entra_oid == adm_oid:
            return CleanupOutcome(
                status="CLEANED",
                user_id_checked=known_user_id,
                user_role_check_executed=True,
                audit_event_check_executed=True,
                deleted_audit_events=1,
                deleted_user_roles=1,
                deleted_user_accounts=1,
            )
        return CleanupOutcome(
            status="INDETERMINATE",
            user_id_checked=None,
            user_role_check_executed=False,
            audit_event_check_executed=False,
        )

    errors = _execute_independent_cleanups(
        _make_factory(_FakeSession([])),
        [
            CleanupTarget("Doctor", doc_oid, known_user_id=101),
            CleanupTarget("HospitalAdmin", adm_oid, known_user_id=102),
            CleanupTarget("ConflictOnlyOther", other_oid, known_user_id=None),
        ],
        cleanup_fn=_fake_cleanup,
    )
    # All three targets attempted even though Doctor failed
    assert attempted == [(doc_oid, 101), (adm_oid, 102), (other_oid, None)]
    assert len(errors) == 1
    assert "Doctor" in errors[0] and doc_oid in errors[0]

    # Primary test exception is preserved and annotated rather than masked
    primary_exc: BaseException | None = None
    with pytest.raises(ValueError, match="original failure") as exc_info:
        try:
            raise ValueError("original failure")
        except BaseException as exc:
            primary_exc = exc
            raise
        finally:
            if errors and primary_exc is not None:
                primary_exc.add_note("Cleanup failures:\n" + "\n".join(errors))
    assert any("Doctor cleanup failed" in note for note in exc_info.value.__notes__)


def test_provision_staff_account_rolls_back_on_commit_failure() -> None:
    oid = str(uuid.uuid4())
    staff_input = validate_staff_input(
        entra_oid=oid,
        display_name="Rollback Unit Staff",
        email=f"{oid}@mediconnect.invalid",
        role="Doctor",
    )

    class _RollbackFakeSession(_FakeSession):
        def __init__(self, results: list[_FakeResult], *, fail_on_commit: bool = True) -> None:
            super().__init__(results)
            self.fail_on_commit = fail_on_commit
            self.pending: list[Any] = []
            self.tx_flushed: list[Any] = []
            self.committed_records: list[Any] = []
            self.flushed = False

        def add(self, obj: Any) -> None:
            self.pending.append(obj)

        def get_bind(self) -> None:
            return None

        def flush(self) -> None:
            self.flushed = True
            for obj in self.pending:
                if isinstance(obj, UserAccount) and obj.user_id is None:
                    obj.user_id = 777
            self.tx_flushed.extend(self.pending)
            self.pending.clear()

        def commit(self) -> None:
            if self.fail_on_commit:
                raise RuntimeError("Simulated commit failure.")
            self.committed_records.extend(self.tx_flushed)
            self.tx_flushed.clear()
            super().commit()

        def rollback(self) -> None:
            super().rollback()
            self.pending.clear()
            self.tx_flushed.clear()

    session = _RollbackFakeSession(
        [
            _FakeResult(scalar_one_or_none_val=Role(role_id=3, role_name="Doctor")),
            _FakeResult(scalar_one_or_none_val=None),
            _FakeResult(scalar_one_or_none_val=None),
        ]
    )

    class _TestOpResolver:
        def resolve_operator(self) -> VerifiedOperator:
            return VerifiedOperator(
                user_id=55,
                external_subject_id="00000000-0000-0000-0000-000000000055",
                display_name="Unit Operator",
            )

    class _TestApprovalProvider:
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

    with pytest.raises(RuntimeError, match="Simulated commit failure"):
        provision_staff_account(
            _make_factory(session),
            staff_input,
            ticket="UNIT-1001",
            operator_resolver=_TestOpResolver(),
            approval_provider=_TestApprovalProvider(),
        )

    assert session.flushed is True
    assert session.rolled_back is True
    assert session.committed is False
    assert session.pending == []
    assert session.tx_flushed == []
    assert session.committed_records == []
    assert not any(
        isinstance(obj, (UserAccount, UserRole, AuditEvent))
        for obj in (*session.pending, *session.tx_flushed, *session.committed_records)
    )


def test_capture_identity_baseline_captures_eight_audit_fields_and_detects_changes() -> None:
    ts = datetime(2026, 12, 18, 12, 0, 0, tzinfo=UTC)
    corr_id = uuid.UUID("11111111-2222-3333-4444-555555555555")

    def _make_baseline_session(event_summary: str) -> _FakeSession:
        user = UserAccount(
            user_id=10,
            identity_provider="EntraID",
            external_subject_id="00000000-0000-0000-0000-000000000010",
            email="staff@mediconnect.invalid",
            display_name="Staff User",
            account_status="Active",
            created_at=ts,
        )
        user_role = UserRole(
            user_role_id=20,
            user_id=10,
            role_id=3,
            assigned_at=ts,
            is_active=True,
        )
        audit = AuditEvent(
            audit_event_id=30,
            actor_user_id=10,
            event_type="StaffAccountProvisioned",
            entity_name="UserAccount",
            entity_id="10",
            event_summary=event_summary,
            occurred_at=ts,
            correlation_id=corr_id,
        )
        return _FakeSession(
            [
                _FakeResult(scalar_one_or_none_val="c4a9e2b17f30"),
                _FakeResult(scalars_all=[user]),
                _FakeResult(scalars_all=[user_role]),
                _FakeResult(scalars_all=[audit]),
                _FakeResult(scalars_all=[]),
            ]
        )

    snap_before = _capture_identity_baseline(
        _make_baseline_session("Provisioned EntraID 'Doctor' UserAccount.")  # type: ignore[arg-type]
    )
    snap_after = _capture_identity_baseline(
        _make_baseline_session("Provisioned EntraID 'Doctor' UserAccount.")  # type: ignore[arg-type]
    )
    snap_changed = _capture_identity_baseline(
        _make_baseline_session("Modified AuditEvent summary.")  # type: ignore[arg-type]
    )

    assert isinstance(snap_before, IdentityBaselineSnapshot)
    assert snap_before.alembic_revision == "c4a9e2b17f30"
    assert snap_before.superadmin_role_count == 0
    assert len(snap_before.audit_events) == 1
    assert len(snap_before.audit_events[0]) == 8
    assert snap_before.audit_events[0] == (
        30,
        10,
        "StaffAccountProvisioned",
        "UserAccount",
        "10",
        "Provisioned EntraID 'Doctor' UserAccount.",
        ts.isoformat(),
        str(corr_id),
    )
    assert snap_before == snap_after
    assert snap_changed != snap_before
