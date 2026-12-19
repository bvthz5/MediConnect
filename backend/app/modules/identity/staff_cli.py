"""Explicit, idempotent CLI for provisioning Workforce (EntraID) staff accounts."""

from __future__ import annotations

import argparse
import re
import sys
import uuid
from collections.abc import Callable, Sequence
from contextlib import AbstractContextManager
from dataclasses import dataclass
from typing import Literal, Protocol, runtime_checkable

from sqlalchemy import func, select
from sqlalchemy.orm import Session

import app.database.models  # noqa: F401
from app.core.exceptions import (
    AuthorizationError,
    ConflictError,
    DomainValidationError,
    ServiceUnavailableError,
)
from app.core.telemetry import SecurityEventName, emit_security_event
from app.database.session import get_session_factory
from app.modules.audit.global_audit import record_global_audit_event
from app.modules.identity.models import Role, UserAccount, UserRole
from app.shared.constants.roles import RoleName
from app.shared.constants.statuses import AccountStatus, IdentityProvider

StaffRoleLiteral = Literal["SuperAdmin", "HospitalAdmin", "Doctor"]
ALLOWED_STAFF_ROLES: frozenset[RoleName] = frozenset(
    {RoleName.SUPER_ADMIN, RoleName.HOSPITAL_ADMIN, RoleName.DOCTOR}
)
_TICKET_PATTERN = re.compile(r"^[A-Z][A-Z0-9]{1,15}-[0-9]{1,8}$")


@dataclass(frozen=True, slots=True)
class VerifiedOperator:
    """Independently resolved operator identity (never guessed from env/CLI strings)."""

    user_id: int
    external_subject_id: str
    display_name: str


@dataclass(frozen=True, slots=True)
class ProvisioningApprovalRequest:
    """Explicit request submitted to an independent organizational approval provider."""

    ticket_id: str
    operator: VerifiedOperator
    target_oid: str
    target_role: RoleName


@dataclass(frozen=True, slots=True)
class VerifiedProvisioningApproval:
    """Cryptographically or organizationally verified second-person approval."""

    approval_reference: str
    approver_id: str
    approver_user_id: int | None
    ticket_id: str
    target_oid: str
    target_role: RoleName


@dataclass(frozen=True, slots=True)
class ProvisioningAuthorization:
    """Validated dual-control authorization context for internal provisioning execution."""

    ticket_id: str
    operator: VerifiedOperator
    approval: VerifiedProvisioningApproval


class OperatorIdentityResolver(Protocol):
    """Port for resolving the executing operator from a trusted identity context."""

    def resolve_operator(self) -> VerifiedOperator: ...


@runtime_checkable
class TargetAwareOperatorIdentityResolver(Protocol):
    """Extended port that enforces target-role privilege boundaries during operator resolution."""

    def resolve_operator_for_target(self, target_role: RoleName) -> VerifiedOperator: ...


class ApprovalProvider(Protocol):
    """Port for verifying independent second-person provisioning approval."""

    def verify_approval(
        self, request: ProvisioningApprovalRequest
    ) -> VerifiedProvisioningApproval: ...


class UnconfiguredOperatorIdentityResolver:
    """Fail-closed default operator resolver when no trusted identity source is wired."""

    def resolve_operator(self) -> VerifiedOperator:
        raise AuthorizationError(
            "No trusted operator identity provider is configured; refusing live provisioning."
        )


class UnconfiguredApprovalProvider:
    """Fail-closed default approval provider when no organizational approval service is wired."""

    def verify_approval(self, request: ProvisioningApprovalRequest) -> VerifiedProvisioningApproval:
        raise AuthorizationError(
            f"No trusted approval provider is configured for {request.target_role.value} "
            f"provisioning (ticket={request.ticket_id}); refusing live write."
        )


def validate_change_ticket(ticket: str | None) -> str:
    """Validate and normalize an explicit change-request/ticket identifier."""
    if ticket is None:
        raise DomainValidationError("A change-request ticket (--ticket) is required.")
    if not isinstance(ticket, str):
        raise DomainValidationError("Change-request ticket (--ticket) must be a string.")
    normalized = ticket.strip().upper()
    if not normalized:
        raise DomainValidationError("A change-request ticket (--ticket) is required.")
    if not _TICKET_PATTERN.fullmatch(normalized):
        raise DomainValidationError(
            "Change-request ticket (--ticket) must match pattern e.g. 'CHG-1042'."
        )
    return normalized


def _is_positive_int(value: object) -> bool:
    """Return True iff `value` is a strict positive `int` (rejecting `bool`, `str`, etc.)."""
    return isinstance(value, int) and not isinstance(value, bool) and value > 0


def _is_nonempty_str(value: object) -> bool:
    """Return True iff `value` is a `str` containing non-whitespace characters."""
    return isinstance(value, str) and bool(value.strip())


def _emit_provisioning_rejection(
    event_name: SecurityEventName,
    *,
    reason_code: str,
    ticket_id: str | None = None,
    actor_user_id: int | None = None,
    target_role: str | None = None,
    approval_reference: str | None = None,
) -> None:
    emit_security_event(
        event_name,
        severity="HIGH",
        outcome="DENIED",
        reason_code=reason_code,
        actor_user_id=actor_user_id,
        target_identity_ref=f"Role:{target_role}" if target_role else None,
        ticket_id=ticket_id if isinstance(ticket_id, str) else None,
        approval_reference=approval_reference if isinstance(approval_reference, str) else None,
    )


def _validate_authorization_fields(
    *,
    ticket_id: str | None,
    operator: VerifiedOperator,
    approval: VerifiedProvisioningApproval,
    data: StaffProvisioningInput,
) -> str:
    """Validate operator, approver, ticket, target match, and anti-self-approval invariants."""
    if not isinstance(ticket_id, str):
        _emit_provisioning_rejection(
            SecurityEventName.STAFF_PROVISIONING_AUTHORIZATION_DENIED,
            reason_code="INVALID_TICKET_TYPE",
            target_role=data.role.value,
        )
        raise AuthorizationError("Provisioning ticket_id must be a non-empty string.")
    normalized_ticket = validate_change_ticket(ticket_id)
    if (
        not isinstance(operator, VerifiedOperator)
        or not _is_positive_int(operator.user_id)
        or not _is_nonempty_str(operator.external_subject_id)
    ):
        _emit_provisioning_rejection(
            SecurityEventName.STAFF_PROVISIONING_AUTHORIZATION_DENIED,
            reason_code="OPERATOR_IDENTITY_UNTRUSTED",
            ticket_id=normalized_ticket,
            target_role=data.role.value,
        )
        raise AuthorizationError("Resolved operator identity is incomplete or untrusted.")
    if (
        not isinstance(approval, VerifiedProvisioningApproval)
        or not _is_nonempty_str(approval.approval_reference)
        or not _is_nonempty_str(approval.approver_id)
        or not _is_nonempty_str(approval.ticket_id)
    ):
        _emit_provisioning_rejection(
            SecurityEventName.STAFF_PROVISIONING_APPROVAL_REJECTED,
            reason_code="APPROVAL_METADATA_MISSING",
            ticket_id=normalized_ticket,
            actor_user_id=operator.user_id,
            target_role=data.role.value,
        )
        raise AuthorizationError("Provisioning approval is missing approver or reference metadata.")
    if approval.approver_user_id is not None and not _is_positive_int(approval.approver_user_id):
        _emit_provisioning_rejection(
            SecurityEventName.STAFF_PROVISIONING_APPROVAL_REJECTED,
            reason_code="APPROVER_USER_ID_INVALID",
            ticket_id=normalized_ticket,
            actor_user_id=operator.user_id,
            target_role=data.role.value,
            approval_reference=approval.approval_reference,
        )
        raise AuthorizationError("Approver UserID must be a positive integer when provided.")
    if approval.ticket_id != normalized_ticket:
        _emit_provisioning_rejection(
            SecurityEventName.STAFF_PROVISIONING_APPROVAL_REJECTED,
            reason_code="APPROVAL_TICKET_MISMATCH",
            ticket_id=normalized_ticket,
            actor_user_id=operator.user_id,
            target_role=data.role.value,
            approval_reference=approval.approval_reference,
        )
        raise AuthorizationError("Provisioning approval ticket does not match ticket_id.")
    if approval.target_oid != data.entra_oid or approval.target_role != data.role:
        _emit_provisioning_rejection(
            SecurityEventName.STAFF_PROVISIONING_APPROVAL_REJECTED,
            reason_code="APPROVAL_TARGET_MISMATCH",
            ticket_id=normalized_ticket,
            actor_user_id=operator.user_id,
            target_role=data.role.value,
            approval_reference=approval.approval_reference,
        )
        raise AuthorizationError("Provisioning approval target does not match requested identity.")
    if (approval.approver_id.strip().lower() == operator.external_subject_id.strip().lower()) or (
        approval.approver_user_id is not None and approval.approver_user_id == operator.user_id
    ):
        _emit_provisioning_rejection(
            SecurityEventName.STAFF_PROVISIONING_APPROVAL_REJECTED,
            reason_code="SELF_APPROVAL_PROHIBITED",
            ticket_id=normalized_ticket,
            actor_user_id=operator.user_id,
            target_role=data.role.value,
            approval_reference=approval.approval_reference,
        )
        raise AuthorizationError(
            "Self-approval is prohibited; approver must be independent of the operator."
        )
    return normalized_ticket


def authorize_live_provisioning(
    *,
    data: StaffProvisioningInput,
    ticket: str | None,
    operator_resolver: OperatorIdentityResolver | None = None,
    approval_provider: ApprovalProvider | None = None,
) -> ProvisioningAuthorization:
    """Enforce operator attribution, change ticket, and independent second-person approval."""
    if ticket is not None and not isinstance(ticket, str):
        _emit_provisioning_rejection(
            SecurityEventName.STAFF_PROVISIONING_AUTHORIZATION_DENIED,
            reason_code="INVALID_TICKET_TYPE",
            target_role=data.role.value,
        )
        raise DomainValidationError("Change-request ticket (--ticket) must be a string.")
    try:
        normalized_ticket = validate_change_ticket(ticket)
    except DomainValidationError:
        _emit_provisioning_rejection(
            SecurityEventName.STAFF_PROVISIONING_AUTHORIZATION_DENIED,
            reason_code="INVALID_TICKET",
            target_role=data.role.value,
        )
        raise

    resolver = operator_resolver or UnconfiguredOperatorIdentityResolver()
    provider = approval_provider or UnconfiguredApprovalProvider()

    try:
        if isinstance(resolver, TargetAwareOperatorIdentityResolver):
            operator = resolver.resolve_operator_for_target(data.role)
        else:
            operator = resolver.resolve_operator()
    except AuthorizationError:
        _emit_provisioning_rejection(
            SecurityEventName.STAFF_PROVISIONING_AUTHORIZATION_DENIED,
            reason_code="OPERATOR_RESOLVER_REJECTED",
            ticket_id=normalized_ticket,
            target_role=data.role.value,
        )
        raise
    except Exception as exc:
        emit_security_event(
            SecurityEventName.STAFF_PROVISIONING_AUTHORIZATION_DENIED,
            severity="HIGH",
            outcome="FAILED",
            reason_code="OPERATOR_RESOLVER_UNAVAILABLE",
            ticket_id=normalized_ticket,
            target_identity_ref=f"Role:{data.role.value}",
            metadata={"error_type": type(exc).__name__},
        )
        raise

    if (
        not isinstance(operator, VerifiedOperator)
        or not _is_positive_int(operator.user_id)
        or not _is_nonempty_str(operator.external_subject_id)
    ):
        _emit_provisioning_rejection(
            SecurityEventName.STAFF_PROVISIONING_AUTHORIZATION_DENIED,
            reason_code="OPERATOR_IDENTITY_UNTRUSTED",
            ticket_id=normalized_ticket,
            target_role=data.role.value,
        )
        raise AuthorizationError("Resolved operator identity is incomplete or untrusted.")

    request = ProvisioningApprovalRequest(
        ticket_id=normalized_ticket,
        operator=operator,
        target_oid=data.entra_oid,
        target_role=data.role,
    )
    try:
        approval = provider.verify_approval(request)
    except AuthorizationError:
        _emit_provisioning_rejection(
            SecurityEventName.STAFF_PROVISIONING_APPROVAL_REJECTED,
            reason_code="APPROVAL_PROVIDER_REJECTED",
            ticket_id=normalized_ticket,
            actor_user_id=operator.user_id,
            target_role=data.role.value,
        )
        raise
    except Exception as exc:
        emit_security_event(
            SecurityEventName.STAFF_PROVISIONING_APPROVAL_REJECTED,
            severity="HIGH",
            outcome="FAILED",
            reason_code="APPROVAL_PROVIDER_UNAVAILABLE",
            actor_user_id=operator.user_id,
            ticket_id=normalized_ticket,
            target_identity_ref=f"Role:{data.role.value}",
            metadata={"error_type": type(exc).__name__},
        )
        raise

    _validate_authorization_fields(
        ticket_id=normalized_ticket,
        operator=operator,
        approval=approval,
        data=data,
    )
    return ProvisioningAuthorization(
        ticket_id=normalized_ticket,
        operator=operator,
        approval=approval,
    )


def _validate_provisioning_authorization(
    authorization: ProvisioningAuthorization | None,
    data: StaffProvisioningInput,
) -> ProvisioningAuthorization:
    """Fail-closed revalidation of dual-control authorization."""
    if authorization is None:
        _emit_provisioning_rejection(
            SecurityEventName.STAFF_PROVISIONING_AUTHORIZATION_DENIED,
            reason_code="MISSING_PROVISIONING_AUTHORIZATION",
            target_role=data.role.value,
        )
        raise AuthorizationError(
            "Live staff provisioning requires verified dual-control authorization."
        )
    _validate_authorization_fields(
        ticket_id=authorization.ticket_id,
        operator=authorization.operator,
        approval=authorization.approval,
        data=data,
    )
    return authorization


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
    raw_oid = entra_oid.strip()
    if not raw_oid:
        raise DomainValidationError("Entra Object ID (--oid) is required.")
    try:
        normalized_oid = str(uuid.UUID(raw_oid))
    except ValueError as exc:
        raise DomainValidationError("Entra Object ID (--oid) must be a valid UUID/GUID.") from exc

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
        raise DomainValidationError(
            "Staff role (--role) must be 'SuperAdmin', 'HospitalAdmin', or 'Doctor'."
        )

    return StaffProvisioningInput(
        entra_oid=normalized_oid,
        display_name=normalized_name,
        email=normalized_email,
        role=resolved_role,
    )


def preview_staff_provisioning(
    session: Session,
    data: StaffProvisioningInput,
) -> StaffProvisioningResult:
    """Perform a read-only dry-run preview of staff provisioning without database writes."""
    return _execute_staff_provisioning(session, data, dry_run=True, authorization=None)


def provision_staff_account(
    session_factory: Callable[[], AbstractContextManager[Session]],
    data: StaffProvisioningInput,
    *,
    ticket: str | None,
    operator_resolver: OperatorIdentityResolver | None = None,
    approval_provider: ApprovalProvider | None = None,
) -> StaffProvisioningResult:
    """Authorize dual-control provisioning before opening a DB session, then execute atomically."""
    authorization = authorize_live_provisioning(
        data=data,
        ticket=ticket,
        operator_resolver=operator_resolver,
        approval_provider=approval_provider,
    )
    with session_factory() as session:
        return _execute_staff_provisioning(
            session,
            data,
            dry_run=False,
            authorization=authorization,
        )


def _execute_staff_provisioning(
    session: Session,
    data: StaffProvisioningInput,
    *,
    dry_run: bool = False,
    authorization: ProvisioningAuthorization | None = None,
) -> StaffProvisioningResult:
    """Private lower-level provisioning write path (not part of the public API)."""
    verified_auth: ProvisioningAuthorization | None = None
    if not dry_run:
        verified_auth = _validate_provisioning_authorization(authorization, data)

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
        actor_user_id: int | None = None
        event_summary = f"Provisioned EntraID '{data.role.value}' UserAccount via admin CLI."
        if verified_auth is not None:
            actor_user_id = verified_auth.operator.user_id
            event_summary = (
                f"Provisioned EntraID '{data.role.value}' UserAccount via admin CLI "
                f"(ticket={verified_auth.ticket_id}, "
                f"approver={verified_auth.approval.approver_id}, "
                f"approval_ref={verified_auth.approval.approval_reference})."
            )

        correlation_id = uuid.uuid4()
        record_global_audit_event(
            session,
            actor_user_id=actor_user_id,
            event_type="StaffAccountProvisioned",
            entity_name="UserAccount",
            entity_id=str(user.user_id),
            event_summary=event_summary[:500],
            correlation_id=correlation_id,
        )
        session.commit()
    except Exception:
        session.rollback()
        raise

    emit_security_event(
        SecurityEventName.STAFF_ACCOUNT_PROVISIONED,
        severity="HIGH" if data.role == RoleName.SUPER_ADMIN else "INFO",
        outcome="SUCCESS",
        reason_code="STAFF_ACCOUNT_PROVISIONED",
        correlation_id=str(correlation_id),
        actor_user_id=verified_auth.operator.user_id if verified_auth is not None else None,
        target_identity_ref=f"UserAccount:{user.user_id}",
        ticket_id=verified_auth.ticket_id if verified_auth is not None else None,
        approval_reference=(
            verified_auth.approval.approval_reference if verified_auth is not None else None
        ),
        metadata={"role": data.role.value, "identity_provider": IdentityProvider.ENTRA_ID.value},
    )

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
        description=(
            "Provision an EntraID Workforce SuperAdmin, HospitalAdmin, or Doctor UserAccount."
        ),
    )
    parser.add_argument("--oid", required=True, help="Verified Entra Object ID (oid claim).")
    parser.add_argument("--display-name", required=True, help="Staff member display name.")
    parser.add_argument("--email", required=True, help="Staff member institutional email.")
    parser.add_argument(
        "--role",
        required=True,
        choices=["SuperAdmin", "HospitalAdmin", "Doctor"],
        help="Explicitly assigned application role ('SuperAdmin', 'HospitalAdmin', or 'Doctor').",
    )
    parser.add_argument(
        "--ticket",
        default=None,
        help="Approved change-request ticket reference (e.g. CHG-1042) for live provisioning.",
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
        help="Skip interactive prompt (never bypasses ticket or independent approval).",
    )
    return parser


def main(
    argv: Sequence[str] | None = None,
    *,
    operator_resolver: OperatorIdentityResolver | None = None,
    approval_provider: ApprovalProvider | None = None,
) -> int:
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
            f"(oid=[REDACTED], email={validated.email})."
        )
        answer = input("Proceed with database write? [y/N]: ").strip().lower()
        if answer not in ("y", "yes"):
            print("Aborted; no database changes made.")
            return 1

    if args.dry_run:
        try:
            with get_session_factory()() as session:
                result = preview_staff_provisioning(session, validated)
        except (ConflictError, DomainValidationError, ServiceUnavailableError) as exc:
            print(f"PROVISIONING REJECTED: {exc.message}", file=sys.stderr)
            return 1
    else:
        try:
            result = provision_staff_account(
                lambda: get_session_factory()(),
                validated,
                ticket=args.ticket,
                operator_resolver=operator_resolver,
                approval_provider=approval_provider,
            )
        except DomainValidationError as exc:
            print(f"VALIDATION ERROR: {exc.message}", file=sys.stderr)
            return 2
        except AuthorizationError as exc:
            print(f"AUTHORIZATION REJECTED: {exc.message}", file=sys.stderr)
            return 1
        except (ConflictError, ServiceUnavailableError) as exc:
            print(f"PROVISIONING REJECTED: {exc.message}", file=sys.stderr)
            return 1

    if result.dry_run:
        status_label = "ALREADY_PROVISIONED" if result.already_provisioned else "WOULD_CREATE"
        print(
            f"[DRY-RUN] {status_label}: provider={result.identity_provider.value}, "
            f"role={result.role.value}, oid=[REDACTED]"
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
