"""Validated medical document storage adapter (Azure Blob Storage with local dev fallback)."""

from __future__ import annotations

import os
import re
import uuid
from dataclasses import dataclass
from pathlib import Path

from app.core.config import get_settings
from app.core.exceptions import DomainValidationError, NotFoundError
from app.core.logging import get_logger

logger = get_logger(__name__)

MAX_DOCUMENT_BYTES = 10 * 1024 * 1024  # 10 MB

ALLOWED_CONTENT_TYPES: dict[str, frozenset[str]] = {
    "application/pdf": frozenset({".pdf"}),
    "image/png": frozenset({".png"}),
    "image/jpeg": frozenset({".jpg", ".jpeg"}),
    "image/webp": frozenset({".webp"}),
    "text/plain": frozenset({".txt"}),
}

_LOCAL_FALLBACK_PREFIX = "local://"


@dataclass(frozen=True, slots=True)
class ValidatedUpload:
    """Sanitized and validated document upload payload."""

    safe_filename: str
    content_type: str
    data: bytes


def sanitize_filename(raw_name: str | None) -> str:
    """Strip path segments and unsafe characters from an uploaded filename."""
    base = Path(raw_name or "report.pdf").name
    cleaned = re.sub(r"[^A-Za-z0-9._-]+", "_", base).strip("._")
    if not cleaned:
        cleaned = "report.pdf"
    return cleaned[:180]


def validate_medical_upload(
    *,
    filename: str | None,
    content_type: str | None,
    data: bytes,
) -> ValidatedUpload:
    """Validate file size, MIME type, and extension before storing a medical report."""
    if not data:
        raise DomainValidationError("Uploaded medical document cannot be empty.")
    if len(data) > MAX_DOCUMENT_BYTES:
        raise DomainValidationError("Uploaded medical document exceeds the 10 MB limit.")

    normalized_ct = (content_type or "").split(";")[0].strip().lower()
    allowed_exts = ALLOWED_CONTENT_TYPES.get(normalized_ct)
    if not allowed_exts:
        raise DomainValidationError(
            "Unsupported document format. Allowed types: PDF, PNG, JPEG, WEBP, TXT."
        )

    safe_name = sanitize_filename(filename)
    ext = Path(safe_name).suffix.lower()
    if ext not in allowed_exts:
        raise DomainValidationError(
            f"File extension '{ext or 'none'}' does not match content type '{normalized_ct}'."
        )

    return ValidatedUpload(safe_filename=safe_name, content_type=normalized_ct, data=data)


def _local_storage_root() -> Path:
    root = Path(os.environ.get("MEDICONNECT_LOCAL_DOCUMENTS_DIR") or ".local_documents")
    root.mkdir(parents=True, exist_ok=True)
    return root.resolve()


class DocumentStorageService:
    """Stores and retrieves medical documents in Azure Blob Storage or local dev storage."""

    def save_document(
        self,
        *,
        hospital_id: int,
        patient_id: int,
        upload: ValidatedUpload,
    ) -> str:
        """Persist document bytes and return an opaque blob_object_key."""
        object_id = uuid.uuid4().hex
        rel_key = f"hospital-{hospital_id}/patient-{patient_id}/{object_id}_{upload.safe_filename}"
        settings = get_settings()

        if settings.azure_storage_account_url and not settings.is_local:
            return self._save_to_azure_blob(rel_key, upload)

        if settings.azure_storage_account_url and settings.is_local:
            try:
                return self._save_to_azure_blob(rel_key, upload)
            except Exception as exc:
                logger.warning(
                    "azure_blob_local_fallback",
                    reason=type(exc).__name__,
                )

        target = (_local_storage_root() / rel_key).resolve()
        root = _local_storage_root()
        if root not in target.parents:
            raise DomainValidationError("Invalid document storage path.")
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(upload.data)
        return f"{_LOCAL_FALLBACK_PREFIX}{rel_key}"

    def load_document(self, *, blob_object_key: str) -> bytes:
        """Read document bytes by blob_object_key."""
        if blob_object_key.startswith(_LOCAL_FALLBACK_PREFIX):
            rel_key = blob_object_key.removeprefix(_LOCAL_FALLBACK_PREFIX)
            root = _local_storage_root()
            target = (root / rel_key).resolve()
            if root not in target.parents or not target.is_file():
                raise NotFoundError("Stored medical document file could not be found.")
            return target.read_bytes()

        return self._load_from_azure_blob(blob_object_key)

    def _save_to_azure_blob(self, rel_key: str, upload: ValidatedUpload) -> str:
        from azure.identity import DefaultAzureCredential
        from azure.storage.blob import BlobServiceClient, ContentSettings

        settings = get_settings()
        client = BlobServiceClient(
            account_url=settings.azure_storage_account_url,
            credential=DefaultAzureCredential(),
        )
        container = client.get_container_client(settings.azure_documents_container)
        blob = container.get_blob_client(rel_key)
        blob.upload_blob(
            upload.data,
            overwrite=False,
            content_settings=ContentSettings(content_type=upload.content_type),
        )
        return rel_key

    def _load_from_azure_blob(self, blob_object_key: str) -> bytes:
        from azure.identity import DefaultAzureCredential
        from azure.storage.blob import BlobServiceClient

        settings = get_settings()
        if not settings.azure_storage_account_url:
            raise NotFoundError("Document storage is not configured.")
        client = BlobServiceClient(
            account_url=settings.azure_storage_account_url,
            credential=DefaultAzureCredential(),
        )
        blob = client.get_blob_client(settings.azure_documents_container, blob_object_key)
        return bytes(blob.download_blob().readall())
