"""Read-only diagnostic tool for HospitalAdmin invitation conflicts.

Usage:
    uv run python -m scripts.diagnose_hospital_admin_invitation --email user@example.com
"""

from __future__ import annotations

import argparse
import json
import sys

from sqlalchemy import func, pool, select, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

import app.database.models  # noqa: F401
from app.core.config import get_settings
from app.database.connection import create_database_engine
from app.modules.hospital.models import HospitalAdminInvitation, HospitalMembership
from app.modules.identity.models import AuthActionToken, UserAccount, UserRole


def diagnose_email(email: str) -> dict[str, object]:
    normalized = email.strip().lower()
    settings = get_settings()
    engine = create_database_engine(settings, poolclass=pool.NullPool)
    try:
        with Session(engine) as session:
            users = (
                session.execute(
                    select(UserAccount).where(func.lower(UserAccount.email) == normalized)
                )
                .scalars()
                .all()
            )
            user_ids = [u.user_id for u in users]

            memberships = (
                session.execute(
                    select(HospitalMembership).where(HospitalMembership.user_id.in_(user_ids))
                )
                .scalars()
                .all()
                if user_ids
                else []
            )
            roles = (
                session.execute(select(UserRole).where(UserRole.user_id.in_(user_ids)))
                .scalars()
                .all()
                if user_ids
                else []
            )
            invitations = (
                session.execute(
                    select(HospitalAdminInvitation).where(
                        func.lower(HospitalAdminInvitation.invited_email) == normalized
                    )
                )
                .scalars()
                .all()
            )
            tokens = (
                session.execute(
                    select(AuthActionToken).where(
                        func.lower(AuthActionToken.target_email) == normalized
                    )
                )
                .scalars()
                .all()
                if user_ids or invitations
                else []
            )
            stale_ck: list[str] = []
            try:
                ck_rows: list[object] = list(
                    session.execute(
                        text(
                            "SELECT name FROM sys.check_constraints "
                            "WHERE name = N'CK_AuthActionToken_CK_AuthActionToken_TokenType'"
                        )
                    )
                    .scalars()
                    .all()
                )
                stale_ck = [str(r) for r in ck_rows]
            except SQLAlchemyError:
                stale_ck = []

            return {
                "email": normalized,
                "accounts": [
                    {
                        "user_id": u.user_id,
                        "identity_provider": u.identity_provider,
                        "account_status": u.account_status,
                        "pending_subject": u.external_subject_id.startswith("pending-invite:"),
                    }
                    for u in users
                ],
                "roles": [
                    {"user_id": r.user_id, "role_id": r.role_id, "is_active": r.is_active}
                    for r in roles
                ],
                "memberships": [
                    {
                        "membership_id": m.membership_id,
                        "hospital_id": m.hospital_id,
                        "user_id": m.user_id,
                        "role_id": m.role_id,
                        "is_active": m.is_active,
                    }
                    for m in memberships
                ],
                "invitations": [
                    {
                        "invitation_id": inv.invitation_id,
                        "hospital_id": inv.hospital_id,
                        "membership_id": inv.membership_id,
                        "invitation_status": inv.invitation_status,
                        "delivery_status": inv.delivery_status,
                        "send_count": inv.send_count,
                    }
                    for inv in invitations
                ],
                "action_tokens": [
                    {
                        "token_id": tok.token_id,
                        "token_type": tok.token_type,
                        "status": tok.status,
                    }
                    for tok in tokens
                ],
                "stale_check_constraints": stale_ck,
            }
    finally:
        engine.dispose()


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Read-only diagnostics for HospitalAdmin invitation conflicts."
    )
    parser.add_argument("--email", required=True, help="Target email address to inspect.")
    args = parser.parse_args()
    report = diagnose_email(args.email)
    print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
