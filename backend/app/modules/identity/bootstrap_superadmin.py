"""Controlled, repeatable, auditable bootstrap for the initial SuperAdmin account."""

from __future__ import annotations

import argparse
import sys
import uuid
from dataclasses import dataclass

from sqlalchemy import func, select
from sqlalchemy.orm import Session

import app.database.models  # noqa: F401
from app.core.config import get_settings
from app.core.telemetry import SecurityEventName, emit_security_event
from app.database.session import get_session_factory
from app.modules.audit.global_audit import record_global_audit_event
from app.modules.audit.models import AuditEvent
from app.modules.hospital.models import HospitalMembership
from app.modules.identity.models import Role, UserAccount, UserRole
from app.shared.constants.roles import RoleName
from app.shared.constants.statuses import AccountStatus, IdentityProvider


@dataclass(frozen=True, slots=True)
class BootstrapResult:
    user_id: int
    external_subject_id: str
    email: str | None
    previous_roles: tuple[str, ...]
    current_roles: tuple[str, ...]
    active_hospital_memberships: int
    changed: bool


def bootstrap_initial_superadmin(
    session: Session,
    *,
    external_subject_id: str,
    email: str,
    display_name: str,
    deactivate_hospital_admin_role: bool = True,
    preserve_existing_account: bool = False,
) -> BootstrapResult:
    """Idempotently ensure the verified Entra OID holds SuperAdmin (without HospitalAdmin)."""
    oid = external_subject_id.strip()
    if not oid:
        raise ValueError("external_subject_id (Entra Object ID) is required.")
    try:
        oid = str(uuid.UUID(oid))
    except ValueError as exc:
        raise ValueError("external_subject_id must be a valid Entra Object ID UUID.") from exc

    normalized_email = email.strip().lower()
    if not normalized_email or "@" not in normalized_email:
        raise ValueError("A valid institutional email address is required.")

    normalized_name = " ".join(display_name.strip().split())
    if not normalized_name:
        raise ValueError("A non-empty display_name is required.")

    super_role = session.execute(
        select(Role).where(Role.role_name == RoleName.SUPER_ADMIN.value)
    ).scalar_one_or_none()
    if super_role is None:
        raise RuntimeError("SuperAdmin role does not exist in dbo.Role.")

    account = session.execute(
        select(UserAccount).where(
            UserAccount.identity_provider == IdentityProvider.ENTRA_ID.value,
            UserAccount.external_subject_id == oid,
        )
    ).scalar_one_or_none()

    changed = False
    if account is None:
        email_conflict = session.execute(
            select(UserAccount).where(
                UserAccount.identity_provider == IdentityProvider.ENTRA_ID.value,
                func.lower(UserAccount.email) == normalized_email,
            )
        ).scalar_one_or_none()
        if email_conflict is not None:
            raise ValueError(
                f"Another EntraID UserAccount (user_id={email_conflict.user_id}) already uses "
                "this email with a different Entra Object ID; refusing to create a duplicate or "
                "reassign an unrelated account."
            )
        account = UserAccount(
            identity_provider=IdentityProvider.ENTRA_ID.value,
            external_subject_id=oid,
            email=normalized_email,
            display_name=normalized_name,
            account_status=AccountStatus.ACTIVE.value,
        )
        session.add(account)
        session.flush()
        changed = True
    elif preserve_existing_account:
        preserved_roles = session.execute(
            select(Role.role_name)
            .join(UserRole, UserRole.role_id == Role.role_id)
            .where(UserRole.user_id == account.user_id, UserRole.is_active == True)  # noqa: E712
        ).scalars()
        role_tuple = tuple(sorted(preserved_roles))
        active_memberships = int(
            session.execute(
                select(HospitalMembership).where(
                    HospitalMembership.user_id == account.user_id,
                    HospitalMembership.is_active == True,  # noqa: E712
                )
            )
            .scalars()
            .all()
            .__len__()
        )
        return BootstrapResult(
            user_id=account.user_id,
            external_subject_id=account.external_subject_id,
            email=account.email,
            previous_roles=role_tuple,
            current_roles=role_tuple,
            active_hospital_memberships=active_memberships,
            changed=False,
        )
    elif account.account_status != AccountStatus.ACTIVE.value:
        account.account_status = AccountStatus.ACTIVE.value
        changed = True

    existing_roles = session.execute(
        select(UserRole, Role)
        .join(Role, Role.role_id == UserRole.role_id)
        .where(UserRole.user_id == account.user_id)
    ).all()
    previous_roles = tuple(sorted(role.role_name for ur, role in existing_roles if ur.is_active))

    has_super = False
    for ur, role in existing_roles:
        if role.role_name == RoleName.SUPER_ADMIN.value:
            if not ur.is_active:
                ur.is_active = True
                changed = True
            has_super = True
        elif (
            deactivate_hospital_admin_role
            and role.role_name == RoleName.HOSPITAL_ADMIN.value
            and ur.is_active
        ):
            ur.is_active = False
            changed = True

    if not has_super:
        session.add(
            UserRole(
                user_id=account.user_id,
                role_id=super_role.role_id,
                is_active=True,
            )
        )
        changed = True

    active_memberships = int(
        session.execute(
            select(HospitalMembership).where(
                HospitalMembership.user_id == account.user_id,
                HospitalMembership.is_active == True,  # noqa: E712
            )
        )
        .scalars()
        .all()
        .__len__()
    )

    if changed:
        summary = (
            f"Bootstrapped SuperAdmin role for EntraID OID={oid} "
            f"(previous_roles={list(previous_roles)})."
        )
        if get_settings().db_rls_enabled:
            record_global_audit_event(
                session,
                actor_user_id=account.user_id,
                event_type="StaffAccountProvisioned",
                entity_name="UserAccount",
                entity_id=str(account.user_id),
                event_summary=summary,
                correlation_id=None,
            )
        else:
            session.add(
                AuditEvent(
                    actor_user_id=account.user_id,
                    event_type="StaffAccountProvisioned",
                    entity_name="UserAccount",
                    entity_id=str(account.user_id),
                    event_summary=summary[:500],
                    correlation_id=None,
                    hospital_id=None,
                )
            )
        emit_security_event(
            SecurityEventName.STAFF_ACCOUNT_PROVISIONED,
            severity="INFO",
            outcome="SUCCESS",
            reason_code="superadmin_bootstrapped",
            actor_user_id=account.user_id,
            target_identity_ref=oid,
            metadata={"role": RoleName.SUPER_ADMIN.value, "previous_roles": list(previous_roles)},
        )
        session.commit()

    updated_roles = session.execute(
        select(Role.role_name)
        .join(UserRole, UserRole.role_id == Role.role_id)
        .where(UserRole.user_id == account.user_id, UserRole.is_active == True)  # noqa: E712
    ).scalars()
    return BootstrapResult(
        user_id=account.user_id,
        external_subject_id=account.external_subject_id,
        email=account.email,
        previous_roles=previous_roles,
        current_roles=tuple(sorted(updated_roles)),
        active_hospital_memberships=active_memberships,
        changed=changed,
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Bootstrap initial MediConnect SuperAdmin.")
    parser.add_argument("--oid", required=True, help="Immutable Microsoft Entra Object ID (oid).")
    parser.add_argument("--email", required=True, help="Administrator UPN / work email.")
    parser.add_argument("--display-name", default="MediConnect Admin", help="Display name.")
    args = parser.parse_args(argv)

    session_factory = get_session_factory()
    with session_factory() as session:
        result = bootstrap_initial_superadmin(
            session,
            external_subject_id=args.oid,
            email=args.email,
            display_name=args.display_name,
        )
    print(
        f"Bootstrap complete: user_id={result.user_id}, oid={result.external_subject_id}, "
        f"previous_roles={result.previous_roles}, current_roles={result.current_roles}, "
        f"changed={result.changed}"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
