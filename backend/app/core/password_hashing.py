"""Argon2id password hashing, constant-time verification, and password strength policy.

Uses `argon2-cffi` configured strictly for Argon2id (`argon2.Type.ID`) with
OWASP-recommended memory/time parameters. Plaintext passwords are never logged or stored.
"""

from __future__ import annotations

import hashlib
import hmac
import secrets
from dataclasses import dataclass

from argon2 import PasswordHasher, Type
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError

from app.core.config import Settings, get_settings
from app.core.exceptions import DomainValidationError

_SPECIAL_CHARS = frozenset("!@#$%^&*()-_=+[]{}|;:',.<>?/`~")


@dataclass(frozen=True, slots=True)
class PasswordPolicyResult:
    """Validation result for password complexity checks."""

    valid: bool
    errors: tuple[str, ...] = ()


class PasswordHashingService:
    """Handles Argon2id hashing, verification, and password strength enforcement."""

    def __init__(self, settings: Settings | None = None) -> None:
        self._settings = settings or get_settings()
        if self._settings.password_hash_algorithm != "argon2id":  # noqa: S105
            raise ValueError(
                f"Unsupported PASSWORD_HASH_ALGORITHM: {self._settings.password_hash_algorithm}"
            )
        self._hasher = PasswordHasher(
            time_cost=3,
            memory_cost=65536,  # 64 MiB
            parallelism=1,
            hash_len=32,
            salt_len=16,
            type=Type.ID,
        )

    @property
    def algorithm(self) -> str:
        return self._settings.password_hash_algorithm

    @property
    def min_length(self) -> int:
        return self._settings.password_min_length

    def validate_password_strength(
        self,
        password: str,
        *,
        email: str | None = None,
    ) -> PasswordPolicyResult:
        """Enforce MediConnect clinical account password strength requirements."""
        errors: list[str] = []
        if not password or len(password) < self.min_length:
            errors.append(f"Password must be at least {self.min_length} characters long.")
        if len(password) > 128:
            errors.append("Password must not exceed 128 characters.")
        if not any(ch.isupper() for ch in password):
            errors.append("Password must include at least one uppercase letter.")
        if not any(ch.islower() for ch in password):
            errors.append("Password must include at least one lowercase letter.")
        if not any(ch.isdigit() for ch in password):
            errors.append("Password must include at least one number.")
        if not any(ch in _SPECIAL_CHARS or not ch.isalnum() for ch in password):
            errors.append("Password must include at least one special character.")
        if email:
            local_part = email.strip().lower().split("@", 1)[0]
            if len(local_part) >= 3 and local_part in password.lower():
                errors.append("Password must not contain your email username.")
        return PasswordPolicyResult(valid=len(errors) == 0, errors=tuple(errors))

    def ensure_valid_password(self, password: str, *, email: str | None = None) -> None:
        """Raise DomainValidationError if password violates strength policy."""
        result = self.validate_password_strength(password, email=email)
        if not result.valid:
            raise DomainValidationError(" ".join(result.errors))

    def hash_password(self, password: str) -> str:
        """Hash a password using Argon2id with a fresh cryptographic salt."""
        return self._hasher.hash(password)

    def verify_password(self, password_hash: str, candidate_password: str) -> bool:
        """Verify candidate password against stored Argon2id hash."""
        if not password_hash or not candidate_password:
            return False
        try:
            return bool(self._hasher.verify(password_hash, candidate_password))
        except (VerifyMismatchError, VerificationError, InvalidHashError):
            return False

    def needs_rehash(self, password_hash: str) -> bool:
        """Return True if stored hash parameters are weaker than current policy."""
        try:
            return bool(self._hasher.check_needs_rehash(password_hash))
        except InvalidHashError:
            return True


def generate_secure_token(num_bytes: int = 32) -> str:
    """Generate a URL-safe cryptographically random token (256-bit default)."""
    return secrets.token_urlsafe(num_bytes)


def hash_action_token(raw_token: str) -> str:
    """Compute a deterministic SHA-256 hex digest of an activation/reset token."""
    return hashlib.sha256(raw_token.strip().encode("utf-8")).hexdigest()


def constant_time_compare(a: str, b: str) -> bool:
    """Constant-time string comparison for security-sensitive digests."""
    return hmac.compare_digest(a.encode("utf-8"), b.encode("utf-8"))
