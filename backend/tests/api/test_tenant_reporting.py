"""M2.2F-A: Two-hospital reporting isolation and SQL query scoping tests."""

from collections.abc import Generator
from datetime import UTC, datetime, timedelta
from unittest.mock import MagicMock

import pytest
from sqlalchemy.dialects import mssql

from app.core.config import Settings
from app.modules.reporting.repository import SqlReportingRepository
from tests.tenant_support import HOSPITAL_A, HOSPITAL_B, TwoHospitalWorld, headers


@pytest.fixture()
def world(test_settings: Settings) -> Generator[TwoHospitalWorld, None, None]:
    w = TwoHospitalWorld(test_settings)
    yield w
    w.app.dependency_overrides.clear()


def test_hospital_a_and_b_dashboards_are_isolated(world: TwoHospitalWorld) -> None:
    resp_a = world.client.get(
        "/api/v1/reporting/admin-dashboard", headers=headers("admin_a", HOSPITAL_A)
    )
    resp_b = world.client.get(
        "/api/v1/reporting/admin-dashboard", headers=headers("admin_b", HOSPITAL_B)
    )

    assert resp_a.status_code == 200
    assert resp_b.status_code == 200
    assert resp_a.json()["kpis"]["total_doctors"] == 5
    assert resp_a.json()["doctors_by_department"][0]["department_name"] == "Cardiology-A"
    assert resp_b.json()["kpis"]["total_doctors"] == 99
    assert resp_b.json()["doctors_by_department"][0]["department_name"] == "Oncology-B"

    # Admin A cannot query Hospital B dashboard
    cross = world.client.get(
        "/api/v1/reporting/admin-dashboard", headers=headers("admin_a", HOSPITAL_B)
    )
    assert cross.status_code == 403
    assert world.reporting_repo.requested_hospital_ids == [HOSPITAL_A, HOSPITAL_B]


def test_sql_reporting_repository_scopes_every_query_with_hospital_id() -> None:
    executed_sql: list[str] = []
    dialect = mssql.dialect()

    class _FakeRow(tuple):
        pass

    class _FakeResult:
        def __init__(self, scalar: int = 0) -> None:
            self._scalar = scalar

        def one(self) -> tuple[int, ...]:
            return (0, 0, 0, 0)

        def scalar_one(self) -> int:
            return self._scalar

        def all(self) -> list[tuple[object, ...]]:
            return []

    def _capture_execute(stmt: object, *_args: object, **_kwargs: object) -> _FakeResult:
        compiled = str(stmt.compile(dialect=dialect))  # type: ignore[attr-defined]
        executed_sql.append(compiled)
        return _FakeResult()

    session = MagicMock()
    session.execute.side_effect = _capture_execute

    repo = SqlReportingRepository(session)
    now = datetime.now(UTC).replace(tzinfo=None)
    repo.get_admin_dashboard_data(
        hospital_id=HOSPITAL_A,
        now_utc_naive=now,
        trend_start_date=(now - timedelta(days=6)).date(),
        trend_end_date=now.date(),
    )

    assert len(executed_sql) == 9  # 9 SQL queries in get_admin_dashboard_data
    for sql in executed_sql:
        assert "[HospitalID]" in sql, f"Missing [HospitalID] filter in reporting SQL: {sql}"

    # Verify join queries filter BOTH Appointment and AppointmentSlot by HospitalID
    join_appt_queries = [
        s for s in executed_sql if "[Appointment]" in s and "[AppointmentSlot]" in s
    ]
    assert len(join_appt_queries) == 3  # upcoming, today, trends
    for sql in join_appt_queries:
        assert "[Appointment].[HospitalID]" in sql
        assert "[AppointmentSlot].[HospitalID]" in sql

    # Verify Department->DoctorDepartment->HospitalDoctor join filters all three tables
    dept_doc_queries = [s for s in executed_sql if "[DoctorDepartment]" in s]
    assert len(dept_doc_queries) == 1
    assert "[Department].[HospitalID]" in dept_doc_queries[0]
    assert "[DoctorDepartment].[HospitalID]" in dept_doc_queries[0]
    assert "[HospitalDoctor].[HospitalID]" in dept_doc_queries[0]
