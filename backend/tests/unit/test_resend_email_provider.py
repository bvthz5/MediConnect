"""Unit tests for ResendEmailProvider HTTP status, timeout, and secret-safety handling."""

from __future__ import annotations

import httpx
import pytest

from app.core.config import Settings
from app.modules.notifications.email_provider import EmailPayload, ResendEmailProvider


def _make_settings(*, api_key: str = "re_test_secret_123456") -> Settings:
    return Settings(
        _env_file=None,
        environment="local",
        email_provider="microsoft_graph",
        email_branded_provider="resend",
        email_from_name="MediConnect",
        email_from_address="noreply@mediconnect.example",
        email_api_base_url="https://api.resend.com",
        email_api_key=api_key,
        database_url=(
            "mssql+pyodbc://@test-sql.database.windows.net:1433/MediConnect"
            "?driver=ODBC+Driver+18+for+SQL+Server&Encrypt=yes"
        ),
    )


def _payload(idempotency_key: str | None = "idem-1") -> EmailPayload:
    return EmailPayload(
        recipient_email="thazthomas1@gmail.com",
        recipient_name="Dr. Thaz",
        subject="Activate your MediConnect Doctor Portal account",
        plain_body="Activate here: https://doctor.mediconnect.example/auth/activate?token=abc",
        html_body="<p>Activate here</p>",
        idempotency_key=idempotency_key,
    )


@pytest.mark.parametrize("status_code", [200, 201])
def test_resend_provider_success_responses(status_code: int) -> None:
    captured: dict[str, object] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured["url"] = str(request.url)
        captured["auth"] = request.headers.get("Authorization")
        captured["idem"] = request.headers.get("Idempotency-Key")
        return httpx.Response(status_code, json={"id": "re_msg_123"})

    client = httpx.Client(transport=httpx.MockTransport(handler))
    provider = ResendEmailProvider(_make_settings(), http_client=client)
    res = provider.send_email(_payload())

    assert res.accepted is True
    assert res.provider == "resend"
    assert res.status == "accepted"
    assert res.message_id == "re_msg_123"
    assert res.http_status == status_code
    assert captured["url"] == "https://api.resend.com/emails"
    assert captured["auth"] == "Bearer re_test_secret_123456"
    assert captured["idem"] == "idem-1"


@pytest.mark.parametrize(
    ("status_code", "body", "expected_code"),
    [
        (400, {"message": "Invalid recipient"}, "resend_http_400"),
        (401, {"message": "Invalid API key"}, "api_auth_failed"),
        (403, {"message": "Domain not verified"}, "api_auth_failed"),
        (429, {"message": "Rate limit exceeded"}, "resend_http_429"),
        (500, {"message": "Internal server error"}, "resend_http_500"),
        (502, {"message": "Bad gateway"}, "resend_http_502"),
        (503, {"message": "Service unavailable"}, "resend_http_503"),
    ],
)
def test_resend_provider_error_responses_never_leak_secrets(
    status_code: int,
    body: dict[str, str],
    expected_code: str,
) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(status_code, json=body)

    client = httpx.Client(transport=httpx.MockTransport(handler))
    provider = ResendEmailProvider(_make_settings(), http_client=client)
    res = provider.send_email(_payload())

    assert res.accepted is False
    assert res.status == "failed"
    assert res.http_status == status_code
    assert res.error_code == expected_code
    assert "re_test_secret_123456" not in (res.error_detail or "")


def test_resend_provider_handles_timeout_and_network_errors_without_blind_retry() -> None:
    calls = 0

    def timeout_handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        raise httpx.ReadTimeout("timed out", request=request)

    client = httpx.Client(transport=httpx.MockTransport(timeout_handler))
    provider = ResendEmailProvider(_make_settings(), http_client=client)
    res = provider.send_email(_payload())

    assert calls == 1
    assert res.accepted is False
    assert res.status == "failed"
    assert res.error_code == "provider_timeout"

    def connect_handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("connection refused", request=request)

    client2 = httpx.Client(transport=httpx.MockTransport(connect_handler))
    provider2 = ResendEmailProvider(_make_settings(), http_client=client2)
    res2 = provider2.send_email(_payload())

    assert res2.accepted is False
    assert res2.status == "failed"
    assert res2.error_code == "provider_network_error"
