"""Unit tests for M2.2G-D hospital membership resolution and SQL compilation."""

from types import SimpleNamespace
from unittest.mock import MagicMock

from sqlalchemy.dialects import mssql

from app.modules.identity.repository import SqlIdentityRepository, UserAccountRecord
from app.modules.identity.schemas import HospitalMembershipRecord
from app.modules.identity.service import IdentityService
from app.shared.constants.roles import RoleName
from app.shared.constants.statuses import AccountStatus, HospitalStatus, IdentityProvider
from tests.conftest import InMemoryIdentityRepository


def test_sql_identity_repo_superadmin_returns_empty_without_querying() -> None:
    session = MagicMock()
    repo = SqlIdentityRepository(session)

    result = repo.get_hospital_memberships_for_user(
        user_id=1,
        roles=frozenset({RoleName.SUPER_ADMIN, RoleName.HOSPITAL_ADMIN}),
        patient_id=None,
        doctor_id=None,
    )

    assert result == []
    session.execute.assert_not_called()


def test_sql_identity_repo_hospital_admin_query_filters_active_membership_and_hospital() -> None:
    session = MagicMock()
    session.execute.return_value.all.return_value = [
        SimpleNamespace(
            hospital_id=1,
            hospital_code="MEDICONNECT_TEST",
            hospital_name="MediConnect Test Hospital",
            hospital_status="Active",
        ),
        SimpleNamespace(
            hospital_id=2,
            hospital_code="MEDICONNECT_TEST_B",
            hospital_name="MediConnect Test Hospital B",
            hospital_status="Active",
        ),
    ]
    repo = SqlIdentityRepository(session)

    result = repo.get_hospital_memberships_for_user(
        user_id=100,
        roles=frozenset({RoleName.HOSPITAL_ADMIN}),
        patient_id=None,
        doctor_id=None,
    )

    assert len(result) == 2
    assert result[0] == HospitalMembershipRecord(
        hospital_id=1,
        hospital_code="MEDICONNECT_TEST",
        hospital_name="MediConnect Test Hospital",
        hospital_status=HospitalStatus.ACTIVE,
        role=RoleName.HOSPITAL_ADMIN,
        is_active=True,
    )
    stmt = session.execute.call_args[0][0]
    compiled = str(stmt.compile(dialect=mssql.dialect()))
    assert "JOIN [HospitalMembership]" in compiled
    assert "JOIN [Role]" in compiled
    assert "[HospitalMembership].[UserID] =" in compiled
    assert "[HospitalMembership].[IsActive] = 1" in compiled
    assert "[Hospital].[HospitalStatus] =" in compiled


def test_sql_identity_repo_doctor_requires_doctor_id_and_active_hospital_doctor() -> None:
    session = MagicMock()
    repo = SqlIdentityRepository(session)

    # Global Doctor role without DoctorID must not query or infer membership.
    assert (
        repo.get_hospital_memberships_for_user(
            user_id=101,
            roles=frozenset({RoleName.DOCTOR}),
            patient_id=None,
            doctor_id=None,
        )
        == []
    )
    session.execute.assert_not_called()

    session.execute.return_value.all.return_value = [
        SimpleNamespace(
            hospital_id=1,
            hospital_code="MEDICONNECT_TEST",
            hospital_name="MediConnect Test Hospital",
            hospital_status="Active",
        )
    ]
    result = repo.get_hospital_memberships_for_user(
        user_id=101,
        roles=frozenset({RoleName.DOCTOR}),
        patient_id=None,
        doctor_id=55,
    )
    assert len(result) == 1
    assert result[0].role == RoleName.DOCTOR

    stmt = session.execute.call_args[0][0]
    compiled = str(stmt.compile(dialect=mssql.dialect()))
    assert "JOIN [HospitalMembership]" in compiled
    assert "JOIN [HospitalDoctor]" in compiled
    assert "[HospitalDoctor].[DoctorID] =" in compiled
    assert "[HospitalDoctor].[DoctorStatus] =" in compiled
    assert "[HospitalMembership].[IsActive] = 1" in compiled
    assert "[Hospital].[HospitalStatus] =" in compiled


def test_sql_identity_repo_patient_requires_patient_id_and_active_hospital_patient() -> None:
    session = MagicMock()
    repo = SqlIdentityRepository(session)

    assert (
        repo.get_hospital_memberships_for_user(
            user_id=103,
            roles=frozenset({RoleName.PATIENT}),
            patient_id=None,
            doctor_id=None,
        )
        == []
    )
    session.execute.assert_not_called()

    session.execute.return_value.all.return_value = [
        SimpleNamespace(
            hospital_id=2,
            hospital_code="MEDICONNECT_TEST_B",
            hospital_name="MediConnect Test Hospital B",
            hospital_status="Active",
        )
    ]
    result = repo.get_hospital_memberships_for_user(
        user_id=103,
        roles=frozenset({RoleName.PATIENT}),
        patient_id=77,
        doctor_id=None,
    )
    assert len(result) == 1
    assert result[0].role == RoleName.PATIENT

    stmt = session.execute.call_args[0][0]
    compiled = str(stmt.compile(dialect=mssql.dialect()))
    assert "JOIN [HospitalPatient]" in compiled
    assert "[HospitalPatient].[PatientID] =" in compiled
    assert "[HospitalPatient].[IsActive] = 1" in compiled
    assert "[Hospital].[HospitalStatus] =" in compiled


def test_identity_service_resolve_principal_populates_memberships_and_excludes_superadmin() -> None:
    repo = InMemoryIdentityRepository()
    repo.users[(IdentityProvider.ENTRA_ID.value, "sup-oid")] = UserAccountRecord(
        user_id=1,
        identity_provider=IdentityProvider.ENTRA_ID.value,
        external_subject_id="sup-oid",
        email="super@mediconnect.local",
        display_name="Super Admin",
        account_status=AccountStatus.ACTIVE.value,
    )
    repo.roles[1] = [RoleName.SUPER_ADMIN]
    repo.hospital_memberships[1] = [
        HospitalMembershipRecord(
            hospital_id=1,
            hospital_code="HOSP_A",
            hospital_name="Hospital A",
            hospital_status=HospitalStatus.ACTIVE,
            role=RoleName.HOSPITAL_ADMIN,
            is_active=True,
        )
    ]

    service = IdentityService(repo)
    from app.core.security import AuthenticatedUser

    principal = service.resolve_principal(
        AuthenticatedUser(
            subject_id="sup-oid",
            identity_provider=IdentityProvider.ENTRA_ID,
            email="super@mediconnect.local",
            display_name="Super Admin",
            roles=frozenset({RoleName.SUPER_ADMIN}),
            mfa_verified=True,
        )
    )
    assert principal.hospital_memberships == ()
