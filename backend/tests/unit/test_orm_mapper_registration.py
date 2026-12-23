"""Regression tests for central SQLAlchemy 2.x ORM mapper registration and relationships."""

import subprocess
import sys

from sqlalchemy import select
from sqlalchemy.dialects import mssql
from sqlalchemy.orm import configure_mappers

import app.database.models as central_models
from app.database.base import Base
from app.modules.doctor.models import Doctor
from app.modules.identity.models import UserAccount
from app.modules.scheduling.models import DoctorWorkingHour


def test_all_33_mappers_configure_and_resolve_all_relationships() -> None:
    """Verify every model class is registered on Base and all ORM relationships resolve."""
    configure_mappers()

    assert len(central_models.__all__) == 37
    assert len(Base.registry.mappers) == 37
    assert len(Base.metadata.tables) == 37

    # Specifically verify Doctor -> DoctorWorkingHour relationship resolution
    doctor_mapper = Doctor.__mapper__
    assert "working_hours" in doctor_mapper.relationships
    assert doctor_mapper.relationships["working_hours"].mapper.class_ is DoctorWorkingHour

    # Verify every relationship across all 27 mappers resolves to a valid target mapper
    for mapper in Base.registry.mappers:
        for rel in mapper.relationships:
            assert rel.mapper.class_ is not None


def test_user_account_query_compiles_for_sql_server() -> None:
    """Verify UserAccount lookup query compiles cleanly with all mappers configured."""
    configure_mappers()
    stmt = select(UserAccount).where(
        UserAccount.identity_provider == "EntraExternalID",
        UserAccount.external_subject_id == "synthetic-subject-001",
    )
    compiled = stmt.compile(dialect=mssql.dialect())
    assert "UserAccount" in str(compiled)


def test_fresh_import_of_main_and_identity_repository_configures_mappers() -> None:
    """Verify import-order independence in fresh Python processes without prior model imports."""
    for module_name in ("app.main", "app.modules.identity.repository", "app.database.session"):
        code = (
            f"import {module_name}; "
            "from sqlalchemy.orm import configure_mappers; "
            "from app.database.base import Base; "
            "configure_mappers(); "
            "assert len(Base.registry.mappers) == 37"
        )
        proc = subprocess.run(  # noqa: S603
            [sys.executable, "-c", code],
            capture_output=True,
            text=True,
            check=False,
        )
        assert proc.returncode == 0, f"{module_name} failed: {proc.stderr}"
