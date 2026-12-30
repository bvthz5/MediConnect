"""Static and AST-level validation for the initial Alembic migration script.

Inspects the generated migration module without executing any DDL against SQL Server.
"""

import ast
import importlib.util
from pathlib import Path

from tests.unit.test_database_models_metadata import EXPECTED_INDEXES, EXPECTED_TABLE_COLUMNS

_POST_INITIAL_TABLES = frozenset(
    {
        "Hospital",
        "HospitalMembership",
        "HospitalDoctor",
        "HospitalPatient",
        "HospitalSpecialization",
        "HospitalAdminInvitation",
        "HospitalNameChangeRequest",
        "DepartmentSpecialization",
        "UserLocalCredential",
        "UserOAuthIdentity",
        "AuthActionToken",
        "GraphCircuitBreakerState",
        "MFAFactor",
        "MFARecoveryCode",
        "DoctorInvitationAuthMethod",
        "DoctorAvailabilityRequest",
        "InvestigationRequest",
        "DoctorCredentialDocument",
        "HospitalAnnouncement",
        "ConversationThread",
        "ThreadMessage",
        "PatientAllergyAssessment",
        "PatientAllergy",
        "DoctorNotificationReceipt",
        "DoctorPreference",
    }
)
_POST_INITIAL_INDEXES = frozenset(
    {
        "IX_HospitalMembership_UserID_IsActive",
        "UX_HospitalPatient_HospitalID_MedicalRecordNumber",
        "IX_HospitalAdminInvitation_MembershipID",
        "IX_HospitalAdminInvitation_InvitedEmail",
        "IX_HospitalAdminInvitation_InvitedUserEntraOID",
        "UX_HospitalAdminInvitation_ActivePerMembership",
        "UX_UserAccount_IdentityProvider_Email",
        "IX_HospitalNameChangeRequest_HospitalID",
        "IX_HospitalNameChangeRequest_RequestStatus",
        "UX_HospitalNameChangeRequest_ActivePerHospital",
        "IX_DepartmentSpecialization_Hospital_Dept",
        "IX_DepartmentSpecialization_Hospital_Spec",
        "UX_Specialization_Global_NormalizedName",
        "UX_Specialization_HospitalLocal_NormalizedName",
        "IX_AuthActionToken_UserID_Type_Status",
        "IX_AuthActionToken_MembershipID",
        "IX_AuthActionToken_InvitationID",
        "IX_MFARecoveryCode_UserID",
        "IX_DoctorAvailabilityRequest_Hospital_Status_StartAt",
        "IX_DoctorAvailabilityRequest_Doctor_StartAt",
        "IX_InvestigationRequest_Hospital_Doctor",
        "IX_InvestigationRequest_Patient",
        "IX_DoctorCredentialDocument_Doctor_Hospital",
        "IX_HospitalAnnouncement_Hospital_Active",
        "IX_ConversationThread_Doctor_Hospital",
        "IX_ThreadMessage_Thread_SentAt",
        "IX_PatientAllergy_Patient_Hospital",
        "IX_DoctorNotificationReceipt_Doctor_Hospital",
    }
)
_INITIAL_TABLES = frozenset(EXPECTED_TABLE_COLUMNS.keys()) - _POST_INITIAL_TABLES
_INITIAL_INDEXES = EXPECTED_INDEXES - _POST_INITIAL_INDEXES

MIGRATION_PATH = (
    Path(__file__).resolve().parents[2]
    / "migrations"
    / "versions"
    / "20261216_0012_874789f78b30_initial_mediconnect_database_schema.py"
)


def _load_migration_ast() -> ast.Module:
    source = MIGRATION_PATH.read_text(encoding="utf-8")
    return ast.parse(source, filename=str(MIGRATION_PATH))


def _get_func_body(module_ast: ast.Module, func_name: str) -> list[ast.stmt]:
    for node in module_ast.body:
        if isinstance(node, ast.FunctionDef) and node.name == func_name:
            return node.body
    raise AssertionError(f"Function {func_name} not found in migration")


def test_initial_migration_importable_and_metadata_valid() -> None:
    assert MIGRATION_PATH.exists()
    spec = importlib.util.spec_from_file_location("initial_migration", MIGRATION_PATH)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)

    assert mod.revision == "874789f78b30"
    assert mod.down_revision is None
    assert callable(mod.upgrade)
    assert callable(mod.downgrade)


def test_upgrade_creates_all_27_tables_14_indexes_and_no_action_fks() -> None:
    tree = _load_migration_ast()
    upgrade_body = _get_func_body(tree, "upgrade")

    created_tables: list[str] = []
    created_indexes: list[str] = []
    fk_calls = 0

    for stmt in upgrade_body:
        if isinstance(stmt, ast.Expr) and isinstance(stmt.value, ast.Call):
            call = stmt.value
            if isinstance(call.func, ast.Attribute) and isinstance(call.func.value, ast.Name):
                if call.func.value.id == "op" and call.func.attr == "create_table":
                    assert isinstance(call.args[0], ast.Constant)
                    created_tables.append(str(call.args[0].value))
                    for arg in call.args[1:]:
                        if (
                            isinstance(arg, ast.Call)
                            and isinstance(arg.func, ast.Attribute)
                            and arg.func.attr == "ForeignKeyConstraint"
                        ):
                            fk_calls += 1
                            kw_map = {
                                kw.arg: kw.value.value
                                for kw in arg.keywords
                                if isinstance(kw.value, ast.Constant)
                            }
                            assert kw_map.get("ondelete") == "NO ACTION"
                            assert kw_map.get("onupdate") == "NO ACTION"
                elif call.func.value.id == "op" and call.func.attr == "create_index":
                    assert isinstance(call.args[0], ast.Constant)
                    created_indexes.append(str(call.args[0].value))
                elif call.func.value.id == "op":
                    assert call.func.attr not in ("drop_table", "drop_column")

    assert len(created_tables) == 27
    assert set(created_tables) == _INITIAL_TABLES
    assert len(created_indexes) == 14
    assert set(created_indexes) == _INITIAL_INDEXES
    assert fk_calls == 37


def test_downgrade_drops_all_27_tables_and_14_indexes_in_reverse() -> None:
    tree = _load_migration_ast()
    upgrade_body = _get_func_body(tree, "upgrade")
    downgrade_body = _get_func_body(tree, "downgrade")

    created_tables = [
        str(stmt.value.args[0].value)
        for stmt in upgrade_body
        if isinstance(stmt, ast.Expr)
        and isinstance(stmt.value, ast.Call)
        and isinstance(stmt.value.func, ast.Attribute)
        and stmt.value.func.attr == "create_table"
        and isinstance(stmt.value.args[0], ast.Constant)
    ]
    dropped_tables = [
        str(stmt.value.args[0].value)
        for stmt in downgrade_body
        if isinstance(stmt, ast.Expr)
        and isinstance(stmt.value, ast.Call)
        and isinstance(stmt.value.func, ast.Attribute)
        and stmt.value.func.attr == "drop_table"
        and isinstance(stmt.value.args[0], ast.Constant)
    ]
    dropped_indexes = [
        str(stmt.value.args[0].value)
        for stmt in downgrade_body
        if isinstance(stmt, ast.Expr)
        and isinstance(stmt.value, ast.Call)
        and isinstance(stmt.value.func, ast.Attribute)
        and stmt.value.func.attr == "drop_index"
        and isinstance(stmt.value.args[0], ast.Constant)
    ]

    assert dropped_tables == list(reversed(created_tables))
    assert len(dropped_indexes) == 14
    assert set(dropped_indexes) == _INITIAL_INDEXES


def test_migration_preserves_sql_server_rowversion_and_filtered_index() -> None:
    source = MIGRATION_PATH.read_text(encoding="utf-8")
    assert "mssql.ROWVERSION()" in source
    assert "mssql_where=sa.text(\"AppointmentStatus = N'Booked'\")" in source
    assert 'mssql_include=["EndAt", "SlotStatus"]' in source
    assert "mssql.UNIQUEIDENTIFIER()" in source
    assert "SYSUTCDATETIME()" in source
