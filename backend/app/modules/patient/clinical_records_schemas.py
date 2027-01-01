"""Pydantic v2 schemas for Patient Medical Records & Prescriptions (read-only)."""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, Field

from app.shared.utilities.pagination import PaginationMeta


class PatientConsultationNoteSummary(BaseModel):
    """Finalized or amended consultation note visible to the patient."""

    note_id: int
    version_no: int
    note_status: str
    note_text: str
    created_at: datetime


class PatientMedicalRecordItem(BaseModel):
    """Completed consultation summary visible to the patient."""

    consultation_id: int
    appointment_id: int
    hospital_id: int
    hospital_name: str
    doctor_id: int
    doctor_name: str
    doctor_qualifications: str | None = None
    started_at: datetime
    completed_at: datetime | None = None
    notes_count: int = 0
    latest_note_preview: str | None = None


class PatientMedicalRecordDetailResponse(BaseModel):
    """Full patient-visible summary for a completed consultation."""

    consultation_id: int
    appointment_id: int
    hospital_id: int
    hospital_name: str
    doctor_id: int
    doctor_name: str
    doctor_qualifications: str | None = None
    started_at: datetime
    completed_at: datetime | None = None
    notes: list[PatientConsultationNoteSummary] = Field(default_factory=list)


class PatientMedicalRecordListResponse(BaseModel):
    """Paginated list of patient medical records (completed consultations)."""

    items: list[PatientMedicalRecordItem]
    meta: PaginationMeta


class PatientPrescriptionItemDetail(BaseModel):
    """Single medication line in a patient prescription."""

    prescription_item_id: int
    medication_name: str
    dosage: str
    frequency: str
    duration: str | None = None
    instructions: str | None = None
    display_order: int


class PatientPrescriptionSummary(BaseModel):
    """Issued or amended prescription summary visible to the patient."""

    prescription_id: int
    prescription_number: str
    consultation_id: int
    hospital_id: int
    hospital_name: str
    doctor_id: int
    doctor_name: str
    prescribed_at: datetime
    prescription_status: str
    items_count: int = 0
    items: list[PatientPrescriptionItemDetail] = Field(default_factory=list)


class PatientPrescriptionListResponse(BaseModel):
    """Paginated list of issued/amended patient prescriptions."""

    items: list[PatientPrescriptionSummary]
    meta: PaginationMeta
