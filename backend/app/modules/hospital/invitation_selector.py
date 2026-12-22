"""Deterministic invitation selection and concurrency guards for HospitalAdmin invitations.

`HospitalAdminInvitation` has a one-to-many relationship with `HospitalMembership` because
historical `Revoked` and `Expired` records are preserved when new invitations are issued.
Queries for a membership's current invitation must never use `.scalar_one_or_none()` without
filtering/selection, nor blindly take `.first()` without lifecycle awareness.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import secrets
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from threading import Lock
from typing import Any, Literal, cast

from sqlalchemy import or_, select, text, update
from sqlalchemy.engine import CursorResult
from sqlalchemy.exc import OperationalError, SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.exceptions import ConflictError, ExternalGatewayError, ServiceUnavailableError
from app.core.logging import get_logger
from app.integrations.email.contracts import GraphInvitationResult
from app.modules.hospital.models import HospitalAdminInvitation

logger = get_logger(__name__)

InvitationRecordStatus = Literal["Pending", "Accepted", "Expired", "Revoked", "Failed"]

_RESEND_IN_FLIGHT_LOCK = Lock()
_RESEND_IN_FLIGHT_MEMBERSHIPS: set[int] = set()

DISPATCH_LOCK_PREFIX = "__mc_dispatch_lock__:"
DISPATCH_LEASE_TTL_SECONDS = 90


def make_dispatch_lock_detail(lease_token: str) -> str:
    """Build the internal DB reservation marker stored while Graph dispatch is in flight."""
    return f"{DISPATCH_LOCK_PREFIX}{lease_token}"


def format_public_delivery_detail(detail: str | None) -> str | None:
    """Mask internal DB reservation tokens before returning delivery details to callers."""
    if detail and detail.startswith(DISPATCH_LOCK_PREFIX):
        return "Invitation submission is currently in progress."
    return detail


def _normalize_lock_resource(resource_key: str) -> str:
    """Return a deterministic, length-bounded sp_getapplock resource name."""
    cleaned = resource_key.strip().lower()
    if len(cleaned) > 180:
        digest = hashlib.sha256(cleaned.encode("utf-8")).hexdigest()
        return f"mc_inv:sha256:{digest}"
    return f"mc_inv:{cleaned}"


def build_identity_lock_key(identity_provider: str, email: str | None) -> str:
    """Build a canonical cross-workflow identity lock key from provider + normalized email."""
    provider = identity_provider.strip().lower()
    norm_email = (email or "").strip().lower()
    return f"identity:{provider}:{norm_email}"


def build_membership_lock_key(membership_id: int) -> str:
    """Build a canonical membership-level lock key."""
    return f"membership:{membership_id}"


def acquire_identity_write_lock(
    session: Session,
    *,
    identity_provider: str,
    email: str | None,
) -> None:
    """Acquire the canonical cross-worker identity lock before UserAccount create/link."""
    acquire_db_invitation_write_lock(
        session,
        build_identity_lock_key(identity_provider, email),
    )


def acquire_db_invitation_write_lock(session: Session, resource_key: str) -> None:
    """Acquire a cross-worker, cross-instance DB transaction lock for invitation reservation.

    - Azure SQL / SQL Server: uses transaction-scoped `sp_getapplock` (`LockOwner='Transaction'`).
    - SQLite: starts an `IMMEDIATE` write transaction so concurrent workers serialize
      before reading `UserAccount` / `HospitalMembership`.
    """
    bind = session.get_bind()
    dialect = bind.dialect.name if bind is not None else ""
    normalized_resource = _normalize_lock_resource(resource_key)
    if dialect == "mssql":
        if not session.in_transaction():
            session.begin()
        try:
            rc: Any = session.execute(
                text(
                    "SET NOCOUNT ON; "
                    "DECLARE @rc INT; "
                    "EXEC @rc = sp_getapplock "
                    "@Resource = :res, @LockMode = 'Exclusive', "
                    "@LockOwner = 'Transaction', @LockTimeout = 5000; "
                    "SELECT @rc AS rc;"
                ),
                {"res": normalized_resource},
            ).scalar_one()
        except SQLAlchemyError as exc:
            session.rollback()
            logger.warning(
                "db_invitation_lock_sql_error",
                dialect="mssql",
                exc_type=type(exc).__name__,
            )
            raise ServiceUnavailableError(
                "Database lock acquisition failed while reserving invitation. Please retry."
            ) from exc
        if rc is None or int(rc) < 0:
            session.rollback()
            raise ConflictError(
                "An invitation submission is already in progress. "
                "Please wait a moment and refresh."
            )
    elif dialect == "sqlite":
        if session.in_transaction():
            session.rollback()
        try:
            session.connection().exec_driver_sql("BEGIN IMMEDIATE")
        except OperationalError as exc:
            session.rollback()
            raise ConflictError(
                "An invitation submission is already in progress. "
                "Please wait a moment and refresh."
            ) from exc


def claim_invitation_dispatch_slot(
    session: Session,
    *,
    invitation_id: int,
    stale_seconds: int = DISPATCH_LEASE_TTL_SECONDS,
) -> str:
    """Atomically claim a DB-backed dispatch lease on an existing invitation row.

    Prevents concurrent Uvicorn workers or app instances from issuing duplicate Graph
    invitations for the same pending/failed invitation, while allowing recovery if a worker
    crashes and the lease exceeds `stale_seconds`.
    """
    lease_token = uuid.uuid4().hex
    now = datetime.now(UTC)
    stale_cutoff = now - timedelta(seconds=stale_seconds)
    stmt = (
        update(HospitalAdminInvitation)
        .where(
            HospitalAdminInvitation.invitation_id == invitation_id,
            HospitalAdminInvitation.invitation_status.in_(("Pending", "Failed")),
            HospitalAdminInvitation.redeemed_at.is_(None),
            or_(
                HospitalAdminInvitation.delivery_detail.is_(None),
                ~HospitalAdminInvitation.delivery_detail.startswith(DISPATCH_LOCK_PREFIX),
                HospitalAdminInvitation.updated_at <= stale_cutoff,
            ),
        )
        .values(
            delivery_detail=make_dispatch_lock_detail(lease_token),
            updated_at=now,
        )
    )
    res = cast("CursorResult[Any]", session.execute(stmt))
    session.commit()
    if (res.rowcount or 0) != 1:
        raise ConflictError(
            "An invitation submission is already in progress for this membership. "
            "Please wait a moment and refresh."
        )
    return lease_token


def release_invitation_dispatch_slot_if_unfinalized(
    session: Session,
    *,
    invitation_id: int,
    lease_token: str,
) -> None:
    """Clear an unfinalized DB dispatch lease if a worker fails before persisting Graph state."""
    try:
        session.rollback()
        now = datetime.now(UTC)
        stmt = (
            update(HospitalAdminInvitation)
            .where(
                HospitalAdminInvitation.invitation_id == invitation_id,
                HospitalAdminInvitation.delivery_detail == make_dispatch_lock_detail(lease_token),
            )
            .values(
                delivery_detail=(
                    "Previous invitation dispatch did not complete; "
                    "check existing invitation state before retrying."
                ),
                updated_at=now,
            )
        )
        session.execute(stmt)
        session.commit()
    except Exception:
        session.rollback()


def derive_invitation_record_status(
    invitation: HospitalAdminInvitation | None,
) -> InvitationRecordStatus | None:
    """Return the lifecycle status of a single invitation record (never AccountStatus)."""
    if invitation is None:
        return None
    status_val = invitation.invitation_status
    if (
        status_val == "Pending"
        and invitation.redeemed_at is None
        and invitation.expires_at is not None
    ):
        exp = (
            invitation.expires_at.replace(tzinfo=UTC)
            if invitation.expires_at.tzinfo is None
            else invitation.expires_at
        )
        if exp <= datetime.now(UTC):
            return "Expired"
    if status_val in ("Pending", "Accepted", "Expired", "Revoked", "Failed"):
        return status_val  # type: ignore[return-value]
    return "Pending"


def select_current_hospital_admin_invitation(
    session: Session,
    *,
    membership_id: int,
    hospital_id: int | None = None,
    lock_for_update: bool = False,
) -> HospitalAdminInvitation | None:
    """Deterministically select the current invitation for a membership without deleting history.

    Selection priority (among rows ordered newest-first by InvitationID):
    1. Any redeemed/accepted invitation (`Accepted` or `redeemed_at` set) — authoritative.
    2. Active non-terminal invitations (`Pending` or `Failed` and not expired). If multiple
       unexpectedly exist, logs a warning and selects the newest active row without deleting
       historical rows.
    3. Otherwise, the newest historical (`Revoked` or `Expired`) invitation.
    """
    stmt = (
        select(HospitalAdminInvitation)
        .where(HospitalAdminInvitation.membership_id == membership_id)
        .order_by(HospitalAdminInvitation.invitation_id.desc())
    )
    if hospital_id is not None:
        stmt = stmt.where(HospitalAdminInvitation.hospital_id == hospital_id)
    if lock_for_update:
        stmt = stmt.with_for_update()

    rows = list(session.execute(stmt).scalars().all())
    if not rows:
        return None

    for inv in rows:
        if inv.invitation_status == "Accepted" or inv.redeemed_at is not None:
            return inv

    active_rows = [
        inv
        for inv in rows
        if derive_invitation_record_status(inv) in ("Pending", "Failed")
    ]
    if active_rows:
        if len(active_rows) > 1:
            logger.warning(
                "duplicate_active_invitations_detected",
                membership_id=membership_id,
                active_count=len(active_rows),
                selected_invitation_id=active_rows[0].invitation_id,
            )
        return active_rows[0]

    return rows[0]


@contextmanager
def acquire_invitation_resend_slot(membership_id: int) -> Iterator[None]:
    """Prevent concurrent Graph resend calls for the same membership without holding DB locks."""
    with _RESEND_IN_FLIGHT_LOCK:
        if membership_id in _RESEND_IN_FLIGHT_MEMBERSHIPS:
            raise ConflictError(
                "An invitation resend is already in progress for this membership. "
                "Please wait a moment and refresh."
            )
        _RESEND_IN_FLIGHT_MEMBERSHIPS.add(membership_id)
    try:
        yield
    finally:
        with _RESEND_IN_FLIGHT_LOCK:
            _RESEND_IN_FLIGHT_MEMBERSHIPS.discard(membership_id)


def _redeem_url_secret_key() -> bytes:
    """Derive a deterministic server-side sealing key for stored Graph redemption URLs."""
    cfg = get_settings()
    seed = "|".join(
        [
            "mediconnect-redeem-url-seal-v1",
            cfg.resolved_graph_tenant_id or cfg.entra_staff_tenant_id or "local",
            cfg.graph_client_id or cfg.entra_staff_client_id or "mediconnect",
        ]
    ).encode("utf-8")
    return hashlib.sha256(seed).digest()


def _keystream(key: bytes, nonce: bytes, length: int) -> bytes:
    out = bytearray()
    counter = 0
    while len(out) < length:
        block = hmac.new(
            key, nonce + counter.to_bytes(4, "big"), hashlib.sha256
        ).digest()
        out.extend(block)
        counter += 1
    return bytes(out[:length])


def protect_redeem_url(url: str | None) -> str | None:
    """Seal an actual Graph inviteRedeemUrl before DB persistence (never stored plaintext)."""
    cleaned = (url or "").strip()
    if not cleaned:
        return None
    raw = cleaned.encode("utf-8")
    key = _redeem_url_secret_key()
    nonce = secrets.token_bytes(16)
    stream = _keystream(key, nonce, len(raw))
    cipher = bytes(a ^ b for a, b in zip(raw, stream, strict=True))
    tag = hmac.new(key, nonce + cipher, hashlib.sha256).digest()[:16]
    return "v1:" + base64.urlsafe_b64encode(nonce + cipher + tag).decode("ascii")


def unprotect_redeem_url(protected: str | None) -> str | None:
    """Unseal a server-protected Graph inviteRedeemUrl for branded email retry only."""
    cleaned = (protected or "").strip()
    if not cleaned or not cleaned.startswith("v1:"):
        return None
    try:
        blob = base64.urlsafe_b64decode(cleaned[3:].encode("ascii"))
        if len(blob) <= 32:
            return None
        nonce, cipher, tag = blob[:16], blob[16:-16], blob[-16:]
        key = _redeem_url_secret_key()
        expected_tag = hmac.new(key, nonce + cipher, hashlib.sha256).digest()[:16]
        if not hmac.compare_digest(tag, expected_tag):
            return None
        stream = _keystream(key, nonce, len(cipher))
        return bytes(a ^ b for a, b in zip(cipher, stream, strict=True)).decode("utf-8")
    except Exception:
        return None


def build_graph_gateway_error(
    graph_res: GraphInvitationResult,
    *,
    delivery_note: str,
    invitation_id: int | None,
    graph_invitation_id: str | None,
) -> ExternalGatewayError:
    """Build a structured 502 ExternalGatewayError from a failed Graph invitation result."""
    is_non_retryable = (
        graph_res.tenant_invitations_blocked
        or graph_res.outcome == "permission_denied"
        or graph_res.error_code == "graph_timeout_ambiguous"
        or (
            graph_res.http_status is not None
            and 400 <= graph_res.http_status < 500
            and graph_res.http_status != 429
        )
    )
    return ExternalGatewayError(
        delivery_note,
        error_code=graph_res.error_code or "graph_delivery_failed",
        graph_error_code=graph_res.graph_error_code or graph_res.error_code,
        graph_http_status=graph_res.http_status,
        graph_request_id=graph_res.graph_request_id,
        graph_correlation_id=graph_res.graph_correlation_id,
        retryable=not is_non_retryable,
        submitted=bool(graph_res.graph_invitation_id),
        invitation_id=invitation_id,
        graph_invitation_id=graph_invitation_id,
    )
