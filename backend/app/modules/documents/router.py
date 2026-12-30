"""Medical document & investigation routes (/api/v1/documents/*)."""

from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, Depends, File, Form, Query, UploadFile, status
from fastapi.responses import Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.dependencies import get_correlation_id
from app.core.exceptions import (
    AuthorizationError,
    ConflictError,
    DomainValidationError,
    NotFoundError,
)
from app.database.session import get_db_session
from app.modules.audit.models import AuditEvent
from app.modules.doctor.models import Doctor
from app.modules.documents.dependencies import get_documents_service
from app.modules.documents.models import DoctorCredentialDocument
from app.modules.documents.schemas import (
    AdminCredentialDocumentItem,
    AdminCredentialDocumentListResponse,
    AdminCredentialReviewRequest,
    CredentialDocumentCategory,
    CredentialVerificationStatus,
    DoctorCredentialDocumentItem,
    DoctorCredentialDocumentListResponse,
    InvestigationCategory,
    InvestigationRequestCreateRequest,
    InvestigationRequestItem,
    InvestigationRequestListResponse,
    InvestigationRequestUpdateRequest,
    InvestigationStatus,
    MedicalDocumentItem,
    MedicalDocumentType,
    PatientInvestigationHistoryResponse,
)
from app.modules.documents.service import DocumentsService
from app.modules.documents.storage import DocumentStorageService, validate_medical_upload
from app.modules.hospital.context import HospitalContext
from app.modules.hospital.dependencies import (
    require_doctor_hospital_context,
    require_hospital_admin_context,
)
from app.modules.patient.dependencies import get_source_ip
from app.shared.constants.roles import RoleName

router = APIRouter(prefix="/documents", tags=["Medical Documents & Investigations"])


@router.get("/me/investigations", response_model=InvestigationRequestListResponse)
def list_my_investigations(
    context: Annotated[HospitalContext, Depends(require_doctor_hospital_context)],
    service: Annotated[DocumentsService, Depends(get_documents_service)],
    patient_id: Annotated[int | None, Query(ge=1)] = None,
    investigation_status: Annotated[InvestigationStatus | None, Query()] = None,
    category: Annotated[InvestigationCategory | None, Query()] = None,
    consultation_id: Annotated[int | None, Query(ge=1)] = None,
    search: Annotated[str | None, Query(max_length=100)] = None,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 20,
) -> InvestigationRequestListResponse:
    """List lab and imaging investigation requests ordered by the authenticated doctor."""
    return service.list_investigations(
        context=context,
        patient_id=patient_id,
        status_filter=investigation_status,
        category_filter=category,
        consultation_id=consultation_id,
        search=search,
        page=page,
        page_size=page_size,
    )


@router.post(
    "/me/investigations",
    response_model=InvestigationRequestItem,
    status_code=status.HTTP_201_CREATED,
)
def create_my_investigation(
    payload: InvestigationRequestCreateRequest,
    context: Annotated[HospitalContext, Depends(require_doctor_hospital_context)],
    service: Annotated[DocumentsService, Depends(get_documents_service)],
    correlation_id: Annotated[str, Depends(get_correlation_id)],
) -> InvestigationRequestItem:
    """Create a laboratory or imaging investigation request for an entitled patient."""
    return service.create_investigation(
        context=context,
        payload=payload,
        correlation_id=correlation_id,
    )


@router.get("/me/investigations/{investigation_id}", response_model=InvestigationRequestItem)
def get_my_investigation_detail(
    investigation_id: int,
    context: Annotated[HospitalContext, Depends(require_doctor_hospital_context)],
    service: Annotated[DocumentsService, Depends(get_documents_service)],
    source_ip: Annotated[str, Depends(get_source_ip)],
) -> InvestigationRequestItem:
    """Retrieve full details and linked report for an investigation request."""
    return service.get_investigation_detail(
        context=context,
        investigation_id=investigation_id,
        source_ip=source_ip,
    )


@router.patch("/me/investigations/{investigation_id}", response_model=InvestigationRequestItem)
def update_my_investigation(
    investigation_id: int,
    payload: InvestigationRequestUpdateRequest,
    context: Annotated[HospitalContext, Depends(require_doctor_hospital_context)],
    service: Annotated[DocumentsService, Depends(get_documents_service)],
    correlation_id: Annotated[str, Depends(get_correlation_id)],
) -> InvestigationRequestItem:
    """Update investigation status, findings summary, clinical interpretation, or links."""
    return service.update_investigation(
        context=context,
        investigation_id=investigation_id,
        payload=payload,
        correlation_id=correlation_id,
    )


@router.get(
    "/me/patients/{patient_id}/investigations",
    response_model=PatientInvestigationHistoryResponse,
)
def list_patient_investigations(
    patient_id: int,
    context: Annotated[HospitalContext, Depends(require_doctor_hospital_context)],
    service: Annotated[DocumentsService, Depends(get_documents_service)],
    source_ip: Annotated[str, Depends(get_source_ip)],
) -> PatientInvestigationHistoryResponse:
    """List investigation history and medical documents for an entitled patient."""
    return service.list_patient_history(
        context=context,
        patient_id=patient_id,
        source_ip=source_ip,
    )


@router.post(
    "/me/reports/upload",
    response_model=MedicalDocumentItem,
    status_code=status.HTTP_201_CREATED,
)
async def upload_medical_report(
    context: Annotated[HospitalContext, Depends(require_doctor_hospital_context)],
    service: Annotated[DocumentsService, Depends(get_documents_service)],
    correlation_id: Annotated[str, Depends(get_correlation_id)],
    patient_id: Annotated[int, Form(ge=1)],
    file: Annotated[UploadFile, File(...)],
    document_type: Annotated[MedicalDocumentType, Form()] = "LabReport",
    consultation_id: Annotated[int | None, Form(ge=1)] = None,
    investigation_id: Annotated[int | None, Form(ge=1)] = None,
) -> MedicalDocumentItem:
    """Upload a validated medical report and optionally link it to an investigation/consultation."""
    raw = await file.read()
    return service.upload_medical_report(
        context=context,
        patient_id=patient_id,
        document_type=document_type,
        consultation_id=consultation_id,
        investigation_id=investigation_id,
        filename=file.filename,
        content_type=file.content_type,
        data=raw,
        correlation_id=correlation_id,
    )


@router.get("/me/reports/{document_id}/download")
def download_medical_report(
    document_id: int,
    context: Annotated[HospitalContext, Depends(require_doctor_hospital_context)],
    service: Annotated[DocumentsService, Depends(get_documents_service)],
    source_ip: Annotated[str, Depends(get_source_ip)],
) -> Response:
    """Download an authorized medical report with strict content-type headers."""
    doc, data = service.download_medical_report(
        context=context,
        document_id=document_id,
        source_ip=source_ip,
    )
    return Response(
        content=data,
        media_type=doc.content_type,
        headers={
            "Content-Disposition": f'attachment; filename="{doc.original_file_name}"',
            "X-Content-Type-Options": "nosniff",
        },
    )


def _to_credential_item(row: DoctorCredentialDocument) -> DoctorCredentialDocumentItem:
    return DoctorCredentialDocumentItem(
        credential_document_id=int(row.credential_document_id),
        doctor_id=int(row.doctor_id),
        hospital_id=int(row.hospital_id),
        document_category=row.document_category,  # type: ignore[arg-type]
        title=row.title,
        original_file_name=row.original_file_name,
        content_type=row.content_type,
        verification_status=row.verification_status,  # type: ignore[arg-type]
        uploaded_at=row.uploaded_at,
        reviewed_at=row.reviewed_at,
        reviewed_by_user_id=(
            int(row.reviewed_by_user_id) if row.reviewed_by_user_id is not None else None
        ),
        reviewer_notes=row.reviewer_notes,
    )


@router.get("/me/credentials", response_model=DoctorCredentialDocumentListResponse)
def list_my_credential_documents(
    context: Annotated[HospitalContext, Depends(require_doctor_hospital_context)],
    db: Annotated[Session, Depends(get_db_session)],
) -> DoctorCredentialDocumentListResponse:
    """List qualification and medical registration documents for the authenticated doctor."""
    if context.effective_role != RoleName.DOCTOR or context.doctor_id is None:
        raise AuthorizationError("Authenticated doctor hospital context is required.")
    rows = (
        db.execute(
            select(DoctorCredentialDocument)
            .where(
                DoctorCredentialDocument.hospital_id == context.hospital_id,
                DoctorCredentialDocument.doctor_id == context.doctor_id,
            )
            .order_by(DoctorCredentialDocument.uploaded_at.desc())
        )
        .scalars()
        .all()
    )
    items = [_to_credential_item(r) for r in rows]
    return DoctorCredentialDocumentListResponse(items=items, total=len(items))


@router.post(
    "/me/credentials",
    response_model=DoctorCredentialDocumentItem,
    status_code=status.HTTP_201_CREATED,
)
async def upload_my_credential_document(
    context: Annotated[HospitalContext, Depends(require_doctor_hospital_context)],
    db: Annotated[Session, Depends(get_db_session)],
    document_category: Annotated[CredentialDocumentCategory, Form()],
    title: Annotated[str, Form(min_length=2, max_length=160)],
    file: Annotated[UploadFile, File()],
) -> DoctorCredentialDocumentItem:
    """Upload a protected qualification or medical registration document (Pending review)."""
    if context.effective_role != RoleName.DOCTOR or context.doctor_id is None:
        raise AuthorizationError("Authenticated doctor hospital context is required.")
    raw = await file.read()
    validated = validate_medical_upload(
        filename=file.filename,
        content_type=file.content_type,
        data=raw,
    )
    storage = DocumentStorageService()
    blob_key = storage.save_document(
        hospital_id=context.hospital_id,
        patient_id=context.doctor_id,
        upload=validated,
    )
    doc = DoctorCredentialDocument(
        doctor_id=context.doctor_id,
        hospital_id=context.hospital_id,
        document_category=document_category,
        title=title.strip(),
        original_file_name=validated.safe_filename,
        blob_object_key=blob_key,
        content_type=validated.content_type,
        verification_status="Pending",
    )
    db.add(doc)
    db.flush()
    db.add(
        AuditEvent(
            actor_user_id=context.user_id,
            event_type="DoctorCredentialDocumentUploaded",
            entity_name="DoctorCredentialDocument",
            entity_id=str(doc.credential_document_id),
            event_summary=(
                f"Doctor uploaded {document_category} credential document '{doc.title}'."
            )[:500],
            hospital_id=context.hospital_id,
        )
    )
    db.commit()
    db.refresh(doc)
    return _to_credential_item(doc)


@router.get("/me/credentials/{credential_document_id}/download")
def download_my_credential_document(
    credential_document_id: int,
    context: Annotated[HospitalContext, Depends(require_doctor_hospital_context)],
    db: Annotated[Session, Depends(get_db_session)],
) -> Response:
    """Download an owned doctor credential document."""
    if context.effective_role != RoleName.DOCTOR or context.doctor_id is None:
        raise AuthorizationError("Authenticated doctor hospital context is required.")
    doc = db.execute(
        select(DoctorCredentialDocument).where(
            DoctorCredentialDocument.credential_document_id == credential_document_id,
            DoctorCredentialDocument.hospital_id == context.hospital_id,
            DoctorCredentialDocument.doctor_id == context.doctor_id,
        )
    ).scalar_one_or_none()
    if doc is None:
        raise NotFoundError("Credential document was not found.")
    data = DocumentStorageService().load_document(blob_object_key=doc.blob_object_key)
    return Response(
        content=data,
        media_type=doc.content_type,
        headers={
            "Content-Disposition": f'attachment; filename="{doc.original_file_name}"',
            "X-Content-Type-Options": "nosniff",
        },
    )


@router.delete(
    "/me/credentials/{credential_document_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
def delete_my_credential_document(
    credential_document_id: int,
    context: Annotated[HospitalContext, Depends(require_doctor_hospital_context)],
    db: Annotated[Session, Depends(get_db_session)],
) -> Response:
    """Delete an unverified (Pending or Rejected) credential document; protect Verified ones."""
    if context.effective_role != RoleName.DOCTOR or context.doctor_id is None:
        raise AuthorizationError("Authenticated doctor hospital context is required.")
    doc = db.execute(
        select(DoctorCredentialDocument).where(
            DoctorCredentialDocument.credential_document_id == credential_document_id,
            DoctorCredentialDocument.hospital_id == context.hospital_id,
            DoctorCredentialDocument.doctor_id == context.doctor_id,
        )
    ).scalar_one_or_none()
    if doc is None:
        raise NotFoundError("Credential document was not found.")
    if doc.verification_status == "Verified":
        raise ConflictError(
            "Verified credential documents are protected and cannot be deleted by the doctor."
        )
    db.delete(doc)
    db.add(
        AuditEvent(
            actor_user_id=context.user_id,
            event_type="DoctorCredentialDocumentDeleted",
            entity_name="DoctorCredentialDocument",
            entity_id=str(credential_document_id),
            event_summary=(
                f"Doctor removed {doc.verification_status} credential "
                f"#{credential_document_id}."
            ),
            hospital_id=context.hospital_id,
        )
    )
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/admin/credentials", response_model=AdminCredentialDocumentListResponse)
def list_hospital_doctor_credentials(
    context: Annotated[HospitalContext, Depends(require_hospital_admin_context)],
    db: Annotated[Session, Depends(get_db_session)],
    verification_status: Annotated[CredentialVerificationStatus | None, Query()] = None,
    doctor_id: Annotated[int | None, Query(ge=1)] = None,
) -> AdminCredentialDocumentListResponse:
    """List doctor credential documents in the active hospital for HospitalAdmin review."""
    stmt = (
        select(DoctorCredentialDocument, Doctor)
        .join(Doctor, Doctor.doctor_id == DoctorCredentialDocument.doctor_id)
        .where(DoctorCredentialDocument.hospital_id == context.hospital_id)
        .order_by(DoctorCredentialDocument.uploaded_at.desc())
    )
    if verification_status is not None:
        stmt = stmt.where(DoctorCredentialDocument.verification_status == verification_status)
    if doctor_id is not None:
        stmt = stmt.where(DoctorCredentialDocument.doctor_id == doctor_id)

    rows = db.execute(stmt).all()
    items = [
        AdminCredentialDocumentItem(
            **_to_credential_item(doc).model_dump(),
            doctor_name=f"Dr. {doctor.first_name} {doctor.last_name}".strip(),
            professional_registration_no=doctor.professional_registration_no,
        )
        for doc, doctor in rows
    ]
    pending_count = sum(1 for item in items if item.verification_status == "Pending")
    return AdminCredentialDocumentListResponse(
        items=items,
        total=len(items),
        pending_count=pending_count,
    )


@router.get("/admin/credentials/{credential_document_id}/download")
def download_hospital_doctor_credential(
    credential_document_id: int,
    context: Annotated[HospitalContext, Depends(require_hospital_admin_context)],
    db: Annotated[Session, Depends(get_db_session)],
) -> Response:
    """Download a doctor credential document scoped to the HospitalAdmin's active hospital."""
    doc = db.execute(
        select(DoctorCredentialDocument).where(
            DoctorCredentialDocument.credential_document_id == credential_document_id,
            DoctorCredentialDocument.hospital_id == context.hospital_id,
        )
    ).scalar_one_or_none()
    if doc is None:
        raise NotFoundError("Credential document was not found in the active hospital.")
    data = DocumentStorageService().load_document(blob_object_key=doc.blob_object_key)
    return Response(
        content=data,
        media_type=doc.content_type,
        headers={
            "Content-Disposition": f'attachment; filename="{doc.original_file_name}"',
            "X-Content-Type-Options": "nosniff",
        },
    )


@router.patch(
    "/admin/credentials/{credential_document_id}/review",
    response_model=AdminCredentialDocumentItem,
)
def review_hospital_doctor_credential(
    credential_document_id: int,
    payload: AdminCredentialReviewRequest,
    context: Annotated[HospitalContext, Depends(require_hospital_admin_context)],
    db: Annotated[Session, Depends(get_db_session)],
) -> AdminCredentialDocumentItem:
    """Approve (Verified) or reject (Rejected) a pending doctor credential document."""
    row = db.execute(
        select(DoctorCredentialDocument, Doctor)
        .join(Doctor, Doctor.doctor_id == DoctorCredentialDocument.doctor_id)
        .where(
            DoctorCredentialDocument.credential_document_id == credential_document_id,
            DoctorCredentialDocument.hospital_id == context.hospital_id,
        )
        .with_for_update()
    ).one_or_none()
    if row is None:
        raise NotFoundError("Credential document was not found in the active hospital.")

    doc, doctor = row
    if int(doctor.user_id) == int(context.user_id):
        raise AuthorizationError("Doctors cannot review or approve their own credentials.")
    if doc.verification_status == "Verified":
        raise ConflictError(
            "This credential document is already Verified and cannot be silently altered."
        )
    notes = (payload.reviewer_notes or "").strip() or None
    if payload.decision == "Rejected" and not notes:
        raise DomainValidationError(
            "Provide reviewer comments explaining why the credential document was rejected."
        )

    now_utc = datetime.now(UTC).replace(tzinfo=None)
    doc.verification_status = payload.decision
    doc.reviewed_at = now_utc
    doc.reviewed_by_user_id = context.user_id
    doc.reviewer_notes = notes

    db.add(
        AuditEvent(
            actor_user_id=context.user_id,
            event_type=f"DoctorCredentialDocument{payload.decision}",
            entity_name="DoctorCredentialDocument",
            entity_id=str(doc.credential_document_id),
            event_summary=(
                f"HospitalAdmin marked credential #{doc.credential_document_id} "
                f"('{doc.title}') as {payload.decision}."
                + (f" Notes: {notes[:200]}" if notes else "")
            )[:500],
            hospital_id=context.hospital_id,
        )
    )
    db.commit()
    db.refresh(doc)
    return AdminCredentialDocumentItem(
        **_to_credential_item(doc).model_dump(),
        doctor_name=f"Dr. {doctor.first_name} {doctor.last_name}".strip(),
        professional_registration_no=doctor.professional_registration_no,
    )
