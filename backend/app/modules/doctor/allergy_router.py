"""Doctor-scoped Patient Allergy Management routes (/api/v1/doctors/me/patients/{id}/allergies)."""

from datetime import UTC, datetime
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, status
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy import select, true
from sqlalchemy.orm import Session

from app.core.exceptions import AuthorizationError, ConflictError, NotFoundError
from app.database.session import get_db_session
from app.modules.appointment.models import Appointment
from app.modules.audit.models import AuditEvent, PatientRecordAccessLog
from app.modules.consultation.models import Consultation
from app.modules.hospital.context import HospitalContext
from app.modules.hospital.dependencies import require_doctor_hospital_context
from app.modules.patient.dependencies import get_source_ip
from app.modules.patient.models import Patient, PatientAllergy, PatientAllergyAssessment
from app.shared.constants.roles import RoleName

allergy_router = APIRouter()

AllergyAssessmentStatus = Literal[
    "NotAssessed",
    "KnownAllergies",
    "NoKnownAllergies",
    "Unknown",
]
AllergyCategory = Literal["Medication", "Food", "Environmental", "Biologic", "Other"]
AllergySeverity = Literal["Mild", "Moderate", "Severe", "LifeThreatening", "Unknown"]
AllergyVerificationStatus = Literal["Unconfirmed", "Confirmed", "Refuted"]


class PatientAllergyCreateRequest(BaseModel):
    """Create a new patient allergy record."""

    model_config = ConfigDict(extra="forbid")

    allergen_name: str = Field(min_length=1, max_length=200)
    normalized_allergen_code: str | None = Field(default=None, max_length=100)
    allergy_category: AllergyCategory = "Medication"
    reaction: str | None = Field(default=None, max_length=300)
    severity: AllergySeverity = "Moderate"
    verification_status: AllergyVerificationStatus = "Confirmed"
    clinical_notes: str | None = Field(default=None, max_length=1000)

    @field_validator("allergen_name")
    @classmethod
    def require_allergen_name(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("allergen_name cannot be blank.")
        return cleaned


class PatientAllergyUpdateRequest(BaseModel):
    """Update an existing patient allergy record."""

    model_config = ConfigDict(extra="forbid")

    allergen_name: str | None = Field(default=None, min_length=1, max_length=200)
    normalized_allergen_code: str | None = Field(default=None, max_length=100)
    allergy_category: AllergyCategory | None = None
    reaction: str | None = Field(default=None, max_length=300)
    severity: AllergySeverity | None = None
    verification_status: AllergyVerificationStatus | None = None
    clinical_notes: str | None = Field(default=None, max_length=1000)
    is_active: bool | None = None


class PatientAllergyStatusUpdateRequest(BaseModel):
    """Explicitly record patient allergy assessment status."""

    model_config = ConfigDict(extra="forbid")

    allergy_status: Literal["NotAssessed", "NoKnownAllergies", "Unknown"]
    clinical_notes: str | None = Field(default=None, max_length=500)


class PatientAllergyItem(BaseModel):
    """Serialized patient allergy record."""

    allergy_id: int
    patient_id: int
    hospital_id: int
    allergen_name: str
    normalized_allergen_code: str | None = None
    allergy_category: AllergyCategory
    reaction: str | None = None
    severity: AllergySeverity
    verification_status: AllergyVerificationStatus
    clinical_notes: str | None = None
    recorded_at: datetime
    created_by_doctor_id: int
    updated_at: datetime
    is_active: bool


class PatientAllergySummaryResponse(BaseModel):
    """Full hospital-scoped allergy status + active/historical allergy records."""

    patient_id: int
    hospital_id: int
    allergy_status: AllergyAssessmentStatus
    assessment_notes: str | None = None
    assessed_at: datetime | None = None
    items: list[PatientAllergyItem] = Field(default_factory=list)


def _ensure_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=UTC)
    return dt.astimezone(UTC)


def _verify_doctor_patient_entitlement(
    db: Session,
    *,
    hospital_id: int,
    doctor_id: int,
    patient_id: int,
) -> Patient:
    patient = db.execute(
        select(Patient).where(Patient.patient_id == patient_id)
    ).scalar_one_or_none()
    if patient is None:
        raise NotFoundError(f"Patient #{patient_id} was not found.")

    has_appt = db.execute(
        select(Appointment.appointment_id).where(
            Appointment.hospital_id == hospital_id,
            Appointment.doctor_id == doctor_id,
            Appointment.patient_id == patient_id,
            Appointment.appointment_status.in_(("Booked", "Completed", "NoShow")),
        )
    ).first()
    has_consult = db.execute(
        select(Consultation.consultation_id).where(
            Consultation.hospital_id == hospital_id,
            Consultation.doctor_id == doctor_id,
            Consultation.patient_id == patient_id,
        )
    ).first()
    if has_appt is None and has_consult is None:
        raise AuthorizationError(
            "You do not have an active care relationship with this patient."
        )
    return patient


def _to_allergy_item(row: PatientAllergy) -> PatientAllergyItem:
    return PatientAllergyItem(
        allergy_id=int(row.allergy_id),
        patient_id=int(row.patient_id),
        hospital_id=int(row.hospital_id),
        allergen_name=row.allergen_name,
        normalized_allergen_code=row.normalized_allergen_code,
        allergy_category=row.allergy_category,  # type: ignore[arg-type]
        reaction=row.reaction,
        severity=row.severity,  # type: ignore[arg-type]
        verification_status=row.verification_status,  # type: ignore[arg-type]
        clinical_notes=row.clinical_notes,
        recorded_at=_ensure_utc(row.recorded_at),
        created_by_doctor_id=int(row.created_by_doctor_id),
        updated_at=_ensure_utc(row.updated_at),
        is_active=bool(row.is_active),
    )


def _build_allergy_summary(
    db: Session,
    *,
    hospital_id: int,
    patient_id: int,
) -> PatientAllergySummaryResponse:
    assessment = db.execute(
        select(PatientAllergyAssessment).where(
            PatientAllergyAssessment.hospital_id == hospital_id,
            PatientAllergyAssessment.patient_id == patient_id,
        )
    ).scalar_one_or_none()
    rows = (
        db.execute(
            select(PatientAllergy)
            .where(
                PatientAllergy.hospital_id == hospital_id,
                PatientAllergy.patient_id == patient_id,
            )
            .order_by(PatientAllergy.recorded_at.desc())
        )
        .scalars()
        .all()
    )
    status_val: AllergyAssessmentStatus = (
        assessment.allergy_status  # type: ignore[assignment]
        if assessment is not None
        else "NotAssessed"
    )
    return PatientAllergySummaryResponse(
        patient_id=patient_id,
        hospital_id=hospital_id,
        allergy_status=status_val,
        assessment_notes=assessment.clinical_notes if assessment else None,
        assessed_at=(
            _ensure_utc(assessment.assessed_at)
            if assessment and assessment.assessed_at
            else None
        ),
        items=[_to_allergy_item(r) for r in rows],
    )


@allergy_router.get(
    "/me/patients/{patient_id}/allergies",
    response_model=PatientAllergySummaryResponse,
)
def get_patient_allergies(
    patient_id: int,
    context: Annotated[HospitalContext, Depends(require_doctor_hospital_context)],
    db: Annotated[Session, Depends(get_db_session)],
    source_ip: Annotated[str, Depends(get_source_ip)],
) -> PatientAllergySummaryResponse:
    """Return hospital-scoped allergy assessment status and allergy history."""
    if context.effective_role != RoleName.DOCTOR or context.doctor_id is None:
        raise AuthorizationError("Authenticated doctor hospital context is required.")
    _verify_doctor_patient_entitlement(
        db,
        hospital_id=context.hospital_id,
        doctor_id=context.doctor_id,
        patient_id=patient_id,
    )
    db.add(
        PatientRecordAccessLog(
            patient_id=patient_id,
            actor_user_id=context.user_id,
            actor_role=RoleName.DOCTOR.value,
            resource_type="PatientAllergy",
            resource_id=str(patient_id),
            access_action="View",
            source_ip_address=source_ip,
            hospital_id=context.hospital_id,
        )
    )
    db.commit()
    return _build_allergy_summary(db, hospital_id=context.hospital_id, patient_id=patient_id)


@allergy_router.put(
    "/me/patients/{patient_id}/allergies/status",
    response_model=PatientAllergySummaryResponse,
)
def update_patient_allergy_status(
    patient_id: int,
    payload: PatientAllergyStatusUpdateRequest,
    context: Annotated[HospitalContext, Depends(require_doctor_hospital_context)],
    db: Annotated[Session, Depends(get_db_session)],
) -> PatientAllergySummaryResponse:
    """Explicitly confirm NoKnownAllergies, Unknown, or NotAssessed status."""
    if context.effective_role != RoleName.DOCTOR or context.doctor_id is None:
        raise AuthorizationError("Authenticated doctor hospital context is required.")
    _verify_doctor_patient_entitlement(
        db,
        hospital_id=context.hospital_id,
        doctor_id=context.doctor_id,
        patient_id=patient_id,
    )
    if payload.allergy_status == "NoKnownAllergies":
        active_known = db.execute(
            select(PatientAllergy.allergy_id).where(
                PatientAllergy.hospital_id == context.hospital_id,
                PatientAllergy.patient_id == patient_id,
                PatientAllergy.is_active == true(),
                PatientAllergy.verification_status != "Refuted",
            )
        ).first()
        if active_known is not None:
            raise ConflictError(
                "Cannot mark No Known Allergies while active unrefuted allergy records exist."
            )

    now_naive = datetime.now(UTC).replace(tzinfo=None)
    assessment = db.execute(
        select(PatientAllergyAssessment).where(
            PatientAllergyAssessment.hospital_id == context.hospital_id,
            PatientAllergyAssessment.patient_id == patient_id,
        )
    ).scalar_one_or_none()
    if assessment is None:
        assessment = PatientAllergyAssessment(
            patient_id=patient_id,
            hospital_id=context.hospital_id,
            allergy_status=payload.allergy_status,
            clinical_notes=payload.clinical_notes,
            assessed_by_doctor_id=context.doctor_id,
            assessed_at=now_naive,
            updated_at=now_naive,
        )
        db.add(assessment)
    else:
        assessment.allergy_status = payload.allergy_status
        assessment.clinical_notes = payload.clinical_notes
        assessment.assessed_by_doctor_id = context.doctor_id
        assessment.assessed_at = now_naive
        assessment.updated_at = now_naive

    db.add(
        AuditEvent(
            actor_user_id=context.user_id,
            event_type="PatientAllergyStatusUpdated",
            entity_name="PatientAllergyAssessment",
            entity_id=str(patient_id),
            event_summary=(
                f"Doctor set allergy status for patient #{patient_id} to {payload.allergy_status}."
            )[:500],
            hospital_id=context.hospital_id,
        )
    )
    db.commit()
    return _build_allergy_summary(db, hospital_id=context.hospital_id, patient_id=patient_id)


@allergy_router.post(
    "/me/patients/{patient_id}/allergies",
    response_model=PatientAllergyItem,
    status_code=status.HTTP_201_CREATED,
)
def add_patient_allergy(
    patient_id: int,
    payload: PatientAllergyCreateRequest,
    context: Annotated[HospitalContext, Depends(require_doctor_hospital_context)],
    db: Annotated[Session, Depends(get_db_session)],
) -> PatientAllergyItem:
    """Add a patient allergy record and update assessment status to KnownAllergies."""
    if context.effective_role != RoleName.DOCTOR or context.doctor_id is None:
        raise AuthorizationError("Authenticated doctor hospital context is required.")
    _verify_doctor_patient_entitlement(
        db,
        hospital_id=context.hospital_id,
        doctor_id=context.doctor_id,
        patient_id=patient_id,
    )
    now_naive = datetime.now(UTC).replace(tzinfo=None)
    row = PatientAllergy(
        patient_id=patient_id,
        hospital_id=context.hospital_id,
        allergen_name=payload.allergen_name,
        normalized_allergen_code=(
            payload.normalized_allergen_code.strip()
            if payload.normalized_allergen_code
            else None
        ),
        allergy_category=payload.allergy_category,
        reaction=payload.reaction.strip() if payload.reaction else None,
        severity=payload.severity,
        verification_status=payload.verification_status,
        clinical_notes=payload.clinical_notes.strip() if payload.clinical_notes else None,
        recorded_at=now_naive,
        created_by_doctor_id=context.doctor_id,
        updated_at=now_naive,
        is_active=True,
    )
    db.add(row)
    db.flush()

    assessment = db.execute(
        select(PatientAllergyAssessment).where(
            PatientAllergyAssessment.hospital_id == context.hospital_id,
            PatientAllergyAssessment.patient_id == patient_id,
        )
    ).scalar_one_or_none()
    if assessment is None:
        db.add(
            PatientAllergyAssessment(
                patient_id=patient_id,
                hospital_id=context.hospital_id,
                allergy_status="KnownAllergies",
                assessed_by_doctor_id=context.doctor_id,
                assessed_at=now_naive,
                updated_at=now_naive,
            )
        )
    else:
        assessment.allergy_status = "KnownAllergies"
        assessment.assessed_by_doctor_id = context.doctor_id
        assessment.assessed_at = now_naive
        assessment.updated_at = now_naive

    db.add(
        AuditEvent(
            actor_user_id=context.user_id,
            event_type="PatientAllergyRecorded",
            entity_name="PatientAllergy",
            entity_id=str(row.allergy_id),
            event_summary=(
                f"Doctor recorded {row.severity} {row.allergy_category} allergy "
                f"'{row.allergen_name}' for patient #{patient_id}."
            )[:500],
            hospital_id=context.hospital_id,
        )
    )
    db.commit()
    db.refresh(row)
    return _to_allergy_item(row)


@allergy_router.patch(
    "/me/patients/{patient_id}/allergies/{allergy_id}",
    response_model=PatientAllergyItem,
)
def update_patient_allergy(
    patient_id: int,
    allergy_id: int,
    payload: PatientAllergyUpdateRequest,
    context: Annotated[HospitalContext, Depends(require_doctor_hospital_context)],
    db: Annotated[Session, Depends(get_db_session)],
) -> PatientAllergyItem:
    """Update reaction, severity, verification status, notes, or active flag of an allergy."""
    if context.effective_role != RoleName.DOCTOR or context.doctor_id is None:
        raise AuthorizationError("Authenticated doctor hospital context is required.")
    _verify_doctor_patient_entitlement(
        db,
        hospital_id=context.hospital_id,
        doctor_id=context.doctor_id,
        patient_id=patient_id,
    )
    row = db.execute(
        select(PatientAllergy).where(
            PatientAllergy.allergy_id == allergy_id,
            PatientAllergy.patient_id == patient_id,
            PatientAllergy.hospital_id == context.hospital_id,
        )
    ).scalar_one_or_none()
    if row is None:
        raise NotFoundError(f"Allergy #{allergy_id} was not found for patient #{patient_id}.")

    if payload.allergen_name is not None:
        row.allergen_name = payload.allergen_name.strip()
    if payload.normalized_allergen_code is not None:
        row.normalized_allergen_code = payload.normalized_allergen_code.strip() or None
    if payload.allergy_category is not None:
        row.allergy_category = payload.allergy_category
    if payload.reaction is not None:
        row.reaction = payload.reaction.strip() or None
    if payload.severity is not None:
        row.severity = payload.severity
    if payload.verification_status is not None:
        row.verification_status = payload.verification_status
    if payload.clinical_notes is not None:
        row.clinical_notes = payload.clinical_notes.strip() or None
    if payload.is_active is not None:
        row.is_active = payload.is_active
    row.updated_at = datetime.now(UTC).replace(tzinfo=None)

    db.add(
        AuditEvent(
            actor_user_id=context.user_id,
            event_type="PatientAllergyUpdated",
            entity_name="PatientAllergy",
            entity_id=str(row.allergy_id),
            event_summary=(
                f"Doctor updated allergy #{row.allergy_id} ('{row.allergen_name}') "
                f"for patient #{patient_id}."
            )[:500],
            hospital_id=context.hospital_id,
        )
    )
    db.commit()
    db.refresh(row)
    return _to_allergy_item(row)
