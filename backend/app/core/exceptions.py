"""Domain exception hierarchy and global FastAPI exception handlers.

Domain and service layers raise MediConnectError subclasses rather than FastAPI HTTPException,
preserving strict dependency direction.
"""

from typing import Any

from fastapi import FastAPI, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from app.core.config import get_settings
from app.core.logging import get_logger
from app.shared.constants.headers import CORRELATION_ID_HEADER

logger = get_logger(__name__)


class ErrorDetail(BaseModel):
    """Single validation or field-level error detail."""

    field: str | None = None
    message: str
    code: str | None = None


class ErrorEnvelope(BaseModel):
    """Standardized error payload returned by all MediConnect REST APIs."""

    error: str
    message: str
    status_code: int
    correlation_id: str | None = None
    details: list[ErrorDetail] = []


class MediConnectError(Exception):
    """Base application exception decoupled from HTTP transport."""

    status_code: int = status.HTTP_500_INTERNAL_SERVER_ERROR
    error_code: str = "internal_error"

    def __init__(
        self,
        message: str,
        *,
        error_code: str | None = None,
        status_code: int | None = None,
        details: list[ErrorDetail] | None = None,
    ) -> None:
        super().__init__(message)
        self.message = message
        if error_code is not None:
            self.error_code = error_code
        if status_code is not None:
            self.status_code = status_code
        self.details = details or []


class AuthenticationError(MediConnectError):
    status_code = status.HTTP_401_UNAUTHORIZED
    error_code = "authentication_failed"


class AuthorizationError(MediConnectError):
    status_code = status.HTTP_403_FORBIDDEN
    error_code = "forbidden"


class NotFoundError(MediConnectError):
    status_code = status.HTTP_404_NOT_FOUND
    error_code = "not_found"


class ConflictError(MediConnectError):
    """Used for duplicate codes, slot-booking race conditions, or RowVersion mismatches."""

    status_code = status.HTTP_409_CONFLICT
    error_code = "conflict"


class DomainValidationError(MediConnectError):
    status_code = status.HTTP_422_UNPROCESSABLE_CONTENT
    error_code = "validation_error"


class ServiceUnavailableError(MediConnectError):
    status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    error_code = "service_unavailable"


def _get_correlation_id(request: Request) -> str | None:
    cid = getattr(request.state, "correlation_id", None)
    if isinstance(cid, str):
        return cid
    header_val = request.headers.get(CORRELATION_ID_HEADER)
    return header_val if header_val else None


def _build_cors_headers_for_error(request: Request) -> dict[str, str]:
    """Attach validated CORS headers on unhandled 500 responses outside CORSMiddleware."""
    origin = request.headers.get("origin")
    if not origin:
        return {}
    allowed_origins = get_settings().cors_origins
    if origin in allowed_origins:
        return {
            "Access-Control-Allow-Origin": origin,
            "Access-Control-Allow-Credentials": "true",
            "Vary": "Origin",
        }
    return {}


def register_exception_handlers(app: FastAPI) -> None:
    """Attach global exception handlers to normalize all API errors."""

    @app.exception_handler(MediConnectError)
    async def handle_domain_error(request: Request, exc: MediConnectError) -> JSONResponse:
        correlation_id = _get_correlation_id(request)
        logger.warning(
            "domain_error",
            error_code=exc.error_code,
            status_code=exc.status_code,
            path=request.url.path,
            correlation_id=correlation_id,
        )
        payload = ErrorEnvelope(
            error=exc.error_code,
            message=exc.message,
            status_code=exc.status_code,
            correlation_id=correlation_id,
            details=exc.details,
        )
        headers: dict[str, Any] = {}
        if exc.status_code == status.HTTP_401_UNAUTHORIZED:
            headers["WWW-Authenticate"] = "Bearer"
        return JSONResponse(
            status_code=exc.status_code,
            content=payload.model_dump(),
            headers=headers,
        )

    @app.exception_handler(RequestValidationError)
    async def handle_validation_error(
        request: Request, exc: RequestValidationError
    ) -> JSONResponse:
        correlation_id = _get_correlation_id(request)
        details = [
            ErrorDetail(
                field=".".join(str(part) for part in err.get("loc", ())),
                message=str(err.get("msg", "Invalid value")),
                code=str(err.get("type", "validation_error")),
            )
            for err in exc.errors()
        ]
        payload = ErrorEnvelope(
            error="validation_error",
            message="Request validation failed.",
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            correlation_id=correlation_id,
            details=details,
        )
        return JSONResponse(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            content=payload.model_dump(),
        )

    @app.exception_handler(Exception)
    async def handle_unexpected_error(request: Request, exc: Exception) -> JSONResponse:
        correlation_id = _get_correlation_id(request)
        logger.exception(
            "unhandled_exception",
            path=request.url.path,
            correlation_id=correlation_id,
            exc_type=type(exc).__name__,
        )
        payload = ErrorEnvelope(
            error="internal_server_error",
            message="An unexpected internal error occurred.",
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            correlation_id=correlation_id,
        )
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content=payload.model_dump(),
            headers=_build_cors_headers_for_error(request),
        )
