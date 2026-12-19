"""Protocol contract for private Azure Blob Storage document operations.

Design rules (BR-02, BR-04, Database Design v2.0, M2.2G-B):
- Containers are strictly private; public blob access is disabled.
- SQL stores only metadata and BlobObjectKey / PdfBlobKey.
- Tenant-owned blobs MUST use a validated ``hospitals/{hospital_id}/...`` prefix.
- Downloads always use short-lived, authorized SAS URLs generated after backend RBAC checks.
"""

from datetime import timedelta
from typing import Protocol

from app.core.exceptions import DomainValidationError


def validate_storage_hospital_id(hospital_id: object) -> int:
    """Validate that a storage hospital_id is a strict positive integer (rejecting bool/None)."""
    if isinstance(hospital_id, bool) or not isinstance(hospital_id, int) or hospital_id <= 0:
        raise DomainValidationError(
            "Storage operations require a valid positive integer hospital_id.",
            error_code="invalid_hospital_storage_id",
        )
    return hospital_id


def _validate_relative_blob_segment(relative_path: str) -> str:
    if not isinstance(relative_path, str):
        raise DomainValidationError(
            "Blob path must be a non-empty string.",
            error_code="invalid_blob_key",
        )
    cleaned = relative_path.strip()
    if not cleaned:
        raise DomainValidationError(
            "Blob path must not be empty.",
            error_code="invalid_blob_key",
        )
    if (
        cleaned.startswith("/")
        or "\\" in cleaned
        or ".." in cleaned.split("/")
        or any(ord(ch) < 32 for ch in cleaned)
    ):
        raise DomainValidationError(
            "Blob path contains forbidden traversal or control characters.",
            error_code="invalid_blob_key",
        )
    if cleaned.startswith("hospitals/"):
        raise DomainValidationError(
            "Caller-supplied 'hospitals/' prefix is forbidden; pass a relative path.",
            error_code="invalid_blob_key",
        )
    return cleaned


def build_hospital_blob_key(hospital_id: int, relative_path: str) -> str:
    """Construct a fail-closed tenant-scoped blob key ``hospitals/{hospital_id}/...``."""
    valid_id = validate_storage_hospital_id(hospital_id)
    cleaned_relative = _validate_relative_blob_segment(relative_path)
    return f"hospitals/{valid_id}/{cleaned_relative}"


def validate_hospital_blob_key(hospital_id: int, blob_key: str) -> str:
    """Verify that ``blob_key`` belongs strictly to ``hospitals/{hospital_id}/...``."""
    valid_id = validate_storage_hospital_id(hospital_id)
    if not isinstance(blob_key, str) or not blob_key.strip():
        raise DomainValidationError(
            "Blob key must be a non-empty string.",
            error_code="invalid_blob_key",
        )
    if (
        "\\" in blob_key
        or blob_key.startswith("/")
        or ".." in blob_key.split("/")
        or any(ord(ch) < 32 for ch in blob_key)
    ):
        raise DomainValidationError(
            "Blob key contains forbidden traversal or control characters.",
            error_code="invalid_blob_key",
        )
    expected_prefix = f"hospitals/{valid_id}/"
    if not blob_key.startswith(expected_prefix) or len(blob_key) <= len(expected_prefix):
        raise DomainValidationError(
            "Blob key does not match the authorized hospital storage prefix.",
            error_code="cross_hospital_blob_key_denied",
        )
    return blob_key


class BlobStoragePort(Protocol):
    """Domain-facing storage abstraction decoupled from azure-storage-blob SDK."""

    async def upload_private_blob(
        self,
        *,
        hospital_id: int,
        container_name: str,
        blob_key: str,
        content: bytes,
        content_type: str,
    ) -> str:
        """Persist binary content to a private container under ``hospitals/{hospital_id}/...``."""
        ...

    async def generate_read_sas_url(
        self,
        *,
        hospital_id: int,
        container_name: str,
        blob_key: str,
        ttl: timedelta = timedelta(minutes=5),
    ) -> str:
        """Issue a short-lived read-only SAS URL for an already authorized caller."""
        ...
