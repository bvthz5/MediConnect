"""Pydantic v2 request and response schemas for the Doctor self-service module."""

from datetime import date, datetime, time

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

MAX_PROFILE_SUMMARY_LENGTH = 1000
MAX_QUALIFICATIONS_LENGTH = 500
MAX_LANGUAGES_LENGTH = 300


class DoctorDepartmentRef(BaseModel):
    """Hospital department assigned to the authenticated doctor."""

    department_id: int
    department_name: str
    is_active: bool


class DoctorSpecializationRef(BaseModel):
    """Clinical specialization assigned to the authenticated doctor."""

    specialization_id: int
    specialization_name: str
    source_type: str
    is_active: bool


class DoctorProfileResponse(BaseModel):
    """Authenticated doctor profile scoped to the active hospital context."""

    doctor_id: int
    user_id: int
    first_name: str
    last_name: str
    full_name: str
    email: str | None = None
    professional_registration_no: str
    profile_summary: str | None = None
    qualifications: str | None = None
    experience_years: int | None = None
    languages_spoken: str | None = None
    has_profile_photo: bool = False
    account_status: str
    doctor_status: str
    hospital_doctor_status: str
    is_online_enabled: bool
    hospital_id: int
    hospital_code: str
    hospital_name: str
    joined_at: datetime
    activated_at: datetime | None = None
    departments: list[DoctorDepartmentRef] = Field(default_factory=list)
    specializations: list[DoctorSpecializationRef] = Field(default_factory=list)


class DoctorProfileUpdateRequest(BaseModel):
    """Permitted self-service update fields for an authenticated doctor."""

    model_config = ConfigDict(extra="forbid")

    profile_summary: str | None = Field(default=None, max_length=MAX_PROFILE_SUMMARY_LENGTH)
    qualifications: str | None = Field(default=None, max_length=MAX_QUALIFICATIONS_LENGTH)
    experience_years: int | None = Field(default=None, ge=0, le=80)
    languages_spoken: str | None = Field(default=None, max_length=MAX_LANGUAGES_LENGTH)

    @field_validator("profile_summary")
    @classmethod
    def normalize_profile_summary(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        if not cleaned:
            return None
        if len(cleaned) > MAX_PROFILE_SUMMARY_LENGTH:
            raise ValueError(
                f"Clinical summary must be {MAX_PROFILE_SUMMARY_LENGTH} characters or fewer."
            )
        return cleaned

    @field_validator("qualifications")
    @classmethod
    def normalize_qualifications(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        return cleaned or None

    @field_validator("languages_spoken")
    @classmethod
    def normalize_languages_spoken(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        return cleaned or None

    @model_validator(mode="after")
    def require_at_least_one_field(self) -> "DoctorProfileUpdateRequest":
        permitted = {
            "profile_summary",
            "qualifications",
            "experience_years",
            "languages_spoken",
        }
        if not (self.model_fields_set & permitted):
            raise ValueError("Provide at least one permitted profile field to update.")
        return self


class DoctorLoginActivityItem(BaseModel):
    """Real audit-backed authentication/security activity item for the doctor."""

    audit_event_id: int
    event_type: str
    event_summary: str
    occurred_at: datetime
    hospital_id: int | None = None


class DoctorLoginActivityResponse(BaseModel):
    """Recent authentication and security events for the authenticated doctor."""

    items: list[DoctorLoginActivityItem] = Field(default_factory=list)
    total: int


class DoctorEntitledPatientSummary(BaseModel):
    """Hospital-scoped patient summary for doctors with an active care relationship."""

    patient_id: int
    first_name: str
    last_name: str
    full_name: str
    medical_record_number: str | None = None
    date_of_birth: date | None = None
    is_active: bool
    enrolled_at: datetime
    appointment_count: int = 0
    upcoming_appointments_count: int = 0
    last_visit_at: datetime | None = None


class DoctorEntitledPatientListResponse(BaseModel):
    """Paginated list of patients entitled to the authenticated doctor."""

    items: list[DoctorEntitledPatientSummary] = Field(default_factory=list)
    total: int
    page: int
    page_size: int
    total_pages: int


class DoctorPatientAppointmentItem(BaseModel):
    """Doctor-patient appointment record inside the patient chart."""

    appointment_id: int
    slot_id: int
    slot_date: date
    start_time: time
    end_time: time
    start_at: datetime
    end_at: datetime
    appointment_mode: str
    appointment_status: str
    is_upcoming: bool


class DoctorPatientConsultationNoteItem(BaseModel):
    """Immutable versioned clinical note linked to a consultation."""

    note_id: int
    version_no: int
    author_doctor_id: int
    author_doctor_name: str
    note_text: str
    created_at: datetime


class DoctorPatientConsultationItem(BaseModel):
    """Hospital-scoped consultation encounter with versioned clinical notes."""

    consultation_id: int
    appointment_id: int
    doctor_id: int
    doctor_name: str
    consultation_status: str
    started_at: datetime
    completed_at: datetime | None = None
    notes: list[DoctorPatientConsultationNoteItem] = Field(default_factory=list)


class DoctorPatientPrescriptionItemDetail(BaseModel):
    """Individual medication line item inside a prescription."""

    prescription_item_id: int
    medication_name: str
    dosage: str
    frequency: str
    duration: str | None = None
    instructions: str | None = None
    display_order: int


class DoctorPatientPrescriptionItem(BaseModel):
    """Electronic prescription header and medications (omits Blob storage keys)."""

    prescription_id: int
    prescription_number: str
    consultation_id: int
    doctor_id: int
    doctor_name: str
    prescription_status: str
    prescribed_at: datetime
    supersedes_prescription_id: int | None = None
    items: list[DoctorPatientPrescriptionItemDetail] = Field(default_factory=list)


class DoctorPatientDocumentItem(BaseModel):
    """Released medical document metadata (never exposes BlobObjectKey)."""

    medical_document_id: int
    consultation_id: int | None = None
    document_type: str
    original_file_name: str
    content_type: str
    uploaded_at: datetime
    is_released: bool


class DoctorEntitledPatientDetailResponse(DoctorEntitledPatientSummary):
    """Audited clinical chart for an entitled patient in the active hospital."""

    hospital_id: int
    hospital_name: str
    appointments: list[DoctorPatientAppointmentItem] = Field(default_factory=list)
    consultations: list[DoctorPatientConsultationItem] = Field(default_factory=list)
    prescriptions: list[DoctorPatientPrescriptionItem] = Field(default_factory=list)
    released_documents: list[DoctorPatientDocumentItem] = Field(default_factory=list)
    clinical_schema_notes: str
