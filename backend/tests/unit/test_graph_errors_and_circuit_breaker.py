"""Unit tests for Graph error classification, circuit breaker, email guard, and validation."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from pathlib import Path

import httpx
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.core.config import Settings
from app.core.email_validation import (
    is_non_routable_email_domain,
    is_valid_email_address,
    normalize_email_address,
    validate_email_address,
)
from app.core.exceptions import DomainValidationError
from app.core.graph_safety import ExternalDispatchBlockedError
from app.integrations.email.circuit_breaker import (
    admin_reset,
    check_before_dispatch,
    clear_in_memory_circuit_breaker,
    dispatch_graph_invitation_with_circuit_breaker,
    get_status,
    record_failure,
    record_success,
)
from app.integrations.email.contracts import (
    EntraB2BInvitationProvider,
    GraphInvitationRequest,
    GraphInvitationResult,
)
from app.integrations.email.graph_errors import (
    GraphFailureCategory,
    classify_graph_exception,
    classify_graph_response,
)
from app.modules.hospital.models import GraphCircuitBreakerState
from app.modules.notifications.email_provider import (
    EmailPayload,
    ResendEmailProvider,
    SmtpEmailProvider,
)


def _settings(**overrides: object) -> Settings:
    base: dict[str, object] = {
        "_env_file": None,
        "environment": "local",
        "database_url": (
            "mssql+pyodbc://@test-sql.database.windows.net:1433/MediConnect"
            "?driver=ODBC+Driver+18+for+SQL+Server&Encrypt=yes"
        ),
        "graph_tenant_id": "0fce2308-ea37-48d6-9489-e2f6db9686ca",
        "email_from_address": "noreply@mediconnect.example",
        "email_api_key": "re_test_key_123",
        "smtp_host": "smtp.example.com",
    }
    base.update(overrides)
    return Settings(**base)  # type: ignore[arg-type]


@pytest.fixture(autouse=True)
def _clean_mem_cb() -> None:
    clear_in_memory_circuit_breaker()


def test_graph_response_classification_covers_all_categories() -> None:
    # 403 tenant_invitations_blocked (code + nested + fallback message)
    r_block = httpx.Response(
        403,
        headers={"request-id": "req-1"},
        json={
            "error": {
                "code": "Forbidden",
                "innerError": {"code": "tenant_invitations_blocked"},
                "message": "Invitations are blocked for this directory due to suspicious activity.",
            }
        },
    )
    info = classify_graph_response(r_block)
    assert info.category == GraphFailureCategory.TENANT_INVITATIONS_BLOCKED
    assert info.retryable is False
    assert info.request_id == "req-1"

    # 403 permission denied
    r_perm = httpx.Response(403, json={"error": {"code": "Authorization_RequestDenied"}})
    assert classify_graph_response(r_perm).category == GraphFailureCategory.INSUFFICIENT_PERMISSIONS

    # 401 invalid credentials
    r_auth = httpx.Response(401, json={"error": {"code": "InvalidAuthenticationToken"}})
    assert classify_graph_response(r_auth).category == GraphFailureCategory.INVALID_CREDENTIALS

    # 429 rate limited
    r_429 = httpx.Response(429, headers={"Retry-After": "12"}, json={"error": {"code": "TooMany"}})
    i_429 = classify_graph_response(r_429)
    assert i_429.category == GraphFailureCategory.RATE_LIMITED
    assert i_429.retry_after_seconds == 12
    assert i_429.retryable is True

    # 503 transient
    assert (
        classify_graph_response(httpx.Response(503)).category
        == GraphFailureCategory.TRANSIENT_SERVICE_ERROR
    )

    # 409 conflict & 400 invalid recipient
    assert (
        classify_graph_response(httpx.Response(409)).category
        == GraphFailureCategory.RECIPIENT_CONFLICT
    )
    r_400 = httpx.Response(400, json={"error": {"message": "Invalid email recipient"}})
    assert classify_graph_response(r_400).category == GraphFailureCategory.INVALID_RECIPIENT


def test_graph_exception_classification_separates_connect_from_ambiguous() -> None:
    req = httpx.Request("POST", "https://graph.microsoft.com/v1.0/invitations")
    assert (
        classify_graph_exception(httpx.ConnectTimeout("x", request=req)).category
        == GraphFailureCategory.NETWORK_CONNECT_FAILURE
    )
    assert (
        classify_graph_exception(httpx.ConnectError("x", request=req)).retryable
        is True
    )
    for exc in (
        httpx.ReadTimeout("x", request=req),
        httpx.WriteTimeout("x", request=req),
        httpx.RemoteProtocolError("x", request=req),
    ):
        info = classify_graph_exception(exc)
        assert info.category == GraphFailureCategory.NETWORK_TIMEOUT_AMBIGUOUS
        assert info.retryable is False


def test_durable_circuit_breaker_lifecycle_and_single_probe_lease(tmp_path: Path) -> None:
    db_file = tmp_path / "circuit_breaker.db"
    engine = create_engine(
        f"sqlite:///{db_file}",
        connect_args={"check_same_thread": False, "timeout": 10},
        future=True,
    )
    with engine.begin() as conn:
        conn.exec_driver_sql(
            """
            CREATE TABLE UserAccount (UserID INTEGER PRIMARY KEY)
            """
        )
        conn.exec_driver_sql(
            """
            CREATE TABLE GraphCircuitBreakerState (
                CircuitID INTEGER PRIMARY KEY AUTOINCREMENT,
                Provider TEXT NOT NULL,
                TenantFingerprint TEXT NOT NULL,
                Operation TEXT NOT NULL,
                State TEXT NOT NULL DEFAULT 'CLOSED',
                OpenedAt TEXT NULL,
                NextProbeAt TEXT NULL,
                LastFailureCategory TEXT NULL,
                LastHTTPStatus INTEGER NULL,
                LastGraphRequestID TEXT NULL,
                ConsecutiveFailures INTEGER NOT NULL DEFAULT 0,
                ProbeLeaseOwner TEXT NULL,
                ProbeLeaseExpiresAt TEXT NULL,
                ResetByUserID INTEGER NULL,
                ResetAt TEXT NULL,
                UpdatedAt TEXT NOT NULL DEFAULT (datetime('now')),
                UNIQUE (Provider, TenantFingerprint, Operation)
            )
            """
        )
    sf = sessionmaker(bind=engine, autoflush=False, autocommit=False, future=True)
    cfg = _settings(graph_invitation_block_cooldown_seconds=60)
    tenant = cfg.resolved_graph_tenant_id

    class CountingBlockedProvider(EntraB2BInvitationProvider):
        def __init__(self) -> None:
            self.calls = 0
            self.should_succeed = False

        def send_invitation(self, request: GraphInvitationRequest) -> GraphInvitationResult:
            self.calls += 1
            if self.should_succeed:
                return GraphInvitationResult(
                    outcome="invitation_created",
                    http_status=201,
                    graph_invitation_id="inv-ok",
                )
            return GraphInvitationResult(
                outcome="permission_denied",
                http_status=403,
                graph_request_id="req-blocked-1",
                tenant_invitations_blocked=True,
                error_code="tenant_invitations_blocked",
                failure_category=GraphFailureCategory.TENANT_INVITATIONS_BLOCKED.value,
            )

    provider = CountingBlockedProvider()
    req = GraphInvitationRequest(
        invited_email="admin@hospital.example",
        display_name="Admin",
        hospital_name="Hosp",
        hospital_code="MC_HOSP",
        redirect_url="https://myapplications.microsoft.com",
    )

    with sf() as db:
        # 1. Starts CLOSED -> calls Graph once -> opens circuit
        res1 = dispatch_graph_invitation_with_circuit_breaker(
            db, provider=provider, request=req, settings=cfg
        )
        assert res1.tenant_invitations_blocked is True
        assert provider.calls == 1
        assert get_status(db, tenant_id=tenant).state == "OPEN"

        # 2. Second request while OPEN -> 0 Graph calls
        res2 = dispatch_graph_invitation_with_circuit_breaker(
            db, provider=provider, request=req, settings=cfg
        )
        assert res2.tenant_invitations_blocked is True
        assert res2.circuit_state == "OPEN"
        assert provider.calls == 1

        # 3. Expire cooldown -> concurrent workers -> only 1 acquires HALF_OPEN probe lease
        row = db.query(GraphCircuitBreakerState).one()
        row.next_probe_at = datetime.now(UTC) - timedelta(seconds=5)
        db.commit()

    def try_probe(_i: int) -> bool:
        with sf() as s:
            return check_before_dispatch(s, tenant_id=tenant, settings=cfg).allowed

    with ThreadPoolExecutor(max_workers=4) as pool:
        allowed_flags = list(pool.map(try_probe, range(4)))
    assert allowed_flags.count(True) == 1

    # 4. Failed probe reopens circuit; admin_reset closes it; successful call keeps it CLOSED
    with sf() as db:
        record_failure(
            db,
            tenant_id=tenant,
            category=GraphFailureCategory.TENANT_INVITATIONS_BLOCKED,
            http_status=403,
            request_id="req-2",
            settings=cfg,
        )
        assert get_status(db, tenant_id=tenant).state == "OPEN"
        snap = admin_reset(db, tenant_id=tenant, actor_user_id=1)
        assert snap.state == "CLOSED"

        provider.should_succeed = True
        res3 = dispatch_graph_invitation_with_circuit_breaker(
            db, provider=provider, request=req, settings=cfg
        )
        assert res3.outcome == "invitation_created"
        assert get_status(db, tenant_id=tenant).state == "CLOSED"
        record_success(db, tenant_id=tenant)


def test_external_email_dispatch_blocked_in_test_mode() -> None:
    cfg = _settings()
    payload = EmailPayload(
        recipient_email="doctor@example.com",
        subject="Test",
        plain_body="Body",
    )
    with pytest.raises(ExternalDispatchBlockedError):
        ResendEmailProvider(cfg).send_email(payload)
    with pytest.raises(ExternalDispatchBlockedError):
        SmtpEmailProvider(cfg).send_email(payload)


def test_email_normalization_and_non_routable_rejection() -> None:
    assert (
        normalize_email_address("  Dr.Jane+onboard@Example.COM ")
        == "dr.jane+onboard@example.com"
    )
    assert is_valid_email_address("doctor+test@example.com") is True
    assert is_valid_email_address("bad\r\n@example.com") is False
    assert is_non_routable_email_domain("doc@test.local") is True
    assert is_non_routable_email_domain("doc@localhost") is True
    assert is_non_routable_email_domain("doc@test.invalid") is True
    assert is_non_routable_email_domain("doc@home.arpa") is True
    with pytest.raises(DomainValidationError) as exc_info:
        validate_email_address("doc@clinic.local", block_non_routable=True)
    assert exc_info.value.error_code == "EMAIL_NON_ROUTABLE"
