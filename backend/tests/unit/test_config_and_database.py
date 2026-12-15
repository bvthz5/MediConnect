"""Unit tests for configuration security invariants and Azure SQL connection string generation."""

import pytest
from pydantic import ValidationError

from app.core.config import Settings
from app.database.connection import _encode_azure_sql_token


def test_dev_mock_auth_rejected_in_production() -> None:
    with pytest.raises(ValidationError, match="dev_mock"):
        Settings(
            environment="production",
            auth_mode="dev_mock",
            dev_auth_allow_insecure_local=True,
            db_auth_mode="entra_managed_identity",
            db_trust_server_certificate=False,
        )


def test_dev_mock_auth_rejected_without_explicit_local_opt_in() -> None:
    with pytest.raises(ValidationError, match="dev_mock"):
        Settings(
            environment="local",
            auth_mode="dev_mock",
            dev_auth_allow_insecure_local=False,
        )


def test_sql_password_rejected_in_production() -> None:
    with pytest.raises(ValidationError, match="Entra-only"):
        Settings(
            environment="production",
            auth_mode="entra",
            db_auth_mode="sql_password",
            db_trust_server_certificate=False,
        )


def test_azure_sql_odbc_connection_string_includes_driver_18_and_always_encrypted() -> None:
    cfg = Settings(
        environment="production",
        auth_mode="entra",
        db_auth_mode="entra_managed_identity",
        db_host="sql-mediconnect-prod.database.windows.net",
        db_name="MediConnectProd",
        db_encrypt=True,
        db_trust_server_certificate=False,
        db_always_encrypted=True,
    )
    conn_str = cfg.build_odbc_connection_string()
    assert "DRIVER={ODBC Driver 18 for SQL Server}" in conn_str
    assert "SERVER=tcp:sql-mediconnect-prod.database.windows.net,1433" in conn_str
    assert "Encrypt=yes" in conn_str
    assert "TrustServerCertificate=no" in conn_str
    assert "ColumnEncryption=Enabled" in conn_str
    assert "PWD=" not in conn_str
    assert cfg.build_sqlalchemy_url().startswith("mssql+pyodbc:///?odbc_connect=")


def test_azure_sql_token_encoding_uses_utf16le_struct() -> None:
    encoded = _encode_azure_sql_token("abc")
    # 4-byte length prefix (value 6) + 6 bytes for 3 UTF-16-LE characters
    assert len(encoded) == 10
    assert encoded[:4] == b"\x06\x00\x00\x00"
