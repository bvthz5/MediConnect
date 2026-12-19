"""M2.2H-C3.7C: Mocked SQLAlchemy connection-pool & SESSION_CONTEXT isolation test harness.

Validates pool checkout/checkin cleanup, connection reuse, rollback/exception handling,
invalidation on cleanup failure, 100-transition sequential reuse, and invalid/SuperAdmin
context rejection without opening any live SQL Server connection.
"""

from contextlib import suppress
from typing import Any

import pytest
from sqlalchemy import Engine, create_engine, event, pool, text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import sessionmaker

from app.core.exceptions import AuthorizationError
from app.database.connection import _register_rls_pool_hooks, has_rls_pool_hooks
from app.database.session import (
    bind_global_patient_session_context,
    bind_hospital_session_context,
)
from app.modules.hospital.context import HospitalContext
from app.modules.identity.schemas import AuthenticatedPrincipal
from app.shared.constants.roles import RoleName
from app.shared.constants.statuses import AccountStatus, IdentityProvider
from tests.integration.security.conftest import build_two_hospital_fixture_bundle


class _SimulatedDBAPIError(Exception):
    """Simulated DBAPI error raised during SQL execution."""


class _FakeDBAPICursor:
    """Minimal DBAPI2 cursor recording executed SQL and managing simulated SESSION_CONTEXT."""

    def __init__(self, conn: "_FakeDBAPIConnection") -> None:
        self._conn = conn
        self.description: Any = None
        self.rowcount: int = -1
        self.arraysize: int = 1
        self._rows: list[tuple[Any, ...]] = []

    def execute(self, operation: str, parameters: Any = None) -> "_FakeDBAPICursor":
        self._conn.executed_sql.append((operation, parameters))
        op_upper = operation.strip().upper()

        if "USP_CLEAR_TENANT_CONTEXT" in op_upper:
            if self._conn.fail_on_clear:
                self._conn.events.append(("CLEAR_CONTEXT_FAILURE", self._conn.conn_id))
                raise _SimulatedDBAPIError("Simulated usp_clear_tenant_context failure")
            self._conn.session_context = {
                "hospital_id": None,
                "patient_id": None,
                "is_global_patient_self": None,
                "rls_bypass": 0,
            }
            self._conn.events.append(("CLEAR_CONTEXT", self._conn.conn_id))
            self.description = None
            self._rows = []
            return self

        if "USP_SET_HOSPITAL_CONTEXT" in op_upper:
            hospital_id = parameters[0] if isinstance(parameters, (list, tuple)) else None
            self._conn.session_context = {
                "hospital_id": hospital_id,
                "patient_id": None,
                "is_global_patient_self": None,
                "rls_bypass": 0,
            }
            self._conn.events.append(("REQUEST_CONTEXT_BINDING_HOSPITAL", hospital_id))
            self.description = None
            self._rows = []
            return self

        if "USP_SET_GLOBAL_PATIENT_CONTEXT" in op_upper:
            patient_id = parameters[0] if isinstance(parameters, (list, tuple)) else None
            self._conn.session_context = {
                "hospital_id": None,
                "patient_id": patient_id,
                "is_global_patient_self": 1,
                "rls_bypass": 0,
            }
            self._conn.events.append(("REQUEST_CONTEXT_BINDING_PATIENT", patient_id))
            self.description = None
            self._rows = []
            return self

        if "USP_SET_RLS_BYPASS" in op_upper:
            self._conn.events.append(("BYPASS_DENIED", self._conn.conn_id))
            raise _SimulatedDBAPIError(
                "The EXECUTE permission was denied on the object 'usp_set_rls_bypass' (229)"
            )

        if op_upper.startswith("SELECT"):
            self._conn.events.append(("APPLICATION_QUERY", dict(self._conn.session_context)))
            self.description = (("hospital_id", None, None, None, None, None, None),)
            self._rows = [(self._conn.session_context["hospital_id"],)]
            return self

        self.description = None
        self._rows = []
        return self

    def fetchall(self) -> list[tuple[Any, ...]]:
        rows = list(self._rows)
        self._rows = []
        return rows

    def fetchone(self) -> tuple[Any, ...] | None:
        if not self._rows:
            return None
        return self._rows.pop(0)

    def close(self) -> None:
        pass


class _FakeDBAPIConnection:
    """Minimal DBAPI2 connection with explicit commit/rollback/close and event log."""

    def __init__(self, conn_id: int, events: list[tuple[Any, ...]]) -> None:
        self.conn_id = conn_id
        self.events = events
        self.autocommit = False
        self.closed = False
        self.fail_on_clear = False
        self.executed_sql: list[tuple[str, Any]] = []
        self.session_context: dict[str, Any] = {
            "hospital_id": None,
            "patient_id": None,
            "is_global_patient_self": None,
            "rls_bypass": 0,
        }

    def cursor(self) -> _FakeDBAPICursor:
        if self.closed:
            raise _SimulatedDBAPIError("Connection is closed")
        return _FakeDBAPICursor(self)

    def commit(self) -> None:
        self.events.append(("COMMIT", self.conn_id))

    def rollback(self) -> None:
        # Note: SQL Server ROLLBACK does NOT clear SESSION_CONTEXT.
        self.events.append(("ROLLBACK", self.conn_id))

    def close(self) -> None:
        self.closed = True
        self.events.append(("DBAPI_CLOSE", self.conn_id))

    def create_function(self, *args: Any, **kwargs: Any) -> None:
        pass


class _FakeDBAPIModule:
    paramstyle = "qmark"
    sqlite_version_info = (3, 45, 0)
    Error = _SimulatedDBAPIError

    class OperationalError(_SimulatedDBAPIError):
        pass

    class ProgrammingError(_SimulatedDBAPIError):
        pass


def _build_mock_pooled_engine(
    *,
    events: list[tuple[Any, ...]],
    created_conns: list[_FakeDBAPIConnection],
    max_overflow: int = 0,
) -> Engine:
    """Create a QueuePool(pool_size=1) engine using fake DBAPI connections."""

    def _creator() -> _FakeDBAPIConnection:
        conn = _FakeDBAPIConnection(len(created_conns) + 1, events)
        created_conns.append(conn)
        events.append(("PHYSICAL_CONNECT", conn.conn_id))
        return conn

    # Use sqlite dialect solely for in-memory SQLAlchemy Engine/QueuePool mechanics;
    # the custom creator returns _FakeDBAPIConnection and never opens any SQLite file/socket.
    engine = create_engine(
        "sqlite://",
        module=_FakeDBAPIModule(),  # type: ignore[arg-type]
        creator=_creator,
        poolclass=pool.QueuePool,
        pool_size=1,
        max_overflow=max_overflow,
        pool_recycle=1800,
    )

    @event.listens_for(engine, "checkout")
    def _rec_checkout(_dbapi_conn: Any, conn_rec: Any, _proxy: Any) -> None:
        events.append(("CHECKOUT", conn_rec.dbapi_connection.conn_id))

    @event.listens_for(engine, "checkin")
    def _rec_checkin(dbapi_conn: Any, _conn_rec: Any) -> None:
        if dbapi_conn is not None:
            events.append(("CHECKIN", dbapi_conn.conn_id))

    @event.listens_for(engine, "invalidate")
    def _rec_invalidate(dbapi_conn: Any, _conn_rec: Any, exc: Any) -> None:
        events.append(
            ("INVALIDATE_CONNECTION", getattr(dbapi_conn, "conn_id", None), type(exc).__name__)
        )

    _register_rls_pool_hooks(engine)
    assert has_rls_pool_hooks(engine) is True
    return engine


def _hospital_ctx(*, hospital_id: int, role: RoleName = RoleName.DOCTOR) -> HospitalContext:
    return HospitalContext(
        hospital_id=hospital_id,
        hospital_code=f"SYNTH_RLS_{hospital_id}",
        hospital_name=f"Synthetic Hospital {hospital_id}",
        user_id=1000 + hospital_id,
        effective_role=role,
    )


def _patient_principal(
    *,
    patient_id: int | None = 5001,
    roles: frozenset[RoleName] = frozenset({RoleName.PATIENT}),
    doctor_id: int | None = None,
    account_status: AccountStatus = AccountStatus.ACTIVE,
) -> AuthenticatedPrincipal:
    return AuthenticatedPrincipal(
        user_id=9001,
        subject_id="synth-rls-patient-a-0005",
        identity_provider=IdentityProvider.ENTRA_EXTERNAL_ID,
        email="synth-patient-a@rls-test.mediconnect.invalid",
        display_name="Synthetic Patient",
        account_status=account_status,
        roles=roles,
        mfa_verified=False,
        patient_id=patient_id,
        doctor_id=doctor_id,
    )


def test_hospital_a_to_hospital_b_pool_reuse_orders_cleanup_before_request() -> None:
    events: list[tuple[Any, ...]] = []
    conns: list[_FakeDBAPIConnection] = []
    engine = _build_mock_pooled_engine(events=events, created_conns=conns)
    factory = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)

    # Request 1: Hospital A
    with factory() as s1:
        bind_hospital_session_context(s1, _hospital_ctx(hospital_id=101))
        val = s1.execute(text("SELECT 1")).scalar_one()
        assert val == 101
        s1.commit()

    # Request 2: Hospital B reuses the exact same physical connection
    with factory() as s2:
        # Before binding Hospital B, context must already be cleared
        assert conns[0].session_context["hospital_id"] is None
        bind_hospital_session_context(s2, _hospital_ctx(hospital_id=202))
        val = s2.execute(text("SELECT 1")).scalar_one()
        assert val == 202
        s2.commit()

    assert len(conns) == 1
    assert conns[0].session_context["hospital_id"] is None
    assert events == [
        ("PHYSICAL_CONNECT", 1),
        ("ROLLBACK", 1),
        ("CHECKOUT", 1),
        ("CLEAR_CONTEXT", 1),
        ("COMMIT", 1),
        ("REQUEST_CONTEXT_BINDING_HOSPITAL", 101),
        (
            "APPLICATION_QUERY",
            {
                "hospital_id": 101,
                "patient_id": None,
                "is_global_patient_self": None,
                "rls_bypass": 0,
            },
        ),
        ("COMMIT", 1),
        ("ROLLBACK", 1),
        ("CHECKIN", 1),
        ("CLEAR_CONTEXT", 1),
        ("COMMIT", 1),
        ("CHECKOUT", 1),
        ("CLEAR_CONTEXT", 1),
        ("COMMIT", 1),
        ("REQUEST_CONTEXT_BINDING_HOSPITAL", 202),
        (
            "APPLICATION_QUERY",
            {
                "hospital_id": 202,
                "patient_id": None,
                "is_global_patient_self": None,
                "rls_bypass": 0,
            },
        ),
        ("COMMIT", 1),
        ("ROLLBACK", 1),
        ("CHECKIN", 1),
        ("CLEAR_CONTEXT", 1),
        ("COMMIT", 1),
    ]
    engine.dispose()


def test_hospital_to_patient_and_patient_to_hospital_transitions_are_mutually_exclusive() -> None:
    events: list[tuple[Any, ...]] = []
    conns: list[_FakeDBAPIConnection] = []
    engine = _build_mock_pooled_engine(events=events, created_conns=conns)
    factory = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)

    with factory() as s1:
        bind_hospital_session_context(s1, _hospital_ctx(hospital_id=101))
        assert conns[0].session_context["hospital_id"] == 101
        assert conns[0].session_context["is_global_patient_self"] is None
        s1.commit()

    with factory() as s2:
        assert conns[0].session_context["hospital_id"] is None
        bind_global_patient_session_context(s2, _patient_principal(patient_id=5001))
        assert conns[0].session_context == {
            "hospital_id": None,
            "patient_id": 5001,
            "is_global_patient_self": 1,
            "rls_bypass": 0,
        }
        s2.commit()

    with factory() as s3:
        assert conns[0].session_context["patient_id"] is None
        assert conns[0].session_context["is_global_patient_self"] is None
        bind_hospital_session_context(s3, _hospital_ctx(hospital_id=202))
        assert conns[0].session_context == {
            "hospital_id": 202,
            "patient_id": None,
            "is_global_patient_self": None,
            "rls_bypass": 0,
        }
        s3.commit()

    assert len(conns) == 1
    engine.dispose()


def test_exception_and_rollback_require_explicit_context_cleanup() -> None:
    events: list[tuple[Any, ...]] = []
    conns: list[_FakeDBAPIConnection] = []
    engine = _build_mock_pooled_engine(events=events, created_conns=conns)
    factory = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)

    with pytest.raises(RuntimeError, match="boom"):
        s = factory()
        try:
            bind_hospital_session_context(s, _hospital_ctx(hospital_id=101))
            # Direct DBAPI rollback does NOT clear SESSION_CONTEXT
            conns[0].rollback()
            assert conns[0].session_context["hospital_id"] == 101
            raise RuntimeError("boom")
        finally:
            s.close()

    # Session close -> rollback -> checkin cleanup clears SESSION_CONTEXT
    assert conns[0].session_context["hospital_id"] is None
    rb_idx = events.index(("ROLLBACK", 1), 1)
    ci_idx = events.index(("CHECKIN", 1))
    cc_idx = events.index(("CLEAR_CONTEXT", 1), ci_idx)
    assert rb_idx < ci_idx < cc_idx
    engine.dispose()


def test_checkout_cleanup_failure_invalidates_connection_and_aborts_request() -> None:
    events: list[tuple[Any, ...]] = []
    conns: list[_FakeDBAPIConnection] = []
    engine = _build_mock_pooled_engine(events=events, created_conns=conns)
    factory = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)

    with factory() as s1:
        bind_hospital_session_context(s1, _hospital_ctx(hospital_id=101))
        s1.commit()

    # Corrupt physical connection 1 so next checkout cleanup fails;
    # QueuePool catches DisconnectionError, invalidates conn 1, and opens fresh conn 2
    conns[0].fail_on_clear = True
    events.clear()

    with factory() as s2:
        bind_hospital_session_context(s2, _hospital_ctx(hospital_id=202))
        assert s2.execute(text("SELECT 1")).scalar_one() == 202
        s2.commit()

    assert conns[0].closed is True
    assert len(conns) == 2
    assert ("CLEAR_CONTEXT_FAILURE", 1) in events
    assert any(ev[0] == "INVALIDATE_CONNECTION" and ev[1] == 1 for ev in events)
    fail_idx = events.index(("CLEAR_CONTEXT_FAILURE", 1))
    inv_idx = next(i for i, ev in enumerate(events) if ev[0] == "INVALIDATE_CONNECTION")
    phys2_idx = events.index(("PHYSICAL_CONNECT", 2))
    query_idx = next(i for i, ev in enumerate(events) if ev[0] == "APPLICATION_QUERY")
    assert fail_idx < inv_idx < phys2_idx < query_idx
    engine.dispose()


def test_checkin_cleanup_failure_invalidates_and_prevents_contaminated_reuse() -> None:
    events: list[tuple[Any, ...]] = []
    conns: list[_FakeDBAPIConnection] = []
    engine = _build_mock_pooled_engine(events=events, created_conns=conns, max_overflow=1)
    factory = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)

    s1 = factory()
    bind_hospital_session_context(s1, _hospital_ctx(hospital_id=101))
    conns[0].fail_on_clear = True

    with pytest.raises(_SimulatedDBAPIError, match="Simulated usp_clear_tenant_context failure"):
        s1.commit()
    s1.close()

    assert conns[0].closed is True
    assert any(ev[0] == "INVALIDATE_CONNECTION" and ev[1] == 1 for ev in events)

    # Subsequent request creates a fresh connection instead of reusing contaminated conn 1
    with factory() as s2:
        s2.connection()
        assert len(conns) == 2
        assert conns[1].session_context["hospital_id"] is None
    engine.dispose()


def test_100_sequential_context_transitions_on_single_physical_connection() -> None:
    events: list[tuple[Any, ...]] = []
    conns: list[_FakeDBAPIConnection] = []
    engine = _build_mock_pooled_engine(events=events, created_conns=conns)
    factory = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)
    bundle = build_two_hospital_fixture_bundle()
    assert len(bundle.hospitals) == 2

    modes = ("hosp_a", "hosp_b", "pat_a", "pat_b", "none")
    for idx in range(100):
        mode = modes[idx % len(modes)]
        with factory() as session:
            session.connection()
            # Every single request starts with completely clean context
            assert conns[0].session_context == {
                "hospital_id": None,
                "patient_id": None,
                "is_global_patient_self": None,
                "rls_bypass": 0,
            }
            if mode == "hosp_a":
                bind_hospital_session_context(session, _hospital_ctx(hospital_id=101))
                assert session.execute(text("SELECT 1")).scalar_one() == 101
            elif mode == "hosp_b":
                bind_hospital_session_context(session, _hospital_ctx(hospital_id=202))
                assert session.execute(text("SELECT 1")).scalar_one() == 202
            elif mode == "pat_a":
                bind_global_patient_session_context(session, _patient_principal(patient_id=5001))
                assert conns[0].session_context["patient_id"] == 5001
                assert conns[0].session_context["is_global_patient_self"] == 1
            elif mode == "pat_b":
                bind_global_patient_session_context(session, _patient_principal(patient_id=5002))
                assert conns[0].session_context["patient_id"] == 5002
                assert conns[0].session_context["is_global_patient_self"] == 1
            else:
                assert session.execute(text("SELECT 1")).scalar_one() is None
            session.commit()

    assert len(conns) == 1
    engine.dispose()


def test_superadmin_and_invalid_context_transitions_fail_closed() -> None:
    events: list[tuple[Any, ...]] = []
    conns: list[_FakeDBAPIConnection] = []
    engine = _build_mock_pooled_engine(events=events, created_conns=conns)
    factory = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)

    with factory() as session:
        # SuperAdmin rejected
        with pytest.raises(AuthorizationError) as exc_sa:
            bind_hospital_session_context(
                session,
                _hospital_ctx(hospital_id=101, role=RoleName.SUPER_ADMIN),
            )
        assert exc_sa.value.error_code == "superadmin_hospital_context_denied"

        # Invalid HospitalID (0, negative, bool) and missing HospitalContext
        for bad_id in (0, -5, True):
            with pytest.raises(AuthorizationError):
                bind_hospital_session_context(
                    session,
                    HospitalContext(
                        hospital_id=bad_id,  # type: ignore[arg-type]
                        hospital_code="SYNTH",
                        hospital_name="Synthetic",
                        user_id=1,
                        effective_role=RoleName.DOCTOR,
                    ),
                )
        with pytest.raises(AuthorizationError):
            bind_hospital_session_context(session, None)  # type: ignore[arg-type]

        # Patient context invalid: missing patient_id, doctor_id, inactive, multi-role
        with pytest.raises(AuthorizationError):
            bind_global_patient_session_context(session, _patient_principal(patient_id=None))
        with pytest.raises(AuthorizationError):
            bind_global_patient_session_context(session, _patient_principal(doctor_id=77))
        with pytest.raises(AuthorizationError):
            bind_global_patient_session_context(
                session,
                _patient_principal(account_status=AccountStatus.DISABLED),
            )
        with pytest.raises(AuthorizationError):
            bind_global_patient_session_context(
                session,
                _patient_principal(roles=frozenset({RoleName.PATIENT, RoleName.DOCTOR})),
            )

        # Unauthorized bypass attempt fails closed
        with pytest.raises(DBAPIError, match="229"):
            session.execute(text("EXEC sec.usp_set_rls_bypass @Enabled = 1"))

    with suppress(Exception):
        engine.dispose()
