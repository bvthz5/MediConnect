"""SQLAlchemy 2.x session factory and FastAPI request-scoped session dependency."""

from collections.abc import Generator

from sqlalchemy.orm import Session, sessionmaker

import app.database.models  # noqa: F401  # Register all 27 ORM mappers before queries execute
from app.database.connection import get_engine


def get_session_factory() -> sessionmaker[Session]:
    """Build a SQLAlchemy 2.x sessionmaker bound to the active Azure SQL engine."""
    return sessionmaker(
        bind=get_engine(),
        autoflush=False,
        autocommit=False,
        expire_on_commit=False,
        class_=Session,
    )


def get_db_session() -> Generator[Session, None, None]:
    """Provide a request-scoped database session with safe rollback on error."""
    factory = get_session_factory()
    session = factory()
    try:
        yield session
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()
