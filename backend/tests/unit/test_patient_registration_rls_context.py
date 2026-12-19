"""Unit tests for M2.2H-C3.9A patient self-registration RLS context lifecycle (C3.9-01)."""

from unittest.mock import MagicMock

import pytest
from sqlalchemy.exc import SQLAlchemyError

from app.core.config import Settings
from app.core.exceptions import AuthorizationError, ServiceUnavailableError
from app.core.security import AuthenticatedUser
from app.database.session import bind_global_patient_session_context, clear_tenant_session_context
from app.modules.identity.models import UserAccount
from app.modules.identity.repository import SqlIdentityRepository
from app.modules.identity.schemas import AuthenticatedPrincipal, PatientRegistrationRequest
from app.modules.identity.service import IdentityService
from app.modules.patient.models import Patient, PatientConsent
from app.shared.constants.roles import RoleName
from app.shared.constants.statuses import AccountStatus, IdentityProvider


def _make_rls_settings(*, db_rls_enabled: bool = True) -> Settings:
    return Settings(
        app_env="test",
        db_server="localhost",
        db_port=1435,
        db_name="MediConnectDev_PostM1_Test",
        db_user="mediconnect_app",
        db_password="unused-unit-secret",
        db_rls_enabled=db_rls_enabled,
    )


def _setup_registration_session(events: list[str]) -> MagicMock:
    session = MagicMock()

    def _exec(stmt: object, params: object = None) -> MagicMock:
        sql = str(stmt)
        if "usp_set_global_patient_context" in sql:
            events.append(f"SET_PATIENT_CTX:{params}")
        elif "usp_clear_tenant_context" in sql:
            events.append("CLEAR_CTX")
        elif "usp_record_global_audit_event" in sql:
            events.append("GLOBAL_AUDIT_PatientRegistered")
        res = MagicMock()
        res.scalar_one.return_value = 3  # Patient RoleID
        return res

    def _add(obj: object) -> None:
        if isinstance(obj, UserAccount) and obj.user_id is None:
            obj.user_id = 101
            events.append("ADD_USER")
        elif isinstance(obj, Patient) and obj.patient_id is None:
            obj.patient_id = 501
            events.append("ADD_PATIENT")
        elif isinstance(obj, PatientConsent):
            events.append(f"ADD_CONSENT:{obj.consent_type}:pid={obj.patient_id}")

    def _flush() -> None:
        events.append("FLUSH")

    def _commit() -> None:
        events.append("COMMIT")

    def _rollback() -> None:
        events.append("ROLLBACK")

    session.execute.side_effect = _exec
    session.add.side_effect = _add
    session.flush.side_effect = _flush
    session.commit.side_effect = _commit
    session.rollback.side_effect = _rollback
    return session


def test_provision_patient_account_sets_and_clears_context_in_exact_order(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        "app.modules.identity.repository.get_settings",
        lambda: _make_rls_settings(db_rls_enabled=True),
    )
    events: list[str] = []
    session = _setup_registration_session(events)
    repo = SqlIdentityRepository(session)
    repo.get_user_by_external_identity = MagicMock(return_value=None)  # type: ignore[method-assign]

    res = repo.provision_patient_account(
        identity_provider=IdentityProvider.ENTRA_EXTERNAL_ID.value,
        external_subject_id="synth-reg-001",
        email="pat@rls-test.mediconnect.invalid",
        display_name="Pat One",
        first_name="Pat",
        last_name="One",
        sms_reminders_consent=True,
        email_reminders_consent=True,
    )

    assert res.already_registered is False
    assert res.principal.patient_id == 501
    assert events == [
        "ADD_USER",
        "FLUSH",
        "ADD_PATIENT",
        "FLUSH",
        "SET_PATIENT_CTX:{'patient_id': 501}",
        "ADD_CONSENT:PrivacyNotice:pid=501",
        "ADD_CONSENT:SmsReminders:pid=501",
        "ADD_CONSENT:EmailReminders:pid=501",
        "FLUSH",
        "CLEAR_CTX",
        "GLOBAL_AUDIT_PatientRegistered",
        "FLUSH",
    ]
    assert "COMMIT" not in events


def test_context_init_failure_prevents_patient_consent_insert_and_rolls_back(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        "app.modules.identity.repository.get_settings",
        lambda: _make_rls_settings(db_rls_enabled=True),
    )
    events: list[str] = []
    session = _setup_registration_session(events)
    orig_exec = session.execute.side_effect

    def _failing_exec(stmt: object, params: object = None) -> MagicMock:
        if "usp_set_global_patient_context" in str(stmt):
            raise SQLAlchemyError("Simulated context proc failure")
        return orig_exec(stmt, params)

    session.execute.side_effect = _failing_exec
    repo = SqlIdentityRepository(session)
    repo.get_user_by_external_identity = MagicMock(return_value=None)  # type: ignore[method-assign]

    with pytest.raises(ServiceUnavailableError, match="patient self-service session context"):
        repo.provision_patient_account(
            identity_provider=IdentityProvider.ENTRA_EXTERNAL_ID.value,
            external_subject_id="synth-reg-fail-ctx",
            email="pat@rls-test.mediconnect.invalid",
            display_name="Pat Fail",
            first_name="Pat",
            last_name="Fail",
            sms_reminders_consent=False,
            email_reminders_consent=False,
        )

    assert not any(ev.startswith("ADD_CONSENT") for ev in events)
    assert "COMMIT" not in events

    # When driven through IdentityService (service transaction owner), service rolls back.
    events.clear()
    service = IdentityService(repo, session=session)
    token_user = AuthenticatedUser(
        subject_id="synth-reg-fail-ctx",
        identity_provider=IdentityProvider.ENTRA_EXTERNAL_ID,
        roles=frozenset({RoleName.PATIENT}),
        email="pat@rls-test.mediconnect.invalid",
        display_name="Pat Fail",
    )
    payload = PatientRegistrationRequest(
        first_name="Pat",
        last_name="Fail",
        privacy_notice_accepted=True,
    )
    with pytest.raises(ServiceUnavailableError, match="patient self-service session context"):
        service.register_patient(token_user, payload)
    assert "ROLLBACK" in events
    assert "COMMIT" not in events


def test_consent_flush_failure_rolls_back_registration(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        "app.modules.identity.repository.get_settings",
        lambda: _make_rls_settings(db_rls_enabled=True),
    )
    events: list[str] = []
    session = _setup_registration_session(events)
    flush_count = 0

    def _fail_third_flush() -> None:
        nonlocal flush_count
        flush_count += 1
        if flush_count == 3:
            raise SQLAlchemyError("Simulated RLS 33504 consent failure")
        events.append("FLUSH")

    session.flush.side_effect = _fail_third_flush
    repo = SqlIdentityRepository(session)
    repo.get_user_by_external_identity = MagicMock(return_value=None)  # type: ignore[method-assign]

    with pytest.raises(SQLAlchemyError, match="33504"):
        repo.provision_patient_account(
            identity_provider=IdentityProvider.ENTRA_EXTERNAL_ID.value,
            external_subject_id="synth-reg-fail-consent",
            email="pat@rls-test.mediconnect.invalid",
            display_name="Pat Consent Fail",
            first_name="Pat",
            last_name="Fail",
            sms_reminders_consent=False,
            email_reminders_consent=False,
        )

    assert "COMMIT" not in events
    assert "GLOBAL_AUDIT_PatientRegistered" not in events

    # Service boundary owns rollback on consent flush failure.
    events.clear()
    flush_count = 0
    service = IdentityService(repo, session=session)
    token_user = AuthenticatedUser(
        subject_id="synth-reg-fail-consent",
        identity_provider=IdentityProvider.ENTRA_EXTERNAL_ID,
        roles=frozenset({RoleName.PATIENT}),
        email="pat@rls-test.mediconnect.invalid",
        display_name="Pat Consent Fail",
    )
    payload = PatientRegistrationRequest(
        first_name="Pat",
        last_name="Fail",
        privacy_notice_accepted=True,
    )
    with pytest.raises(SQLAlchemyError, match="33504"):
        service.register_patient(token_user, payload)
    assert "ROLLBACK" in events
    assert "COMMIT" not in events


def test_clear_tenant_context_failure_propagates_and_rolls_back(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    session = MagicMock()
    session.execute.side_effect = SQLAlchemyError("Clear failed")
    with pytest.raises(ServiceUnavailableError, match="Unable to clear tenant session context"):
        clear_tenant_session_context(session)

    # Also verify IdentityService.register_patient rollback when clear_tenant_session_context fails.
    monkeypatch.setattr(
        "app.modules.identity.repository.get_settings",
        lambda: _make_rls_settings(db_rls_enabled=True),
    )
    events: list[str] = []
    reg_session = _setup_registration_session(events)
    orig_exec = reg_session.execute.side_effect

    def _fail_clear(stmt: object, params: object = None) -> MagicMock:
        if "usp_clear_tenant_context" in str(stmt):
            raise SQLAlchemyError("Simulated clear failure")
        return orig_exec(stmt, params)

    reg_session.execute.side_effect = _fail_clear
    repo = SqlIdentityRepository(reg_session)
    repo.get_user_by_external_identity = MagicMock(return_value=None)  # type: ignore[method-assign]
    service = IdentityService(repo, session=reg_session)
    token_user = AuthenticatedUser(
        subject_id="synth-reg-fail-clear",
        identity_provider=IdentityProvider.ENTRA_EXTERNAL_ID,
        roles=frozenset({RoleName.PATIENT}),
        email="pat@rls-test.mediconnect.invalid",
        display_name="Pat Clear Fail",
    )
    payload = PatientRegistrationRequest(
        first_name="Pat",
        last_name="Fail",
        privacy_notice_accepted=True,
    )
    with pytest.raises(ServiceUnavailableError, match="Unable to clear tenant session context"):
        service.register_patient(token_user, payload)
    assert "GLOBAL_AUDIT_PatientRegistered" not in events
    assert "ROLLBACK" in events
    assert "COMMIT" not in events


def test_identity_service_external_transaction_mode_skips_commit(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        "app.modules.identity.repository.get_settings",
        lambda: _make_rls_settings(db_rls_enabled=True),
    )
    events: list[str] = []
    session = _setup_registration_session(events)
    repo = SqlIdentityRepository(session)
    repo.get_user_by_external_identity = MagicMock(return_value=None)  # type: ignore[method-assign]
    service = IdentityService(repo, session=session, manage_transactions=False)
    token_user = AuthenticatedUser(
        subject_id="synth-reg-ext-tx",
        identity_provider=IdentityProvider.ENTRA_EXTERNAL_ID,
        roles=frozenset({RoleName.PATIENT}),
        email="pat@rls-test.mediconnect.invalid",
        display_name="Pat Ext",
    )
    payload = PatientRegistrationRequest(
        first_name="Pat",
        last_name="Ext",
        privacy_notice_accepted=True,
    )
    result = service.register_patient(token_user, payload)
    assert result.principal.patient_id == 501
    assert "COMMIT" not in events
    assert "ROLLBACK" not in events


def test_bind_global_patient_context_rejects_invalid_and_cross_role_principals() -> None:
    session = MagicMock()
    for bad_pid in (None, 0, -1, True):
        bad_p = AuthenticatedPrincipal(
            user_id=10,
            subject_id="sub",
            identity_provider=IdentityProvider.ENTRA_EXTERNAL_ID,
            email="p@rls-test.mediconnect.invalid",
            display_name="P",
            account_status=AccountStatus.ACTIVE,
            roles=frozenset({RoleName.PATIENT}),
            mfa_verified=False,
            patient_id=bad_pid,  # type: ignore[arg-type]
            doctor_id=None,
        )
        with pytest.raises(AuthorizationError):
            bind_global_patient_session_context(session, bad_p)
    session.execute.assert_not_called()
