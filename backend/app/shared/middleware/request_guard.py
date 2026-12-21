"""Perimeter anti-hacking middleware: body size limits, probe blocking, and CSRF Origin checks."""

from __future__ import annotations

import re
from urllib.parse import unquote

from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint
from starlette.requests import Request
from starlette.responses import JSONResponse, Response
from starlette.types import ASGIApp

from app.core.telemetry import SecurityEventName, emit_security_event
from app.shared.constants.headers import CORRELATION_ID_HEADER

_MUTATING_METHODS = frozenset({"POST", "PUT", "PATCH", "DELETE"})

# Common automated exploitation, path-traversal, dotfile, and reflected-XSS probe patterns
_SUSPICIOUS_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("NULL_BYTE_PROBE", re.compile(r"(?:%00|\x00)")),
    ("PATH_TRAVERSAL_PROBE", re.compile(r"(?:\.\./|\.\.\\)")),
    (
        "SENSITIVE_FILE_PROBE",
        re.compile(
            r"(?i)/(?:\.env|\.git(?:/|$)|wp-admin|wp-login\.php|phpinfo|etc/passwd|web\.config)"
        ),
    ),
    ("XSS_URL_PROBE", re.compile(r"(?i)(?:<\s*script\b|javascript:|onerror\s*=|onload\s*=)")),
)


class RequestGuardMiddleware(BaseHTTPMiddleware):
    """Defense-in-depth request sanitizer protecting API routes from abuse and common attacks."""

    def __init__(
        self,
        app: ASGIApp,
        *,
        allowed_origins: list[str],
        max_body_bytes: int = 2_097_152,
    ) -> None:
        super().__init__(app)
        self._allowed_origins = {
            o.strip().rstrip("/").lower() for o in allowed_origins if o.strip()
        }
        self._max_body_bytes = max(1024, max_body_bytes)

    @staticmethod
    def _error_response(
        request: Request, *, status_code: int, error: str, message: str
    ) -> JSONResponse:
        correlation_id = getattr(request.state, "correlation_id", "") or request.headers.get(
            CORRELATION_ID_HEADER, ""
        )
        return JSONResponse(
            status_code=status_code,
            content={
                "error": error,
                "message": message,
                "correlation_id": correlation_id,
                "details": [],
            },
        )

    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        correlation_id = getattr(request.state, "correlation_id", "") or request.headers.get(
            CORRELATION_ID_HEADER, ""
        )

        # 1. Inspect raw & decoded path + query for traversal, null-byte, dotfile, or XSS probes
        raw_target = request.url.path + (f"?{request.url.query}" if request.url.query else "")
        decoded_target = unquote(raw_target)
        for reason_code, pattern in _SUSPICIOUS_PATTERNS:
            if pattern.search(raw_target) or pattern.search(decoded_target):
                emit_security_event(
                    SecurityEventName.SUSPICIOUS_REQUEST_BLOCKED,
                    severity="HIGH",
                    outcome="DENIED",
                    correlation_id=correlation_id or None,
                    reason_code=reason_code,
                    metadata={"method": request.method, "path": request.url.path[:120]},
                )
                return self._error_response(
                    request,
                    status_code=403,
                    error="request_blocked",
                    message="Suspicious request pattern rejected by security policy.",
                )

        # 2. Enforce strict Origin allowlist on state-changing browser requests (CSRF defense)
        if request.method in _MUTATING_METHODS and self._allowed_origins:
            origin = request.headers.get("origin", "").strip().rstrip("/").lower()
            if origin and origin not in self._allowed_origins:
                emit_security_event(
                    SecurityEventName.SUSPICIOUS_REQUEST_BLOCKED,
                    severity="HIGH",
                    outcome="DENIED",
                    correlation_id=correlation_id or None,
                    reason_code="CSRF_ORIGIN_MISMATCH",
                    metadata={"method": request.method, "path": request.url.path[:120]},
                )
                return self._error_response(
                    request,
                    status_code=403,
                    error="forbidden_origin",
                    message="Cross-origin state-changing request is not permitted.",
                )

        # 3. Enforce Content-Length DoS cap on request payloads
        content_length_raw = request.headers.get("content-length")
        if content_length_raw is not None:
            try:
                content_length = int(content_length_raw)
            except ValueError:
                return self._error_response(
                    request,
                    status_code=400,
                    error="invalid_content_length",
                    message="Invalid Content-Length header.",
                )
            if content_length > self._max_body_bytes:
                emit_security_event(
                    SecurityEventName.SUSPICIOUS_REQUEST_BLOCKED,
                    severity="WARNING",
                    outcome="DENIED",
                    correlation_id=correlation_id or None,
                    reason_code="PAYLOAD_TOO_LARGE",
                    metadata={"content_length": content_length, "max_bytes": self._max_body_bytes},
                )
                return self._error_response(
                    request,
                    status_code=413,
                    error="payload_too_large",
                    message="Request body exceeds maximum permitted size.",
                )

        return await call_next(request)
