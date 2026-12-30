"""Pydantic v2 schemas for Doctor Medical Investigations & Documents."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

InvestigationCategory = Literal["Lab", "Imaging"]
InvestigationPriority = Literal["Routine", "Urgent", "Stat"]
InvestigationStatus = Literal["Requested", "InProgress", "Completed", "Cancelled"]
MedicalDocumentType = Literal["LabReport", "ImagingReport", "ClinicalDocument", "DischargeSummary"]


class MedicalDocumentItem(BaseModel):
    """Metadata of a stored medical document."""

    medical_document_id: int
    hospital_id: int
    patient_id: int
    consultation_id: int | None = None
    uploaded_by_user_id: int
    document_type: str
    original_file_name: str
    content_type: str
    uploaded_at: datetime
    is_released: bool


class InvestigationRequestCreateRequest(BaseModel):
    """Payload to order a new laboratory or imaging investigation for an entitled patient."""

    patient_id: int = Field(ge=1)
    consultation_id: int | None = Field(default=None, ge=1)
    investigation_category: InvestigationCategory
    test_name: str = Field(min_length=2, max_length=160)
    clinical_indication: str | None = Field(default=None, max_length=1000)
    priority: InvestigationPriority = "Routine"


class InvestigationRequestUpdateRequest(BaseModel):
    """Payload to update status, findings, clinical interpretation, or consultation link."""

    investigation_status: InvestigationStatus | None = None
    findings_summary: str | None = Field(default=None, max_length=2000)
    clinical_interpretation: str | None = Field(default=None, max_length=2000)
    consultation_id: int | None = Field(default=None, ge=1)
    medical_document_id: int | None = Field(default=None, ge=1)


class InvestigationRequestItem(BaseModel):
    """Serialized investigation request with patient, consultation, and document context."""

    investigation_request_id: int
    hospital_id: int
    patient_id: int
    patient_name: str
    medical_record_number: str | None = None
    doctor_id: int
    consultation_id: int | None = None
    medical_document_id: int | None = None
    document: MedicalDocumentItem | None = None
    investigation_category: InvestigationCategory
    test_name: str
    clinical_indication: str | None = None
    priority: InvestigationPriority
    investigation_status: InvestigationStatus
    findings_summary: str | None = None
    clinical_interpretation: str | None = None
    requested_at: datetime
    completed_at: datetime | None = None
    updated_at: datetime


class InvestigationRequestListResponse(BaseModel):
    """Paginated investigation requests for the authenticated doctor."""

    items: list[InvestigationRequestItem]
    total: int
    page: int
    page_size: int


class PatientInvestigationHistoryResponse(BaseModel):
    """Patient-scoped investigation history and authorized medical documents."""

    patient_id: int
    patient_name: str
    medical_record_number: str | None = None
    investigations: list[InvestigationRequestItem]
    documents: list[MedicalDocumentItem]


CredentialDocumentCategory = Literal[
    "Qualification",
    "MedicalRegistration",
    "BoardCertificate",
    "Other",
]
CredentialVerificationStatus = Literal["Pending", "Verified", "Rejected"]


class DoctorCredentialDocumentItem(BaseModel):
    """Doctor credential document metadata (never exposes BlobObjectKey)."""

    credential_document_id: int
    doctor_id: int
    hospital_id: int
    document_category: CredentialDocumentCategory
    title: str
    original_file_name: str
    content_type: str
    verification_status: CredentialVerificationStatus
    uploaded_at: datetime
    reviewed_at: datetime | None = None
    reviewed_by_user_id: int | None = None
    reviewer_notes: str | None = None


class DoctorCredentialDocumentListResponse(BaseModel):
    """List of credential documents uploaded by the authenticated doctor."""

    items: list[DoctorCredentialDocumentItem] = Field(default_factory=list)
    total: int


class AdminCredentialDocumentItem(DoctorCredentialDocumentItem):
    """HospitalAdmin view of a doctor's submitted credential document."""

    doctor_name: str
    professional_registration_no: str


class AdminCredentialDocumentListResponse(BaseModel):
    """Hospital-scoped list of doctor credential documents for admin review."""

    items: list[AdminCredentialDocumentItem] = Field(default_factory=list)
    total: int
    pending_count: int = 0


class AdminCredentialReviewRequest(BaseModel):
    """HospitalAdmin approval or rejection decision for a doctor credential document."""

    model_config = ConfigDict(extra="forbid")

    decision: Literal["Verified", "Rejected"]
    reviewer_notes: str | None = Field(default=None, max_length=500)
