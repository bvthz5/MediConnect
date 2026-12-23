"""Security regression tests for the centralized Microsoft Graph test-isolation guard.

Proves that automated tests can NEVER construct unrestricted live Microsoft Graph
providers, inherit live `.env` Graph credentials, invite non-routable local domains,
or invoke real Entra invitation/directory/mail endpoints — while preserving full
production functionality outside test mode.
"""

from __future__ import annotations

import ast
import sys
from pathlib import Path

import httpx
import jwt
import pytest

from app.cli.check_entra_invitations import run_entra_invitation_diagnostics
from app.core.config import Settings, get_settings
from app.core.graph_safety import (
    LiveGraphBlockedInTestError,
    is_mocked_http_client,
    is_test_execution_context,
)
from app.integrations.email import (
    DisabledEntraDirectoryProvider,
    DisabledEntraInvitationProvider,
    EntraB2BInvitationProvider,
    GraphInvitationRequest,
    GraphInvitationResult,
    MicrosoftGraphDirectoryProvider,
    MicrosoftGraphInvitationProvider,
    MicrosoftGraphMailProvider,
    TransactionalEmailMessage,
)
from app.modules.platform.router import get_directory_provider, get_invitation_provider

_SAMPLE_GRAPH_SETTINGS_KWARGS: dict[str, object] = {
    "environment": "local",
    "auth_mode": "entra",
    "email_provider": "microsoft_graph",
    "email_from_address": "admin@hospital.org",
    "graph_tenant_id": "11111111-1111-1111-1111-111111111111",
    "graph_client_id": "22222222-2222-2222-2222-222222222222",
    "graph_auth_mode": "client_secret",
    "graph_client_secret": "synthetic-test-secret-only",
    "mediconnect_invitation_redirect_url": "https://myapplications.microsoft.com",
}


def _graph_settings(**overrides: object) -> Settings:
    merged = {**_SAMPLE_GRAPH_SETTINGS_KWARGS, **overrides}
    return Settings(_env_file=None, **merged)  # type: ignore[arg-type, call-arg]


def _mock_client(status_code: int = 201, payload: dict[str, object] | None = None) -> httpx.Client:
    body = payload or {
        "id": "mock-inv-1",
        "status": "PendingAcceptance",
        "inviteRedeemUrl": "https://login.microsoftonline.com/redeem?mock=1",
        "invitedUser": {"id": "aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee"},
    }
    return httpx.Client(
        transport=httpx.MockTransport(lambda _req: httpx.Response(status_code, json=body))
    )


def _mock_token(roles: list[str] | None = None) -> str:
    return jwt.encode(
        {"aud": "https://graph.microsoft.com", "roles": roles or ["User.Invite.All", "Mail.Send"]},
        "unit-test-signing-key-at-least-32-bytes!!",
        algorithm="HS256",
    )


def test_cannot_construct_unrestricted_live_graph_providers_in_test_mode() -> None:
    """All Microsoft Graph providers fail closed at construction without mocks in test mode."""
    cfg = _graph_settings()
    real_client = httpx.Client()
    try:
        assert is_mocked_http_client(None) is False
        assert is_mocked_http_client(real_client) is False
        assert is_mocked_http_client(_mock_client()) is True

        # 1. Missing both http_client and token_provider
        with pytest.raises(LiveGraphBlockedInTestError):
            MicrosoftGraphInvitationProvider(cfg)
        with pytest.raises(LiveGraphBlockedInTestError):
            MicrosoftGraphDirectoryProvider(cfg)
        with pytest.raises(LiveGraphBlockedInTestError):
            MicrosoftGraphMailProvider(cfg)

        # 2. Providing token_provider alone without mocked http_client still fails closed
        with pytest.raises(LiveGraphBlockedInTestError):
            MicrosoftGraphInvitationProvider(cfg, token_provider=lambda: "mock-token")
        with pytest.raises(LiveGraphBlockedInTestError):
            MicrosoftGraphDirectoryProvider(cfg, token_provider=lambda: "mock-token")
        with pytest.raises(LiveGraphBlockedInTestError):
            MicrosoftGraphMailProvider(cfg, token_provider=lambda: "mock-token")

        # 3. Providing a REAL network httpx.Client (HTTPTransport) still fails closed
        with pytest.raises(LiveGraphBlockedInTestError):
            MicrosoftGraphInvitationProvider(
                cfg, http_client=real_client, token_provider=lambda: "mock-token"
            )
        with pytest.raises(LiveGraphBlockedInTestError):
            MicrosoftGraphDirectoryProvider(
                cfg, http_client=real_client, token_provider=lambda: "mock-token"
            )
        with pytest.raises(LiveGraphBlockedInTestError):
            MicrosoftGraphMailProvider(
                cfg, http_client=real_client, token_provider=lambda: "mock-token"
            )

        # 4. Providing mocked http_client alone without token_provider still fails closed
        with pytest.raises(LiveGraphBlockedInTestError):
            MicrosoftGraphInvitationProvider(cfg, http_client=_mock_client())
        with pytest.raises(LiveGraphBlockedInTestError):
            MicrosoftGraphDirectoryProvider(cfg, http_client=_mock_client())
        with pytest.raises(LiveGraphBlockedInTestError):
            MicrosoftGraphMailProvider(cfg, http_client=_mock_client())

        # 5. Router factories fail closed if live Graph settings are passed in test mode
        with pytest.raises(LiveGraphBlockedInTestError):
            get_invitation_provider(cfg)
        with pytest.raises(LiveGraphBlockedInTestError):
            get_directory_provider(cfg)
    finally:
        real_client.close()


def test_guard_does_not_rely_solely_on_pytest_current_test(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Guard remains active during collection/setup even when PYTEST_CURRENT_TEST is absent."""
    monkeypatch.delenv("PYTEST_CURRENT_TEST", raising=False)
    monkeypatch.delenv("PYTEST_VERSION", raising=False)
    monkeypatch.delenv("MEDICONNECT_TEST_MODE", raising=False)
    monkeypatch.delenv("MEDICONNECT_BLOCK_LIVE_GRAPH", raising=False)
    monkeypatch.delenv("ENVIRONMENT", raising=False)

    # Still detected via pytest/_pytest in sys.modules
    assert is_test_execution_context() is True
    with pytest.raises(LiveGraphBlockedInTestError):
        MicrosoftGraphInvitationProvider(_graph_settings())

    # Also detected explicitly via ENVIRONMENT=test or settings.environment == "test"
    monkeypatch.setattr(sys, "argv", ["python", "script.py"])
    monkeypatch.delitem(sys.modules, "pytest", raising=False)
    monkeypatch.delitem(sys.modules, "_pytest", raising=False)
    assert is_test_execution_context() is False

    assert is_test_execution_context(_graph_settings(environment="test")) is True
    monkeypatch.setenv("ENVIRONMENT", "test")
    assert is_test_execution_context() is True
    monkeypatch.delenv("ENVIRONMENT", raising=False)

    monkeypatch.setenv("MEDICONNECT_TEST_MODE", "1")
    assert is_test_execution_context() is True
    monkeypatch.delenv("MEDICONNECT_TEST_MODE", raising=False)

    monkeypatch.setenv("MEDICONNECT_BLOCK_LIVE_GRAPH", "true")
    assert is_test_execution_context() is True


def test_post_init_mutation_and_cli_diagnostics_cannot_bypass_guard() -> None:
    """Operation-level guards block create, resend, delete, restore, status, mail, and CLI."""
    cfg = _graph_settings()

    inv_provider = MicrosoftGraphInvitationProvider(
        cfg,
        http_client=_mock_client(),
        token_provider=lambda: _mock_token(),
    )
    inv_provider._http_client = None  # Simulate accidental/hostile bypass of __init__
    with pytest.raises(LiveGraphBlockedInTestError):
        inv_provider.send_invitation(
            GraphInvitationRequest(
                invited_email="admin@hospital.org",
                display_name="Admin",
                hospital_name="General Hospital",
                hospital_code="MC_GEN",
                redirect_url="https://myapplications.microsoft.com",
            )
        )

    inv_provider._http_client = _mock_client()
    inv_provider._token_provider = None
    with pytest.raises(LiveGraphBlockedInTestError):
        inv_provider._acquire_access_token()

    dir_provider = MicrosoftGraphDirectoryProvider(
        cfg,
        http_client=_mock_client(),
        token_provider=lambda: _mock_token(),
    )
    dir_provider._http_client = None
    for op in (
        lambda: dir_provider.get_user_status("aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee"),
        lambda: dir_provider.delete_user("aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee"),
        lambda: dir_provider.restore_deleted_user("aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee"),
    ):
        with pytest.raises(LiveGraphBlockedInTestError):
            op()

    mail_provider = MicrosoftGraphMailProvider(
        cfg,
        http_client=_mock_client(),
        token_provider=lambda: _mock_token(),
    )
    mail_provider._http_client = None
    with pytest.raises(LiveGraphBlockedInTestError):
        mail_provider.send_email(
            TransactionalEmailMessage(
                email_type="onboarding_notification",
                recipient_email="admin@hospital.org",
                recipient_name="Admin",
                subject="Test",
                plain_body="Test",
            )
        )

    # CLI diagnostic utility fails closed in tests unless mocked client + token are passed
    with pytest.raises(LiveGraphBlockedInTestError):
        run_entra_invitation_diagnostics(settings=cfg)

    # CLI works cleanly when explicit mocked client + token_provider are passed
    cli_client = httpx.Client(
        transport=httpx.MockTransport(
            lambda _req: httpx.Response(403, headers={"request-id": "mock-cli-req"})
        )
    )
    try:
        report = run_entra_invitation_diagnostics(
            settings=cfg,
            http_client=cli_client,
            token_provider=lambda: _mock_token(["User.Invite.All"]),
        )
        assert report.token_acquired is True
        assert report.has_user_invite_all is True
    finally:
        cli_client.close()


def test_real_dotenv_graph_credentials_are_never_loaded_in_test_mode(tmp_path: Path) -> None:
    """`.env` Graph/email credentials are stripped automatically during test execution."""
    fake_dotenv = tmp_path / ".env"
    fake_dotenv.write_text(
        "\n".join(
            [
                "ENVIRONMENT=local",
                "EMAIL_PROVIDER=microsoft_graph",
                "EMAIL_BRANDED_PROVIDER=resend",
                "EMAIL_FROM_ADDRESS=real.admin@contoso.onmicrosoft.com",
                "EMAIL_API_KEY=re_live_should_never_load",
                "GRAPH_TENANT_ID=0fce2308-ea37-48d6-9489-e2f6db9686ca",
                "GRAPH_CLIENT_ID=d567ba58-9dfa-472c-87da-00e47199fb4b",
                "GRAPH_AUTH_MODE=client_secret",
                "GRAPH_CLIENT_SECRET=live-secret-must-never-load",
                "ACS_EMAIL_CONNECTION_STRING=endpoint=https://live/;accesskey=secret",
            ]
        ),
        encoding="utf-8",
    )

    loaded = Settings(_env_file=str(fake_dotenv))  # type: ignore[call-arg]
    assert loaded.email_provider == "none"
    assert loaded.is_graph_invitation_configured is False
    assert loaded.graph_tenant_id == ""
    assert loaded.graph_client_id == ""
    assert loaded.graph_client_secret is None
    assert loaded.email_api_key is None
    assert loaded.acs_email_connection_string is None

    # Default get_settings() during pytest also never inherits real .env Graph credentials
    get_settings.cache_clear()
    default_settings = get_settings()
    assert default_settings.email_provider == "none"
    assert default_settings.is_graph_invitation_configured is False
    assert default_settings.graph_client_secret is None


def test_non_routable_domains_blocked_before_token_and_http_on_graph_providers() -> None:
    """All reserved non-routable local domains are rejected before token or HTTP calls."""
    token_calls = 0
    http_calls = 0

    def _forbid_token() -> str:
        nonlocal token_calls
        token_calls += 1
        raise AssertionError("Token acquisition must not occur for non-routable domains.")

    def _forbid_http(request: httpx.Request) -> httpx.Response:
        nonlocal http_calls
        http_calls += 1
        raise AssertionError(f"HTTP call must not occur for non-routable domain: {request.url}")

    cfg = _graph_settings()
    client = httpx.Client(transport=httpx.MockTransport(_forbid_http))
    try:
        inv_provider = MicrosoftGraphInvitationProvider(
            cfg, http_client=client, token_provider=_forbid_token
        )
        mail_provider = MicrosoftGraphMailProvider(
            cfg, http_client=client, token_provider=_forbid_token
        )
        for domain in (
            "mediconnect.local",
            "sub.localhost",
            "tenant.invalid",
            "corp.internal",
            "office.lan",
            "router.home.arpa",
        ):
            email = f"synthetic.user@{domain}"
            inv_res = inv_provider.send_invitation(
                GraphInvitationRequest(
                    invited_email=email,
                    display_name="Synthetic",
                    hospital_name="Test Hospital",
                    hospital_code="MC_T",
                    redirect_url="https://myapplications.microsoft.com",
                )
            )
            assert inv_res.outcome == "delivery_failed"
            assert inv_res.error_code == "non_routable_recipient_domain"

            mail_res = mail_provider.send_email(
                TransactionalEmailMessage(
                    email_type="onboarding_notification",
                    recipient_email=email,
                    recipient_name="Synthetic",
                    subject="Test",
                    plain_body="Test",
                )
            )
            assert mail_res.accepted is False
            assert mail_res.error_code == "non_routable_recipient_domain"

        assert token_calls == 0
        assert http_calls == 0
    finally:
        client.close()


def test_fake_and_disabled_providers_and_dependency_overrides_work_normally() -> None:
    """Fake providers, disabled providers, and mocked Graph providers operate cleanly in tests."""
    disabled_cfg = Settings(
        _env_file=None,  # type: ignore[call-arg]
        environment="local",
        auth_mode="dev_mock",
        dev_auth_allow_insecure_local=True,
        email_provider="none",
    )
    inv_from_router = get_invitation_provider(disabled_cfg)
    dir_from_router = get_directory_provider(disabled_cfg)
    assert isinstance(inv_from_router, DisabledEntraInvitationProvider)
    assert isinstance(dir_from_router, DisabledEntraDirectoryProvider)

    res = inv_from_router.send_invitation(
        GraphInvitationRequest(
            invited_email="admin@hospital.org",
            display_name="Admin",
            hospital_name="Hospital",
            hospital_code="MC_H",
            redirect_url="https://myapplications.microsoft.com",
        )
    )
    assert res.outcome == "not_configured"
    assert (
        dir_from_router.get_user_status("aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee").status
        == "not_configured"
    )
    assert (
        dir_from_router.delete_user("aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee").outcome
        == "not_configured"
    )

    class _FakeInviteProvider(EntraB2BInvitationProvider):
        def __init__(self) -> None:
            self.sent: list[str] = []

        def send_invitation(self, request: GraphInvitationRequest) -> GraphInvitationResult:
            self.sent.append(request.invited_email)
            return GraphInvitationResult(
                outcome="invitation_created",
                http_status=201,
                graph_invitation_id="fake-inv-1",
                invited_user_oid="fake-oid-1",
            )

    fake = _FakeInviteProvider()
    fake_res = fake.send_invitation(
        GraphInvitationRequest(
            invited_email="doctor@hospital.org",
            display_name="Doctor",
            hospital_name="Hospital",
            hospital_code="MC_H",
            redirect_url="https://myapplications.microsoft.com",
        )
    )
    assert fake_res.outcome == "invitation_created"
    assert fake.sent == ["doctor@hospital.org"]


def test_production_graph_providers_remain_constructible_outside_test_mode(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Outside test execution contexts, production Graph providers construct without error."""
    monkeypatch.delenv("PYTEST_CURRENT_TEST", raising=False)
    monkeypatch.delenv("PYTEST_VERSION", raising=False)
    monkeypatch.delenv("MEDICONNECT_TEST_MODE", raising=False)
    monkeypatch.delenv("MEDICONNECT_BLOCK_LIVE_GRAPH", raising=False)
    monkeypatch.delenv("ENVIRONMENT", raising=False)
    monkeypatch.setattr(sys, "argv", ["uvicorn", "app.main:app"])
    monkeypatch.delitem(sys.modules, "pytest", raising=False)
    monkeypatch.delitem(sys.modules, "_pytest", raising=False)

    prod_cfg = Settings(
        _env_file=None,  # type: ignore[call-arg]
        environment="production",
        auth_mode="entra",
        database_url=(
            "mssql+pyodbc://@sql-mediconnect-prod.database.windows.net:1433/MediConnect"
            "?driver=ODBC+Driver+18+for+SQL+Server&Encrypt=yes&TrustServerCertificate=no"
        ),
        db_auth_mode="entra_managed_identity",
        entra_staff_tenant_id="11111111-1111-1111-1111-111111111111",
        entra_staff_audience="api://mediconnect-api",
        entra_patient_tenant_id="22222222-2222-2222-2222-222222222222",
        entra_patient_audience="api://mediconnect-patient-api",
        token_revocation_backend="database",
        email_provider="microsoft_graph",
        email_from_address="noreply@hospital.org",
        graph_tenant_id="11111111-1111-1111-1111-111111111111",
        graph_client_id="33333333-3333-3333-3333-333333333333",
        graph_auth_mode="managed_identity",
        mediconnect_invitation_redirect_url="https://admin.mediconnect.health/onboarding",
    )
    assert is_test_execution_context(prod_cfg) is False

    # Production factory & constructors succeed (zero network calls made in __init__)
    inv_provider = get_invitation_provider(prod_cfg)
    dir_provider = get_directory_provider(prod_cfg)
    mail_provider = MicrosoftGraphMailProvider(prod_cfg)
    assert isinstance(inv_provider, MicrosoftGraphInvitationProvider)
    assert isinstance(dir_provider, MicrosoftGraphDirectoryProvider)
    assert isinstance(mail_provider, MicrosoftGraphMailProvider)


def test_no_test_file_constructs_unmocked_live_graph_provider() -> None:
    """Static audit: every MicrosoftGraph*Provider call in backend/tests passes mocks."""
    tests_root = Path(__file__).resolve().parents[1]
    target_names = {
        "MicrosoftGraphInvitationProvider",
        "MicrosoftGraphDirectoryProvider",
        "MicrosoftGraphMailProvider",
    }
    this_file = Path(__file__).resolve()
    violations: list[str] = []

    for py_file in sorted(tests_root.rglob("*.py")):
        if py_file.resolve() == this_file:
            continue
        tree = ast.parse(py_file.read_text(encoding="utf-8"), filename=str(py_file))
        for node in ast.walk(tree):
            if not isinstance(node, ast.Call):
                continue
            func_name: str | None = None
            if isinstance(node.func, ast.Name):
                func_name = node.func.id
            elif isinstance(node.func, ast.Attribute):
                func_name = node.func.attr
            if func_name not in target_names:
                continue
            kw_names = {kw.arg for kw in node.keywords if kw.arg is not None}
            if "http_client" not in kw_names or "token_provider" not in kw_names:
                rel = py_file.relative_to(tests_root)
                violations.append(
                    f"{rel}:{node.lineno}: {func_name}(...) missing http_client/token_provider"
                )

    assert not violations, "Unmocked MicrosoftGraph*Provider construction in tests:\n" + "\n".join(
        violations
    )
