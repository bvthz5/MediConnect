"""Structured Microsoft Graph error and exception classification."""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
from typing import Any

import httpx


class GraphFailureCategory(StrEnum):
    """Typed classification for Microsoft Graph B2B invitation failures."""

    TENANT_INVITATIONS_BLOCKED = "tenant_invitations_blocked"
    INVALID_CREDENTIALS = "invalid_credentials"
    INSUFFICIENT_PERMISSIONS = "insufficient_permissions"
    INVALID_RECIPIENT = "invalid_recipient"
    RECIPIENT_CONFLICT = "recipient_conflict"
    RATE_LIMITED = "rate_limited"
    TRANSIENT_SERVICE_ERROR = "transient_service_error"
    NETWORK_CONNECT_FAILURE = "network_connect_failure"
    NETWORK_TIMEOUT_AMBIGUOUS = "network_timeout_ambiguous"
    MALFORMED_RESPONSE = "malformed_response"
    UNKNOWN = "unknown"


@dataclass(frozen=True, slots=True)
class GraphErrorInfo:
    """Sanitized, structured Microsoft Graph failure classification."""

    category: GraphFailureCategory
    http_status: int | None = None
    graph_error_code: str | None = None
    nested_error_code: str | None = None
    message: str | None = None
    request_id: str | None = None
    client_request_id: str | None = None
    response_date: str | None = None
    retry_after_seconds: int | None = None
    retryable: bool = False


def parse_retry_after(raw: str | None) -> int | None:
    """Parse integer Retry-After header seconds."""
    if not raw:
        return None
    try:
        val = int(raw.strip())
    except ValueError:
        return None
    return val if val >= 0 else None


def extract_graph_diagnostic_ids(resp: httpx.Response) -> tuple[str | None, str | None]:
    """Extract request-id and client-request-id from headers or error.innerError."""
    req_id = resp.headers.get("request-id")
    corr_id = resp.headers.get("client-request-id")
    if req_id and corr_id:
        return req_id, corr_id
    try:
        payload = resp.json()
        if isinstance(payload, dict):
            err = payload.get("error")
            if isinstance(err, dict):
                inner = err.get("innerError")
                if isinstance(inner, dict):
                    if not req_id and inner.get("request-id"):
                        req_id = str(inner["request-id"])
                    if not corr_id and inner.get("client-request-id"):
                        corr_id = str(inner["client-request-id"])
    except Exception:
        return req_id, corr_id or req_id
    return req_id, corr_id or req_id


def _extract_error_fields(resp: httpx.Response) -> tuple[str | None, str | None, str | None]:
    try:
        payload: Any = resp.json()
    except Exception:
        return None, None, None
    if not isinstance(payload, dict):
        return None, None, None
    err = payload.get("error")
    if not isinstance(err, dict):
        return None, None, None

    code = str(err["code"]).strip() if err.get("code") else None
    msg = str(err["message"]).strip() if err.get("message") else None

    nested_code: str | None = None
    inner = err.get("innerError")
    if isinstance(inner, dict) and inner.get("code"):
        nested_code = str(inner["code"]).strip()
    elif isinstance(err.get("details"), list) and err["details"]:
        first = err["details"][0]
        if isinstance(first, dict) and first.get("code"):
            nested_code = str(first["code"]).strip()
    return code, nested_code, msg


def classify_graph_response(resp: httpx.Response) -> GraphErrorInfo:
    """Classify a non-2xx Microsoft Graph HTTP response defensively."""
    req_id, corr_id = extract_graph_diagnostic_ids(resp)
    code, nested_code, msg = _extract_error_fields(resp)
    retry_after = parse_retry_after(resp.headers.get("Retry-After"))
    resp_date = resp.headers.get("Date")
    lower_msg = (msg or "").lower()
    lower_code = (code or "").lower()
    lower_nested = (nested_code or "").lower()

    is_tenant_blocked = (
        lower_code == "tenant_invitations_blocked"
        or lower_nested == "tenant_invitations_blocked"
        or "suspicious activity" in lower_msg
        or "blocked for this directory" in lower_msg
    )

    if resp.status_code in (401, 403):
        if is_tenant_blocked:
            category = GraphFailureCategory.TENANT_INVITATIONS_BLOCKED
        elif resp.status_code == 401 or lower_code in (
            "invalidauthenticationtoken",
            "expiredauthenticationtoken",
        ):
            category = GraphFailureCategory.INVALID_CREDENTIALS
        else:
            category = GraphFailureCategory.INSUFFICIENT_PERMISSIONS
        return GraphErrorInfo(
            category=category,
            http_status=resp.status_code,
            graph_error_code=code,
            nested_error_code=nested_code,
            message=msg,
            request_id=req_id,
            client_request_id=corr_id,
            response_date=resp_date,
            retry_after_seconds=retry_after,
            retryable=False,
        )

    if resp.status_code == 429:
        return GraphErrorInfo(
            category=GraphFailureCategory.RATE_LIMITED,
            http_status=resp.status_code,
            graph_error_code=code,
            nested_error_code=nested_code,
            message=msg,
            request_id=req_id,
            client_request_id=corr_id,
            response_date=resp_date,
            retry_after_seconds=retry_after,
            retryable=True,
        )

    if resp.status_code in (500, 502, 503, 504):
        return GraphErrorInfo(
            category=GraphFailureCategory.TRANSIENT_SERVICE_ERROR,
            http_status=resp.status_code,
            graph_error_code=code,
            nested_error_code=nested_code,
            message=msg,
            request_id=req_id,
            client_request_id=corr_id,
            response_date=resp_date,
            retry_after_seconds=retry_after,
            retryable=True,
        )

    if resp.status_code == 409:
        category = GraphFailureCategory.RECIPIENT_CONFLICT
    elif resp.status_code == 400:
        category = (
            GraphFailureCategory.INVALID_RECIPIENT
            if any(k in lower_msg for k in ("email", "recipient", "domain", "user"))
            else GraphFailureCategory.UNKNOWN
        )
    else:
        category = GraphFailureCategory.UNKNOWN

    return GraphErrorInfo(
        category=category,
        http_status=resp.status_code,
        graph_error_code=code,
        nested_error_code=nested_code,
        message=msg,
        request_id=req_id,
        client_request_id=corr_id,
        response_date=resp_date,
        retry_after_seconds=retry_after,
        retryable=False,
    )


def classify_graph_exception(exc: Exception) -> GraphErrorInfo:
    """Distinguish pre-submission connect failures from ambiguous post-submission timeouts."""
    if isinstance(exc, (httpx.ConnectTimeout, httpx.ConnectError, httpx.PoolTimeout)):
        return GraphErrorInfo(
            category=GraphFailureCategory.NETWORK_CONNECT_FAILURE,
            message=f"Microsoft Graph connection failed ({type(exc).__name__}).",
            retryable=True,
        )
    if isinstance(
        exc,
        (httpx.ReadTimeout, httpx.WriteTimeout, httpx.TimeoutException, httpx.RemoteProtocolError),
    ):
        return GraphErrorInfo(
            category=GraphFailureCategory.NETWORK_TIMEOUT_AMBIGUOUS,
            message=(
                f"Microsoft Graph request outcome is ambiguous ({type(exc).__name__}); "
                "verify invitation state before retrying."
            ),
            retryable=False,
        )
    return GraphErrorInfo(
        category=GraphFailureCategory.UNKNOWN,
        message=f"Microsoft Graph request failed ({type(exc).__name__}).",
        retryable=False,
    )
