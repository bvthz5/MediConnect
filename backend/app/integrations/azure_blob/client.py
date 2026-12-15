"""Protocol contract for private Azure Blob Storage document operations.

Design rules (BR-02, BR-04, Database Design v2.0):
- Containers are strictly private; public blob access is disabled.
- SQL stores only metadata and BlobObjectKey / PdfBlobKey.
- Downloads always use short-lived, authorized SAS URLs generated after backend RBAC checks.
"""

from datetime import timedelta
from typing import Protocol


class BlobStoragePort(Protocol):
    """Domain-facing storage abstraction decoupled from azure-storage-blob SDK."""

    async def upload_private_blob(
        self,
        *,
        container_name: str,
        blob_key: str,
        content: bytes,
        content_type: str,
    ) -> str:
        """Persist binary content to a private container and return its canonical object key."""
        ...

    async def generate_read_sas_url(
        self,
        *,
        container_name: str,
        blob_key: str,
        ttl: timedelta = timedelta(minutes=5),
    ) -> str:
        """Issue a short-lived read-only SAS URL for an already authorized caller."""
        ...
