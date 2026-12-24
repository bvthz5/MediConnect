"""MSSQL dialect compilation regression tests for Department and Specialization queries."""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.dialects import mssql

from app.modules.hospital.models import Department, HospitalSpecialization


def test_department_and_specialization_is_active_compile_valid_tsql() -> None:
    dialect = mssql.dialect()
    dept_stmt = select(Department).where(
        Department.hospital_id == 2,
        Department.is_active == True,  # noqa: E712
    )
    dept_sql = str(dept_stmt.compile(dialect=dialect, compile_kwargs={"literal_binds": True}))
    assert "IS 1" not in dept_sql
    assert "IS 0" not in dept_sql
    assert "= 1" in dept_sql

    spec_stmt = select(HospitalSpecialization).where(
        HospitalSpecialization.hospital_id == 2,
        HospitalSpecialization.is_active == False,  # noqa: E712
    )
    spec_sql = str(spec_stmt.compile(dialect=dialect, compile_kwargs={"literal_binds": True}))
    assert "IS 1" not in spec_sql
    assert "IS 0" not in spec_sql
    assert "= 0" in spec_sql
