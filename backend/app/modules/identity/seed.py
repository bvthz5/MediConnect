"""Idempotent seeding of the four canonical MediConnect roles in dbo.Role."""

from sqlalchemy import select
from sqlalchemy.orm import Session

import app.database.models  # noqa: F401
from app.database.session import get_session_factory
from app.modules.identity.models import Role
from app.shared.constants.roles import RoleName

CANONICAL_ROLE_DESCRIPTIONS: dict[RoleName, str] = {
    RoleName.SUPER_ADMIN: "Platform-level SaaS super administrator (Entra ID + MFA).",
    RoleName.HOSPITAL_ADMIN: "Hospital Administrator portal role (Entra ID + MFA).",
    RoleName.DOCTOR: "Licensed Physician portal role (Entra ID + MFA).",
    RoleName.PATIENT: "Patient self-service portal role (Entra External ID).",
}


def seed_canonical_roles(session: Session) -> list[str]:
    """Insert missing canonical Role rows without modifying or duplicating existing rows."""
    existing = set(session.execute(select(Role.role_name)).scalars().all())
    created: list[str] = []
    for role_name, description in CANONICAL_ROLE_DESCRIPTIONS.items():
        if role_name.value not in existing:
            session.add(Role(role_name=role_name.value, description=description))
            created.append(role_name.value)
    if created:
        session.commit()
    return created


if __name__ == "__main__":
    with get_session_factory()() as db_session:
        inserted = seed_canonical_roles(db_session)
        rows = db_session.execute(select(Role.role_id, Role.role_name).order_by(Role.role_id)).all()
        print("SEEDED_NOW:", inserted)
        print("ALL_ROLES:", rows)
