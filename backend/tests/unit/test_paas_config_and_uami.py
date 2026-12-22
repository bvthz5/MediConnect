"""Unit tests for C3.17C PaaS configuration, UAMI client_id binding, and fail-closed invariants."""

from __future__ import annotations

from typing import Any
from unittest.mock import MagicMock, patch

import pytest

from app.core.config import Settings
from app.database.connection import create_database_engine

VALID_UAMI_CLIENT_ID = "11111111-2222-3333-4444-555555555555"
STAFF_TENANT_ID = "aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee"
PATIENT_TENANT_ID = "ffffffff-1111-2222-3333-444444444444"


def _prod_kwargs(**overrides: Any) -> dict[str, Any]:
    base: dict[str, Any] = {
        "environment": "production",
        "debug": False,
        "database_provider": "azure_sql",
        "database_url": (
            "mssql+pyodbc://@sql-mc-prod.database.windows.net:1433/MediConnectProd"
            "?driver=ODBC+Driver+18+for+SQL+Server&Encrypt=yes&TrustServerCertificate=no"
        ),
        "db_auth_mode": "entra_managed_identity",
        "azure_client_id": VALID_UAMI_CLIENT_ID,
        "db_encrypt": True,
        "db_trust_server_certificate": False,
        "auth_mode": "entra",
        "entra_staff_tenant_id": STAFF_TENANT_ID,
        "entra_staff_client_id": "22222222-3333-4444-5555-666666666666",
        "entra_staff_audience": "api://mediconnect-api",
        "entra_patient_tenant_id": PATIENT_TENANT_ID,
        "entra_patient_client_id": "33333333-4444-5555-6666-777777777777",
        "entra_patient_subdomain": "mediconnectpatients",
        "entra_patient_audience": "api://mediconnect-api",
    }
    base.update(overrides)
    return base


def test_db_rls_enabled_defaults_to_false() -> None:
    """DB_RLS_ENABLED must default to False in both local and production Settings."""
    local_cfg = Settings(_env_file=None)
    prod_cfg = Settings(_env_file=None, **_prod_kwargs())
    assert local_cfg.db_rls_enabled is False
    assert prod_cfg.db_rls_enabled is False


def test_azure_client_id_env_aliases(monkeypatch: pytest.MonkeyPatch) -> None:
    """Settings must accept both AZURE_CLIENT_ID and MANAGED_IDENTITY_CLIENT_ID."""
    monkeypatch.setenv("AZURE_CLIENT_ID", VALID_UAMI_CLIENT_ID)
    cfg1 = Settings(_env_file=None)
    assert cfg1.azure_client_id == VALID_UAMI_CLIENT_ID

    monkeypatch.delenv("AZURE_CLIENT_ID", raising=False)
    monkeypatch.setenv("MANAGED_IDENTITY_CLIENT_ID", VALID_UAMI_CLIENT_ID)
    cfg2 = Settings(_env_file=None)
    assert cfg2.azure_client_id == VALID_UAMI_CLIENT_ID


@pytest.mark.parametrize("env_name", ["staging", "production"])
def test_create_database_engine_requires_azure_client_id_for_uami(env_name: str) -> None:
    """Missing AZURE_CLIENT_ID must fail closed in create_database_engine for UAMI mode."""
    cfg = Settings(_env_file=None, **_prod_kwargs(environment=env_name, azure_client_id=""))
    with pytest.raises(ValueError, match="AZURE_CLIENT_ID"):
        create_database_engine(cfg)


@pytest.mark.parametrize("bad_id", ["not-a-uuid", "12345", "00000000-0000-0000-0000-00000000000g"])
def test_malformed_azure_client_id_fails_closed(bad_id: str) -> None:
    """Malformed AZURE_CLIENT_ID must raise ValueError."""
    with pytest.raises(ValueError, match="valid UUID"):
        Settings(_env_file=None, **_prod_kwargs(azure_client_id=bad_id))


def test_create_database_engine_passes_explicit_uami_client_id() -> None:
    """create_database_engine must instantiate ManagedIdentityCredential(client_id=...)."""
    cfg = Settings(_env_file=None, **_prod_kwargs())
    mock_cred = MagicMock()
    mock_engine = MagicMock()

    with (
        patch("azure.identity.ManagedIdentityCredential", return_value=mock_cred) as cred_cls,
        patch("app.database.connection.create_engine", return_value=mock_engine),
        patch("app.database.connection.event.listens_for", return_value=lambda fn: fn),
    ):
        engine = create_database_engine(cfg)

    assert engine is mock_engine
    cred_cls.assert_called_once_with(client_id=VALID_UAMI_CLIENT_ID)


def test_create_database_engine_fails_closed_when_uami_client_id_missing_or_invalid() -> None:
    """Fail closed in create_database_engine if azure_client_id is empty or invalid."""
    missing_cfg = Settings.model_construct(
        **_prod_kwargs(azure_client_id=""),
    )
    with pytest.raises(ValueError, match="AZURE_CLIENT_ID"):
        create_database_engine(missing_cfg)

    invalid_cfg = Settings.model_construct(
        **_prod_kwargs(azure_client_id="invalid-uuid"),
    )
    with pytest.raises(ValueError, match="valid UUID"):
        create_database_engine(invalid_cfg)
