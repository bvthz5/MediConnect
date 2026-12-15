"""Shared pytest fixtures for MediConnect backend API, unit, and integration tests."""

from collections.abc import Generator

import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings, get_settings
from app.main import create_app


@pytest.fixture()
def test_settings() -> Settings:
    """Isolated local test settings with explicitly enabled local mock auth."""
    return Settings(
        environment="local",
        auth_mode="dev_mock",
        dev_auth_allow_insecure_local=True,
        db_auth_mode="sql_password",
        db_host="localhost",
        db_port=1433,
        db_name="MediConnectTest",
        db_user="sa",
        db_password="TestPassword!123",
        db_trust_server_certificate=True,
    )


@pytest.fixture()
def client(test_settings: Settings) -> Generator[TestClient, None, None]:
    """FastAPI TestClient wired with deterministic test settings."""
    application = create_app(settings=test_settings)
    application.dependency_overrides[get_settings] = lambda: test_settings
    with TestClient(application) as test_client:
        yield test_client
    application.dependency_overrides.clear()
