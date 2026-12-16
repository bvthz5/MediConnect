"""Explicit, idempotent CLI for provisioning Workforce (EntraID) Doctor & Admin accounts."""

import argparse
import sys
import uuid
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Literal

from sqlalchemy import func, select
from sqlalchemy.orm import Session

import app.database.models  # noqa: F401
from app.core.exceptions import ConflictError, DomainValidationError, ServiceUnavailableError
from app.database.session import get_session_factory
from app.modules.audit.models import AuditEvent
from app.modules.identity.models import Role, UserAccount, UserRole
from app.shared.constants.roles import RoleName
from app.shared.constants.statuses import AccountStatus, IdentityProvider

StaffRoleLiteral = Literal["Admin", "Doctor"]
ALLOWED_STAFF_ROLES: frozenset[RoleName] = frozenset({RoleName.ADMIN, RoleName.DOCTOR})


@dataclass(frozen=True, slots=True)
class StaffProvisioningInput:
    """Validated inputs required for Workforce staff account provisioning."""

    entra_oid: str
    display_name: str
    email: str
    role: RoleName


@dataclass(frozen=True, slots=True)
class StaffProvisioningResult:
    """Outcome of a staff provisioning (or dry-run) operation."""

    user_id: int | None
    entra_oid: str
    identity_provider: IdentityProvider
    display_name: str
    email: str
    role: RoleName
    account_status: AccountStatus
    already_provisioned: bool
    dry_run: bool


def validate_staff_input(
    *,
    entra_oid: str,
    display_name: str,
    email: str,
    role: str,
) -> StaffProvisioningInput:
    """Validate and normalize explicit staff provisioning arguments."""
    normalized_oid = entra_oid.strip()
    if not normalized_oid or len(normalized_oid) > 200:
        raise DomainValidationError("Entra Object ID (--oid) must be 1-200 non-whitespace chars.")

    normalized_name = " ".join(display_name.strip().split())
    if not normalized_name or len(normalized_name) > 150:
        raise DomainValidationError("Display name (--display-name) must be 1-150 chars.")

    normalized_email = email.strip().lower()
    if (
        not normalized_email
        or len(normalized_email) > 254
        or "@" not in normalized_email
        or "." not in normalized_email.split("@", 1)[1]
    ):
        raise DomainValidationError("A valid email address (--email) is required.")

    role_lookup = {r.value.lower(): r for r in ALLOWED_STAFF_ROLES}
    resolved_role = role_lookup.get(role.strip().lower())
    if resolved_role is None:
        raise DomainValidationError("Staff role (--role) must be either 'Admin' or 'Doctor'.")

    return StaffProvisioningInput(
        entra_oid=normalized_oid,
        display_name=normalized_name,
        email=normalized_email,
        role=resolved_role,
    )


def provision_staff_account(
    session: Session,
    data: StaffProvisioningInput,
    *,
    dry_run: bool = False,
) -> StaffProvisioningResult:
    """Atomically and idempotently provision a Workforce EntraID UserAccount and UserRole."""
    target_role_row = session.execute(
        select(Role).where(Role.role_name == data.role.value)
    ).scalar_one_or_none()
    if target_role_row is None:
        raise ServiceUnavailableError(
            f"Canonical role '{data.role.value}' is not seeded in dbo.Role."
        )

    email_conflict = session.execute(
        select(UserAccount).where(
            UserAccount.identity_provider == IdentityProvider.ENTRA_ID.value,
            func.lower(UserAccount.email) == data.email.lower(),
            UserAccount.external_subject_id != data.entra_oid,
        )
    ).scalar_one_or_none()
    if email_conflict is not None:
        raise ConflictError(
            "An EntraID UserAccount with this email already exists for a different Object ID."
        )

    existing_user = session.execute(
        select(UserAccount).where(
            UserAccount.identity_provider == IdentityProvider.ENTRA_ID.value,
            UserAccount.external_subject_id == data.entra_oid,
        )
    ).scalar_one_or_none()

    if existing_user is not None:
        if existing_user.account_status != AccountStatus.ACTIVE.value:
            raise ConflictError(
                f"Existing UserAccount (UserID={existing_user.user_id}) is "
                f"{existing_user.account_status}; refusing to alter status."
            )
        if (existing_user.email or "").lower() != data.email.lower() or (
            existing_user.display_name != data.display_name
        ):
            raise ConflictError(
                "Existing UserAccount metadata conflicts with supplied email or display name."
            )

        existing_roles = session.execute(
            select(Role.role_name, UserRole.is_active)
            .join(UserRole, UserRole.role_id == Role.role_id)
            .where(UserRole.user_id == existing_user.user_id)
        ).all()

        for existing_role_name, is_active in existing_roles:
            if existing_role_name != data.role.value:
                raise ConflictError(
                    f"Existing UserAccount already has role '{existing_role_name}'; "
                    "refusing to silently change roles."
                )
            if not is_active:
                raise ConflictError(
                    f"Existing '{data.role.value}' UserRole is inactive; "
                    "refusing to silently reactivate."
                )

        if len(existing_roles) == 1:
            return StaffProvisioningResult(
                user_id=existing_user.user_id,
                entra_oid=existing_user.external_subject_id,
                identity_provider=IdentityProvider.ENTRA_ID,
                display_name=existing_user.display_name,
                email=existing_user.email or data.email,
                role=data.role,
                account_status=AccountStatus.ACTIVE,
                already_provisioned=True,
                dry_run=dry_run,
            )

        raise ConflictError(
            "Existing UserAccount has no active role assignment; manual review required."
        )

    if dry_run:
        return StaffProvisioningResult(
            user_id=None,
            entra_oid=data.entra_oid,
            identity_provider=IdentityProvider.ENTRA_ID,
            display_name=data.display_name,
            email=data.email,
            role=data.role,
            account_status=AccountStatus.ACTIVE,
            already_provisioned=False,
            dry_run=True,
        )

    try:
        user = UserAccount(
            identity_provider=IdentityProvider.ENTRA_ID.value,
            external_subject_id=data.entra_oid,
            email=data.email,
            display_name=data.display_name,
            account_status=AccountStatus.ACTIVE.value,
        )
        session.add(user)
        session.flush()

        session.add(
            UserRole(
                user_id=user.user_id,
                role_id=target_role_row.role_id,
                is_active=True,
            )
        )
        session.add(
            AuditEvent(
                actor_user_id=None,
                event_type="StaffAccountProvisioned",
                entity_name="UserAccount",
                entity_id=str(user.user_id),
                event_summary=(
                    f"Provisioned EntraID '{data.role.value}' UserAccount via admin CLI."
                ),
                correlation_id=uuid.uuid4(),
            )
        )
        session.commit()
    except Exception:
        session.rollback()
        raise

    return StaffProvisioningResult(
        user_id=user.user_id,
        entra_oid=user.external_subject_id,
        identity_provider=IdentityProvider.ENTRA_ID,
        display_name=user.display_name,
        email=user.email or data.email,
        role=data.role,
        account_status=AccountStatus.ACTIVE,
        already_provisioned=False,
        dry_run=False,
    )


def build_parser() -> argparse.ArgumentParser:
    """Create the CLI argument parser for staff provisioning."""
    parser = argparse.ArgumentParser(
        prog="python -m app.modules.identity.staff_cli",
        description="Provision an EntraID Workforce Doctor or Admin UserAccount + UserRole.",
    )
    parser.add_argument("--oid", required=True, help="Verified Entra Object ID (oid claim).")
    parser.add_argument("--display-name", required=True, help="Staff member display name.")
    parser.add_argument("--email", required=True, help="Staff member institutional email.")
    parser.add_argument(
        "--role",
        required=True,
        choices=["Admin", "Doctor"],
        help="Explicitly assigned application role ('Admin' or 'Doctor').",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Validate and preview without writing to the database.",
    )
    parser.add_argument(
        "--yes",
        "-y",
        action="store_true",
        help="Confirm database write without interactive prompt.",
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """CLI entrypoint for Workforce staff identity provisioning."""
    parser = build_parser()
    args = parser.parse_args(list(argv) if argv is not None else None)

    try:
        validated = validate_staff_input(
            entra_oid=args.oid,
            display_name=args.display_name,
            email=args.email,
            role=args.role,
        )
    except DomainValidationError as exc:
        print(f"VALIDATION ERROR: {exc.message}", file=sys.stderr)
        return 2

    if not args.dry_run and not args.yes:
        print(
            f"About to provision EntraID '{validated.role.value}' account "
            f"(oid={validated.entra_oid}, email={validated.email})."
        )
        answer = input("Proceed with database write? [y/N]: ").strip().lower()
        if answer not in ("y", "yes"):
            print("Aborted; no database changes made.")
            return 1

    try:
        with get_session_factory()() as session:
            result = provision_staff_account(session, validated, dry_run=args.dry_run)
    except (ConflictError, DomainValidationError, ServiceUnavailableError) as exc:
        print(f"PROVISIONING REJECTED: {exc.message}", file=sys.stderr)
        return 1

    if result.dry_run:
        status_label = "ALREADY_PROVISIONED" if result.already_provisioned else "WOULD_CREATE"
        print(
            f"[DRY-RUN] {status_label}: provider={result.identity_provider.value}, "
            f"role={result.role.value}, oid={result.entra_oid}"
        )
        return 0

    action_label = "ALREADY_PROVISIONED" if result.already_provisioned else "CREATED"
    print(
        f"[{action_label}] user_id={result.user_id}, provider={result.identity_provider.value}, "
        f"role={result.role.value}, status={result.account_status.value}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
