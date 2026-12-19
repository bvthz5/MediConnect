"""API tests for CORS X-Hospital-ID tenant header allowlist (M2.2G-B)."""

from fastapi.testclient import TestClient

from app.core.config import get_settings
from app.main import create_app


def test_cors_preflight_allows_x_hospital_id_for_configured_origin() -> None:
    settings = get_settings()
    allowed_origin = settings.cors_origins[0]
    app = create_app()
    client = TestClient(app)

    response = client.options(
        "/api/v1/hospital/configuration",
        headers={
            "Origin": allowed_origin,
            "Access-Control-Request-Method": "GET",
            "Access-Control-Request-Headers": "Authorization, X-Hospital-ID",
        },
    )

    assert response.status_code == 200
    assert response.headers.get("access-control-allow-origin") == allowed_origin
    assert response.headers.get("access-control-allow-credentials") == "true"
    allow_headers = (response.headers.get("access-control-allow-headers") or "").lower()
    assert "x-hospital-id" in allow_headers
    assert "authorization" in allow_headers


def test_cors_preflight_rejects_unlisted_origin() -> None:
    app = create_app()
    client = TestClient(app)

    response = client.options(
        "/api/v1/hospital/configuration",
        headers={
            "Origin": "https://untrusted.example.com",
            "Access-Control-Request-Method": "GET",
            "Access-Control-Request-Headers": "Authorization, X-Hospital-ID",
        },
    )

    assert "access-control-allow-origin" not in response.headers
