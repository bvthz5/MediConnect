"""Safety guards and transaction-aware fixture harness for M2.2H-C3.7B+ security tests.

IMPORTANT:
- No database connection or writes happen at import time.
- Live SQL Server execution requires explicit RUN_DB_INTEGRATION_TESTS=1 AND passing
  all 7 runtime safety checks against the disposable database only.
"""

import os
from collections.abc import Generator
from contextlib import contextmanager, suppress
from dataclasses import dataclass

from sqlalchemy import Engine, text
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.database.connection import create_database_engine
from tests.integration.security.fixtures import (
    AuditEventSpec,
    ClinicalDatasetSpec,
    HospitalSpec,
    HybridDatasetSpec,
    IdentitySpec,
    MembershipDatasetSpec,
    build_synthetic_audit_events,
    build_synthetic_clinical_dataset,
    build_synthetic_hospitals,
    build_synthetic_hybrid_dataset,
    build_synthetic_identities,
    build_synthetic_memberships,
)
from tests.integration.security.fixtures.hospitals import SYNTHETIC_HOSPITAL_KEY_PREFIX
from tests.integration.security.fixtures.identities import (
    SYNTHETIC_EMAIL_DOMAIN,
    SYNTHETIC_SUBJECT_PREFIX,
)

EXPECTED_SQL_SERVER = r"Thaz\MSSQLSERVER04"
DISPOSABLE_DB_NAME = "MediConnectDev_PostM1_Test"
PROTECTED_MAIN_DB_NAME = "MediConnectDev"
EXPECTED_ALEMBIC_REVISION = "a3c9e1b72f04"
EXPECTED_POLICY_NAME = "HospitalTenantIsolationPolicy"
EXPECTED_APP_PRINCIPAL = "mediconnect_app"


class FixtureSafetyError(RuntimeError):
    """Raised when a security fixture guard detects an unsafe target or configuration."""


@dataclass(frozen=True, slots=True)
class TwoHospitalFixtureBundle:
    """Complete deterministic, synthetic two-hospital fixture bundle."""

    hospitals: tuple[HospitalSpec, HospitalSpec]
    identities: tuple[IdentitySpec, ...]
    memberships: MembershipDatasetSpec
    clinical: ClinicalDatasetSpec
    hybrid: HybridDatasetSpec
    audit: tuple[AuditEventSpec, ...]


def build_two_hospital_fixture_bundle() -> TwoHospitalFixtureBundle:
    """Construct the deterministic in-memory two-hospital fixture bundle (no DB writes)."""
    return TwoHospitalFixtureBundle(
        hospitals=build_synthetic_hospitals(),
        identities=build_synthetic_identities(),
        memberships=build_synthetic_memberships(),
        clinical=build_synthetic_clinical_dataset(),
        hybrid=build_synthetic_hybrid_dataset(),
        audit=build_synthetic_audit_events(),
    )


def validate_fixture_environment_opt_in(
    *,
    run_db_integration_tests: str | None,
    settings: Settings,
) -> None:
    """Fail closed unless explicit opt-in and disposable-database configuration are present."""
    if run_db_integration_tests != "1":
        raise FixtureSafetyError(
            "RUN_DB_INTEGRATION_TESTS=1 is required before opening a live security test session."
        )
    if not settings.db_name:
        raise FixtureSafetyError("Database name configuration is missing.")
    normalized_db = settings.db_name.strip()
    if normalized_db.casefold() == PROTECTED_MAIN_DB_NAME.casefold():
        raise FixtureSafetyError(
            f"Refusing to run security fixtures against protected database "
            f"{PROTECTED_MAIN_DB_NAME!r}."
        )
    if "prod" in normalized_db.casefold() or "azure" in normalized_db.casefold():
        raise FixtureSafetyError(
            f"Refusing to run security fixtures against disallowed database {normalized_db!r}."
        )
    if normalized_db != DISPOSABLE_DB_NAME:
        raise FixtureSafetyError(
            f"Security fixtures require exact disposable database {DISPOSABLE_DB_NAME!r}, "
            f"got {normalized_db!r}."
        )


def validate_synthetic_bundle_markers(bundle: TwoHospitalFixtureBundle) -> None:
    """Verify every hospital and identity fixture uses synthetic-only identifiers."""
    for hosp in bundle.hospitals:
        if not hosp.hospital_code.startswith(SYNTHETIC_HOSPITAL_KEY_PREFIX):
            raise FixtureSafetyError(
                f"Non-synthetic hospital_code detected: {hosp.hospital_code!r}"
            )
    for ident in bundle.identities:
        if not ident.external_subject_id.startswith(SYNTHETIC_SUBJECT_PREFIX):
            raise FixtureSafetyError(
                f"Non-synthetic external_subject_id detected: {ident.external_subject_id!r}"
            )
        if not ident.email.endswith(f"@{SYNTHETIC_EMAIL_DOMAIN}"):
            raise FixtureSafetyError(f"Non-synthetic email domain detected: {ident.email!r}")


def verify_live_database_preflight(
    session: Session,
    *,
    require_rls_enabled: bool,
) -> None:
    """Verify live SQL Server identity, DB name, revision, RLS policy state, and principal."""
    row = session.execute(
        text(
            "SELECT @@SERVERNAME, DB_NAME(), "
            "CAST(DATABASEPROPERTYEX(DB_NAME(), 'Status') AS NVARCHAR(40)), "
            "USER_NAME()"
        )
    ).one()
    server_name, db_name, db_status, principal_name = (
        str(row[0]),
        str(row[1]),
        str(row[2]),
        str(row[3]),
    )
    if server_name != EXPECTED_SQL_SERVER:
        raise FixtureSafetyError(
            f"Unexpected SQL Server {server_name!r} != {EXPECTED_SQL_SERVER!r}"
        )
    if db_name == PROTECTED_MAIN_DB_NAME or db_name != DISPOSABLE_DB_NAME:
        raise FixtureSafetyError(f"Refusing live DB {db_name!r}; expected {DISPOSABLE_DB_NAME!r}.")
    if db_status != "ONLINE":
        raise FixtureSafetyError(f"Database status is {db_status!r}, expected 'ONLINE'.")
    if principal_name != EXPECTED_APP_PRINCIPAL:
        raise FixtureSafetyError(
            f"Expected test principal {EXPECTED_APP_PRINCIPAL!r}, got {principal_name!r}."
        )

    rev = str(session.execute(text("SELECT version_num FROM dbo.alembic_version")).scalar_one())
    if rev != EXPECTED_ALEMBIC_REVISION:
        raise FixtureSafetyError(
            f"Unexpected Alembic revision {rev!r}; expected {EXPECTED_ALEMBIC_REVISION!r}."
        )

    pol_enabled = session.execute(
        text("SELECT is_enabled FROM sys.security_policies WHERE name = :pol_name"),
        {"pol_name": EXPECTED_POLICY_NAME},
    ).scalar_one_or_none()
    if pol_enabled is None:
        raise FixtureSafetyError(f"Missing RLS policy {EXPECTED_POLICY_NAME!r}.")
    if bool(pol_enabled) != require_rls_enabled:
        raise FixtureSafetyError(
            f"Policy {EXPECTED_POLICY_NAME!r} is_enabled={bool(pol_enabled)}, "
            f"expected {require_rls_enabled}."
        )


@contextmanager
def guarded_security_test_session(
    *,
    require_rls_enabled: bool = True,
) -> Generator[Session, None, None]:
    """Open an isolated, rollback-only disposable DB session after passing all 7 safety guards."""
    settings = get_settings()
    validate_fixture_environment_opt_in(
        run_db_integration_tests=os.getenv("RUN_DB_INTEGRATION_TESTS"),
        settings=settings,
    )
    bundle = build_two_hospital_fixture_bundle()
    validate_synthetic_bundle_markers(bundle)

    engine: Engine = create_database_engine(settings)
    conn = engine.connect()
    outer_tx = conn.begin()
    session = Session(
        bind=conn,
        autoflush=False,
        autocommit=False,
        expire_on_commit=False,
        join_transaction_mode="create_savepoint",
    )
    try:
        verify_live_database_preflight(session, require_rls_enabled=require_rls_enabled)
        yield session
    finally:
        with suppress(Exception):
            session.execute(text("EXEC sec.usp_clear_tenant_context"))
        session.close()
        outer_tx.rollback()
        conn.close()
        engine.dispose()
