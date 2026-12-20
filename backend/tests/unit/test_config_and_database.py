"""Unit tests for configuration security invariants and Azure SQL connection string generation."""

import pytest
from pydantic import ValidationError

from app.core.config import Settings
from app.database.connection import _encode_azure_sql_token


def test_dev_mock_auth_rejected_in_production() -> None:
    with pytest.raises(ValidationError, match="dev_mock"):
        Settings(
            _env_file=None,  # type: ignore[call-arg]
            environment="production",
            auth_mode="dev_mock",
            dev_auth_allow_insecure_local=True,
            db_auth_mode="entra_managed_identity",
            db_trust_server_certificate=False,
        )


def test_dev_mock_auth_rejected_without_explicit_local_opt_in() -> None:
    with pytest.raises(ValidationError, match="dev_mock"):
        Settings(
            _env_file=None,  # type: ignore[call-arg]
            environment="local",
            auth_mode="dev_mock",
            dev_auth_allow_insecure_local=False,
        )


def test_sql_password_rejected_in_production() -> None:
    with pytest.raises(ValidationError, match="Entra-only"):
        Settings(
            _env_file=None,  # type: ignore[call-arg]
            environment="production",
            auth_mode="entra",
            db_auth_mode="sql_password",
            db_trust_server_certificate=False,
        )


def test_azure_sql_odbc_connection_string_includes_driver_18_and_always_encrypted() -> None:
    cfg = Settings(
        _env_file=None,  # type: ignore[call-arg]
        environment="production",
        auth_mode="entra",
        entra_staff_tenant_id="11111111-1111-1111-1111-111111111111",
        entra_staff_audience="api://mediconnect-workforce",
        entra_patient_tenant_id="22222222-2222-2222-2222-222222222222",
        entra_patient_subdomain="mediconnectpatients",
        entra_patient_audience="api://mediconnect-patients",
        db_auth_mode="entra_managed_identity",
        db_host="sql-mediconnect-prod.database.windows.net",
        db_port=1433,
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


def test_production_fails_closed_without_entra_issuers_or_with_duplicate_issuers() -> None:
    with pytest.raises(ValidationError, match="Entra ID staff issuer"):
        Settings(
            _env_file=None,  # type: ignore[call-arg]
            environment="production",
            auth_mode="entra",
            db_auth_mode="entra_managed_identity",
            db_trust_server_certificate=False,
        )

    with pytest.raises(ValidationError, match="must be distinct"):
        Settings(
            _env_file=None,  # type: ignore[call-arg]
            environment="local",
            auth_mode="entra",
            entra_staff_issuer="https://same-issuer.example/v2.0",
            entra_patient_issuer="https://same-issuer.example/v2.0",
        )


def test_azure_sql_token_encoding_uses_utf16le_struct() -> None:
    encoded = _encode_azure_sql_token("abc")
    # 4-byte length prefix (value 6) + 6 bytes for 3 UTF-16-LE characters
    assert len(encoded) == 10
    assert encoded[:4] == b"\x06\x00\x00\x00"


def test_sql_password_special_characters_are_odbc_escaped_and_url_encoded() -> None:
    cfg = Settings(
        _env_file=None,  # type: ignore[call-arg]
        environment="local",
        auth_mode="entra",
        db_auth_mode="sql_password",
        db_host="localhost",
        db_port=64113,
        db_name="MediConnectDev",
        db_user="mediconnect_app",
        db_password="P@ss;w}rd=123&%+",
        db_encrypt=True,
        db_trust_server_certificate=True,
    )
    conn_str = cfg.build_odbc_connection_string()
    assert "SERVER=tcp:localhost,64113;" in conn_str
    assert "UID={mediconnect_app};" in conn_str
    assert "PWD={P@ss;w}}rd=123&%+};" in conn_str
    url = cfg.build_sqlalchemy_url()
    assert url.startswith("mssql+pyodbc:///?odbc_connect=")
    assert "P@ss;w}rd" not in url  # Must be URL-encoded in odbc_connect query param
    assert "P@ss;w}rd" not in repr(cfg)


def test_migration_credentials_used_when_requested() -> None:
    cfg = Settings(
        _env_file=None,  # type: ignore[call-arg]
        environment="local",
        auth_mode="entra",
        db_auth_mode="sql_password",
        db_host="localhost",
        db_port=64113,
        db_name="MediConnectDev",
        db_user="mediconnect_app",
        db_password="AppSecret!123",
        db_migration_user="mediconnect_migrator",
        db_migration_password="Mig}Secret!456",
        db_encrypt=True,
        db_trust_server_certificate=True,
    )
    app_conn = cfg.build_odbc_connection_string(use_migration_credentials=False)
    mig_conn = cfg.build_odbc_connection_string(use_migration_credentials=True)
    assert "UID={mediconnect_app};" in app_conn
    assert "UID={mediconnect_migrator};" in mig_conn
    assert "PWD={Mig}}Secret!456};" in mig_conn
    assert "AppSecret!123" not in repr(cfg)
    assert "Mig}Secret!456" not in repr(cfg)


def test_migration_user_without_password_raises_value_error() -> None:
    cfg = Settings(
        _env_file=None,  # type: ignore[call-arg]
        environment="local",
        auth_mode="entra",
        db_auth_mode="sql_password",
        db_user="mediconnect_app",
        db_password="AppSecret!123",
        db_migration_user="mediconnect_migrator",
        db_migration_password=None,
    )
    with pytest.raises(ValueError, match="DB_MIGRATION_PASSWORD"):
        cfg.build_odbc_connection_string(use_migration_credentials=True)
