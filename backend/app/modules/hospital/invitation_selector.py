"""Deterministic invitation selection and concurrency guards for HospitalAdmin invitations.

`HospitalAdminInvitation` has a one-to-many relationship with `HospitalMembership` because
historical `Revoked` and `Expired` records are preserved when new invitations are issued.
Queries for a membership's current invitation must never use `.scalar_one_or_none()` without
filtering/selection, nor blindly take `.first()` without lifecycle awareness.
"""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from threading import Lock
from typing import Literal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.exceptions import ConflictError
from app.core.logging import get_logger
from app.modules.hospital.models import HospitalAdminInvitation

logger = get_logger(__name__)

InvitationRecordStatus = Literal["Pending", "Accepted", "Expired", "Revoked", "Failed"]

_RESEND_IN_FLIGHT_LOCK = Lock()
_RESEND_IN_FLIGHT_MEMBERSHIPS: set[int] = set()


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
