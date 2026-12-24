"""RFC 6238 TOTP MFA, encrypted secret storage, and single-use recovery code utilities."""

from __future__ import annotations

import base64
import hashlib
import hmac
import secrets
import struct
import time
from urllib.parse import quote

from app.core.config import Settings
from app.core.local_jwt import get_local_jwt_signing_key

TOTP_PERIOD_SECONDS = 30
TOTP_DIGITS = 6
TOTP_SKEW_STEPS = 1
RECOVERY_CODE_COUNT = 8


def generate_totp_secret() -> str:
    """Return a 160-bit cryptographically random Base32 TOTP secret (unpadded)."""
    return base64.b32encode(secrets.token_bytes(20)).decode("ascii").rstrip("=")


def build_totp_provisioning_uri(*, secret: str, email: str, issuer: str = "MediConnect") -> str:
    """Build a standard otpauth://totp URI for authenticator apps (never log secret/URI)."""
    label = quote(f"{issuer}:{email.strip().lower()}", safe=":@")
    return (
        f"otpauth://totp/{label}?secret={secret}&issuer={quote(issuer)}"
        f"&algorithm=SHA1&digits={TOTP_DIGITS}&period={TOTP_PERIOD_SECONDS}"
    )


def _derive_mfa_key(settings: Settings) -> bytes:
    configured = settings.mfa_encryption_key.strip()
    if (
        not configured
        and settings.doctor_mfa_required
        and settings.environment not in ("local", "development")
    ):
        raise ValueError(
            "MFA_ENCRYPTION_KEY must be configured in staging/production "
            "when Doctor MFA is required."
        )
    raw = configured or get_local_jwt_signing_key(settings)
    return hashlib.sha256(f"mediconnect-mfa-secret:{raw}".encode()).digest()


def encrypt_totp_secret(settings: Settings, secret: str) -> str:
    """Encrypt a TOTP Base32 secret using HMAC-SHA256 stream + integrity tag."""
    key = _derive_mfa_key(settings)
    nonce = secrets.token_bytes(16)
    plaintext = secret.encode("utf-8")
    pad = bytearray()
    counter = 0
    while len(pad) < len(plaintext):
        block = hmac.new(key, nonce + struct.pack(">I", counter), hashlib.sha256).digest()
        pad.extend(block)
        counter += 1
    ciphertext = bytes(a ^ b for a, b in zip(plaintext, pad[: len(plaintext)], strict=True))
    mac = hmac.new(key, nonce + ciphertext, hashlib.sha256).digest()
    return "v1:" + base64.urlsafe_b64encode(nonce + mac + ciphertext).decode("ascii")


def decrypt_totp_secret(settings: Settings, encrypted_secret: str) -> str:
    """Verify MAC and decrypt a stored TOTP secret."""
    if not encrypted_secret.startswith("v1:"):
        raise ValueError("Unsupported encrypted TOTP secret format.")
    blob = base64.urlsafe_b64decode(encrypted_secret[3:].encode("ascii"))
    if len(blob) < 49:
        raise ValueError("Corrupted encrypted TOTP secret.")
    nonce, mac, ciphertext = blob[:16], blob[16:48], blob[48:]
    key = _derive_mfa_key(settings)
    expected_mac = hmac.new(key, nonce + ciphertext, hashlib.sha256).digest()
    if not hmac.compare_digest(mac, expected_mac):
        raise ValueError("TOTP secret integrity check failed.")
    pad = bytearray()
    counter = 0
    while len(pad) < len(ciphertext):
        block = hmac.new(key, nonce + struct.pack(">I", counter), hashlib.sha256).digest()
        pad.extend(block)
        counter += 1
    plaintext = bytes(a ^ b for a, b in zip(ciphertext, pad[: len(ciphertext)], strict=True))
    return plaintext.decode("utf-8")


def compute_totp_code(secret: str, *, for_time: int | None = None) -> str:
    """Compute a 6-digit RFC 6238 TOTP code."""
    padded = secret.strip().upper()
    padded += "=" * ((8 - len(padded) % 8) % 8)
    key = base64.b32decode(padded, casefold=True)
    ts = int(time.time()) if for_time is None else int(for_time)
    counter = ts // TOTP_PERIOD_SECONDS
    digest = hmac.new(key, struct.pack(">Q", counter), hashlib.sha1).digest()
    offset = digest[-1] & 0x0F
    code_int = (struct.unpack(">I", digest[offset : offset + 4])[0] & 0x7FFFFFFF) % (
        10**TOTP_DIGITS
    )
    return f"{code_int:0{TOTP_DIGITS}d}"


def verify_totp_code_with_step(
    secret: str,
    code: str,
    *,
    now: int | None = None,
    skew_steps: int = TOTP_SKEW_STEPS,
) -> int | None:
    """Verify a 6-digit TOTP code with ±skew_steps tolerance and return the matched time step."""
    cleaned = code.strip().replace(" ", "").replace("-", "")
    if len(cleaned) != TOTP_DIGITS or not cleaned.isdigit():
        return None
    ts = int(time.time()) if now is None else int(now)
    base_step = ts // TOTP_PERIOD_SECONDS
    for offset in range(-skew_steps, skew_steps + 1):
        step = base_step + offset
        candidate = compute_totp_code(secret, for_time=step * TOTP_PERIOD_SECONDS)
        if hmac.compare_digest(cleaned, candidate):
            return step
    return None


def verify_totp_code(
    secret: str,
    code: str,
    *,
    now: int | None = None,
    skew_steps: int = TOTP_SKEW_STEPS,
) -> bool:
    """Verify a 6-digit TOTP code with ±skew_steps clock-skew tolerance."""
    return (
        verify_totp_code_with_step(secret, code, now=now, skew_steps=skew_steps) is not None
    )


def generate_recovery_codes(count: int = RECOVERY_CODE_COUNT) -> list[str]:
    """Generate human-readable single-use recovery codes (e.g., XXXX-XXXX)."""
    alphabet = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
    codes: list[str] = []
    for _ in range(count):
        part1 = "".join(secrets.choice(alphabet) for _ in range(4))
        part2 = "".join(secrets.choice(alphabet) for _ in range(4))
        codes.append(f"{part1}-{part2}")
    return codes


def hash_recovery_code(code: str) -> str:
    """Hash a normalized recovery code with SHA-256."""
    normalized = code.strip().upper().replace(" ", "").replace("-", "")
    return hashlib.sha256(normalized.encode("utf-8")).hexdigest()
