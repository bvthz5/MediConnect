"""Pydantic v2 request and response schemas for Doctor Electronic Prescriptions."""

from datetime import date, datetime, time
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator


class PrescriptionItemInput(BaseModel):
    """Validated medicine line item when issuing or amending a prescription."""

    model_config = ConfigDict(extra="forbid")

    medication_name: str = Field(min_length=1, max_length=200)
    dosage: str = Field(min_length=1, max_length=100)
    frequency: str = Field(min_length=1, max_length=100)
    duration: str | None = Field(default=None, max_length=100)
    instructions: str | None = Field(default=None, max_length=500)

    @field_validator("medication_name", "dosage", "frequency")
    @classmethod
    def require_non_empty_text(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Field cannot be blank or whitespace.")
        return cleaned

    @field_validator("duration", "instructions")
    @classmethod
    def normalize_optional_text(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        return cleaned or None


class DoctorPrescriptionCreateRequest(BaseModel):
    """Payload to issue a new electronic prescription for a doctor-owned consultation."""

    model_config = ConfigDict(extra="forbid")

    consultation_id: int = Field(gt=0)
    items: list[PrescriptionItemInput] = Field(min_length=1, max_length=50)
    safety_acknowledgement: str | None = Field(default=None, max_length=500)


class DoctorPrescriptionAmendRequest(BaseModel):
    """Payload to formally amend an Issued prescription by issuing a superseding record."""

    model_config = ConfigDict(extra="forbid")

    items: list[PrescriptionItemInput] = Field(min_length=1, max_length=50)
    amendment_reason: str | None = Field(default=None, max_length=300)
    safety_acknowledgement: str | None = Field(default=None, max_length=500)

    @field_validator("amendment_reason")
    @classmethod
    def normalize_reason(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        return cleaned or None


class DoctorPrescriptionWithdrawRequest(BaseModel):
    """Optional audit reason payload when withdrawing an Issued prescription."""

    model_config = ConfigDict(extra="forbid")

    withdrawal_reason: str | None = Field(default=None, max_length=300)

    @field_validator("withdrawal_reason")
    @classmethod
    def normalize_reason(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        return cleaned or None


class DoctorPrescriptionItemResponse(BaseModel):
    """Ordered medication line item belonging to an issued or amended prescription."""

    prescription_item_id: int
    medication_name: str
    dosage: str
    frequency: str
    duration: str | None = None
    instructions: str | None = None
    display_order: int


class EligiblePrescriptionConsultationItem(BaseModel):
    """Doctor-owned Open or Completed consultation eligible for e-prescribing."""

    consultation_id: int
    appointment_id: int
    patient_id: int
    patient_name: str
    medical_record_number: str | None = None
    date_of_birth: date | None = None
    slot_date: date
    start_time: time
    end_time: time
    appointment_mode: str
    consultation_status: str
    started_at: datetime
    completed_at: datetime | None = None
    existing_prescription_count: int = 0


class DoctorPrescriptionAmendmentLink(BaseModel):
    """Summary reference in a prescription amendment chain."""

    prescription_id: int
    prescription_number: str
    prescription_status: str
    prescribed_at: datetime
    supersedes_prescription_id: int | None = None


class DoctorPrescriptionSummary(BaseModel):
    """Hospital-scoped e-prescription header + ordered medicines (no PII or PdfBlobKey)."""

    prescription_id: int
    prescription_number: str
    consultation_id: int
    consultation_status: str
    consultation_started_at: datetime
    appointment_id: int
    slot_date: date
    start_time: time
    end_time: time
    appointment_mode: str
    patient_id: int
    patient_name: str
    medical_record_number: str | None = None
    date_of_birth: date | None = None
    doctor_id: int
    doctor_name: str
    hospital_id: int
    hospital_name: str
    prescribed_at: datetime
    prescription_status: str
    supersedes_prescription_id: int | None = None
    item_count: int
    items: list[DoctorPrescriptionItemResponse] = Field(default_factory=list)


class DoctorPrescriptionStatusCounts(BaseModel):
    """Status totals across the doctor's prescriptions in the active hospital."""

    issued: int = 0
    amended: int = 0
    withdrawn: int = 0


class DoctorPrescriptionListResponse(BaseModel):
    """Paginated list of doctor-owned prescriptions."""

    items: list[DoctorPrescriptionSummary] = Field(default_factory=list)
    total: int
    page: int
    page_size: int
    total_pages: int
    status_counts: DoctorPrescriptionStatusCounts


class DoctorPrescriptionDetailResponse(DoctorPrescriptionSummary):
    """Read-only prescription detail with amendment chain history."""

    supersedes: DoctorPrescriptionAmendmentLink | None = None
    superseded_by: DoctorPrescriptionAmendmentLink | None = None
    amendment_history: list[DoctorPrescriptionAmendmentLink] = Field(default_factory=list)


class PrescriptionSafetyWarning(BaseModel):
    """Single structured medication safety warning."""

    warning_category: Literal[
        "Allergy",
        "AllergyStatus",
        "AllergyCrossReactivity",
        "DrugInteraction",
        "DuplicateTherapy",
        "DuplicateIngredient",
        "Contraindication",
    ]
    severity: Literal[
        "Mild",
        "Moderate",
        "Major",
        "Severe",
        "LifeThreatening",
        "Contraindicated",
        "Unknown",
    ]
    affected_medications: list[str] = Field(default_factory=list)
    explanation: str
    clinical_source: str
    requires_acknowledgement: bool = False


class PrescriptionSafetyScreenResponse(BaseModel):
    """Structured backend safety screening output with source & completeness metadata."""

    screening_complete: bool
    knowledge_base_status: Literal["CONFIGURED", "UNCONFIGURED"]
    knowledge_base_source: str | None = None
    knowledge_base_version: str | None = None
    screened_at: datetime
    allergy_status: Literal["NotAssessed", "KnownAllergies", "NoKnownAllergies", "Unknown"]
    screening_notice: str | None = None
    warnings: list[PrescriptionSafetyWarning] = Field(default_factory=list)
