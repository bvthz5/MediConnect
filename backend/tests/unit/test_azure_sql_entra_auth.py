"""Unit tests for Azure SQL Entra authentication, URL selection, and token injection."""

from __future__ import annotations

import struct
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest

from app.core.config import Settings
from app.database.connection import (
    AZURE_SQL_TOKEN_SCOPE,
    SQL_COPT_SS_ACCESS_TOKEN,
    _encode_azure_sql_token,
    create_database_engine,
)


def _make_settings(**overrides: object) -> Settings:
    defaults: dict[str, object] = {
        "_env_file": None,
        "environment": "local",
        "database_provider": "azure_sql",
        "database_url": (
            "mssql+pyodbc://@sql-test.database.windows.net:1433/MediConnect"
            "?driver=ODBC+Driver+18+for+SQL+Server&Encrypt=yes&TrustServerCertificate=no"
        ),
        "database_migration_url": (
            "mssql+pyodbc://@sql-test.database.windows.net:1433/MediConnect"
            "?driver=ODBC+Driver+18+for+SQL+Server&Encrypt=yes&TrustServerCertificate=no"
        ),
        "db_auth_mode": "entra",
    }
    defaults.update(overrides)
    return Settings(**defaults)  # type: ignore[arg-type]


def test_local_entra_mode_uses_entra_default_even_when_azure_client_id_set() -> None:
    cfg = _make_settings(
        environment="local",
        db_auth_mode="entra",
        azure_client_id="4103395f-96a3-4b31-98ba-3af1b69ddfc8",
    )
    assert cfg.resolved_db_auth_mode(use_migration_credentials=False) == "entra_default"
    assert cfg.resolved_db_auth_mode(use_migration_credentials=True) == "entra_default"


def test_staging_entra_mode_requires_managed_identity() -> None:
    cfg = _make_settings(
        environment="staging",
        auth_mode="entra",
        db_auth_mode="entra",
        azure_client_id="4103395f-96a3-4b31-98ba-3af1b69ddfc8",
        entra_staff_tenant_id="0fce2308-ea37-48d6-9489-e2f6db9686ca",
        entra_staff_client_id="7816ae89-ed31-482e-8a89-be62d2eb28d8",
        entra_staff_audience="4103395f-96a3-4b31-98ba-3af1b69ddfc8",
        entra_patient_tenant_id="a6536979-d559-45c5-818b-b32da3566514",
        entra_patient_client_id="d26daa28-8ef1-46b4-97f5-1e165879450d",
        entra_patient_subdomain="mediconnectpatients",
        entra_patient_audience="7be26783-f53c-4e83-953e-6cfde6760474",
        local_jwt_signing_key="test-signing-key-32-characters-long",
    )
    assert cfg.resolved_db_auth_mode(use_migration_credentials=False) == "entra_managed_identity"


def test_managed_identity_requires_valid_azure_client_id() -> None:
    cfg = _make_settings(db_auth_mode="entra_managed_identity", azure_client_id="")
    with pytest.raises(ValueError, match="AZURE_CLIENT_ID"):
        create_database_engine(cfg)


def test_sql_credentials_rejected_when_db_auth_mode_is_entra() -> None:
    with pytest.raises(ValueError, match="must not contain SQL username/password"):
        _make_settings(
            db_auth_mode="entra",
            database_url=(
                "mssql+pyodbc://user:pass@sql-test.database.windows.net:1433/MediConnect"
                "?driver=ODBC+Driver+18+for+SQL+Server&Encrypt=yes&TrustServerCertificate=no"
            ),
        )


def test_encode_azure_sql_token_packs_utf16le_struct() -> None:
    packed = _encode_azure_sql_token("abc")
    length = struct.unpack("<I", packed[:4])[0]
    assert length == 6
    assert packed[4:].decode("utf-16-le") == "abc"


def test_do_connect_injects_fresh_token_and_strips_conflicting_keys() -> None:
    cfg = _make_settings(environment="local", db_auth_mode="entra")
    fake_cred = MagicMock()
    fake_cred.get_token.side_effect = [
        SimpleNamespace(token="token-one"),
        SimpleNamespace(token="token-two"),
    ]

    with (
        patch("azure.identity.AzureCliCredential", return_value=fake_cred),
        patch("azure.identity.DefaultAzureCredential", return_value=MagicMock()),
        patch("azure.identity.ChainedTokenCredential", return_value=fake_cred),
    ):
        engine = create_database_engine(cfg, use_migration_credentials=True)
        # Simulate two physical connection attempts via SQLAlchemy's do_connect event
        for expected in ("token-one", "token-two"):
            cparams: dict[str, object] = {"uid": "stale", "Authentication": "SqlPassword"}
            engine.dialect.dispatch.do_connect(engine.dialect, None, (), cparams)
            assert "uid" not in cparams
            assert "Authentication" not in cparams
            attrs = cparams["attrs_before"]
            assert isinstance(attrs, dict)
            assert attrs[SQL_COPT_SS_ACCESS_TOKEN] == _encode_azure_sql_token(expected)
        assert fake_cred.get_token.call_count == 2
        fake_cred.get_token.assert_called_with(AZURE_SQL_TOKEN_SCOPE)
