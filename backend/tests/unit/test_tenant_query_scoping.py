"""M2.2F-A: Repository SQL scoping, session lifecycle, and background/file guards."""

from unittest.mock import MagicMock

import pytest
from sqlalchemy.dialects import mssql

from app.core.exceptions import AuthorizationError
from app.database import session as session_module
from app.modules.hospital.context import ensure_same_hospital_ownership
from app.modules.hospital.models import HospitalConfiguration
from app.modules.hospital.repository import SqlHospitalRepository


def test_sql_hospital_repository_scopes_reads_and_writes_by_hospital_id() -> None:
    executed_sql: list[str] = []
    added_objects: list[object] = []
    dialect = mssql.dialect()

    class _FakeResult:
        def scalars(self) -> "_FakeResult":
            return self

        def all(self) -> list[object]:
            return []

    def _capture_execute(stmt: object, *_args: object, **_kwargs: object) -> _FakeResult:
        executed_sql.append(str(stmt.compile(dialect=dialect)))  # type: ignore[attr-defined]
        return _FakeResult()

    mock_session = MagicMock()
    mock_session.execute.side_effect = _capture_execute
    mock_session.add.side_effect = added_objects.append

    repo = SqlHospitalRepository(mock_session)
    repo.upsert_canonical_entries(
        hospital_id=1,
        entries={"hospital.profile.name": "Alpha"},
        optional_keys_to_delete=(),
        actor_user_id=3,
        event_type="HospitalConfigurationUpdated",
        event_summary="Updated Alpha",
    )

    assert len(executed_sql) >= 2
    for sql in executed_sql:
        assert "[HospitalConfiguration].[HospitalID]" in sql

    cfg_objs = [o for o in added_objects if isinstance(o, HospitalConfiguration)]
    assert len(cfg_objs) == 1
    assert cfg_objs[0].hospital_id == 1


def test_get_db_session_rolls_back_and_closes_on_error(monkeypatch: pytest.MonkeyPatch) -> None:
    fake_session = MagicMock()
    monkeypatch.setattr(session_module, "get_session_factory", lambda: lambda: fake_session)

    gen = session_module.get_db_session()
    yielded = next(gen)
    assert yielded is fake_session

    with pytest.raises(RuntimeError, match="boom"):
        gen.throw(RuntimeError("boom"))

    fake_session.rollback.assert_called_once()
    fake_session.close.assert_called_once()


def test_get_db_session_closes_cleanly_on_success(monkeypatch: pytest.MonkeyPatch) -> None:
    fake_session = MagicMock()
    monkeypatch.setattr(session_module, "get_session_factory", lambda: lambda: fake_session)

    gen = session_module.get_db_session()
    assert next(gen) is fake_session
    with pytest.raises(StopIteration):
        next(gen)

    fake_session.rollback.assert_not_called()
    fake_session.close.assert_called_once()


def test_file_and_notification_hospital_ownership_guards() -> None:
    # Document download / metadata from Hospital B denied under Hospital A context
    with pytest.raises(AuthorizationError):
        ensure_same_hospital_ownership(
            expected_hospital_id=1,
            related_hospital_ids={"medical_document.hospital_id": 2},
            actor_user_id=3,
        )

    # Notification delivery referencing Hospital B notification denied under Hospital A context
    with pytest.raises(AuthorizationError):
        ensure_same_hospital_ownership(
            expected_hospital_id=1,
            related_hospital_ids={
                "notification.hospital_id": 1,
                "notification_delivery.hospital_id": 2,
            },
            actor_user_id=3,
        )
