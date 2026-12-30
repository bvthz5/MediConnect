"""Short-lived HS256 JWT issuance and verification for MediConnect local-password Doctor sessions.

Strictly separated from Microsoft Entra ID RS256 validation (`iss` = `mediconnect-local-auth`,
`aud` = `mediconnect-doctor-portal`). Never accepted when `LOCAL_PASSWORD_AUTH_ENABLED=false`.
"""

from __future__ import annotations

import secrets
import threading
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

import jwt
from jwt import InvalidTokenError

from app.core.config import Settings
from app.core.exceptions import AuthenticationError
from app.core.telemetry import SecurityEventName, emit_security_event

LOCAL_JWT_ISSUER = "mediconnect-local-auth"
LOCAL_JWT_AUDIENCE = "mediconnect-doctor-portal"
LOCAL_ADMIN_JWT_AUDIENCE = "mediconnect-admin-portal"
LOCAL_PATIENT_JWT_AUDIENCE = "mediconnect-patient-portal"

_ephemeral_lock = threading.Lock()
_ephemeral_local_key: str | None = None


def get_local_jwt_signing_key(settings: Settings) -> str:
    """Resolve the HS256 signing key for MediConnect local-password JWTs."""
    configured = settings.local_jwt_signing_key.strip()
    if len(configured) >= 32:
        return configured
    if settings.environment in ("staging", "production"):
        raise AuthenticationError(
            "Local authentication signing key is not configured for this environment."
        )
    global _ephemeral_local_key
    with _ephemeral_lock:
        if _ephemeral_local_key is None:
            _ephemeral_local_key = secrets.token_urlsafe(48)
        return _ephemeral_local_key


def issue_doctor_local_access_token(
    settings: Settings,
    *,
    user_id: int,
    email: str,
    display_name: str,
    must_change_password: bool,
    auth_method: str = "local_password",
    mfa_verified: bool = False,
    min_iat: float | None = None,
) -> tuple[str, int]:
    """Issue a signed HS256 JWT for an authenticated MediConnect Doctor."""
    if auth_method not in ("local_password", "google_oauth"):
        raise AuthenticationError("Unsupported Doctor authentication method.")
    now = datetime.now(UTC)
    iat_ts = now.timestamp()
    if min_iat is not None and iat_ts <= min_iat:
        iat_ts = min_iat + 0.05
    ttl_seconds = settings.local_jwt_access_ttl_minutes * 60
    exp = now + timedelta(seconds=ttl_seconds)
    payload: dict[str, Any] = {
        "iss": LOCAL_JWT_ISSUER,
        "aud": LOCAL_JWT_AUDIENCE,
        "sub": str(user_id),
        "uid": user_id,
        "jti": str(uuid.uuid4()),
        "iat": iat_ts,
        "nbf": int(now.timestamp()),
        "exp": int(exp.timestamp()),
        "auth_method": auth_method,
        "roles": ["Doctor"],
        "must_change_password": must_change_password,
        "mfa_verified": mfa_verified,
        "email": email,
        "name": display_name,
    }
    signing_key = get_local_jwt_signing_key(settings)
    token = jwt.encode(payload, signing_key, algorithm="HS256")
    return token, ttl_seconds


def issue_hospital_admin_local_access_token(
    settings: Settings,
    *,
    user_id: int,
    email: str,
    display_name: str,
    auth_method: str = "local_password",
    must_change_password: bool = False,
    min_iat: float | None = None,
) -> tuple[str, int]:
    """Issue a signed HS256 JWT for an authenticated MediConnect HospitalAdmin."""
    if auth_method not in ("local_password", "google_oauth"):
        raise AuthenticationError("Unsupported HospitalAdmin authentication method.")
    now = datetime.now(UTC)
    iat_ts = now.timestamp()
    if min_iat is not None and iat_ts <= min_iat:
        iat_ts = min_iat + 0.05
    ttl_seconds = settings.local_jwt_access_ttl_minutes * 60
    exp = now + timedelta(seconds=ttl_seconds)
    payload: dict[str, Any] = {
        "iss": LOCAL_JWT_ISSUER,
        "aud": LOCAL_ADMIN_JWT_AUDIENCE,
        "sub": str(user_id),
        "uid": user_id,
        "jti": str(uuid.uuid4()),
        "iat": iat_ts,
        "nbf": int(now.timestamp()),
        "exp": int(exp.timestamp()),
        "auth_method": auth_method,
        "roles": ["HospitalAdmin"],
        "must_change_password": must_change_password,
        "email": email,
        "name": display_name,
    }
    signing_key = get_local_jwt_signing_key(settings)
    token = jwt.encode(payload, signing_key, algorithm="HS256")
    return token, ttl_seconds


def issue_patient_local_access_token(
    settings: Settings,
    *,
    user_id: int,
    email: str,
    display_name: str,
    auth_method: str = "local_password",
    min_iat: float | None = None,
) -> tuple[str, int]:
    """Issue a signed HS256 JWT for an authenticated MediConnect Patient."""
    if auth_method not in ("local_password", "google_oauth"):
        raise AuthenticationError("Unsupported Patient authentication method.")
    now = datetime.now(UTC)
    iat_ts = now.timestamp()
    if min_iat is not None and iat_ts <= min_iat:
        iat_ts = min_iat + 0.05
    ttl_seconds = settings.local_jwt_access_ttl_minutes * 60
    exp = now + timedelta(seconds=ttl_seconds)
    payload: dict[str, Any] = {
        "iss": LOCAL_JWT_ISSUER,
        "aud": LOCAL_PATIENT_JWT_AUDIENCE,
        "sub": str(user_id),
        "uid": user_id,
        "jti": str(uuid.uuid4()),
        "iat": iat_ts,
        "nbf": int(now.timestamp()),
        "exp": int(exp.timestamp()),
        "auth_method": auth_method,
        "roles": ["Patient"],
        "must_change_password": False,
        "email": email,
        "name": display_name,
    }
    signing_key = get_local_jwt_signing_key(settings)
    token = jwt.encode(payload, signing_key, algorithm="HS256")
    return token, ttl_seconds


def verify_local_access_token(
    settings: Settings,
    token: str,
    *,
    expected_audiences: tuple[str, ...] = (
        LOCAL_JWT_AUDIENCE,
        LOCAL_ADMIN_JWT_AUDIENCE,
        LOCAL_PATIENT_JWT_AUDIENCE,
    ),
) -> dict[str, Any]:
    """Verify signature, issuer, audience, expiry, and required claims of a MediConnect JWT."""
    signing_key = get_local_jwt_signing_key(settings)
    try:
        verified: dict[str, Any] = jwt.decode(
            token,
            key=signing_key,
            algorithms=["HS256"],
            audience=list(expected_audiences),
            issuer=LOCAL_JWT_ISSUER,
            options={
                "require": ["exp", "iss", "aud", "sub", "uid", "jti", "iat"],
                "verify_exp": True,
                "verify_nbf": True,
                "verify_iss": True,
                "verify_aud": True,
            },
        )
    except InvalidTokenError as exc:
        emit_security_event(
            SecurityEventName.AUTHENTICATION_TOKEN_REJECTED,
            severity="WARNING",
            outcome="DENIED",
            reason_code="LOCAL_JWT_INVALID",
            metadata={"error_type": type(exc).__name__},
        )
        raise AuthenticationError("Invalid or expired session token.") from exc

    auth_method = verified.get("auth_method")
    if auth_method == "local_password" and not settings.local_password_auth_enabled:
        raise AuthenticationError("Local password authentication is disabled.")
    if auth_method not in ("local_password", "google_oauth"):
        raise AuthenticationError("Invalid local authentication token.")
    return verified


def verify_doctor_local_access_token(settings: Settings, token: str) -> dict[str, Any]:
    """Verify signature, issuer, audience, expiry, and required claims of a local-password JWT."""
    if not settings.local_password_auth_enabled:
        raise AuthenticationError("Local password authentication is disabled.")
    verified = verify_local_access_token(
        settings,
        token,
        expected_audiences=(LOCAL_JWT_AUDIENCE,),
    )
    if verified.get("auth_method") != "local_password":
        raise AuthenticationError("Invalid local authentication token.")
    return verified
