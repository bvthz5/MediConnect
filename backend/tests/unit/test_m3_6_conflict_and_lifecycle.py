"""Unit tests for M3.6 IntegrityError classification, migration SQL, and reset guards."""

from __future__ import annotations

import pytest
from alembic import command as alembic_command
from pydantic import ValidationError
from sqlalchemy.exc import IntegrityError

from app.core.config import Settings
from app.core.exceptions import ConflictError, MediConnectError
from app.database.bootstrap import _build_alembic_config
from app.modules.platform.service import _classify_integrity_error
from scripts.reset_database import expected_confirmation_phrase, validate_reset_preconditions


def _make_integrity_error(msg: str) -> IntegrityError:
    return IntegrityError("INSERT INTO ...", {}, Exception(msg))


def test_classify_integrity_error_maps_check_constraint_to_500_not_409() -> None:
    exc = _make_integrity_error(
        '("23000", "[23000] [SQL Server]The INSERT statement conflicted with the CHECK '
        'constraint \\"CK_AuthActionToken_CK_AuthActionToken_TokenType\\". (547)")'
    )
    mapped = _classify_integrity_error(exc)
    assert isinstance(mapped, MediConnectError)
    assert not isinstance(mapped, ConflictError)
    assert mapped.status_code == 500
    assert mapped.error_code == "database_constraint_error"


def test_classify_integrity_error_maps_unique_indexes_to_specific_409_codes() -> None:
    inv_err = _classify_integrity_error(
        _make_integrity_error(
            "Cannot insert duplicate key row in object 'dbo.HospitalAdminInvitation' "
            "with unique index 'UX_HospitalAdminInvitation_ActivePerMembership'. (2601)"
        )
    )
    assert isinstance(inv_err, ConflictError)
    assert inv_err.status_code == 409
    assert inv_err.error_code == "HOSPITAL_ADMIN_INVITATION_ALREADY_PENDING"

    user_err = _classify_integrity_error(
        _make_integrity_error(
            "Cannot insert duplicate key row in object 'dbo.UserAccount' "
            "with unique index 'UX_UserAccount_IdentityProvider_Email'. (2627)"
        )
    )
    assert isinstance(user_err, ConflictError)
    assert user_err.error_code == "HOSPITAL_ADMIN_EMAIL_ALREADY_REGISTERED"

    mem_err = _classify_integrity_error(
        _make_integrity_error(
            "Violation of UNIQUE KEY constraint "
            "'UQ_HospitalMembership_HospitalID_UserID_RoleID'. (2627)"
        )
    )
    assert isinstance(mem_err, ConflictError)
    assert mem_err.error_code == "HOSPITAL_ADMIN_MEMBERSHIP_ALREADY_EXISTS"


def test_m3_6_offline_sql_drops_doubled_check_constraint(
    capsys: pytest.CaptureFixture[str],
) -> None:
    cfg = _build_alembic_config()
    alembic_command.upgrade(cfg, "a1b2c3d4e5f6:b2c3d4e5f6a7", sql=True)
    out = capsys.readouterr().out
    assert "CK_AuthActionToken_CK_AuthActionToken_TokenType" in out
    assert "N'HospitalAdminActivation'" in out


def test_reset_database_preconditions_block_production_and_unconfirmed() -> None:
    with pytest.raises(ValueError, match="prohibited"):
        validate_reset_preconditions(
            environment="production",
            server="sql-mediconnect-dev-ci.database.windows.net",
            database="MediConnect",
            configured_server="sql-mediconnect-dev-ci.database.windows.net",
            configured_database="MediConnect",
            db_reset_allowed=True,
            confirm_phrase=expected_confirmation_phrase("MediConnect"),
            dry_run=False,
        )

    with pytest.raises(ValueError, match="protected system database"):
        validate_reset_preconditions(
            environment="local",
            server="sql-mediconnect-dev-ci.database.windows.net",
            database="master",
            configured_server="sql-mediconnect-dev-ci.database.windows.net",
            configured_database="MediConnect",
            db_reset_allowed=True,
            confirm_phrase=expected_confirmation_phrase("master"),
            dry_run=False,
        )

    with pytest.raises(ValueError, match="DB_RESET_ALLOWED"):
        validate_reset_preconditions(
            environment="local",
            server="sql-mediconnect-dev-ci.database.windows.net",
            database="MediConnect",
            configured_server="sql-mediconnect-dev-ci.database.windows.net",
            configured_database="MediConnect",
            db_reset_allowed=False,
            confirm_phrase=expected_confirmation_phrase("MediConnect"),
            dry_run=False,
        )

    # Dry run succeeds without DB_RESET_ALLOWED=true
    validate_reset_preconditions(
        environment="local",
        server="sql-mediconnect-dev-ci.database.windows.net",
        database="MediConnect",
        configured_server="sql-mediconnect-dev-ci.database.windows.net",
        configured_database="MediConnect",
        db_reset_allowed=False,
        confirm_phrase=None,
        dry_run=True,
    )


def test_settings_rejects_db_reset_allowed_in_production() -> None:
    with pytest.raises(ValidationError, match="DB_RESET_ALLOWED"):
        Settings(
            _env_file=None,  # type: ignore[call-arg]
            environment="production",
            db_reset_allowed=True,
            database_url="mssql+pyodbc://@sql-mediconnect-dev-ci.database.windows.net:1433/MediConnect?driver=ODBC+Driver+18+for+SQL+Server&Encrypt=yes&TrustServerCertificate=no",
            jwt_secret_key="x" * 48,
            entra_staff_tenant_id="11111111-1111-1111-1111-111111111111",
            entra_staff_client_id="22222222-2222-2222-2222-222222222222",
            entra_patient_tenant_id="33333333-3333-3333-3333-333333333333",
            entra_patient_client_id="44444444-4444-4444-4444-444444444444",
            azure_client_id="55555555-5555-5555-5555-555555555555",
            cors_origins=["https://admin.mediconnect.example"],
            mediconnect_invitation_redirect_url="https://admin.mediconnect.example/auth/callback",
        )
