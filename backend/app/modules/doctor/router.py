"""Doctor directory and self-service profile route group."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, File, Query, UploadFile, status
from fastapi.responses import Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.dependencies import get_correlation_id
from app.core.exceptions import DomainValidationError, NotFoundError
from app.database.session import get_db_session
from app.modules.audit.models import AuditEvent
from app.modules.doctor.allergy_router import allergy_router
from app.modules.doctor.dependencies import get_doctor_service
from app.modules.doctor.models import Doctor
from app.modules.doctor.schemas import (
    DoctorEntitledPatientDetailResponse,
    DoctorEntitledPatientListResponse,
    DoctorLoginActivityItem,
    DoctorLoginActivityResponse,
    DoctorProfileResponse,
    DoctorProfileUpdateRequest,
)
from app.modules.doctor.service import DoctorService
from app.modules.documents.storage import (
    DocumentStorageService,
    ValidatedUpload,
    sanitize_filename,
)
from app.modules.hospital.context import HospitalContext
from app.modules.hospital.dependencies import require_doctor_hospital_context
from app.modules.patient.dependencies import get_source_ip

router = APIRouter(prefix="/doctors", tags=["Doctors"])

_MAX_PHOTO_BYTES = 2 * 1024 * 1024  # 2 MB
_ALLOWED_PHOTO_TYPES: dict[str, frozenset[str]] = {
    "image/png": frozenset({".png"}),
    "image/jpeg": frozenset({".jpg", ".jpeg"}),
    "image/webp": frozenset({".webp"}),
}
_AUTH_EVENT_PREFIXES = (
    "DoctorLocal",
    "DoctorGoogle",
    "DoctorMfa",
    "DoctorPassword",
    "DoctorLogin",
    "DoctorAuth",
    "Auth",
    "Mfa",
    "Password",
)


def _parse_corr_uuid(raw: str | None) -> uuid.UUID | None:
    if not raw:
        return None
    try:
        return uuid.UUID(raw)
    except ValueError:
        return None


@router.get("/me", response_model=DoctorProfileResponse)
def get_my_doctor_profile(
    context: Annotated[HospitalContext, Depends(require_doctor_hospital_context)],
    service: Annotated[DoctorService, Depends(get_doctor_service)],
) -> DoctorProfileResponse:
    """Return the authenticated doctor's profile within the active hospital context."""
    return service.get_my_profile(context=context)


@router.patch("/me", response_model=DoctorProfileResponse)
def update_my_doctor_profile(
    payload: DoctorProfileUpdateRequest,
    context: Annotated[HospitalContext, Depends(require_doctor_hospital_context)],
    service: Annotated[DoctorService, Depends(get_doctor_service)],
    correlation_id: Annotated[str, Depends(get_correlation_id)],
) -> DoctorProfileResponse:
    """Update permitted profile fields for the authenticated doctor only."""
    return service.update_my_profile(
        context=context,
        payload=payload,
        correlation_id=correlation_id,
    )


@router.post("/me/photo", response_model=DoctorProfileResponse)
async def upload_my_profile_photo(
    file: Annotated[UploadFile, File(...)],
    context: Annotated[HospitalContext, Depends(require_doctor_hospital_context)],
    db: Annotated[Session, Depends(get_db_session)],
    service: Annotated[DoctorService, Depends(get_doctor_service)],
    correlation_id: Annotated[str, Depends(get_correlation_id)],
) -> DoctorProfileResponse:
    """Upload and persist the authenticated doctor's profile photograph via Blob storage."""
    data = await file.read()
    if not data:
        raise DomainValidationError("Uploaded profile photograph cannot be empty.")
    if len(data) > _MAX_PHOTO_BYTES:
        raise DomainValidationError("Profile photograph must be 2 MB or smaller.")

    ct = (file.content_type or "").split(";")[0].strip().lower()
    if ct not in _ALLOWED_PHOTO_TYPES:
        raise DomainValidationError("Profile photograph must be a PNG, JPEG, or WebP image.")

    safe_name = sanitize_filename(file.filename or "avatar.png")
    doctor = db.execute(
        select(Doctor).where(
            Doctor.doctor_id == context.doctor_id,
            Doctor.user_id == context.user_id,
        )
    ).scalar_one_or_none()
    if doctor is None:
        raise NotFoundError("Doctor profile was not found.")

    storage = DocumentStorageService()
    blob_key = storage.save_document(
        hospital_id=context.hospital_id,
        patient_id=int(doctor.doctor_id),
        upload=ValidatedUpload(
            safe_filename=f"doctor_photo_{safe_name}",
            content_type=ct,
            data=data,
        ),
    )
    doctor.profile_photo_blob_key = blob_key
    doctor.profile_photo_content_type = ct
    db.add(
        AuditEvent(
            actor_user_id=context.user_id,
            event_type="DoctorProfilePhotoUpdated",
            entity_name="Doctor",
            entity_id=str(doctor.doctor_id),
            event_summary="Doctor updated profile photograph.",
            correlation_id=_parse_corr_uuid(correlation_id),
            hospital_id=context.hospital_id,
        )
    )
    db.commit()
    return service.get_my_profile(context=context)


@router.get("/me/photo")
def get_my_profile_photo(
    context: Annotated[HospitalContext, Depends(require_doctor_hospital_context)],
    db: Annotated[Session, Depends(get_db_session)],
) -> Response:
    """Download the authenticated doctor's persisted profile photograph."""
    doctor = db.execute(
        select(Doctor).where(
            Doctor.doctor_id == context.doctor_id,
            Doctor.user_id == context.user_id,
        )
    ).scalar_one_or_none()
    if doctor is None or not doctor.profile_photo_blob_key:
        raise NotFoundError("Profile photograph has not been uploaded.")

    data = DocumentStorageService().load_document(blob_object_key=doctor.profile_photo_blob_key)
    return Response(
        content=data,
        media_type=doctor.profile_photo_content_type or "image/png",
        headers={"Cache-Control": "private, max-age=300"},
    )


@router.get("/public/{doctor_id}/photo")
def get_public_doctor_photo(
    doctor_id: int,
    db: Annotated[Session, Depends(get_db_session)],
) -> Response:
    """Serve an active participating doctor's uploaded profile photograph for directory views."""
    doctor = db.execute(
        select(Doctor).where(
            Doctor.doctor_id == doctor_id,
            Doctor.doctor_status == "Active",
        )
    ).scalar_one_or_none()
    if doctor is None or not doctor.profile_photo_blob_key:
        raise NotFoundError("Profile photograph has not been uploaded.")

    data = DocumentStorageService().load_document(blob_object_key=doctor.profile_photo_blob_key)
    return Response(
        content=data,
        media_type=doctor.profile_photo_content_type or "image/png",
        headers={"Cache-Control": "public, max-age=300"},
    )


@router.delete("/me/photo", status_code=status.HTTP_204_NO_CONTENT)
def delete_my_profile_photo(
    context: Annotated[HospitalContext, Depends(require_doctor_hospital_context)],
    db: Annotated[Session, Depends(get_db_session)],
    correlation_id: Annotated[str, Depends(get_correlation_id)],
) -> Response:
    """Remove the authenticated doctor's persisted profile photograph."""
    doctor = db.execute(
        select(Doctor).where(
            Doctor.doctor_id == context.doctor_id,
            Doctor.user_id == context.user_id,
        )
    ).scalar_one_or_none()
    if doctor is None:
        raise NotFoundError("Doctor profile was not found.")

    doctor.profile_photo_blob_key = None
    doctor.profile_photo_content_type = None
    db.add(
        AuditEvent(
            actor_user_id=context.user_id,
            event_type="DoctorProfilePhotoRemoved",
            entity_name="Doctor",
            entity_id=str(doctor.doctor_id),
            event_summary="Doctor removed profile photograph.",
            correlation_id=_parse_corr_uuid(correlation_id),
            hospital_id=context.hospital_id,
        )
    )
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/me/login-activity", response_model=DoctorLoginActivityResponse)
def list_my_login_activity(
    context: Annotated[HospitalContext, Depends(require_doctor_hospital_context)],
    db: Annotated[Session, Depends(get_db_session)],
    limit: Annotated[int, Query(ge=1, le=50)] = 20,
) -> DoctorLoginActivityResponse:
    """Return real audit-backed authentication and security activity for the current doctor."""
    rows = db.execute(
        select(AuditEvent)
        .where(AuditEvent.actor_user_id == context.user_id)
        .order_by(AuditEvent.occurred_at.desc())
        .limit(100)
    ).scalars().all()

    filtered = [
        r
        for r in rows
        if r.event_type.startswith(_AUTH_EVENT_PREFIXES)
        or "login" in r.event_type.lower()
        or "mfa" in r.event_type.lower()
        or "password" in r.event_type.lower()
        or "session" in r.event_type.lower()
    ][:limit]

    items = [
        DoctorLoginActivityItem(
            audit_event_id=int(r.audit_event_id),
            event_type=r.event_type,
            event_summary=r.event_summary,
            occurred_at=r.occurred_at,
            hospital_id=int(r.hospital_id) if r.hospital_id is not None else None,
        )
        for r in filtered
    ]
    return DoctorLoginActivityResponse(items=items, total=len(items))


@router.get("/me/patients", response_model=DoctorEntitledPatientListResponse)
def list_my_entitled_patients(
    context: Annotated[HospitalContext, Depends(require_doctor_hospital_context)],
    service: Annotated[DoctorService, Depends(get_doctor_service)],
    search: Annotated[str | None, Query(max_length=100)] = None,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 20,
) -> DoctorEntitledPatientListResponse:
    """List patients with an authorized care relationship with the authenticated doctor."""
    return service.list_entitled_patients(
        context=context,
        search=search,
        page=page,
        page_size=page_size,
    )


@router.get("/me/patients/{patient_id}", response_model=DoctorEntitledPatientDetailResponse)
def get_my_entitled_patient_detail(
    patient_id: int,
    context: Annotated[HospitalContext, Depends(require_doctor_hospital_context)],
    service: Annotated[DoctorService, Depends(get_doctor_service)],
    source_ip: Annotated[str, Depends(get_source_ip)],
) -> DoctorEntitledPatientDetailResponse:
    """Return audited clinical history for one entitled patient in the active hospital."""
    return service.get_entitled_patient_detail(
        context=context,
        patient_id=patient_id,
        source_ip=source_ip,
    )


router.include_router(allergy_router)
