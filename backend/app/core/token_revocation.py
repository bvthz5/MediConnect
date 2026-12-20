"""Thread-safe, bounded, TTL-expiring token revocation store for sign-out invalidation.

When an administrator or user calls ``POST /api/v1/identity/logout``, their active
bearer token (keyed by JWT ``jti`` when present and SHA-256 token digest) is placed
in this denylist until its natural expiration (``exp``) so any replayed or cached
token—such as from browser back-button history, proxy logs, or stolen headers—is
immediately rejected with HTTP 401 Unauthorized.
"""

from __future__ import annotations

import hashlib
import threading
import time
from typing import Any

import jwt
from jwt import InvalidTokenError

_DEFAULT_TTL_SECONDS = 3600.0
_MAX_ENTRIES = 10_000


def _token_fingerprint(token: str) -> str:
    return "sha256:" + hashlib.sha256(token.strip().encode("utf-8")).hexdigest()


def extract_token_metadata(token: str) -> tuple[str | None, float | None]:
    """Safely inspect unverified JWT ``jti`` and ``exp`` claims without trusting them."""
    stripped = token.strip()
    if stripped.count(".") != 2:
        return None, None
    try:
        claims: dict[str, Any] = jwt.decode(
            stripped,
            options={"verify_signature": False, "verify_exp": False, "verify_aud": False},
        )
    except InvalidTokenError:
        return None, None

    raw_jti = claims.get("jti")
    jti = str(raw_jti).strip() if isinstance(raw_jti, str) and raw_jti.strip() else None
    raw_exp = claims.get("exp")
    exp_ts: float | None = None
    if isinstance(raw_exp, (int, float)) and raw_exp > 0:
        exp_ts = float(raw_exp)
    return jti, exp_ts


class TokenRevocationStore:
    """In-memory bounded denylist storing revoked token fingerprints until expiry."""

    def __init__(self, *, max_entries: int = _MAX_ENTRIES) -> None:
        self._max_entries = max(100, max_entries)
        self._lock = threading.Lock()
        self._revoked: dict[str, float] = {}
        self._revoked_subjects: dict[str, tuple[float, float]] = {}

    def _prune_unlocked(self, now: float) -> None:
        expired = [key for key, exp in self._revoked.items() if exp <= now]
        for key in expired:
            del self._revoked[key]
        expired_subs = [
            sub for sub, (_revoked_at, exp) in self._revoked_subjects.items() if exp <= now
        ]
        for sub in expired_subs:
            del self._revoked_subjects[sub]
        if len(self._revoked) > self._max_entries:
            # Evict earliest-expiring entries first to preserve memory bounds
            overflow = len(self._revoked) - self._max_entries
            oldest = sorted(self._revoked.items(), key=lambda item: item[1])[:overflow]
            for key, _ in oldest:
                del self._revoked[key]
        if len(self._revoked_subjects) > self._max_entries:
            overflow = len(self._revoked_subjects) - self._max_entries
            oldest_subs = sorted(
                self._revoked_subjects.items(), key=lambda item: item[1][1]
            )[:overflow]
            for sub, _ in oldest_subs:
                del self._revoked_subjects[sub]

    def revoke_subject(
        self,
        subject_id: str,
        *,
        ttl_seconds: float = _DEFAULT_TTL_SECONDS,
    ) -> None:
        """Invalidate all tokens issued for ``subject_id`` prior to now."""
        cleaned = (subject_id or "").strip().lower()
        if not cleaned:
            return
        now = time.time()
        retain_until = now + max(60.0, ttl_seconds)
        with self._lock:
            self._prune_unlocked(now)
            self._revoked_subjects[cleaned] = (now, retain_until)

    def is_subject_revoked(
        self,
        subject_id: str,
        *,
        issued_at: float | None = None,
    ) -> bool:
        """Return True if ``subject_id`` had sessions revoked after ``issued_at``."""
        cleaned = (subject_id or "").strip().lower()
        if not cleaned:
            return False
        now = time.time()
        with self._lock:
            entry = self._revoked_subjects.get(cleaned)
            if entry is None:
                return False
            revoked_at, exp = entry
            if exp <= now:
                del self._revoked_subjects[cleaned]
                return False
            if issued_at is None:
                return True
            return issued_at <= revoked_at

    def revoke_token(
        self,
        token: str,
        *,
        jti: str | None = None,
        expires_at: float | None = None,
        ttl_seconds: float = _DEFAULT_TTL_SECONDS,
    ) -> None:
        if not token or not token.strip():
            return
        now = time.time()
        detected_jti, detected_exp = extract_token_metadata(token)
        resolved_jti = jti or detected_jti
        resolved_exp = expires_at or detected_exp or (now + max(60.0, ttl_seconds))
        # Retain at least 60s even for near-expired tokens to defeat clock-skew replay
        retain_until = max(resolved_exp, now + 60.0)

        with self._lock:
            self._prune_unlocked(now)
            self._revoked[_token_fingerprint(token)] = retain_until
            if resolved_jti:
                self._revoked[f"jti:{resolved_jti}"] = retain_until

    def is_token_revoked(self, token: str, *, jti: str | None = None) -> bool:
        if not token or not token.strip():
            return False
        now = time.time()
        fp = _token_fingerprint(token)
        jti_key = f"jti:{jti}" if jti else None

        with self._lock:
            exp_fp = self._revoked.get(fp)
            if exp_fp is not None:
                if exp_fp > now:
                    return True
                del self._revoked[fp]
            if jti_key is not None:
                exp_jti = self._revoked.get(jti_key)
                if exp_jti is not None:
                    if exp_jti > now:
                        return True
                    del self._revoked[jti_key]
        return False

    def clear(self) -> None:
        with self._lock:
            self._revoked.clear()
            self._revoked_subjects.clear()


_GLOBAL_REVOCATION_STORE = TokenRevocationStore()


def get_token_revocation_store() -> TokenRevocationStore:
    """Return the process-wide token revocation denylist."""
    return _GLOBAL_REVOCATION_STORE
