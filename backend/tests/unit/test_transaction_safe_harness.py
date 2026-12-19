"""Unit tests for the M2.2H-C3.9D external_sqlalchemy_transaction harness."""

import pytest
from sqlalchemy import Integer, String, create_engine, select
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

from tests.transaction_support import (
    InternalCommitDetectedError,
    external_sqlalchemy_transaction,
)


class _HarnessBase(DeclarativeBase):
    pass


class _HarnessRow(_HarnessBase):
    __tablename__ = "harness_probe"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    label: Mapped[str] = mapped_column(String(50), nullable=False)


def test_external_transaction_harness_rolls_back_flushed_writes() -> None:
    engine = create_engine("sqlite:///:memory:")
    _HarnessBase.metadata.create_all(engine)

    with external_sqlalchemy_transaction(engine) as (session, trace):
        session.add(_HarnessRow(label="ephemeral"))
        session.flush()
        assert trace.flushes == 1
        assert trace.commits == 0
        assert session.execute(select(_HarnessRow)).scalars().all()

    with engine.connect() as conn:
        remaining = conn.execute(select(_HarnessRow)).all()
    assert remaining == []


def test_external_transaction_harness_detects_forbidden_internal_commit() -> None:
    engine = create_engine("sqlite:///:memory:")
    _HarnessBase.metadata.create_all(engine)

    with (
        pytest.raises(InternalCommitDetectedError, match=r"Session\.commit\(\)"),
        external_sqlalchemy_transaction(engine, forbid_internal_commit=True) as (session, trace),
    ):
        session.add(_HarnessRow(label="committed-by-mistake"))
        session.commit()

    assert trace.commits == 1
    with engine.connect() as conn:
        remaining = conn.execute(select(_HarnessRow)).all()
    assert remaining == []
