"""FastAPI dependencies for the Medical Documents & Investigations module."""

from typing import Annotated

from fastapi import Depends
from sqlalchemy.orm import Session

from app.database.session import get_db_session
from app.modules.documents.repository import SqlDocumentsRepository
from app.modules.documents.service import DocumentsService
from app.modules.documents.storage import DocumentStorageService


def get_documents_service(
    session: Annotated[Session, Depends(get_db_session)],
) -> DocumentsService:
    """Provide the DocumentsService for authenticated doctor document/investigation routes."""
    return DocumentsService(
        repository=SqlDocumentsRepository(session=session),
        storage=DocumentStorageService(),
    )
