"""API tests for liveness, readiness, versioned health, OpenAPI, and middleware headers."""

from unittest.mock import patch

from fastapi.testclient import TestClient

from app.database.health import DatabaseHealthResult
from app.shared.constants.headers import CORRELATION_ID_HEADER


def test_health_live_returns_ok_and_security_headers(client: TestClient) -> None:
    response = client.get("/health/live")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "alive"
    assert body["service"] == "MediConnect API"
    assert response.headers.get(CORRELATION_ID_HEADER)
    assert response.headers.get("X-Content-Type-Options") == "nosniff"
    assert response.headers.get("X-Frame-Options") == "DENY"
    assert response.headers.get("Cache-Control") == "no-store"


def test_correlation_id_propagated_when_supplied(client: TestClient) -> None:
    supplied_id = "11111111-2222-3333-4444-555555555555"
    response = client.get("/health/live", headers={CORRELATION_ID_HEADER: supplied_id})
    assert response.status_code == 200
    assert response.headers.get(CORRELATION_ID_HEADER) == supplied_id


def test_health_ready_returns_200_when_database_healthy(client: TestClient) -> None:
    with patch(
        "app.main.check_database_health",
        return_value=DatabaseHealthResult(status="healthy", latency_ms=4.2),
    ):
        response = client.get("/health/ready")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ready"
    assert body["database_status"] == "healthy"
    assert body["database_latency_ms"] == 4.2


def test_health_ready_returns_503_when_database_unreachable(client: TestClient) -> None:
    with patch(
        "app.main.check_database_health",
        return_value=DatabaseHealthResult(
            status="unhealthy",
            latency_ms=10.0,
            detail="Database unreachable (OperationalError)",
        ),
    ):
        response = client.get("/health/ready")
    assert response.status_code == 503
    body = response.json()
    assert body["status"] == "degraded"
    assert body["database_status"] == "unhealthy"


def test_health_ready_distinguishes_connected_db_from_schema_mismatch(client: TestClient) -> None:
    with patch(
        "app.main.check_database_health",
        return_value=DatabaseHealthResult(
            status="connected",
            latency_ms=8.5,
            alembic_revision="c4d5e6f7a8b9",
            alembic_head="d5e6f7a8b9c0",
            schema_ready=False,
            detail="Azure SQL connected, but schema revision mismatch.",
        ),
    ):
        response = client.get("/health/ready")
    assert response.status_code == 503
    body = response.json()
    assert body["status"] == "degraded"
    assert body["database_status"] == "connected"
    assert body["schema_ready"] is False
    assert body["alembic_revision"] == "c4d5e6f7a8b9"
    assert body["alembic_head"] == "d5e6f7a8b9c0"


def test_api_v1_health_exposes_all_13_modules_and_27_tables(client: TestClient) -> None:
    response = client.get("/api/v1/health")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["api_version"] == "v1"

    modules = body["registered_modules"]
    assert len(modules) == 13
    owned_tables = [table for module in modules for table in module["owned_tables"]]
    assert len(owned_tables) == 27
    assert len(set(owned_tables)) == 27


def test_openapi_schema_accessible(client: TestClient) -> None:
    response = client.get("/api/v1/openapi.json")
    assert response.status_code == 200
    schema = response.json()
    assert schema["info"]["title"] == "MediConnect API"
    assert "/api/v1/health" in schema["paths"]
    assert "/api/v1/identity/me" in schema["paths"]
