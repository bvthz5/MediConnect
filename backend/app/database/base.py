"""SQLAlchemy 2.x DeclarativeBase with explicit SQL Server naming conventions.

Database Design v2.0 standards enforced here:
- Singular PascalCase table names and PascalCase columns (declared per model in Phase 2).
- Deterministic constraint/index naming for backward-compatible Alembic migrations.
- No cascade deletes; soft deactivation via IsActive / status columns.
"""

from sqlalchemy import MetaData
from sqlalchemy.orm import DeclarativeBase

NAMING_CONVENTION: dict[str, str] = {
    "ix": "IX_%(table_name)s_%(column_0_N_name)s",
    "uq": "UQ_%(table_name)s_%(column_0_N_name)s",
    "ck": "CK_%(table_name)s_%(constraint_name)s",
    "fk": "FK_%(table_name)s_%(column_0_N_name)s_%(referred_table_name)s",
    "pk": "PK_%(table_name)s",
}


class Base(DeclarativeBase):
    """Base ORM class shared by all 13 MediConnect backend modules."""

    metadata = MetaData(naming_convention=NAMING_CONVENTION)
