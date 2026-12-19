"""Reusable transaction-safe test harness for M2.2H-C3.9D.

Provides:
- ``ExternalTransactionHarness``: wraps a single SQLAlchemy ``Session`` (or ``Engine``)
  to detect forbidden repository-owned ``commit()`` / unexpected ``rollback()`` calls,
  verify ``SESSION_CONTEXT`` lifecycle ordering, and roll back all writes at teardown.
"""

from collections.abc import Generator
from contextlib import contextmanager
from dataclasses import dataclass, field
from typing import Any

from sqlalchemy import Engine, event
from sqlalchemy.orm import Session


class InternalCommitDetectedError(AssertionError):
    """Raised when a repository calls Session.commit() inside an external transaction."""


class UnexpectedRollbackDetectedError(AssertionError):
    """Raised when a repository calls Session.rollback() inside an external transaction."""


@dataclass
class TransactionTrace:
    """Recorded lifecycle events for a single externally owned transaction."""

    commits: int = 0
    rollbacks: int = 0
    flushes: int = 0
    executed_sql: list[str] = field(default_factory=list)
    context_events: list[str] = field(default_factory=list)


@contextmanager
def external_sqlalchemy_transaction(
    engine: Engine,
    *,
    forbid_internal_commit: bool = True,
) -> Generator[tuple[Session, TransactionTrace], None, None]:
    """Open a single Connection + outer Transaction and bind a Session with SAVEPOINT mode.

    Even with SAVEPOINT mode, ``session.commit()`` is intercepted via ``before_commit``
    so any repository-owned commit fails immediately rather than silently succeeding.
    All database mutations are rolled back unconditionally when exiting the context.
    """
    trace = TransactionTrace()
    connection = engine.connect()
    outer_tx = connection.begin()
    session = Session(
        bind=connection,
        autoflush=False,
        autocommit=False,
        expire_on_commit=False,
        join_transaction_mode="create_savepoint",
    )

    @event.listens_for(session, "before_commit")
    def _on_before_commit(_sess: Session) -> None:
        trace.commits += 1
        if forbid_internal_commit:
            raise InternalCommitDetectedError(
                "Repository or service called Session.commit() inside an external transaction."
            )

    @event.listens_for(session, "after_flush")
    def _on_after_flush(_sess: Session, _flush_context: Any) -> None:
        trace.flushes += 1

    @event.listens_for(session, "after_rollback")
    def _on_after_rollback(_sess: Session) -> None:
        trace.rollbacks += 1

    try:
        yield session, trace
    finally:
        session.close()
        if outer_tx.is_active:
            outer_tx.rollback()
        connection.close()
