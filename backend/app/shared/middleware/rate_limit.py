"""Sliding-window API rate-limiting middleware to prevent brute-force and scraping abuse."""

from __future__ import annotations

import threading
import time
from collections import deque

from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint
from starlette.requests import Request
from starlette.responses import JSONResponse, Response
from starlette.types import ASGIApp

from app.core.telemetry import SecurityEventName, emit_security_event
from app.shared.constants.headers import CORRELATION_ID_HEADER

_SENSITIVE_PATH_FRAGMENTS = (
    "/api/v1/identity/",
    "/invitations",
    "/roles",
    "/suspend",
    "/block",
    "/revoke",
)
_EXEMPT_PATHS = frozenset({"/health/live", "/health/ready"})
_MAX_TRACKED_KEYS = 10_000


class RateLimitMiddleware(BaseHTTPMiddleware):
    """Per-client sliding-window rate limiter with stricter quotas for auth/admin mutations."""

    def __init__(
        self,
        app: ASGIApp,
        *,
        enabled: bool = True,
        requests_per_minute: int = 300,
        sensitive_requests_per_minute: int = 60,
        window_seconds: float = 60.0,
    ) -> None:
        super().__init__(app)
        self._enabled = enabled
        self._limit = max(1, requests_per_minute)
        self._sensitive_limit = max(1, sensitive_requests_per_minute)
        self._window = max(1.0, window_seconds)
        self._lock = threading.Lock()
        self._buckets: dict[str, deque[float]] = {}

    @staticmethod
    def _client_key(request: Request) -> str:
        forwarded = request.headers.get("x-forwarded-for", "").strip()
        if forwarded:
            first_ip = forwarded.split(",")[0].strip()
            if first_ip:
                return first_ip
        return request.client.host if request.client else "unknown"

    @staticmethod
    def _is_sensitive(path: str) -> bool:
        lower = path.lower()
        return any(fragment in lower for fragment in _SENSITIVE_PATH_FRAGMENTS)

    def _record_and_check(self, bucket_key: str, limit: int) -> tuple[bool, int, int]:
        now = time.monotonic()
        cutoff = now - self._window
        with self._lock:
            if len(self._buckets) > _MAX_TRACKED_KEYS and bucket_key not in self._buckets:
                # Evict stale buckets first to keep memory strictly bounded
                stale = [k for k, q in self._buckets.items() if not q or q[-1] <= cutoff]
                for k in stale:
                    del self._buckets[k]
                if len(self._buckets) > _MAX_TRACKED_KEYS:
                    self._buckets.clear()

            dq = self._buckets.setdefault(bucket_key, deque())
            while dq and dq[0] <= cutoff:
                dq.popleft()

            if len(dq) >= limit:
                retry_after = max(1, int(self._window - (now - dq[0])) + 1)
                return False, 0, retry_after

            dq.append(now)
            remaining = max(0, limit - len(dq))
            return True, remaining, 0

    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        if not self._enabled or request.method == "OPTIONS":
            return await call_next(request)

        path = request.url.path
        if path in _EXEMPT_PATHS:
            return await call_next(request)

        sensitive = self._is_sensitive(path)
        limit = self._sensitive_limit if sensitive else self._limit
        tier = "sensitive" if sensitive else "general"
        client_id = self._client_key(request)
        allowed, remaining, retry_after = self._record_and_check(f"{tier}:{client_id}", limit)

        if not allowed:
            correlation_id = getattr(request.state, "correlation_id", "") or request.headers.get(
                CORRELATION_ID_HEADER, ""
            )
            emit_security_event(
                SecurityEventName.RATE_LIMIT_EXCEEDED,
                severity="WARNING",
                outcome="DENIED",
                correlation_id=correlation_id or None,
                reason_code="RATE_LIMIT_EXCEEDED",
                metadata={"tier": tier, "path": path, "limit": limit},
            )
            return JSONResponse(
                status_code=429,
                headers={
                    "Retry-After": str(retry_after),
                    "X-RateLimit-Limit": str(limit),
                    "X-RateLimit-Remaining": "0",
                },
                content={
                    "error": "rate_limit_exceeded",
                    "message": "Too many requests. Please wait before retrying.",
                    "correlation_id": correlation_id,
                    "details": [],
                },
            )

        response = await call_next(request)
        response.headers.setdefault("X-RateLimit-Limit", str(limit))
        response.headers.setdefault("X-RateLimit-Remaining", str(remaining))
        return response
