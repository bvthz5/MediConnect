"""Durable, distributed token revocation denylist (Database, Redis, or In-Memory).

Supports:
- Single-session revocation via JWT ``jti`` and SHA-256 token fingerprint.
- Subject-wide session invalidation via ``sub:<subject_id>`` timestamp comparison.
- Multi-worker / multi-instance / restart persistence via ``dbo.TokenRevocation``
  (SQL Server / Azure SQL / SQLite) or optional Redis (``REDIS_URL``).
- Fail-closed behavior: when configured as fail-closed and the backing store is
  unavailable, raises ``TokenRevocationUnavailableError`` so callers reject tokens
  with HTTP 401 rather than silently accepting potentially revoked sessions.
"""

from __future__ import annotations

import hashlib
import importlib
import threading
import time
from collections.abc import Callable
from typing import Any

import jwt
from jwt import InvalidTokenError
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.logging import get_logger

logger = get_logger(__name__)

_DEFAULT_TTL_SECONDS = 3600.0
_MAX_ENTRIES = 10_000


class TokenRevocationUnavailableError(RuntimeError):
    """Raised when fail-closed revocation storage cannot be reached."""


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
    """Thread-safe, multi-backend token & subject revocation store."""

    def __init__(
        self,
        *,
        max_entries: int = _MAX_ENTRIES,
        fail_closed: bool = True,
    ) -> None:
        self._max_entries = max(100, max_entries)
        self._fail_closed = fail_closed
        self._lock = threading.Lock()
        self._revoked: dict[str, float] = {}
        self._revoked_subjects: dict[str, tuple[float, float]] = {}
        self._session_factory: Callable[[], Session] | None = None
        self._redis_client: Any | None = None
        self._backend_mode: str = "memory"

    @property
    def backend_mode(self) -> str:
        return self._backend_mode

    def configure_memory_backend(self, *, fail_closed: bool = True) -> None:
        with self._lock:
            self._session_factory = None
            self._redis_client = None
            self._backend_mode = "memory"
            self._fail_closed = fail_closed

    def configure_database_backend(
        self,
        session_factory: Callable[[], Session],
        *,
        fail_closed: bool = True,
    ) -> None:
        with self._lock:
            self._session_factory = session_factory
            self._redis_client = None
            self._backend_mode = "database"
            self._fail_closed = fail_closed

    def configure_redis_backend(
        self,
        redis_url: str,
        *,
        fail_closed: bool = True,
    ) -> None:
        try:
            redis_mod = importlib.import_module("redis")
        except ImportError as exc:
            raise RuntimeError(
                "TOKEN_REVOCATION_BACKEND=redis requires the 'redis' Python package."
            ) from exc
        client = redis_mod.from_url(redis_url, decode_responses=True, socket_timeout=2.0)
        with self._lock:
            self._session_factory = None
            self._redis_client = client
            self._backend_mode = "redis"
            self._fail_closed = fail_closed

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

    def _db_upsert(self, entries: list[tuple[str, float, float]], now: float) -> None:
        assert self._session_factory is not None
        with self._session_factory() as db:
            db.execute(
                text("DELETE FROM TokenRevocation WHERE ExpiresAtEpoch <= :now"),
                {"now": now},
            )
            for key, revoked_at, expires_at in entries:
                row = db.execute(
                    text(
                        "SELECT RevokedAtEpoch, ExpiresAtEpoch "
                        "FROM TokenRevocation WHERE RevocationKey = :k"
                    ),
                    {"k": key},
                ).first()
                if row is None:
                    db.execute(
                        text(
                            "INSERT INTO TokenRevocation "
                            "(RevocationKey, RevokedAtEpoch, ExpiresAtEpoch) "
                            "VALUES (:k, :r, :e)"
                        ),
                        {"k": key, "r": revoked_at, "e": expires_at},
                    )
                else:
                    db.execute(
                        text(
                            "UPDATE TokenRevocation "
                            "SET RevokedAtEpoch = :r, ExpiresAtEpoch = :e "
                            "WHERE RevocationKey = :k"
                        ),
                        {
                            "k": key,
                            "r": max(float(row[0]), revoked_at),
                            "e": max(float(row[1]), expires_at),
                        },
                    )
            db.commit()

    def _db_get(self, keys: list[str], now: float) -> dict[str, tuple[float, float]]:
        assert self._session_factory is not None
        result: dict[str, tuple[float, float]] = {}
        with self._session_factory() as db:
            for key in keys:
                row = db.execute(
                    text(
                        "SELECT RevocationKey, RevokedAtEpoch, ExpiresAtEpoch "
                        "FROM TokenRevocation "
                        "WHERE RevocationKey = :k AND ExpiresAtEpoch > :now"
                    ),
                    {"k": key, "now": now},
                ).first()
                if row is not None:
                    result[str(row[0])] = (float(row[1]), float(row[2]))
        return result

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
        retain_until = max(resolved_exp, now + 60.0)
        fp = _token_fingerprint(token)

        if self._backend_mode == "database" and self._session_factory is not None:
            entries = [(fp, now, retain_until)]
            if resolved_jti:
                entries.append((f"jti:{resolved_jti}", now, retain_until))
            try:
                self._db_upsert(entries, now)
                return
            except SQLAlchemyError as exc:
                logger.error("token_revocation_db_write_failed", exc_type=type(exc).__name__)
                if self._fail_closed:
                    raise TokenRevocationUnavailableError(
                        "Token revocation store unavailable."
                    ) from exc

        if self._backend_mode == "redis" and self._redis_client is not None:
            ttl_int = max(60, int(retain_until - now))
            try:
                self._redis_client.setex(f"mc:rev:{fp}", ttl_int, str(now))
                if resolved_jti:
                    self._redis_client.setex(f"mc:rev:jti:{resolved_jti}", ttl_int, str(now))
                return
            except Exception as exc:
                logger.error("token_revocation_redis_write_failed", exc_type=type(exc).__name__)
                if self._fail_closed:
                    raise TokenRevocationUnavailableError(
                        "Redis token revocation store unavailable."
                    ) from exc

        with self._lock:
            self._prune_unlocked(now)
            self._revoked[fp] = retain_until
            if resolved_jti:
                self._revoked[f"jti:{resolved_jti}"] = retain_until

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

        if self._backend_mode == "database" and self._session_factory is not None:
            try:
                self._db_upsert([(f"sub:{cleaned}", now, retain_until)], now)
                return
            except SQLAlchemyError as exc:
                logger.error("subject_revocation_db_write_failed", exc_type=type(exc).__name__)
                if self._fail_closed:
                    raise TokenRevocationUnavailableError(
                        "Token revocation store unavailable."
                    ) from exc

        if self._backend_mode == "redis" and self._redis_client is not None:
            ttl_int = max(60, int(retain_until - now))
            try:
                self._redis_client.setex(f"mc:rev:sub:{cleaned}", ttl_int, str(now))
                return
            except Exception as exc:
                logger.error("subject_revocation_redis_write_failed", exc_type=type(exc).__name__)
                if self._fail_closed:
                    raise TokenRevocationUnavailableError(
                        "Redis token revocation store unavailable."
                    ) from exc

        with self._lock:
            self._prune_unlocked(now)
            self._revoked_subjects[cleaned] = (now, retain_until)

    def is_token_revoked(self, token: str, *, jti: str | None = None) -> bool:
        if not token or not token.strip():
            return False
        now = time.time()
        fp = _token_fingerprint(token)
        keys = [fp, f"jti:{jti}"] if jti else [fp]

        if self._backend_mode == "database" and self._session_factory is not None:
            try:
                found = self._db_get(keys, now)
                return bool(found)
            except SQLAlchemyError as exc:
                logger.error("token_revocation_db_read_failed", exc_type=type(exc).__name__)
                if self._fail_closed:
                    raise TokenRevocationUnavailableError(
                        "Token revocation store unavailable."
                    ) from exc

        if self._backend_mode == "redis" and self._redis_client is not None:
            try:
                redis_keys = [f"mc:rev:{k}" for k in keys]
                return bool(self._redis_client.exists(*redis_keys))
            except Exception as exc:
                logger.error("token_revocation_redis_read_failed", exc_type=type(exc).__name__)
                if self._fail_closed:
                    raise TokenRevocationUnavailableError(
                        "Redis token revocation store unavailable."
                    ) from exc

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
        sub_key = f"sub:{cleaned}"

        if self._backend_mode == "database" and self._session_factory is not None:
            try:
                found = self._db_get([sub_key], now)
                entry = found.get(sub_key)
                if entry is None:
                    return False
                revoked_at, _ = entry
                if issued_at is None:
                    return True
                return issued_at <= revoked_at
            except SQLAlchemyError as exc:
                logger.error("subject_revocation_db_read_failed", exc_type=type(exc).__name__)
                if self._fail_closed:
                    raise TokenRevocationUnavailableError(
                        "Token revocation store unavailable."
                    ) from exc

        if self._backend_mode == "redis" and self._redis_client is not None:
            try:
                raw_val = self._redis_client.get(f"mc:rev:{sub_key}")
                if raw_val is None:
                    return False
                if issued_at is None:
                    return True
                return issued_at <= float(raw_val)
            except Exception as exc:
                logger.error("subject_revocation_redis_read_failed", exc_type=type(exc).__name__)
                if self._fail_closed:
                    raise TokenRevocationUnavailableError(
                        "Redis token revocation store unavailable."
                    ) from exc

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

    def clear(self) -> None:
        with self._lock:
            self._revoked.clear()
            self._revoked_subjects.clear()
        if self._backend_mode == "database" and self._session_factory is not None:
            try:
                with self._session_factory() as db:
                    db.execute(text("DELETE FROM TokenRevocation"))
                    db.commit()
            except SQLAlchemyError:
                pass


_GLOBAL_REVOCATION_STORE = TokenRevocationStore()


def get_token_revocation_store() -> TokenRevocationStore:
    """Return the process-wide token revocation denylist."""
    return _GLOBAL_REVOCATION_STORE


def configure_token_revocation_store(
    settings: Any,
    *,
    session_factory: Callable[[], Session] | None = None,
) -> TokenRevocationStore:
    """Configure the shared revocation store from runtime settings."""
    store = get_token_revocation_store()
    backend = getattr(settings, "token_revocation_backend", "auto")
    fail_closed = bool(getattr(settings, "token_revocation_fail_closed", True))
    redis_url = (getattr(settings, "redis_url", None) or "").strip()

    if backend == "memory":
        store.configure_memory_backend(fail_closed=fail_closed)
        return store

    if backend == "redis" or (backend == "auto" and redis_url):
        store.configure_redis_backend(redis_url, fail_closed=fail_closed)
        return store

    if backend == "database" and session_factory is not None:
        store.configure_database_backend(session_factory, fail_closed=fail_closed)
        return store

    if backend == "auto" and session_factory is not None:
        try:
            from sqlalchemy import inspect

            with session_factory() as db:
                has_table = inspect(db.get_bind()).has_table("TokenRevocation")
            if has_table:
                store.configure_database_backend(session_factory, fail_closed=fail_closed)
                return store
        except Exception:
            if getattr(settings, "environment", "local") in ("staging", "production"):
                raise
    return store
