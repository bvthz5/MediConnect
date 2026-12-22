"""Unit tests for cloud-only Azure SQL configuration invariants and URL validation."""

import pytest
from pydantic import ValidationError

from app.core.config import Settings
from app.database.connection import _encode_azure_sql_token
from app.database.health import check_database_health

TEST_ENTRA_URL = (
    "mssql+pyodbc://@sql-mediconnect-dev.database.windows.net:1433/MediConnect"
    "?driver=ODBC+Driver+18+for+SQL+Server&Encrypt=yes&TrustServerCertificate=no"
)
TEST_PROD_ENTRA_URL = (
    "mssql+pyodbc://@sql-mediconnect-prod.database.windows.net:1433/MediConnectProd"
    "?driver=ODBC+Driver+18+for+SQL+Server&Encrypt=yes&TrustServerCertificate=no"
)
TEST_SQL_URL = (
    "mssql+pyodbc://mediconnect_app:AppSecret!123@sql-mediconnect-dev.database.windows.net:1433/MediConnect"
    "?driver=ODBC+Driver+18+for+SQL+Server&Encrypt=yes&TrustServerCertificate=no"
)
TEST_MIG_ENTRA_URL = (
    "mssql+pyodbc://@sql-mediconnect-dev.database.windows.net:1433/MediConnect"
    "?driver=ODBC+Driver+18+for+SQL+Server&Encrypt=yes&TrustServerCertificate=no"
)


def test_dev_mock_auth_rejected_in_production() -> None:
    with pytest.raises(ValidationError, match="dev_mock"):
        Settings(
            _env_file=None,  # type: ignore[call-arg]
            environment="production",
            auth_mode="dev_mock",
            dev_auth_allow_insecure_local=True,
            database_url=TEST_PROD_ENTRA_URL,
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
            database_url=TEST_SQL_URL,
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
        database_url=TEST_PROD_ENTRA_URL,
        db_auth_mode="entra_managed_identity",
        db_encrypt=True,
        db_trust_server_certificate=False,
        db_always_encrypted=True,
    )
    conn_str = cfg.build_odbc_connection_string()
    assert "DRIVER={ODBC Driver 18 for SQL Server}" in conn_str
    assert "SERVER=tcp:sql-mediconnect-prod.database.windows.net,1433" in conn_str
    assert "DATABASE=MediConnectProd" in conn_str
    assert "Encrypt=yes" in conn_str
    assert "TrustServerCertificate=no" in conn_str
    assert "ColumnEncryption=Enabled" in conn_str
    assert "PWD=" not in conn_str
    assert cfg.build_sqlalchemy_url().startswith("mssql+pyodbc:///?odbc_connect=")
    assert cfg.db_host == "sql-mediconnect-prod.database.windows.net"
    assert cfg.db_name == "MediConnectProd"


def test_production_fails_closed_without_entra_issuers_or_with_duplicate_issuers() -> None:
    with pytest.raises(ValidationError, match="Entra ID staff issuer"):
        Settings(
            _env_file=None,  # type: ignore[call-arg]
            environment="production",
            auth_mode="entra",
            database_url=TEST_PROD_ENTRA_URL,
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


@pytest.mark.parametrize(
    "bad_url",
    [
        "sqlite:///mediconnect.db",
        "sqlite:///:memory:",
        "postgresql://user:pass@localhost:5432/mediconnect",
        "mssql+pyodbc://sa:Secret!123@localhost:1433/MediConnectDev?driver=ODBC+Driver+18+for+SQL+Server",
        "mssql+pyodbc://sa:Secret!123@127.0.0.1:1435/MediConnectDev?driver=ODBC+Driver+18+for+SQL+Server",
        "mssql+pyodbc://sa:Secret!123@mssql:1433/MediConnectDev?driver=ODBC+Driver+18+for+SQL+Server",
        "mssql+pyodbc://@sql-mc.database.windows.net:1433/MediConnect?TrustServerCertificate=yes",
        "mssql+pyodbc://@sql-mc.database.windows.net:1433/MediConnect?Encrypt=no",
        "mssql+pyodbc://@not-azure.example.com:1433/MediConnect",
    ],
)
def test_non_azure_or_insecure_database_urls_are_rejected(bad_url: str) -> None:
    with pytest.raises(ValidationError):
        Settings(
            _env_file=None,  # type: ignore[call-arg]
            environment="local",
            database_url=bad_url,
            db_auth_mode="sql_password" if "@" in bad_url and "://" in bad_url else "entra",
        )


def test_missing_database_url_fails_clearly_with_no_local_fallback() -> None:
    cfg = Settings(_env_file=None, environment="local", database_url="")  # type: ignore[call-arg]
    with pytest.raises(ValueError, match="DATABASE_URL is required"):
        cfg.build_sqlalchemy_url()

    with pytest.raises(ValidationError, match="DATABASE_URL"):
        Settings(
            _env_file=None,  # type: ignore[call-arg]
            environment="production",
            database_url="",
            db_auth_mode="entra_managed_identity",
            entra_staff_tenant_id="11111111-1111-1111-1111-111111111111",
            entra_patient_tenant_id="22222222-2222-2222-2222-222222222222",
        )


def test_sql_password_special_characters_are_odbc_escaped_and_redacted() -> None:
    odbc_url = (
        "mssql+pyodbc:///?odbc_connect="
        "DRIVER%3D%7BODBC+Driver+18+for+SQL+Server%7D%3B"
        "SERVER%3Dtcp%3Asql-mediconnect-dev.database.windows.net%2C1433%3B"
        "DATABASE%3DMediConnect%3B"
        "Encrypt%3Dyes%3BTrustServerCertificate%3Dno%3B"
        "UID%3D%7Bmediconnect_app%7D%3B"
        "PWD%3D%7BP%40ss%3Bw%7D%7Drd%3D123%26%25%2B%7D%3B"
    )
    cfg = Settings(
        _env_file=None,  # type: ignore[call-arg]
        environment="local",
        auth_mode="entra",
        database_url=odbc_url,
        db_auth_mode="sql_password",
    )
    conn_str = cfg.build_odbc_connection_string()
    assert "SERVER=tcp:sql-mediconnect-dev.database.windows.net,1433;" in conn_str
    assert "UID={mediconnect_app};" in conn_str
    assert "PWD={P@ss;w}}rd=123&%+};" in conn_str
    assert "P@ss;w}rd" not in repr(cfg)
    assert cfg.redact_database_url() == "azure_sql://sql-mediconnect-dev.database.windows.net:1433/MediConnect"


def test_migration_url_uses_entra_even_when_runtime_uses_temp_sql_auth() -> None:
    cfg = Settings(
        _env_file=None,  # type: ignore[call-arg]
        environment="local",
        auth_mode="entra",
        database_url=TEST_SQL_URL,
        database_migration_url=TEST_MIG_ENTRA_URL,
        db_auth_mode="sql_password",
    )
    app_conn = cfg.build_odbc_connection_string(use_migration_credentials=False)
    mig_conn = cfg.build_odbc_connection_string(use_migration_credentials=True)
    assert "UID={mediconnect_app};" in app_conn
    assert "UID=" not in mig_conn
    assert "PWD=" not in mig_conn
    assert cfg.uses_entra_auth(use_migration_credentials=False) is False
    assert cfg.uses_entra_auth(use_migration_credentials=True) is True
    assert "AppSecret!123" not in repr(cfg)


def test_entra_auth_rejects_embedded_sql_credentials() -> None:
    with pytest.raises(ValidationError, match="must not contain SQL username/password"):
        Settings(
            _env_file=None,  # type: ignore[call-arg]
            environment="local",
            database_url=TEST_SQL_URL,
            db_auth_mode="entra",
        )


def test_db_auto_create_and_insecure_tls_flags_are_always_rejected() -> None:
    with pytest.raises(ValidationError, match="DB_AUTO_CREATE"):
        Settings(_env_file=None, environment="local", db_auto_create=True)  # type: ignore[call-arg]

    with pytest.raises(ValidationError, match="DB_TRUST_SERVER_CERTIFICATE"):
        Settings(_env_file=None, environment="local", db_trust_server_certificate=True)  # type: ignore[call-arg]

    with pytest.raises(ValidationError, match="DB_ENCRYPT"):
        Settings(_env_file=None, environment="local", db_encrypt=False)  # type: ignore[call-arg]


def test_check_database_health_handles_missing_database_url_gracefully(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from app.database import connection

    connection.dispose_engine()
    monkeypatch.setattr(
        "app.database.connection.get_settings",
        lambda: Settings(_env_file=None, environment="local", database_url=""),  # type: ignore[call-arg]
    )
    result = check_database_health()
    assert result.status == "unhealthy"
    assert result.detail == "Azure SQL DATABASE_URL is missing or invalid."


def test_runtime_and_migration_urls_must_target_same_azure_server_and_database() -> None:
    with pytest.raises(ValidationError, match="same Azure SQL logical server and database"):
        Settings(
            _env_file=None,  # type: ignore[call-arg]
            environment="local",
            database_url=TEST_SQL_URL,
            database_migration_url=(
                "mssql+pyodbc://@sql-other-server.database.windows.net:1433/MediConnect"
                "?driver=ODBC+Driver+18+for+SQL+Server&Encrypt=yes&TrustServerCertificate=no"
            ),
            db_auth_mode="sql_password",
        )

    with pytest.raises(ValidationError, match="same Azure SQL logical server and database"):
        Settings(
            _env_file=None,  # type: ignore[call-arg]
            environment="local",
            database_url=TEST_SQL_URL,
            database_migration_url=(
                "mssql+pyodbc://@sql-mediconnect-dev.database.windows.net:1433/OtherDatabase"
                "?driver=ODBC+Driver+18+for+SQL+Server&Encrypt=yes&TrustServerCertificate=no"
            ),
            db_auth_mode="sql_password",
        )


def test_transient_azure_sql_serverless_retry_and_non_retryable_errors() -> None:
    from unittest.mock import MagicMock

    from sqlalchemy.exc import OperationalError

    from app.database.connection import (
        connect_with_serverless_retry,
        is_transient_azure_sql_error,
    )

    assert is_transient_azure_sql_error(
        OperationalError("SELECT 1", {}, Exception("Database is currently resuming (40613)"))
    )
    assert is_transient_azure_sql_error(
        OperationalError("SELECT 1", {}, Exception("TCP Provider: Timeout error [258] (258)"))
    )
    assert not is_transient_azure_sql_error(
        OperationalError("SELECT 1", {}, Exception("Login failed for user 'x'. (18456)"))
    )
    assert not is_transient_azure_sql_error(
        OperationalError("SELECT 1", {}, Exception("Client IP blocked by firewall (40615)"))
    )

    # Recovers on second attempt after Serverless wake-up error
    mock_conn = MagicMock()
    mock_engine = MagicMock()
    mock_engine.connect.side_effect = [
        OperationalError("SELECT 1", {}, Exception("Database not currently available (40613)")),
        mock_conn,
    ]
    conn, attempts = connect_with_serverless_retry(
        mock_engine, max_attempts=3, base_delay_seconds=0.0
    )
    assert conn is mock_conn
    assert attempts == 2

    # Never retries authentication error (18456)
    auth_engine = MagicMock()
    auth_engine.connect.side_effect = OperationalError(
        "SELECT 1", {}, Exception("Login failed for user 'x'. (18456)")
    )
    with pytest.raises(OperationalError, match="18456"):
        connect_with_serverless_retry(auth_engine, max_attempts=3, base_delay_seconds=0.0)
    assert auth_engine.connect.call_count == 1


def test_check_database_cli_handles_missing_url_without_leaking_secrets() -> None:
    from app.cli.check_database import run_database_diagnostics

    cfg = Settings(_env_file=None, environment="local", database_url="")  # type: ignore[call-arg]
    report = run_database_diagnostics(cfg)
    assert report.is_healthy is False
    assert report.connection_status == "failed"
    assert report.detail is not None and "DATABASE_URL" in report.detail


def test_classify_azure_sql_error_distinguishes_firewall_pause_auth_and_timeout() -> None:
    from sqlalchemy.exc import OperationalError, ProgrammingError

    from app.database.connection import classify_azure_sql_error

    fw_msg = classify_azure_sql_error(
        ProgrammingError(
            "SELECT 1",
            {},
            Exception(
                "Cannot open server 'sql-mediconnect-dev-ci' requested by the login. "
                "Client with IP address '223.181.9.131' is not allowed to access "
                "the server. (40615)"
            ),
        )
    )
    assert "40615" in fw_msg
    assert "firewall" in fw_msg.lower()

    pause_msg = classify_azure_sql_error(
        OperationalError("SELECT 1", {}, Exception("Database is not currently available (40613)"))
    )
    assert "40613" in pause_msg
    assert "auto-pause" in pause_msg.lower()

    auth_msg = classify_azure_sql_error(
        OperationalError("SELECT 1", {}, Exception("Login failed for user 'secret_user' (18456)"))
    )
    assert "18456" in auth_msg
    assert "secret_user" not in auth_msg

    timeout_msg = classify_azure_sql_error(
        OperationalError("SELECT 1", {}, Exception("[HYT00] Login timeout expired"))
    )
    assert "timed out" in timeout_msg.lower()

