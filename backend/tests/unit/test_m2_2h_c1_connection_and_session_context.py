"""Non-database unit tests for M2.2H-C1 connection lifecycle and SESSION_CONTEXT binding."""

from dataclasses import dataclass
from typing import Annotated, Any
from unittest.mock import MagicMock

import pytest
from fastapi import Depends, FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event, pool, text
from sqlalchemy.exc import DisconnectionError, SQLAlchemyError
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import Settings, get_settings
from app.core.exceptions import (
    AuthorizationError,
    DomainValidationError,
    ServiceUnavailableError,
)
from app.database.connection import (
    _register_rls_pool_hooks,
    create_database_engine,
    dispose_engine,
    get_engine,
    has_rls_pool_hooks,
)
from app.database.session import (
    bind_global_patient_session_context,
    bind_hospital_session_context,
    get_db_session,
)
from app.modules.hospital.context import HospitalContext
from app.modules.hospital.dependencies import (
    get_hospital_context_service,
    require_doctor_hospital_context,
    require_hospital_admin_context,
    require_hospital_context,
    require_hospital_roles,
    require_patient_hospital_context,
)
from app.modules.identity.dependencies import (
    get_current_principal,
    require_doctor_mfa,
    require_hospital_admin_mfa,
)
from app.modules.identity.schemas import AuthenticatedPrincipal
from app.modules.patient.dependencies import require_patient_self_principal
from app.shared.constants.roles import RoleName
from app.shared.constants.statuses import AccountStatus, IdentityProvider


def _make_settings(**overrides: Any) -> Settings:
    defaults: dict[str, Any] = {
        "environment": "test",
        "database_provider": "azure_sql",
        "database_url": (
            "mssql+pyodbc://mediconnect_app:app-secret-not-used@"
            "sql-mediconnect-test.database.windows.net:1433/MediConnectTest"
            "?driver=ODBC+Driver+18+for+SQL+Server&Encrypt=yes&TrustServerCertificate=no"
        ),
        "database_migration_url": (
            "mssql+pyodbc://mediconnect_migrator:migrator-secret-not-used@"
            "sql-mediconnect-test.database.windows.net:1433/MediConnectTest"
            "?driver=ODBC+Driver+18+for+SQL+Server&Encrypt=yes&TrustServerCertificate=no"
        ),
        "db_auth_mode": "sql_password",
        "db_rls_enabled": False,
    }
    defaults.update(overrides)
    return Settings(_env_file=None, **defaults)


def _make_principal(
    *,
    role: RoleName = RoleName.PATIENT,
    user_id: int = 101,
    patient_id: int | None = 501,
    doctor_id: int | None = None,
    account_status: AccountStatus = AccountStatus.ACTIVE,
    mfa_verified: bool = True,
) -> AuthenticatedPrincipal:
    return AuthenticatedPrincipal(
        user_id=user_id,
        subject_id="11111111-1111-4111-8111-111111111111",
        identity_provider=(
            IdentityProvider.ENTRA_EXTERNAL_ID
            if role == RoleName.PATIENT
            else IdentityProvider.ENTRA_ID
        ),
        email="user@example.org",
        display_name="Test User",
        account_status=account_status,
        roles=frozenset({role}),
        mfa_verified=mfa_verified,
        patient_id=patient_id,
        doctor_id=doctor_id,
    )


def _make_hospital_context(
    *,
    hospital_id: int = 10,
    role: RoleName = RoleName.DOCTOR,
    user_id: int = 202,
) -> HospitalContext:
    return HospitalContext(
        hospital_id=hospital_id,
        hospital_code="HOSP_A",
        hospital_name="Hospital A",
        user_id=user_id,
        effective_role=role,
        doctor_id=301 if role == RoleName.DOCTOR else None,
        patient_id=501 if role == RoleName.PATIENT else None,
    )


class _RecordingCursor:
    def __init__(
        self, calls: list[tuple[str, str]], fail_on_execute: Exception | None = None
    ) -> None:
        self._calls = calls
        self._fail_on_execute = fail_on_execute
        self.closed = False

    def execute(self, sql: str) -> None:
        self._calls.append(("execute", sql))
        if self._fail_on_execute is not None:
            raise self._fail_on_execute

    def close(self) -> None:
        self.closed = True
        self._calls.append(("cursor_close", ""))


class _RecordingDbapiConnection:
    def __init__(
        self, calls: list[tuple[str, str]], fail_on_execute: Exception | None = None
    ) -> None:
        self._calls = calls
        self._fail_on_execute = fail_on_execute
        self.closed = False
        self.rolled_back = False

    def cursor(self) -> _RecordingCursor:
        return _RecordingCursor(self._calls, fail_on_execute=self._fail_on_execute)

    def commit(self) -> None:
        self._calls.append(("commit", ""))

    def rollback(self) -> None:
        self.rolled_back = True
        self._calls.append(("rollback", ""))

    def close(self) -> None:
        self.closed = True
        self._calls.append(("close", ""))


# ---------------------------------------------------------------------------
# C1-A: Engine pooling & credential separation
# ---------------------------------------------------------------------------


def test_runtime_engine_uses_queuepool_and_app_credentials() -> None:
    dispose_engine()
    settings = _make_settings()
    engine = create_database_engine(settings)
    try:
        assert isinstance(engine.pool, pool.QueuePool)
        assert engine.url.drivername == "mssql+pyodbc"
        assert "mediconnect_app" in (engine.url.query.get("odbc_connect") or "")
        assert "mediconnect_migrator" not in (engine.url.query.get("odbc_connect") or "")
    finally:
        engine.dispose()


def test_migration_engine_uses_nullpool_and_migration_credentials() -> None:
    settings = _make_settings(db_rls_enabled=True)
    engine = create_database_engine(
        settings,
        use_migration_credentials=True,
        poolclass=pool.NullPool,
    )
    try:
        assert isinstance(engine.pool, pool.NullPool)
        odbc = engine.url.query.get("odbc_connect") or ""
        assert "mediconnect_migrator" in odbc
        assert "mediconnect_app" not in odbc
        assert not has_rls_pool_hooks(engine)
    finally:
        engine.dispose()


def test_get_engine_caches_runtime_engine_without_migration_credentials(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    dispose_engine()
    monkeypatch.setattr(
        "app.database.connection.get_settings",
        lambda: _make_settings(db_rls_enabled=False),
    )
    engine = get_engine()
    try:
        assert isinstance(engine.pool, pool.QueuePool)
        assert get_engine() is engine
        odbc = engine.url.query.get("odbc_connect") or ""
        assert "mediconnect_app" in odbc
        assert "mediconnect_migrator" not in odbc
    finally:
        dispose_engine()


# ---------------------------------------------------------------------------
# C1-B: Pool checkout/checkin cleanup & invalidation
# ---------------------------------------------------------------------------


def test_rls_pool_hooks_not_registered_when_rls_disabled() -> None:
    settings = _make_settings(db_rls_enabled=False)
    engine = create_database_engine(settings)
    try:
        assert not has_rls_pool_hooks(engine)
    finally:
        engine.dispose()


def test_rls_pool_hooks_registered_once_when_rls_enabled() -> None:
    settings = _make_settings(db_rls_enabled=True)
    engine = create_database_engine(settings)
    try:
        assert has_rls_pool_hooks(engine) is True
        # Calling registration again must be idempotent
        _register_rls_pool_hooks(engine)
        assert has_rls_pool_hooks(engine) is True
    finally:
        engine.dispose()


def test_rls_pool_hooks_execute_clear_on_checkout_and_checkin() -> None:
    calls: list[tuple[str, str]] = []
    engine = create_engine("sqlite:///:memory:")
    try:
        _register_rls_pool_hooks(engine)
        conn = _RecordingDbapiConnection(calls)
        record = MagicMock()

        engine.pool.dispatch.checkout(conn, record, None)
        engine.pool.dispatch.checkin(conn, record)

        executes = [sql for op, sql in calls if op == "execute"]
        assert executes == [
            "EXEC sec.usp_clear_tenant_context",
            "EXEC sec.usp_clear_tenant_context",
        ]
        assert not conn.closed
        record.invalidate.assert_not_called()
    finally:
        engine.dispose()


def test_rls_checkout_failure_invalidates_closes_and_raises_disconnection_error() -> None:
    calls: list[tuple[str, str]] = []
    engine = create_engine("sqlite:///:memory:")
    try:
        _register_rls_pool_hooks(engine)
        conn = _RecordingDbapiConnection(calls, fail_on_execute=RuntimeError("dbapi boom"))
        record = MagicMock()

        with pytest.raises(
            DisconnectionError,
            match="Failed to clear tenant SESSION_CONTEXT on connection checkout",
        ):
            engine.pool.dispatch.checkout(conn, record, None)

        record.invalidate.assert_called_once()
        assert conn.closed is True
    finally:
        engine.dispose()


def test_rls_checkin_failure_invalidates_closes_and_reraises() -> None:
    calls: list[tuple[str, str]] = []
    engine = create_engine("sqlite:///:memory:")
    try:
        _register_rls_pool_hooks(engine)
        conn = _RecordingDbapiConnection(calls, fail_on_execute=RuntimeError("checkin boom"))
        record = MagicMock()

        with pytest.raises(RuntimeError, match="checkin boom"):
            engine.pool.dispatch.checkin(conn, record)

        record.invalidate.assert_called_once()
        assert conn.closed is True
    finally:
        engine.dispose()


# ---------------------------------------------------------------------------
# C1-C: bind_hospital_session_context
# ---------------------------------------------------------------------------


def test_bind_hospital_session_context_executes_parameterized_procedure() -> None:
    session = MagicMock(spec=Session)
    ctx = _make_hospital_context(hospital_id=42, role=RoleName.HOSPITAL_ADMIN)

    bind_hospital_session_context(session, ctx)

    session.execute.assert_called_once()
    stmt, params = session.execute.call_args.args
    assert "EXEC sec.usp_set_hospital_context @HospitalID = :hospital_id" in str(stmt)
    assert params == {"hospital_id": 42}


@pytest.mark.parametrize("bad_context", [None, 42, "42", {"hospital_id": 42}])
def test_bind_hospital_session_context_rejects_untrusted_inputs(bad_context: Any) -> None:
    session = MagicMock(spec=Session)
    with pytest.raises(AuthorizationError):
        bind_hospital_session_context(session, bad_context)
    session.execute.assert_not_called()


def test_bind_hospital_session_context_rejects_superadmin_and_invalid_hospital_id() -> None:
    session = MagicMock(spec=Session)
    superadmin_ctx = _make_hospital_context(hospital_id=1, role=RoleName.SUPER_ADMIN)
    with pytest.raises(AuthorizationError, match="SuperAdmin"):
        bind_hospital_session_context(session, superadmin_ctx)

    bad_id_ctx = _make_hospital_context(hospital_id=0, role=RoleName.DOCTOR)
    with pytest.raises(AuthorizationError):
        bind_hospital_session_context(session, bad_id_ctx)

    bool_id_ctx = _make_hospital_context(hospital_id=True, role=RoleName.DOCTOR)  # type: ignore[arg-type]
    with pytest.raises(AuthorizationError):
        bind_hospital_session_context(session, bool_id_ctx)

    session.execute.assert_not_called()


def test_bind_hospital_session_context_fails_closed_on_sql_error() -> None:
    session = MagicMock(spec=Session)
    session.execute.side_effect = SQLAlchemyError("db error")
    ctx = _make_hospital_context(hospital_id=10, role=RoleName.DOCTOR)

    with pytest.raises(ServiceUnavailableError):
        bind_hospital_session_context(session, ctx)


# ---------------------------------------------------------------------------
# C1-D: bind_global_patient_session_context
# ---------------------------------------------------------------------------


def test_bind_global_patient_session_context_executes_parameterized_procedure() -> None:
    session = MagicMock(spec=Session)
    principal = _make_principal(role=RoleName.PATIENT, patient_id=777)

    bind_global_patient_session_context(session, principal)

    session.execute.assert_called_once()
    stmt, params = session.execute.call_args.args
    assert "EXEC sec.usp_set_global_patient_context @PatientID = :patient_id" in str(stmt)
    assert params == {"patient_id": 777}


@pytest.mark.parametrize(
    ("role", "patient_id", "status"),
    [
        (RoleName.DOCTOR, None, AccountStatus.ACTIVE),
        (RoleName.HOSPITAL_ADMIN, None, AccountStatus.ACTIVE),
        (RoleName.SUPER_ADMIN, None, AccountStatus.ACTIVE),
        (RoleName.PATIENT, 777, AccountStatus.DISABLED),
        (RoleName.PATIENT, 777, AccountStatus.PENDING),
        (RoleName.PATIENT, None, AccountStatus.ACTIVE),
        (RoleName.PATIENT, 0, AccountStatus.ACTIVE),
        (RoleName.PATIENT, -5, AccountStatus.ACTIVE),
    ],
)
def test_bind_global_patient_session_context_rejects_invalid_principals(
    role: RoleName,
    patient_id: int | None,
    status: AccountStatus,
) -> None:
    session = MagicMock(spec=Session)
    principal = _make_principal(role=role, patient_id=patient_id, account_status=status)

    with pytest.raises((AuthorizationError, DomainValidationError)):
        bind_global_patient_session_context(session, principal)
    session.execute.assert_not_called()


@pytest.mark.parametrize(
    ("roles", "doctor_id"),
    [
        (frozenset({RoleName.PATIENT, RoleName.DOCTOR}), None),
        (frozenset({RoleName.PATIENT, RoleName.HOSPITAL_ADMIN}), None),
        (frozenset({RoleName.PATIENT, RoleName.SUPER_ADMIN}), None),
        (frozenset({RoleName.PATIENT, RoleName.DOCTOR, RoleName.HOSPITAL_ADMIN}), None),
        (frozenset({RoleName.PATIENT}), 301),
    ],
)
def test_bind_global_patient_session_context_rejects_multirole_and_doctor_identity(
    roles: frozenset[RoleName],
    doctor_id: int | None,
) -> None:
    session = MagicMock(spec=Session)
    principal = AuthenticatedPrincipal(
        user_id=101,
        subject_id="11111111-1111-4111-8111-111111111111",
        identity_provider=IdentityProvider.ENTRA_EXTERNAL_ID,
        email="user@example.org",
        display_name="Multi Role User",
        account_status=AccountStatus.ACTIVE,
        roles=roles,
        mfa_verified=True,
        patient_id=777,
        doctor_id=doctor_id,
    )

    with pytest.raises(AuthorizationError):
        bind_global_patient_session_context(session, principal)
    session.execute.assert_not_called()


def test_bind_global_patient_session_context_fails_closed_on_sql_error() -> None:
    session = MagicMock(spec=Session)
    session.execute.side_effect = SQLAlchemyError("db error")
    principal = _make_principal(role=RoleName.PATIENT, patient_id=777)

    with pytest.raises(ServiceUnavailableError):
        bind_global_patient_session_context(session, principal)


# ---------------------------------------------------------------------------
# C1-E & C1-F: FastAPI dependency integration & same-connection verification
# ---------------------------------------------------------------------------


@dataclass
class _StubContextService:
    context: HospitalContext
    calls: list[str]

    def resolve_context(self, **kwargs: Any) -> HospitalContext:
        self.calls.append("resolve_context")
        return self.context


def test_hospital_dependencies_bind_on_same_connection_when_rls_enabled(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    executed: list[tuple[int, str, dict[str, Any]]] = []
    sqlite_engine = create_engine("sqlite:///:memory:")
    factory = sessionmaker(bind=sqlite_engine, autoflush=False, expire_on_commit=False)

    # Intercept SQL execution on Session so we can verify both the SQL procedure
    # and subsequent query share the exact same Session / underlying DBAPI connection.
    def _intercept_execute(
        conn: Any,
        clauseelement: Any,
        multiparams: Any,
        params: Any,
        execution_options: Any,
    ) -> tuple[Any, Any, Any]:
        sql_str = str(clauseelement)
        if sql_str.startswith("EXEC sec.usp_set_hospital_context"):
            raw_conn_id = id(conn.connection.dbapi_connection)
            executed.append((raw_conn_id, sql_str, dict(params or {})))
            # Rewrite to harmless SQLite no-op so SQLite doesn't choke on T-SQL EXEC
            return text("SELECT 1"), multiparams, params
        raw_conn_id = id(conn.connection.dbapi_connection)
        executed.append((raw_conn_id, sql_str, dict(params or {})))
        return clauseelement, multiparams, params

    event.listen(sqlite_engine, "before_execute", _intercept_execute, retval=True)

    app = FastAPI()
    principal = _make_principal(role=RoleName.DOCTOR, doctor_id=301, patient_id=None)
    ctx = _make_hospital_context(hospital_id=88, role=RoleName.DOCTOR)
    stub_service = _StubContextService(context=ctx, calls=[])

    def _override_session() -> Any:
        session = factory()
        try:
            yield session
        finally:
            session.close()

    app.dependency_overrides[get_db_session] = _override_session
    app.dependency_overrides[get_settings] = lambda: _make_settings(db_rls_enabled=True)
    app.dependency_overrides[get_current_principal] = lambda: principal
    app.dependency_overrides[require_doctor_mfa] = lambda: principal
    app.dependency_overrides[require_hospital_admin_mfa] = lambda: principal
    app.dependency_overrides[get_hospital_context_service] = lambda: stub_service  # type: ignore[assignment]

    @app.get("/test-hospital-doctor")
    def _route(
        context: Annotated[HospitalContext, Depends(require_doctor_hospital_context)],
        session: Annotated[Session, Depends(get_db_session)],
    ) -> dict[str, int]:
        stub_service.calls.append("route")
        session.execute(text("SELECT 42"))
        return {"hospital_id": context.hospital_id}

    client = TestClient(app)
    resp = client.get("/test-hospital-doctor", headers={"X-Hospital-ID": "88"})
    assert resp.status_code == 200
    assert resp.json() == {"hospital_id": 88}
    assert stub_service.calls == ["resolve_context", "route"]
    assert len(executed) == 2
    assert executed[0][0] == executed[1][0]  # Same physical DBAPI connection!
    assert "EXEC sec.usp_set_hospital_context @HospitalID = :hospital_id" in executed[0][1]
    assert executed[0][2] == {"hospital_id": 88}
    assert executed[1][1] == "SELECT 42"

    sqlite_engine.dispose()


@pytest.mark.parametrize(
    "dependency",
    [
        require_hospital_context,
        require_hospital_roles(RoleName.DOCTOR),
        require_hospital_admin_context,
        require_doctor_hospital_context,
        require_patient_hospital_context,
    ],
)
def test_all_hospital_context_dependencies_skip_binding_when_rls_disabled(
    dependency: Any,
) -> None:
    app = FastAPI()
    session = MagicMock(spec=Session)
    principal = _make_principal(role=RoleName.DOCTOR, doctor_id=301, patient_id=None)
    ctx = _make_hospital_context(hospital_id=15, role=RoleName.DOCTOR)
    stub_service = _StubContextService(context=ctx, calls=[])

    app.dependency_overrides[get_db_session] = lambda: session
    app.dependency_overrides[get_settings] = lambda: _make_settings(db_rls_enabled=False)
    app.dependency_overrides[get_current_principal] = lambda: principal
    app.dependency_overrides[require_doctor_mfa] = lambda: principal
    app.dependency_overrides[require_hospital_admin_mfa] = lambda: principal
    app.dependency_overrides[get_hospital_context_service] = lambda: stub_service  # type: ignore[assignment]

    @app.get("/test")
    def _route(context: Annotated[HospitalContext, Depends(dependency)]) -> dict[str, int]:
        return {"hospital_id": context.hospital_id}

    client = TestClient(app)
    resp = client.get("/test", headers={"X-Hospital-ID": "15"})
    assert resp.status_code == 200
    session.execute.assert_not_called()


def test_patient_self_principal_dependency_binds_only_when_rls_enabled() -> None:
    session = MagicMock(spec=Session)
    principal = _make_principal(role=RoleName.PATIENT, patient_id=909)

    result_disabled = require_patient_self_principal(
        principal=principal,
        session=session,
        settings=_make_settings(db_rls_enabled=False),
    )
    assert result_disabled is principal
    session.execute.assert_not_called()

    result_enabled = require_patient_self_principal(
        principal=principal,
        session=session,
        settings=_make_settings(db_rls_enabled=True),
    )
    assert result_enabled is principal
    session.execute.assert_called_once()
    stmt, params = session.execute.call_args.args
    assert "EXEC sec.usp_set_global_patient_context @PatientID = :patient_id" in str(stmt)
    assert params == {"patient_id": 909}
