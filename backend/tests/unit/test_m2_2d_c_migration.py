"""Non-database unit and offline-SQL tests for M2.2D-C Alembic migration."""

import importlib.util
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

MIGRATION_FILE = (
    Path(__file__).resolve().parents[2]
    / "migrations"
    / "versions"
    / "20261219_0015_d7e4b2a91c03_m2_2d_hospital_id_backfill_and_composite_constraints.py"
)

_SPEC = importlib.util.spec_from_file_location("m2_2d_c_migration", MIGRATION_FILE)
assert _SPEC is not None and _SPEC.loader is not None
MIGRATION = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(MIGRATION)


class _FakeResult:
    def __init__(self, rows: list[tuple[Any, ...]] | None = None, rowcount: int = 0) -> None:
        self._rows = rows or []
        self.rowcount = rowcount

    def all(self) -> list[tuple[Any, ...]]:
        return self._rows

    def scalar_one(self) -> Any:
        return self._rows[0][0]


class _FakeConnection:
    def __init__(self, responder: Callable[[str, dict[str, Any] | None], _FakeResult]) -> None:
        self._responder = responder
        self.executed: list[tuple[str, dict[str, Any] | None]] = []

    def execute(self, stmt: Any, params: dict[str, Any] | None = None) -> _FakeResult:
        sql_text = str(stmt)
        self.executed.append((sql_text, params))
        return self._responder(sql_text, params)


def test_migration_revision_and_parent_and_17_plus_3_tables() -> None:
    assert MIGRATION.revision == "d7e4b2a91c03"
    assert MIGRATION.down_revision == "c4a9e2b17f30"
    assert len(MIGRATION.STRICT_HOSPITAL_OWNED_TABLES) == 17
    assert len(MIGRATION.HYBRID_TABLES) == 3
    assert len(MIGRATION.ALL_HOSPITAL_ID_TABLES) == 20
    assert len(MIGRATION.PARENT_CHILD_RELATIONSHIPS) == 8


def test_resolve_active_hospital_id_fail_closed_cases() -> None:
    # Missing hospital
    missing_conn = _FakeConnection(lambda _sql, _p: _FakeResult([]))
    with pytest.raises(RuntimeError, match="does not exist"):
        MIGRATION.resolve_active_hospital_id(missing_conn, "MEDICONNECT_TEST")

    # Inactive hospital
    inactive_conn = _FakeConnection(lambda _sql, _p: _FakeResult([(1, "Inactive")]))
    with pytest.raises(RuntimeError, match="expected 'Active'"):
        MIGRATION.resolve_active_hospital_id(inactive_conn, "MEDICONNECT_TEST")

    # Duplicate HospitalCode
    dup_conn = _FakeConnection(lambda _sql, _p: _FakeResult([(1, "Active"), (2, "Active")]))
    with pytest.raises(RuntimeError, match="Ambiguous duplicate"):
        MIGRATION.resolve_active_hospital_id(dup_conn, "MEDICONNECT_TEST")

    # Valid active hospital
    ok_conn = _FakeConnection(lambda _sql, _p: _FakeResult([(7, "Active")]))
    assert MIGRATION.resolve_active_hospital_id(ok_conn, "MEDICONNECT_TEST") == 7


def test_backfill_tier_ordering_null_only_and_hybrid_preservation() -> None:
    conn = _FakeConnection(lambda _sql, _p: _FakeResult(rowcount=1))
    affected = MIGRATION.run_online_backfill(conn, default_hospital_id=5)

    assert len(affected) == 17  # 17 strict tables only; hybrid tables remain NULL
    sql_statements = [sql for sql, _ in conn.executed]

    # Every UPDATE must guard with WHERE ... HospitalID IS NULL
    for sql in sql_statements:
        assert "UPDATE " in sql
        assert "HospitalID IS NULL" in sql

    # Never blindly update hybrid tables (PatientConsent, PatientRecordAccessLog, AuditEvent)
    assert not any("PatientConsent" in sql for sql in sql_statements)
    assert not any("PatientRecordAccessLog" in sql for sql in sql_statements)
    assert not any("AuditEvent" in sql for sql in sql_statements)

    # Tier ordering: Tier 0 Department before Tier 1 DoctorDepartment;
    # Appointment -> Consultation -> Prescription -> PrescriptionItem
    idx_dept = next(i for i, s in enumerate(sql_statements) if "UPDATE dbo.[Department]" in s)
    idx_dd = next(i for i, s in enumerate(sql_statements) if "UPDATE dd SET dd.HospitalID" in s)
    idx_slot = next(i for i, s in enumerate(sql_statements) if "UPDATE dbo.[AppointmentSlot]" in s)
    idx_appt = next(i for i, s in enumerate(sql_statements) if "UPDATE a SET a.HospitalID" in s)
    idx_cons = next(i for i, s in enumerate(sql_statements) if "UPDATE c SET c.HospitalID" in s)
    idx_rx = next(i for i, s in enumerate(sql_statements) if "UPDATE p SET p.HospitalID" in s)
    idx_rxi = next(i for i, s in enumerate(sql_statements) if "UPDATE pi SET pi.HospitalID" in s)
    assert idx_dept < idx_dd
    assert idx_slot < idx_appt < idx_cons < idx_rx < idx_rxi


def test_parent_child_mismatch_and_orphan_and_duplicate_guards() -> None:
    # Mismatch on 3rd relationship
    call_idx = {"n": 0}

    def _mismatch_responder(_sql: str, _p: Any) -> _FakeResult:
        call_idx["n"] += 1
        return _FakeResult([(1 if call_idx["n"] == 3 else 0,)])

    with pytest.raises(RuntimeError, match="Parent/child HospitalID mismatch"):
        MIGRATION.assert_parent_child_consistency(_FakeConnection(_mismatch_responder))

    # Orphan / NULL check
    orphan_conn = _FakeConnection(lambda sql, _p: _FakeResult([(1 if "NOT EXISTS" in sql else 0,)]))
    with pytest.raises(RuntimeError, match="orphan HospitalID rows"):
        MIGRATION.assert_no_orphans_or_nulls(orphan_conn)

    # Duplicate composite key check
    dup_conn = _FakeConnection(lambda _sql, _p: _FakeResult([(1, "hospital.profile.name", 2)]))
    with pytest.raises(RuntimeError, match="Duplicate composite keys"):
        MIGRATION.assert_no_composite_duplicates(dup_conn)


def test_upgrade_and_downgrade_operations_and_failure_propagation(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    ops_log: list[tuple[Any, ...]] = []

    class _FakeOp:
        def __init__(self, conn: _FakeConnection) -> None:
            self._conn = conn

        def get_bind(self) -> _FakeConnection:
            return self._conn

        def drop_constraint(self, name: str, table: str, type_: str = "") -> None:
            ops_log.append(("drop_constraint", name, table, type_))

        def alter_column(self, table: str, col: str, **kwargs: Any) -> None:
            ops_log.append(("alter_column", table, col, kwargs.get("nullable")))

        def create_foreign_key(
            self, name: str, src: str, dst: str, *args: Any, **kwargs: Any
        ) -> None:
            ops_log.append(("create_foreign_key", name, src, dst, kwargs.get("ondelete")))

        def create_unique_constraint(self, name: str, table: str, cols: list[str]) -> None:
            ops_log.append(("create_unique_constraint", name, table, tuple(cols)))

    class _FakeContext:
        def is_offline_mode(self) -> bool:
            return False

        def get_x_argument(self, as_dictionary: bool = False) -> dict[str, str]:
            _ = as_dictionary
            return {"hospital_code": "MEDICONNECT_TEST"}

    def _ok_responder(sql: str, _p: Any) -> _FakeResult:
        if "FROM dbo.Hospital WHERE HospitalCode" in sql:
            return _FakeResult([(1, "Active")])
        if "HAVING COUNT(*) > 1" in sql:
            return _FakeResult([])
        if "SELECT COUNT(*)" in sql:
            return _FakeResult([(0,)])
        return _FakeResult(rowcount=1)

    fake_conn = _FakeConnection(_ok_responder)
    monkeypatch.setattr(MIGRATION, "op", _FakeOp(fake_conn))
    monkeypatch.setattr(MIGRATION, "context", _FakeContext())

    MIGRATION.upgrade()

    # 3 dropped UQs, 17 NOT NULL alterations, 20 FKs, 3 composite UQs
    dropped = [x for x in ops_log if x[0] == "drop_constraint"]
    altered_not_null = [x for x in ops_log if x[0] == "alter_column" and x[3] is False]
    fks = [x for x in ops_log if x[0] == "create_foreign_key"]
    created_uqs = [x for x in ops_log if x[0] == "create_unique_constraint"]

    assert len(dropped) == 3
    assert len(altered_not_null) == 17
    assert all(x[1] not in MIGRATION.HYBRID_TABLES for x in altered_not_null)
    assert len(fks) == 20
    assert all(x[4] == "NO ACTION" for x in fks)
    assert len(created_uqs) == 3

    # Downgrade succeeds cleanly when no cross-hospital duplicates exist
    ops_log.clear()
    MIGRATION.downgrade()
    assert len([x for x in ops_log if x[0] == "drop_constraint" and x[3] == "unique"]) == 3
    assert len([x for x in ops_log if x[0] == "drop_constraint" and x[3] == "foreignkey"]) == 20
    assert len([x for x in ops_log if x[0] == "alter_column" and x[3] is True]) == 17
    assert len([x for x in ops_log if x[0] == "create_unique_constraint"]) == 3
    assert not any("DELETE" in sql for sql, _ in fake_conn.executed)

    # Downgrade fails closed if cross-hospital duplicates exist
    dup_conn = _FakeConnection(
        lambda sql, _p: (
            _FakeResult([("Cardiology", 2)]) if "HAVING COUNT(*) > 1" in sql else _FakeResult()
        )
    )
    monkeypatch.setattr(MIGRATION, "op", _FakeOp(dup_conn))
    with pytest.raises(RuntimeError, match="DOWNGRADE ABORT"):
        MIGRATION.downgrade()


def test_offline_alembic_sql_generation_and_single_head() -> None:
    backend_dir = Path(__file__).resolve().parents[2]
    heads_proc = subprocess.run(
        [sys.executable, "-m", "alembic", "heads"],
        cwd=str(backend_dir),
        capture_output=True,
        text=True,
        check=False,
    )
    assert heads_proc.returncode == 0, heads_proc.stderr
    head_lines = [ln for ln in heads_proc.stdout.splitlines() if "(head)" in ln]
    assert len(head_lines) == 1
    assert "d5e6f7a8b9c0 (head)" in heads_proc.stdout

    up_proc = subprocess.run(
        [sys.executable, "-m", "alembic", "upgrade", "c4a9e2b17f30:d7e4b2a91c03", "--sql"],
        cwd=str(backend_dir),
        capture_output=True,
        text=True,
        check=False,
    )
    assert up_proc.returncode == 0, up_proc.stderr
    assert "UQ_HospitalConfiguration_HospitalID_ConfigKey" in up_proc.stdout
    assert "UQ_Department_HospitalID_DepartmentName" in up_proc.stdout
    assert "UQ_HospitalHoliday_HospitalID_HolidayDate" in up_proc.stdout
    assert "FK_Appointment_HospitalID_Hospital" in up_proc.stdout
    assert "WHERE HospitalID IS NULL" in up_proc.stdout

    down_proc = subprocess.run(
        [sys.executable, "-m", "alembic", "downgrade", "d7e4b2a91c03:c4a9e2b17f30", "--sql"],
        cwd=str(backend_dir),
        capture_output=True,
        text=True,
        check=False,
    )
    assert down_proc.returncode == 0, down_proc.stderr
    assert "UQ_HospitalConfiguration_ConfigKey" in down_proc.stdout


def test_pre_backfill_orphan_check_aborts_before_any_update_and_allows_nulls(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # 1. Zero orphans across all 20 tables permits continuation; NULLs do not trigger orphan check
    null_ok_conn = _FakeConnection(lambda _sql, _p: _FakeResult([(0,)]))
    MIGRATION.assert_no_orphan_hospital_ids(null_ok_conn)
    assert len(null_ok_conn.executed) == 20
    assert all("t.HospitalID IS NOT NULL" in sql for sql, _ in null_ok_conn.executed)

    # 2. Existing orphan inside upgrade() aborts BEFORE any UPDATE or DDL
    ops_log: list[str] = []

    class _FakeOp:
        def __init__(self, conn: _FakeConnection) -> None:
            self._conn = conn

        def get_bind(self) -> _FakeConnection:
            return self._conn

        def drop_constraint(self, *_args: Any, **_kwargs: Any) -> None:
            ops_log.append("drop_constraint")

        def alter_column(self, *_args: Any, **_kwargs: Any) -> None:
            ops_log.append("alter_column")

    class _FakeContext:
        def is_offline_mode(self) -> bool:
            return False

        def get_x_argument(self, as_dictionary: bool = False) -> dict[str, str]:
            _ = as_dictionary
            return {"hospital_code": "MEDICONNECT_TEST"}

    def _orphan_responder(sql: str, _p: Any) -> _FakeResult:
        if "FROM dbo.Hospital WHERE HospitalCode" in sql:
            return _FakeResult([(1, "Active")])
        if "NOT EXISTS" in sql:
            return _FakeResult([(2,)])
        return _FakeResult([(0,)])

    fake_conn = _FakeConnection(_orphan_responder)
    monkeypatch.setattr(MIGRATION, "op", _FakeOp(fake_conn))
    monkeypatch.setattr(MIGRATION, "context", _FakeContext())

    with pytest.raises(RuntimeError, match="orphan HospitalID rows"):
        MIGRATION.upgrade()

    assert not any("UPDATE " in sql for sql, _ in fake_conn.executed)
    assert ops_log == []


def test_resolve_target_hospital_code_configuration_cases(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    class _Ctx:
        def __init__(self, x_args: dict[str, str]) -> None:
            self._x = x_args

        def get_x_argument(self, as_dictionary: bool = False) -> dict[str, str]:
            _ = as_dictionary
            return self._x

    # Missing config -> explicit default test code
    monkeypatch.delenv("MEDICONNECT_BACKFILL_HOSPITAL_CODE", raising=False)
    monkeypatch.setattr(MIGRATION, "context", _Ctx({}))
    assert MIGRATION.resolve_target_hospital_code() == "MEDICONNECT_TEST"

    # Empty string and whitespace-only string in env -> fail closed
    for bad in ("", "   ", "BAD CODE"):
        monkeypatch.setenv("MEDICONNECT_BACKFILL_HOSPITAL_CODE", bad)
        monkeypatch.setattr(MIGRATION, "context", _Ctx({}))
        with pytest.raises(RuntimeError, match="Invalid MEDICONNECT_BACKFILL_HOSPITAL_CODE"):
            MIGRATION.resolve_target_hospital_code()

    # Valid env var
    monkeypatch.setenv("MEDICONNECT_BACKFILL_HOSPITAL_CODE", "HOSP_ENV")
    monkeypatch.setattr(MIGRATION, "context", _Ctx({}))
    assert MIGRATION.resolve_target_hospital_code() == "HOSP_ENV"

    # Valid explicit Alembic -x argument
    monkeypatch.delenv("MEDICONNECT_BACKFILL_HOSPITAL_CODE", raising=False)
    monkeypatch.setattr(MIGRATION, "context", _Ctx({"hospital_code": "HOSP_X"}))
    assert MIGRATION.resolve_target_hospital_code() == "HOSP_X"

    # Empty/whitespace in -x -> fail closed (does not fall back)
    for bad in ("", "  ", "BAD CODE"):
        monkeypatch.setattr(MIGRATION, "context", _Ctx({"hospital_code": bad}))
        with pytest.raises(RuntimeError, match="Invalid Alembic -x hospital_code"):
            MIGRATION.resolve_target_hospital_code()

    # Valid -x + empty/whitespace env -> fail closed (never silently ignore invalid env)
    for bad in ("", "   "):
        monkeypatch.setenv("MEDICONNECT_BACKFILL_HOSPITAL_CODE", bad)
        monkeypatch.setattr(MIGRATION, "context", _Ctx({"hospital_code": "HOSP_X"}))
        with pytest.raises(RuntimeError, match="Invalid MEDICONNECT_BACKFILL_HOSPITAL_CODE"):
            MIGRATION.resolve_target_hospital_code()

    # Empty/whitespace -x + valid env -> fail closed (never silently ignore invalid -x)
    monkeypatch.setenv("MEDICONNECT_BACKFILL_HOSPITAL_CODE", "HOSP_ENV")
    for bad in ("", "   "):
        monkeypatch.setattr(MIGRATION, "context", _Ctx({"hospital_code": bad}))
        with pytest.raises(RuntimeError, match="Invalid Alembic -x hospital_code"):
            MIGRATION.resolve_target_hospital_code()

    # Conflicting -x and env var -> fail closed
    monkeypatch.setenv("MEDICONNECT_BACKFILL_HOSPITAL_CODE", "HOSP_ENV")
    monkeypatch.setattr(MIGRATION, "context", _Ctx({"hospital_code": "HOSP_X"}))
    with pytest.raises(RuntimeError, match="Conflicting HospitalCode"):
        MIGRATION.resolve_target_hospital_code()

    # Identical valid -x and env var -> succeeds
    monkeypatch.setenv("MEDICONNECT_BACKFILL_HOSPITAL_CODE", "HOSP_SAME")
    monkeypatch.setattr(MIGRATION, "context", _Ctx({"hospital_code": "HOSP_SAME"}))
    assert MIGRATION.resolve_target_hospital_code() == "HOSP_SAME"
