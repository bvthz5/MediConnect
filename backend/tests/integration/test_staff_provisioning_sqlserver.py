"""Isolated SQL Server integration tests for Workforce (EntraID) staff provisioning.

Targets ONLY the disposable database ``MediConnectDev_PostM1_Test`` on ``Thaz\\MSSQLSERVER04``
at Alembic revision ``c4a9e2b17f30``. Never uses the shared engine or ``MediConnectDev``.
"""

import os
import uuid
from collections.abc import Callable, Generator, Sequence
from contextlib import contextmanager, nullcontext
from dataclasses import dataclass
from typing import Any, Literal, cast

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import ColumnElement, CursorResult, Engine, delete, or_, select, text
from sqlalchemy.orm import Session, sessionmaker

import app.database.models  # noqa: F401
from app.core.config import get_settings
from app.core.exceptions import AuthorizationError, ConflictError
from app.database.connection import create_database_engine
from app.database.session import get_db_session
from app.main import create_app
from app.modules.audit.models import AuditEvent
from app.modules.identity.models import Role, UserAccount, UserRole
from app.modules.identity.repository import SqlIdentityRepository
from app.modules.identity.service import IdentityService
from app.modules.identity.staff_cli import (
    ApprovalProvider,
    OperatorIdentityResolver,
    ProvisioningApprovalRequest,
    VerifiedOperator,
    VerifiedProvisioningApproval,
    preview_staff_provisioning,
    provision_staff_account,
    validate_staff_input,
)
from app.modules.patient.models import Patient, PatientConsent
from app.shared.constants.roles import RoleName
from app.shared.constants.statuses import AccountStatus, IdentityProvider

EXPECTED_SERVER_NAME = r"Thaz\MSSQLSERVER04"
DISPOSABLE_DB_NAME = "MediConnectDev_PostM1_Test"
PROTECTED_MAIN_DB_NAME = "MediConnectDev"
EXPECTED_ALEMBIC_REVISION = "c4a9e2b17f30"


def _build_test_providers(
    session_factory: sessionmaker[Session],
) -> tuple[OperatorIdentityResolver, ApprovalProvider]:
    """Build test operator resolver (backed by disposable DB UserID) and approval provider."""

    class _TestOperatorResolver:
        def resolve_operator(self) -> VerifiedOperator:
            with session_factory() as s:
                op_row = s.execute(
                    select(UserAccount).order_by(UserAccount.user_id).limit(1)
                ).scalar_one()
                return VerifiedOperator(
                    user_id=int(op_row.user_id),
                    external_subject_id=str(op_row.external_subject_id),
                    display_name=str(op_row.display_name),
                )

    class _TestApprovalProvider:
        def verify_approval(
            self, request: ProvisioningApprovalRequest
        ) -> VerifiedProvisioningApproval:
            return VerifiedProvisioningApproval(
                approval_reference=f"APR-{request.ticket_id}",
                approver_id="test-independent-approver",
                approver_user_id=None,
                ticket_id=request.ticket_id,
                target_oid=request.target_oid,
                target_role=request.target_role,
            )

    return _TestOperatorResolver(), _TestApprovalProvider()


pytestmark = pytest.mark.skipif(
    os.getenv("RUN_DB_INTEGRATION_TESTS") != "1",
    reason="Set RUN_DB_INTEGRATION_TESTS=1 with a running SQL Server / Azure SQL instance.",
)


@dataclass(frozen=True)
class IdentityBaselineSnapshot:
    """Complete column-level snapshot to verify exact pre/post-test database restoration."""

    alembic_revision: str
    user_accounts: tuple[tuple[int, str, str, str | None, str, str, str], ...]
    user_roles: tuple[tuple[int, int, int, str, bool], ...]
    audit_events: tuple[tuple[int, int | None, str, str, str | None, str, str, str | None], ...]
    superadmin_role_count: int


@contextmanager
def _disposable_session_factory() -> Generator[tuple[Engine, sessionmaker[Session]], None, None]:
    """Create a dedicated, short-lived engine targeting ONLY MediConnectDev_PostM1_Test."""
    disposable_settings = get_settings().model_copy(update={"db_name": DISPOSABLE_DB_NAME})
    engine = create_database_engine(settings=disposable_settings)
    factory = sessionmaker(
        bind=engine,
        autoflush=False,
        autocommit=False,
        expire_on_commit=False,
        class_=Session,
    )
    try:
        yield engine, factory
    finally:
        engine.dispose()


def _assert_disposable_sqlserver_target(session: Session) -> None:
    """Fail closed unless connected to ONLINE MediConnectDev_PostM1_Test at c4a9e2b17f30."""
    row = session.execute(
        text(
            "SELECT @@SERVERNAME, DB_NAME(), "
            "CAST(DATABASEPROPERTYEX(DB_NAME(), 'Status') AS NVARCHAR(40))"
        )
    ).one()
    server_name, db_name, db_status = str(row[0] or ""), str(row[1] or ""), str(row[2] or "")
    alembic_rev = str(
        session.execute(text("SELECT version_num FROM dbo.alembic_version")).scalar_one_or_none()
        or ""
    )

    if server_name != EXPECTED_SERVER_NAME:
        raise RuntimeError(f"SAFETY ABORT: Unexpected SQL Server instance: {server_name!r}")
    if db_name == PROTECTED_MAIN_DB_NAME:
        raise RuntimeError("SAFETY ABORT: Connected to protected MediConnectDev.")
    if db_name != DISPOSABLE_DB_NAME:
        raise RuntimeError(f"SAFETY ABORT: Unexpected target database: {db_name!r}")
    if db_status != "ONLINE":
        raise RuntimeError(f"SAFETY ABORT: Unexpected database status: {db_status!r}")
    if alembic_rev != EXPECTED_ALEMBIC_REVISION:
        raise RuntimeError(f"SAFETY ABORT: Unexpected Alembic revision: {alembic_rev!r}")


def _capture_identity_baseline(session: Session) -> IdentityBaselineSnapshot:
    """Capture all UserAccount, UserRole, and AuditEvent columns for pre/post comparison."""
    alembic_rev = str(
        session.execute(text("SELECT version_num FROM dbo.alembic_version")).scalar_one()
    )
    users = tuple(
        (
            int(u.user_id),
            str(u.identity_provider),
            str(u.external_subject_id),
            str(u.email) if u.email is not None else None,
            str(u.display_name),
            str(u.account_status),
            u.created_at.isoformat(),
        )
        for u in session.execute(select(UserAccount).order_by(UserAccount.user_id)).scalars().all()
    )
    roles = tuple(
        (
            int(ur.user_role_id),
            int(ur.user_id),
            int(ur.role_id),
            ur.assigned_at.isoformat(),
            bool(ur.is_active),
        )
        for ur in session.execute(select(UserRole).order_by(UserRole.user_role_id)).scalars().all()
    )
    audits = tuple(
        (
            int(a.audit_event_id),
            int(a.actor_user_id) if a.actor_user_id is not None else None,
            str(a.event_type),
            str(a.entity_name),
            str(a.entity_id) if a.entity_id is not None else None,
            str(a.event_summary),
            a.occurred_at.isoformat(),
            str(a.correlation_id) if a.correlation_id is not None else None,
        )
        for a in (
            session.execute(select(AuditEvent).order_by(AuditEvent.audit_event_id)).scalars().all()
        )
    )
    superadmin_count = int(
        session.execute(
            select(UserRole)
            .join(Role, Role.role_id == UserRole.role_id)
            .where(Role.role_name == RoleName.SUPER_ADMIN.value)
        )
        .scalars()
        .all()
        .__len__()
    )
    return IdentityBaselineSnapshot(
        alembic_revision=alembic_rev,
        user_accounts=users,
        user_roles=roles,
        audit_events=audits,
        superadmin_role_count=superadmin_count,
    )


def _install_disposable_db_override(
    app: FastAPI,
    session_factory: sessionmaker[Session],
) -> None:
    """Route all FastAPI get_db_session requests exclusively to the disposable database."""

    def _override_db_session() -> Generator[Session, None, None]:
        session = session_factory()
        try:
            _assert_disposable_sqlserver_target(session)
            yield session
        except Exception:
            session.rollback()
            raise
        finally:
            session.close()

    app.dependency_overrides[get_db_session] = _override_db_session


@dataclass(frozen=True)
class CleanupOutcome:
    """Auditable outcome of _cleanup_staff_oid (UNEXPECTED_REMAINDER raises RuntimeError)."""

    status: Literal["CLEANED", "ALREADY_ABSENT", "INDETERMINATE"]
    user_id_checked: int | None
    user_role_check_executed: bool
    audit_event_check_executed: bool
    deleted_audit_events: int = 0
    deleted_user_roles: int = 0
    deleted_user_accounts: int = 0


def _cleanup_staff_oid(
    session_factory: sessionmaker[Session],
    entra_oid: str,
    *,
    expected_email: str | None = None,
    known_user_id: int | None = None,
) -> CleanupOutcome:
    """FK-safe, strictly scoped cleanup of synthetic EntraID test records on the disposable DB."""
    with session_factory() as session:
        _assert_disposable_sqlserver_target(session)
        user = session.execute(
            select(UserAccount).where(
                UserAccount.identity_provider == IdentityProvider.ENTRA_ID.value,
                UserAccount.external_subject_id == entra_oid,
            )
        ).scalar_one_or_none()
        if user is None:
            # 1. UserAccount remnants (cross-provider OID, expected email, or known_user_id)
            remnant_clauses: list[ColumnElement[bool]] = [
                UserAccount.external_subject_id == entra_oid
            ]
            if expected_email is not None:
                remnant_clauses.append(UserAccount.email == expected_email)
            if known_user_id is not None:
                remnant_clauses.append(UserAccount.user_id == known_user_id)

            remnant_accounts = (
                session.execute(select(UserAccount.user_id).where(or_(*remnant_clauses)))
                .scalars()
                .all()
            )
            if remnant_accounts:
                raise RuntimeError(
                    f"UNEXPECTED_REMAINDER: remnant UserAccount rows for absent EntraID OID: "
                    f"{remnant_accounts}"
                )

            # 2. Attributable UserRole and AuditEvent checks (only when known_user_id is available)
            if known_user_id is None:
                return CleanupOutcome(
                    status="INDETERMINATE",
                    user_id_checked=None,
                    user_role_check_executed=False,
                    audit_event_check_executed=False,
                )

            remnant_roles = (
                session.execute(
                    select(UserRole.user_role_id).where(UserRole.user_id == known_user_id)
                )
                .scalars()
                .all()
            )
            if remnant_roles:
                raise RuntimeError(
                    f"UNEXPECTED_REMAINDER: remnant UserRole rows for UserID={known_user_id}: "
                    f"{remnant_roles}"
                )

            remnant_audits = (
                session.execute(
                    select(AuditEvent.audit_event_id).where(
                        or_(
                            AuditEvent.actor_user_id == known_user_id,
                            (AuditEvent.entity_name == "UserAccount")
                            & (AuditEvent.entity_id == str(known_user_id)),
                        )
                    )
                )
                .scalars()
                .all()
            )
            if remnant_audits:
                raise RuntimeError(
                    f"UNEXPECTED_REMAINDER: remnant AuditEvent rows for UserID={known_user_id}: "
                    f"{remnant_audits}"
                )

            return CleanupOutcome(
                status="ALREADY_ABSENT",
                user_id_checked=known_user_id,
                user_role_check_executed=True,
                audit_event_check_executed=True,
            )

        uid = int(user.user_id)
        try:
            matching_audit_ids = (
                session.execute(
                    select(AuditEvent.audit_event_id).where(
                        or_(
                            AuditEvent.actor_user_id == uid,
                            (AuditEvent.entity_name == "UserAccount")
                            & (AuditEvent.entity_id == str(uid)),
                        )
                    )
                )
                .scalars()
                .all()
            )
            ae_res = cast(
                CursorResult[Any],
                session.execute(
                    delete(AuditEvent).where(
                        or_(
                            AuditEvent.actor_user_id == uid,
                            (AuditEvent.entity_name == "UserAccount")
                            & (AuditEvent.entity_id == str(uid)),
                        )
                    )
                ),
            )
            if ae_res.rowcount != len(matching_audit_ids):
                raise RuntimeError(
                    f"Unexpected AuditEvent delete count: "
                    f"{ae_res.rowcount} != {len(matching_audit_ids)}"
                )

            ur_res = cast(
                CursorResult[Any],
                session.execute(delete(UserRole).where(UserRole.user_id == uid)),
            )
            if ur_res.rowcount not in (0, 1):
                raise RuntimeError(f"Unexpected UserRole delete count: {ur_res.rowcount}")

            ua_res = cast(
                CursorResult[Any],
                session.execute(
                    delete(UserAccount).where(
                        UserAccount.user_id == uid,
                        UserAccount.identity_provider == IdentityProvider.ENTRA_ID.value,
                        UserAccount.external_subject_id == entra_oid,
                    )
                ),
            )
            if ua_res.rowcount != 1:
                raise RuntimeError(f"Unexpected UserAccount delete count: {ua_res.rowcount}")
            session.commit()
            return CleanupOutcome(
                status="CLEANED",
                user_id_checked=uid,
                user_role_check_executed=True,
                audit_event_check_executed=True,
                deleted_audit_events=int(ae_res.rowcount or 0),
                deleted_user_roles=int(ur_res.rowcount or 0),
                deleted_user_accounts=int(ua_res.rowcount or 0),
            )
        except Exception:
            session.rollback()
            raise


@dataclass(frozen=True)
class CleanupTarget:
    """Target specification for independent post-test cleanup."""

    label: str
    entra_oid: str
    expected_email: str | None = None
    known_user_id: int | None = None


def _validate_cleanup_outcome(
    label: str,
    outcome: CleanupOutcome,
    *,
    known_user_id: int | None,
) -> None:
    """Explicitly validate CleanupOutcome for both known and unknown UserID paths."""
    if known_user_id is not None:
        if outcome.status not in ("CLEANED", "ALREADY_ABSENT"):
            raise RuntimeError(
                f"{label} cleanup returned unexpected status {outcome.status!r} "
                f"for known UserID={known_user_id}."
            )
        if outcome.user_id_checked != known_user_id:
            raise RuntimeError(
                f"{label} cleanup checked UserID={outcome.user_id_checked!r} "
                f"instead of expected {known_user_id}."
            )
        if not outcome.user_role_check_executed or not outcome.audit_event_check_executed:
            raise RuntimeError(
                f"{label} cleanup skipped required dependent checks "
                f"for known UserID={known_user_id}."
            )
        return

    if outcome.status == "ALREADY_ABSENT":
        if (
            outcome.user_id_checked is None
            or not outcome.user_role_check_executed
            or not outcome.audit_event_check_executed
        ):
            raise RuntimeError(
                f"{label} cleanup invalidly reported ALREADY_ABSENT with incomplete "
                f"verification fields: {outcome!r}"
            )
        return

    if outcome.status == "CLEANED":
        if (
            outcome.user_id_checked is None
            or not outcome.user_role_check_executed
            or not outcome.audit_event_check_executed
        ):
            raise RuntimeError(
                f"{label} cleanup reported CLEANED with incomplete verification fields: {outcome!r}"
            )
        return

    if outcome.status == "INDETERMINATE":
        if (
            outcome.user_id_checked is not None
            or outcome.user_role_check_executed
            or outcome.audit_event_check_executed
        ):
            raise RuntimeError(
                f"{label} cleanup reported INDETERMINATE with inconsistent flags: {outcome!r}"
            )
        return

    raise RuntimeError(f"{label} cleanup returned unknown status: {outcome.status!r}")


def _execute_independent_cleanups(
    session_factory: sessionmaker[Session],
    targets: Sequence[CleanupTarget],
    *,
    cleanup_fn: Callable[..., CleanupOutcome] = _cleanup_staff_oid,
) -> list[str]:
    """Attempt every cleanup target independently, returning formatted errors without masking."""
    errors: list[str] = []
    for target in targets:
        try:
            outcome = cleanup_fn(
                session_factory,
                target.entra_oid,
                expected_email=target.expected_email,
                known_user_id=target.known_user_id,
            )
            _validate_cleanup_outcome(
                target.label,
                outcome,
                known_user_id=target.known_user_id,
            )
        except Exception as exc:
            errors.append(f"{target.label} (oid={target.entra_oid}): {type(exc).__name__}: {exc}")
    return errors


def test_sqlserver_superadmin_provisioning_isolated() -> None:
    """Verify isolated SuperAdmin provisioning, MFA, SDR-19 denials, and exact cleanup."""
    sup_oid = str(uuid.uuid4())
    sup_email = f"synth-sup-{sup_oid}@mediconnect.invalid"

    with _disposable_session_factory() as (_engine, factory):
        with factory() as session:
            _assert_disposable_sqlserver_target(session)
            pre_baseline = _capture_identity_baseline(session)
            assert (
                session.execute(
                    select(UserAccount).where(UserAccount.external_subject_id == sup_oid)
                ).scalar_one_or_none()
                is None
            )

        app = create_app(
            settings=get_settings().model_copy(
                update={
                    "environment": "local",
                    "auth_mode": "dev_mock",
                    "dev_auth_allow_insecure_local": True,
                    "db_name": DISPOSABLE_DB_NAME,
                }
            )
        )
        local_dev_settings = get_settings().model_copy(
            update={
                "environment": "local",
                "auth_mode": "dev_mock",
                "dev_auth_allow_insecure_local": True,
                "db_name": DISPOSABLE_DB_NAME,
            }
        )
        app.dependency_overrides[get_settings] = lambda: local_dev_settings
        _install_disposable_db_override(app, factory)

        created_user_id: int | None = None
        primary_exc: BaseException | None = None
        try:
            # Verify dependency override resolves strictly to MediConnectDev_PostM1_Test
            override_gen = app.dependency_overrides[get_db_session]()
            override_session = next(override_gen)
            try:
                bound_db = override_session.execute(text("SELECT DB_NAME()")).scalar_one()
                assert bound_db == DISPOSABLE_DB_NAME
            finally:
                override_gen.close()

            sup_input = validate_staff_input(
                entra_oid=sup_oid,
                display_name="Synthetic SuperAdmin Test",
                email=sup_email,
                role="SuperAdmin",
            )
            op_res, app_prov = _build_test_providers(factory)
            res = provision_staff_account(
                factory,
                sup_input,
                ticket="TEST-1001",
                operator_resolver=op_res,
                approval_provider=app_prov,
            )
            with factory() as session:
                assert res.already_provisioned is False
                assert res.user_id is not None
                created_user_id = int(res.user_id)
                assert res.role == RoleName.SUPER_ADMIN

                # Verify exactly 1 UserAccount, 1 active SuperAdmin UserRole, and 1 AuditEvent
                created_roles = session.execute(
                    select(Role.role_name, UserRole.is_active)
                    .join(UserRole, UserRole.role_id == Role.role_id)
                    .where(UserRole.user_id == res.user_id)
                ).all()
                assert created_roles == [(RoleName.SUPER_ADMIN.value, True)]

                prov_audits = (
                    session.execute(
                        select(AuditEvent).where(
                            AuditEvent.entity_name == "UserAccount",
                            AuditEvent.entity_id == str(res.user_id),
                            AuditEvent.event_type == "StaffAccountProvisioned",
                        )
                    )
                    .scalars()
                    .all()
                )
                assert len(prov_audits) == 1

            with TestClient(app) as client:
                # Missing MFA -> 403
                no_mfa = client.get(
                    "/api/v1/identity/me",
                    headers={"Authorization": f"Bearer dev:superadmin:{sup_oid}"},
                )
                assert no_mfa.status_code == 403

                # Valid MFA -> 200 with SuperAdmin role
                me_resp = client.get(
                    "/api/v1/identity/me",
                    headers={"Authorization": f"Bearer dev:superadmin:{sup_oid}:mfa"},
                )
                assert me_resp.status_code == 200
                assert me_resp.json()["roles"] == [RoleName.SUPER_ADMIN.value]
                assert me_resp.json()["mfa_verified"] is True

                # Does not inherit HospitalAdmin dashboard or HospitalConfiguration privileges
                assert (
                    client.get(
                        "/api/v1/reporting/admin-dashboard",
                        headers={"Authorization": f"Bearer dev:superadmin:{sup_oid}:mfa"},
                    ).status_code
                    == 403
                )
                assert (
                    client.get(
                        "/api/v1/hospital/configuration",
                        headers={"Authorization": f"Bearer dev:superadmin:{sup_oid}:mfa"},
                    ).status_code
                    == 403
                )

            # Verify SDR-19 clinical resource denial on resolved SuperAdmin principal
            with factory() as session:
                svc = IdentityService(SqlIdentityRepository(session))
                from app.core.security import AuthenticatedUser

                sup_principal = svc.resolve_principal(
                    AuthenticatedUser(
                        subject_id=sup_oid,
                        identity_provider=IdentityProvider.ENTRA_ID,
                        roles=frozenset({RoleName.SUPER_ADMIN}),
                        email=sup_email,
                        display_name="Synthetic SuperAdmin Test",
                        mfa_verified=True,
                    )
                )
                with pytest.raises(AuthorizationError):
                    svc.ensure_resource_access(sup_principal, "Appointment", "read")
                with pytest.raises(AuthorizationError):
                    svc.ensure_resource_access(sup_principal, "PatientProfile", "read")
                session.commit()
        except BaseException as exc:
            primary_exc = exc
            raise
        finally:
            app.dependency_overrides.clear()
            try:
                outcome = _cleanup_staff_oid(
                    factory,
                    sup_oid,
                    expected_email=sup_email,
                    known_user_id=created_user_id,
                )
                _validate_cleanup_outcome(
                    "SuperAdmin",
                    outcome,
                    known_user_id=created_user_id,
                )
            except Exception as cleanup_exc:
                if primary_exc is not None:
                    primary_exc.add_note(
                        f"SuperAdmin cleanup failure (oid={sup_oid}): "
                        f"{type(cleanup_exc).__name__}: {cleanup_exc}"
                    )
                else:
                    raise

        with factory() as session:
            post_baseline = _capture_identity_baseline(session)
            assert post_baseline == pre_baseline


def test_sqlserver_staff_provisioning_dry_run_idempotency_conflicts_and_me() -> None:
    doc_oid = str(uuid.uuid4())
    adm_oid = str(uuid.uuid4())
    other_oid = str(uuid.uuid4())

    with _disposable_session_factory() as (_engine, factory):
        with factory() as session:
            _assert_disposable_sqlserver_target(session)

        local_dev_settings = get_settings().model_copy(
            update={
                "environment": "local",
                "auth_mode": "dev_mock",
                "dev_auth_allow_insecure_local": True,
                "db_name": DISPOSABLE_DB_NAME,
            }
        )
        app = create_app(settings=local_dev_settings)
        app.dependency_overrides[get_settings] = lambda: local_dev_settings
        _install_disposable_db_override(app, factory)

        doc_user_id: int | None = None
        adm_user_id: int | None = None
        primary_exc: BaseException | None = None
        try:
            doc_input = validate_staff_input(
                entra_oid=doc_oid,
                display_name="Dr. Synthetic Test",
                email=f"{doc_oid}@mediconnect.invalid",
                role="Doctor",
            )
            adm_input = validate_staff_input(
                entra_oid=adm_oid,
                display_name="Admin Synthetic Test",
                email=f"{adm_oid}@mediconnect.invalid",
                role="HospitalAdmin",
            )

            with factory() as session:
                dry_res = preview_staff_provisioning(session, doc_input)
                assert dry_res.dry_run is True
                assert dry_res.user_id is None
                assert dry_res.already_provisioned is False

            with factory() as session:
                assert (
                    session.execute(
                        select(UserAccount).where(UserAccount.external_subject_id == doc_oid)
                    ).scalar_one_or_none()
                    is None
                )

            op_res, app_prov = _build_test_providers(factory)
            doc_res = provision_staff_account(
                factory,
                doc_input,
                ticket="TEST-1002",
                operator_resolver=op_res,
                approval_provider=app_prov,
            )
            assert doc_res.already_provisioned is False
            assert doc_res.user_id is not None
            doc_user_id = int(doc_res.user_id)

            adm_res = provision_staff_account(
                factory,
                adm_input,
                ticket="TEST-1003",
                operator_resolver=op_res,
                approval_provider=app_prov,
            )
            assert adm_res.already_provisioned is False
            assert adm_res.user_id is not None
            adm_user_id = int(adm_res.user_id)

            with factory() as session:
                assert (
                    session.execute(
                        select(Patient).where(
                            Patient.user_id.in_([doc_res.user_id, adm_res.user_id])
                        )
                    ).scalar_one_or_none()
                    is None
                )
                assert (
                    session.execute(
                        select(PatientConsent)
                        .join(Patient, Patient.patient_id == PatientConsent.patient_id)
                        .where(Patient.user_id.in_([doc_res.user_id, adm_res.user_id]))
                    ).scalar_one_or_none()
                    is None
                )

            repeat_res = provision_staff_account(
                factory,
                doc_input,
                ticket="TEST-1002",
                operator_resolver=op_res,
                approval_provider=app_prov,
            )
            assert repeat_res.already_provisioned is True
            assert repeat_res.user_id == doc_res.user_id

            role_conflict_in = validate_staff_input(
                entra_oid=doc_oid,
                display_name="Dr. Synthetic Test",
                email=f"{doc_oid}@mediconnect.invalid",
                role="HospitalAdmin",
            )
            with pytest.raises(ConflictError, match="refusing to silently change roles"):
                provision_staff_account(
                    factory,
                    role_conflict_in,
                    ticket="TEST-1004",
                    operator_resolver=op_res,
                    approval_provider=app_prov,
                )

            meta_conflict_in = validate_staff_input(
                entra_oid=doc_oid,
                display_name="Different Name",
                email=f"{doc_oid}@mediconnect.invalid",
                role="Doctor",
            )
            with pytest.raises(ConflictError, match="metadata conflicts"):
                provision_staff_account(
                    factory,
                    meta_conflict_in,
                    ticket="TEST-1005",
                    operator_resolver=op_res,
                    approval_provider=app_prov,
                )

            email_conflict_in = validate_staff_input(
                entra_oid=other_oid,
                display_name="Other Person",
                email=f"{doc_oid}@mediconnect.invalid",
                role="Doctor",
            )
            with pytest.raises(ConflictError, match="different Object ID"):
                provision_staff_account(
                    factory,
                    email_conflict_in,
                    ticket="TEST-1006",
                    operator_resolver=op_res,
                    approval_provider=app_prov,
                )

            with factory() as session:
                adm_row = session.execute(
                    select(UserAccount).where(UserAccount.external_subject_id == adm_oid)
                ).scalar_one()
                adm_row.account_status = AccountStatus.DISABLED.value
                session.commit()

                with pytest.raises(ConflictError, match="Disabled"):
                    provision_staff_account(
                        lambda: nullcontext(session),
                        adm_input,
                        ticket="TEST-1003",
                        operator_resolver=op_res,
                        approval_provider=app_prov,
                    )

                adm_row.account_status = AccountStatus.ACTIVE.value
                session.commit()

            with TestClient(app) as client:
                doc_me = client.get(
                    "/api/v1/identity/me",
                    headers={"Authorization": f"Bearer dev:doctor:{doc_oid}:mfa"},
                )
                assert doc_me.status_code == 200
                assert doc_me.json()["roles"] == ["Doctor"]

                adm_me = client.get(
                    "/api/v1/identity/me",
                    headers={"Authorization": f"Bearer dev:hospitaladmin:{adm_oid}:mfa"},
                )
                assert adm_me.status_code == 200
                assert adm_me.json()["roles"] == ["HospitalAdmin"]
        except BaseException as exc:
            primary_exc = exc
            raise
        finally:
            app.dependency_overrides.clear()
            cleanup_errors = _execute_independent_cleanups(
                factory,
                [
                    CleanupTarget(
                        label="Doctor",
                        entra_oid=doc_oid,
                        expected_email=f"{doc_oid}@mediconnect.invalid",
                        known_user_id=doc_user_id,
                    ),
                    CleanupTarget(
                        label="HospitalAdmin",
                        entra_oid=adm_oid,
                        expected_email=f"{adm_oid}@mediconnect.invalid",
                        known_user_id=adm_user_id,
                    ),
                    CleanupTarget(
                        label="ConflictOnlyOther",
                        entra_oid=other_oid,
                        expected_email=f"{doc_oid}@mediconnect.invalid",
                        known_user_id=None,
                    ),
                ],
            )
            if cleanup_errors:
                summary = "Cleanup failures:\n" + "\n".join(cleanup_errors)
                if primary_exc is not None:
                    primary_exc.add_note(summary)
                else:
                    raise RuntimeError(summary)


def test_sqlserver_staff_provisioning_rolls_back_on_error(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify failed provisioning rolls back with zero UserAccount/UserRole/AuditEvent."""
    oid = str(uuid.uuid4())
    expected_email = f"{oid}@mediconnect.invalid"
    with _disposable_session_factory() as (_engine, factory), factory() as session:
        _assert_disposable_sqlserver_target(session)
        pre_baseline = _capture_identity_baseline(session)
        staff_input = validate_staff_input(
            entra_oid=oid,
            display_name="Rollback Staff",
            email=expected_email,
            role="Doctor",
        )
        op_res, app_prov = _build_test_providers(factory)
        original_commit = session.commit

        def failing_commit() -> None:
            raise RuntimeError("Simulated commit failure.")

        monkeypatch.setattr(session, "commit", failing_commit)
        try:
            with pytest.raises(RuntimeError, match="Simulated commit failure"):
                provision_staff_account(
                    lambda: nullcontext(session),
                    staff_input,
                    ticket="TEST-1007",
                    operator_resolver=op_res,
                    approval_provider=app_prov,
                )
        finally:
            monkeypatch.setattr(session, "commit", original_commit)

        with factory() as verify_session:
            _assert_disposable_sqlserver_target(verify_session)
            leftover = verify_session.execute(
                select(UserAccount).where(
                    or_(
                        UserAccount.external_subject_id == oid,
                        UserAccount.email == expected_email,
                    )
                )
            ).scalar_one_or_none()
            assert leftover is None
            post_baseline = _capture_identity_baseline(verify_session)
            assert post_baseline == pre_baseline
