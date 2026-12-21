"""API security hardening tests: logout revocation, rate limiting, request guard, headers."""

from __future__ import annotations

import time

import jwt
from fastapi.testclient import TestClient

from app.core.config import Settings, get_settings
from app.core.token_revocation import get_token_revocation_store
from app.main import create_app
from app.modules.identity.dependencies import get_identity_repository
from tests.conftest import InMemoryIdentityRepository


def test_logout_revokes_bearer_token_and_records_audit_event(
    client: TestClient,
    identity_repo: InMemoryIdentityRepository,
) -> None:
    sup_headers = {"Authorization": "Bearer dev:superadmin:sup-001:mfa"}
    adm_headers = {"Authorization": "Bearer dev:hospitaladmin:adm-001:mfa"}

    # 1. Valid SuperAdmin token succeeds before logout
    me_before = client.get("/api/v1/identity/me", headers=sup_headers)
    assert me_before.status_code == 200

    # 2. Explicit logout revokes token server-side and audits UserSignedOut
    logout_res = client.post("/api/v1/identity/logout", headers=sup_headers)
    assert logout_res.status_code == 200
    assert logout_res.json() == {"status": "signed_out", "revoked": True}
    assert any(ev["event_type"] == "UserSignedOut" for ev in identity_repo.audit_events)

    # 3. Replaying the logged-out SuperAdmin token is immediately rejected with 401
    replayed = client.get("/api/v1/identity/me", headers=sup_headers)
    assert replayed.status_code == 401
    assert "revoked" in replayed.json()["message"].lower()

    # 4. Another administrator's active session remains unaffected
    other_admin = client.get("/api/v1/identity/me", headers=adm_headers)
    assert other_admin.status_code == 200


def test_token_revocation_store_handles_jwt_jti_and_expiry() -> None:
    store = get_token_revocation_store()
    sample_jwt = jwt.encode(
        {"sub": "user-1", "jti": "jti-abc-123", "exp": int(time.time()) + 600},
        "test-signing-key-at-least-32-bytes-long!!",
        algorithm="HS256",
    )
    assert store.is_token_revoked(sample_jwt, jti="jti-abc-123") is False
    store.revoke_token(sample_jwt)
    assert store.is_token_revoked(sample_jwt) is True
    assert store.is_token_revoked("different-token-string", jti="jti-abc-123") is True


def test_security_headers_and_production_docs_lockdown(
    test_settings: Settings,
    identity_repo: InMemoryIdentityRepository,
) -> None:
    prod_settings = test_settings.model_copy(
        update={
            "environment": "production",
            "auth_mode": "entra",
            "dev_auth_allow_insecure_local": False,
        }
    )
    app = create_app(settings=prod_settings)
    app.dependency_overrides[get_settings] = lambda: prod_settings
    app.dependency_overrides[get_identity_repository] = lambda: identity_repo

    with TestClient(app) as prod_client:
        health = prod_client.get("/health/live")
        assert health.status_code == 200
        assert health.headers["X-Content-Type-Options"] == "nosniff"
        assert health.headers["X-Frame-Options"] == "DENY"
        assert health.headers["Cache-Control"] == "no-store"
        assert health.headers["Pragma"] == "no-cache"
        assert health.headers["Expires"] == "0"
        assert "camera=()" in health.headers["Permissions-Policy"]
        assert health.headers["X-Permitted-Cross-Domain-Policies"] == "none"
        assert health.headers["Cross-Origin-Opener-Policy"] == "same-origin"
        assert health.headers["Cross-Origin-Resource-Policy"] == "same-site"
        assert "frame-ancestors 'none'" in health.headers["Content-Security-Policy"]
        assert "max-age=31536000" in health.headers["Strict-Transport-Security"]

        # Production disables interactive Swagger/OpenAPI discovery endpoints
        assert prod_client.get("/docs").status_code == 404
        assert prod_client.get("/redoc").status_code == 404
        assert prod_client.get("/api/v1/openapi.json").status_code == 404


def test_anti_hacking_request_guard_blocks_probes_csrf_and_oversized_payloads(
    test_settings: Settings,
    identity_repo: InMemoryIdentityRepository,
) -> None:
    guarded_settings = test_settings.model_copy(update={"max_request_body_bytes": 2048})
    app = create_app(settings=guarded_settings)
    app.dependency_overrides[get_settings] = lambda: guarded_settings
    app.dependency_overrides[get_identity_repository] = lambda: identity_repo

    with TestClient(app) as guarded_client:
        # Dotfile / traversal / XSS URL probes blocked with 403
        for malicious_path in (
            "/.env",
            "/.git/config",
            "/wp-admin/install.php",
            "/api/v1/health?q=<script>alert(1)</script>",
            "/api/v1/health?file=../../etc/passwd",
            "/api/v1/health?x=%00",
        ):
            res = guarded_client.get(malicious_path)
            assert (
                res.status_code == 403
            ), f"Expected 403 for {malicious_path}, got {res.status_code}"
            assert res.json()["error"] == "request_blocked"

        # Forged cross-origin POST blocked (CSRF defense)
        csrf_res = guarded_client.post(
            "/api/v1/identity/logout",
            headers={
                "Authorization": "Bearer dev:superadmin:sup-001:mfa",
                "Origin": "https://evil.attacker.invalid",
            },
        )
        assert csrf_res.status_code == 403
        assert csrf_res.json()["error"] == "forbidden_origin"

        # Oversized payload rejected with 413 Payload Too Large
        big_res = guarded_client.post(
            "/api/v1/identity/logout",
            headers={
                "Authorization": "Bearer dev:superadmin:sup-001:mfa",
                "Origin": "http://localhost:5175",
            },
            content="x" * 4096,
        )
        assert big_res.status_code == 413
        assert big_res.json()["error"] == "payload_too_large"


def test_rate_limiting_throttles_excessive_sensitive_requests_and_exempts_health(
    test_settings: Settings,
    identity_repo: InMemoryIdentityRepository,
) -> None:
    tight_settings = test_settings.model_copy(
        update={
            "rate_limit_enabled": True,
            "rate_limit_requests_per_minute": 5,
            "rate_limit_sensitive_requests_per_minute": 3,
        }
    )
    app = create_app(settings=tight_settings)
    app.dependency_overrides[get_settings] = lambda: tight_settings
    app.dependency_overrides[get_identity_repository] = lambda: identity_repo

    with TestClient(app) as tight_client:
        hdrs = {"Authorization": "Bearer dev:superadmin:sup-001:mfa"}
        for _ in range(3):
            ok = tight_client.get("/api/v1/identity/me", headers=hdrs)
            assert ok.status_code == 200
            assert ok.headers["X-RateLimit-Limit"] == "3"

        throttled = tight_client.get("/api/v1/identity/me", headers=hdrs)
        assert throttled.status_code == 429
        assert throttled.json()["error"] == "rate_limit_exceeded"
        assert int(throttled.headers["Retry-After"]) >= 1
        assert throttled.headers["X-RateLimit-Remaining"] == "0"

        # Liveness probe remains exempt even after API rate limit is reached
        assert tight_client.get("/health/live").status_code == 200
