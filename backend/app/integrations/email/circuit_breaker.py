"""Durable, multi-worker-safe tenant circuit breaker for Microsoft Graph invitations."""

from __future__ import annotations

import hashlib
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from threading import Lock
from typing import Literal, cast

from sqlalchemy import inspect as sa_inspect
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.logging import get_logger
from app.integrations.email.contracts import (
    EntraB2BInvitationProvider,
    GraphInvitationRequest,
    GraphInvitationResult,
)
from app.integrations.email.graph_errors import GraphFailureCategory
from app.modules.hospital.invitation_selector import acquire_db_invitation_write_lock
from app.modules.hospital.models import GraphCircuitBreakerState

logger = get_logger(__name__)

CircuitStateValue = Literal["CLOSED", "OPEN", "HALF_OPEN"]
_PROVIDER_NAME = "microsoft_graph"
_OPERATION_NAME = "b2b_invitation"

# Fallback in-process store used only when a minimal SQLite unit-test DB omits the table.
_MEMORY_LOCK = Lock()
_MEMORY_STATES: dict[str, dict[str, object]] = {}
_TENANT_LOCKS_GUARD = Lock()
_TENANT_LOCKS: dict[str, Lock] = {}


def _get_tenant_lock(fingerprint: str) -> Lock:
    with _TENANT_LOCKS_GUARD:
        lock = _TENANT_LOCKS.get(fingerprint)
        if lock is None:
            lock = Lock()
            _TENANT_LOCKS[fingerprint] = lock
        return lock


def clear_in_memory_circuit_breaker() -> None:
    """Clear fallback in-memory circuit-breaker state between isolated unit tests."""
    with _MEMORY_LOCK:
        _MEMORY_STATES.clear()


def _tenant_fingerprint(tenant_id: str) -> str:
    cleaned = (tenant_id or "").strip().lower() or "default"
    return hashlib.sha256(cleaned.encode("utf-8")).hexdigest()


def _utc_aware(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    return dt.replace(tzinfo=UTC) if dt.tzinfo is None else dt.astimezone(UTC)


def _has_circuit_table(session: Session) -> bool:
    try:
        bind = session.get_bind()
        if bind is None:
            return False
        return bool(sa_inspect(bind).has_table("GraphCircuitBreakerState"))
    except Exception:
        return False


@dataclass(frozen=True, slots=True)
class CircuitDecision:
    """Result of checking the tenant circuit breaker before a Graph call."""

    allowed: bool
    state: CircuitStateValue
    lease_token: str | None = None
    next_probe_at: datetime | None = None
    last_graph_request_id: str | None = None
    last_failure_category: str | None = None
    detail: str | None = None


@dataclass(frozen=True, slots=True)
class CircuitStatusSnapshot:
    """Read-only circuit breaker status for administrative visibility."""

    enabled: bool
    state: CircuitStateValue
    tenant_configured: bool
    opened_at: datetime | None = None
    next_probe_at: datetime | None = None
    last_failure_category: str | None = None
    last_http_status: int | None = None
    last_graph_request_id: str | None = None
    consecutive_failures: int = 0
    probe_in_flight: bool = False
    reset_at: datetime | None = None
    updated_at: datetime | None = None


def _get_or_create_row(
    session: Session,
    *,
    fingerprint: str,
    now: datetime,
) -> GraphCircuitBreakerState:
    row = session.execute(
        select(GraphCircuitBreakerState).where(
            GraphCircuitBreakerState.provider == _PROVIDER_NAME,
            GraphCircuitBreakerState.tenant_fingerprint == fingerprint,
            GraphCircuitBreakerState.operation == _OPERATION_NAME,
        )
    ).scalar_one_or_none()
    if row is None:
        row = GraphCircuitBreakerState(
            provider=_PROVIDER_NAME,
            tenant_fingerprint=fingerprint,
            operation=_OPERATION_NAME,
            state="CLOSED",
            consecutive_failures=0,
            updated_at=now,
        )
        session.add(row)
        session.flush()
    return row


def check_before_dispatch(
    session: Session,
    *,
    tenant_id: str,
    settings: Settings,
) -> CircuitDecision:
    """Check whether a Graph invitation dispatch is allowed for this tenant."""
    if not settings.graph_invitation_circuit_breaker_enabled:
        return CircuitDecision(allowed=True, state="CLOSED")

    fingerprint = _tenant_fingerprint(tenant_id)
    now = datetime.now(UTC)

    if not _has_circuit_table(session):
        return _check_memory(fingerprint, settings=settings, now=now)

    with _get_tenant_lock(fingerprint):
        acquire_db_invitation_write_lock(session, f"graph_circuit:{fingerprint}")
        row = _get_or_create_row(session, fingerprint=fingerprint, now=now)

        if row.state == "CLOSED":
            return CircuitDecision(allowed=True, state="CLOSED")

        next_probe = _utc_aware(row.next_probe_at)
        lease_expires = _utc_aware(row.probe_lease_expires_at)

        if row.state == "OPEN":
            if next_probe is not None and now < next_probe:
                return CircuitDecision(
                    allowed=False,
                    state="OPEN",
                    next_probe_at=next_probe,
                    last_graph_request_id=row.last_graph_request_id,
                    last_failure_category=row.last_failure_category,
                    detail=(
                        "Microsoft Entra guest invitations are temporarily restricted for this "
                        "directory (circuit breaker OPEN). Contact Microsoft support before "
                        "resubmitting."
                    ),
                )
            # Cooldown elapsed: transition to HALF_OPEN and acquire single-worker probe lease
            lease_token = uuid.uuid4().hex
            row.state = "HALF_OPEN"
            row.probe_lease_owner = lease_token
            row.probe_lease_expires_at = now + timedelta(
                seconds=settings.graph_invitation_half_open_lease_seconds
            )
            row.updated_at = now
            session.commit()
            logger.info("graph_circuit_half_open", circuit_state="HALF_OPEN")
            return CircuitDecision(
                allowed=True,
                state="HALF_OPEN",
                lease_token=lease_token,
                last_graph_request_id=row.last_graph_request_id,
            )

        # State is HALF_OPEN
        if row.probe_lease_owner and lease_expires is not None and now < lease_expires:
            return CircuitDecision(
                allowed=False,
                state="HALF_OPEN",
                next_probe_at=lease_expires,
                last_graph_request_id=row.last_graph_request_id,
                last_failure_category=row.last_failure_category,
                detail=(
                    "A controlled Microsoft Graph recovery probe is already in progress. "
                    "Wait for it to complete before resubmitting."
                ),
            )

        # Stale lease expired: allow this worker to claim the half-open probe lease
        lease_token = uuid.uuid4().hex
        row.probe_lease_owner = lease_token
        row.probe_lease_expires_at = now + timedelta(
            seconds=settings.graph_invitation_half_open_lease_seconds
        )
        row.updated_at = now
        session.commit()
        logger.info(
            "graph_circuit_half_open",
            circuit_state="HALF_OPEN",
            stale_lease_recovered=True,
        )
        return CircuitDecision(
            allowed=True,
            state="HALF_OPEN",
            lease_token=lease_token,
            last_graph_request_id=row.last_graph_request_id,
        )


def record_success(
    session: Session,
    *,
    tenant_id: str,
    lease_token: str | None = None,
) -> None:
    """Close the circuit breaker after a confirmed Graph invitation success."""
    fingerprint = _tenant_fingerprint(tenant_id)
    now = datetime.now(UTC)

    if not _has_circuit_table(session):
        with _MEMORY_LOCK:
            _MEMORY_STATES.pop(fingerprint, None)
        return

    acquire_db_invitation_write_lock(session, f"graph_circuit:{fingerprint}")
    row = _get_or_create_row(session, fingerprint=fingerprint, now=now)
    was_open = row.state != "CLOSED"
    if row.probe_lease_owner and lease_token and row.probe_lease_owner != lease_token:
        return
    row.state = "CLOSED"
    row.opened_at = None
    row.next_probe_at = None
    row.consecutive_failures = 0
    row.probe_lease_owner = None
    row.probe_lease_expires_at = None
    row.updated_at = now
    session.commit()
    if was_open:
        logger.info("graph_circuit_closed", circuit_state="CLOSED")


def record_failure(
    session: Session,
    *,
    tenant_id: str,
    category: GraphFailureCategory,
    http_status: int | None,
    request_id: str | None,
    settings: Settings,
    lease_token: str | None = None,
) -> CircuitStateValue:
    """Update circuit-breaker state after a Graph failure and return resulting state."""
    if not settings.graph_invitation_circuit_breaker_enabled:
        return "CLOSED"

    fingerprint = _tenant_fingerprint(tenant_id)
    now = datetime.now(UTC)
    should_open = category == GraphFailureCategory.TENANT_INVITATIONS_BLOCKED

    if not _has_circuit_table(session):
        return _record_memory_failure(
            fingerprint,
            category=category,
            http_status=http_status,
            request_id=request_id,
            settings=settings,
            now=now,
            should_open=should_open,
        )

    acquire_db_invitation_write_lock(session, f"graph_circuit:{fingerprint}")
    row = _get_or_create_row(session, fingerprint=fingerprint, now=now)

    if should_open or row.state == "HALF_OPEN":
        row.state = "OPEN"
        if row.opened_at is None:
            row.opened_at = now
        row.next_probe_at = now + timedelta(
            seconds=settings.graph_invitation_block_cooldown_seconds
        )
        row.last_failure_category = category.value
        row.last_http_status = http_status
        if request_id:
            row.last_graph_request_id = request_id
        row.consecutive_failures = int(row.consecutive_failures or 0) + 1
        row.probe_lease_owner = None
        row.probe_lease_expires_at = None
        row.updated_at = now
        session.commit()
        logger.warning(
            "graph_circuit_opened",
            circuit_state="OPEN",
            failure_category=category.value,
            http_status=http_status,
            graph_request_id=request_id,
        )
        return "OPEN"

    # Non-tenant failure while CLOSED: clear probe lease if set, keep CLOSED
    if lease_token and row.probe_lease_owner == lease_token:
        row.probe_lease_owner = None
        row.probe_lease_expires_at = None
        row.updated_at = now
        session.commit()
    return row.state  # type: ignore[return-value]


def admin_reset(
    session: Session,
    *,
    tenant_id: str,
    actor_user_id: int,
) -> CircuitStatusSnapshot:
    """Allow an authorized SuperAdmin to reset local circuit state for a controlled probe."""
    fingerprint = _tenant_fingerprint(tenant_id)
    now = datetime.now(UTC)

    if not _has_circuit_table(session):
        with _MEMORY_LOCK:
            _MEMORY_STATES.pop(fingerprint, None)
        return CircuitStatusSnapshot(
            enabled=True,
            state="CLOSED",
            tenant_configured=bool(tenant_id.strip()),
            reset_at=now,
            updated_at=now,
        )

    acquire_db_invitation_write_lock(session, f"graph_circuit:{fingerprint}")
    row = _get_or_create_row(session, fingerprint=fingerprint, now=now)
    row.state = "CLOSED"
    row.opened_at = None
    row.next_probe_at = None
    row.consecutive_failures = 0
    row.probe_lease_owner = None
    row.probe_lease_expires_at = None
    row.reset_by_user_id = actor_user_id
    row.reset_at = now
    row.updated_at = now
    session.commit()
    logger.info("graph_circuit_admin_reset", actor_user_id=actor_user_id, circuit_state="CLOSED")
    return get_status(session, tenant_id=tenant_id, enabled=True)


def get_status(
    session: Session,
    *,
    tenant_id: str,
    enabled: bool = True,
) -> CircuitStatusSnapshot:
    """Return the current persisted circuit-breaker snapshot without mutating state."""
    fingerprint = _tenant_fingerprint(tenant_id)
    configured = bool((tenant_id or "").strip())

    if not _has_circuit_table(session):
        with _MEMORY_LOCK:
            mem = _MEMORY_STATES.get(fingerprint)
        if not mem:
            return CircuitStatusSnapshot(
                enabled=enabled, state="CLOSED", tenant_configured=configured
            )
        return CircuitStatusSnapshot(
            enabled=enabled,
            state=mem["state"],  # type: ignore[arg-type]
            tenant_configured=configured,
            opened_at=mem.get("opened_at"),  # type: ignore[arg-type]
            next_probe_at=mem.get("next_probe_at"),  # type: ignore[arg-type]
            last_failure_category=mem.get("last_failure_category"),  # type: ignore[arg-type]
            last_http_status=mem.get("last_http_status"),  # type: ignore[arg-type]
            last_graph_request_id=mem.get("last_graph_request_id"),  # type: ignore[arg-type]
            consecutive_failures=int(cast(int, mem.get("consecutive_failures") or 0)),
        )

    row = session.execute(
        select(GraphCircuitBreakerState).where(
            GraphCircuitBreakerState.provider == _PROVIDER_NAME,
            GraphCircuitBreakerState.tenant_fingerprint == fingerprint,
            GraphCircuitBreakerState.operation == _OPERATION_NAME,
        )
    ).scalar_one_or_none()
    if row is None:
        return CircuitStatusSnapshot(
            enabled=enabled, state="CLOSED", tenant_configured=configured
        )
    now = datetime.now(UTC)
    lease_exp = _utc_aware(row.probe_lease_expires_at)
    probe_in_flight = bool(row.probe_lease_owner and lease_exp and now < lease_exp)
    return CircuitStatusSnapshot(
        enabled=enabled,
        state=row.state,  # type: ignore[arg-type]
        tenant_configured=configured,
        opened_at=_utc_aware(row.opened_at),
        next_probe_at=_utc_aware(row.next_probe_at),
        last_failure_category=row.last_failure_category,
        last_http_status=row.last_http_status,
        last_graph_request_id=row.last_graph_request_id,
        consecutive_failures=int(row.consecutive_failures or 0),
        probe_in_flight=probe_in_flight,
        reset_at=_utc_aware(row.reset_at),
        updated_at=_utc_aware(row.updated_at),
    )


def _check_memory(fingerprint: str, *, settings: Settings, now: datetime) -> CircuitDecision:
    with _MEMORY_LOCK:
        mem = _MEMORY_STATES.get(fingerprint)
        if not mem or mem["state"] == "CLOSED":
            return CircuitDecision(allowed=True, state="CLOSED")
        next_probe = mem.get("next_probe_at")
        lease_exp = mem.get("probe_lease_expires_at")
        if mem["state"] == "OPEN":
            if isinstance(next_probe, datetime) and now < next_probe:
                return CircuitDecision(
                    allowed=False,
                    state="OPEN",
                    next_probe_at=next_probe,
                    last_graph_request_id=mem.get("last_graph_request_id"),  # type: ignore[arg-type]
                    last_failure_category=mem.get("last_failure_category"),  # type: ignore[arg-type]
                    detail=(
                        "Microsoft Entra guest invitations are temporarily restricted for this "
                        "directory (circuit breaker OPEN)."
                    ),
                )
            lease_token = uuid.uuid4().hex
            mem["state"] = "HALF_OPEN"
            mem["probe_lease_owner"] = lease_token
            mem["probe_lease_expires_at"] = now + timedelta(
                seconds=settings.graph_invitation_half_open_lease_seconds
            )
            return CircuitDecision(allowed=True, state="HALF_OPEN", lease_token=lease_token)

        if mem.get("probe_lease_owner") and isinstance(lease_exp, datetime) and now < lease_exp:
            return CircuitDecision(
                allowed=False,
                state="HALF_OPEN",
                next_probe_at=lease_exp,
                detail="A controlled Microsoft Graph recovery probe is already in progress.",
            )
        lease_token = uuid.uuid4().hex
        mem["probe_lease_owner"] = lease_token
        mem["probe_lease_expires_at"] = now + timedelta(
            seconds=settings.graph_invitation_half_open_lease_seconds
        )
        return CircuitDecision(allowed=True, state="HALF_OPEN", lease_token=lease_token)


def _record_memory_failure(
    fingerprint: str,
    *,
    category: GraphFailureCategory,
    http_status: int | None,
    request_id: str | None,
    settings: Settings,
    now: datetime,
    should_open: bool,
) -> CircuitStateValue:
    with _MEMORY_LOCK:
        mem = _MEMORY_STATES.setdefault(
            fingerprint, {"state": "CLOSED", "consecutive_failures": 0}
        )
        if should_open or mem["state"] == "HALF_OPEN":
            mem["state"] = "OPEN"
            mem.setdefault("opened_at", now)
            mem["next_probe_at"] = now + timedelta(
                seconds=settings.graph_invitation_block_cooldown_seconds
            )
            mem["last_failure_category"] = category.value
            mem["last_http_status"] = http_status
            if request_id:
                mem["last_graph_request_id"] = request_id
            mem["consecutive_failures"] = int(cast(int, mem.get("consecutive_failures") or 0)) + 1
            mem["probe_lease_owner"] = None
            mem["probe_lease_expires_at"] = None
            return "OPEN"
        return str(mem["state"])  # type: ignore[return-value]


def dispatch_graph_invitation_with_circuit_breaker(
    session: Session,
    *,
    provider: EntraB2BInvitationProvider,
    request: GraphInvitationRequest,
    settings: Settings,
) -> GraphInvitationResult:
    """Execute a Graph B2B invitation guarded by the durable tenant circuit breaker."""
    tenant_id = settings.resolved_graph_tenant_id
    decision = check_before_dispatch(session, tenant_id=tenant_id, settings=settings)
    if not decision.allowed:
        logger.warning(
            "invitation_resubmit_blocked",
            reason="graph_circuit_open",
            circuit_state=decision.state,
            graph_request_id=decision.last_graph_request_id,
        )
        return GraphInvitationResult(
            outcome="permission_denied",
            http_status=403,
            graph_request_id=decision.last_graph_request_id,
            graph_correlation_id=decision.last_graph_request_id,
            tenant_invitations_blocked=True,
            email_delivery_status="not_sent",
            error_code="tenant_invitations_blocked",
            graph_error_code="tenant_invitations_blocked",
            error_detail=decision.detail
            or (
                "Microsoft Entra guest invitations are temporarily restricted for this "
                "directory. Contact Microsoft support before resubmitting."
            ),
            failure_category=GraphFailureCategory.TENANT_INVITATIONS_BLOCKED.value,
            circuit_state=decision.state,
            retryable=False,
        )

    try:
        res = provider.send_invitation(request)
    except Exception:
        record_failure(
            session,
            tenant_id=tenant_id,
            category=GraphFailureCategory.UNKNOWN,
            http_status=None,
            request_id=None,
            settings=settings,
            lease_token=decision.lease_token,
        )
        raise

    if res.outcome in ("invitation_created", "already_redeemed", "email_delivery_failed"):
        record_success(session, tenant_id=tenant_id, lease_token=decision.lease_token)
        return res

    if res.outcome != "not_configured":
        if res.tenant_invitations_blocked:
            cat = GraphFailureCategory.TENANT_INVITATIONS_BLOCKED
        elif res.failure_category:
            try:
                cat = GraphFailureCategory(res.failure_category)
            except ValueError:
                cat = GraphFailureCategory.UNKNOWN
        else:
            cat = GraphFailureCategory.UNKNOWN
        record_failure(
            session,
            tenant_id=tenant_id,
            category=cat,
            http_status=res.http_status,
            request_id=res.graph_request_id,
            settings=settings,
            lease_token=decision.lease_token,
        )
    return res
