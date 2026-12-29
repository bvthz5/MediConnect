"""Pydantic v2 request and response schemas for Doctor Consultations & Clinical Notes."""

from datetime import date, datetime, time

from pydantic import BaseModel, ConfigDict, Field, model_validator

MAX_NOTE_SECTION_LENGTH = 3000
MAX_TOTAL_NOTE_LENGTH = 10000


def format_consultation_note_text(
    *,
    symptoms: str | None = None,
    clinical_observations: str | None = None,
    assessment_notes: str | None = None,
    note_text: str | None = None,
) -> str:
    """Format labeled clinical sections into a single immutable NoteText payload."""
    parts: list[str] = []
    cleaned_symptoms = symptoms.strip() if symptoms else ""
    cleaned_obs = clinical_observations.strip() if clinical_observations else ""
    cleaned_assessment = assessment_notes.strip() if assessment_notes else ""
    cleaned_raw = note_text.strip() if note_text else ""

    if cleaned_symptoms:
        parts.append(f"Symptoms:\n{cleaned_symptoms}")
    if cleaned_obs:
        parts.append(f"Clinical Observations:\n{cleaned_obs}")
    if cleaned_assessment:
        parts.append(f"Assessment / Clinical Notes:\n{cleaned_assessment}")

    combined = "\n\n".join(parts) if parts else cleaned_raw

    if len(combined) > MAX_TOTAL_NOTE_LENGTH:
        raise ValueError(
            f"Combined consultation note must be {MAX_TOTAL_NOTE_LENGTH} characters or fewer."
        )
    return combined


def parse_consultation_note_sections(
    note_text: str,
) -> tuple[str | None, str | None, str | None]:
    """Extract labeled Symptoms, Clinical Observations, and Assessment sections if present."""
    labels = {
        "Symptoms:": "symptoms",
        "Clinical Observations:": "clinical_observations",
        "Assessment / Clinical Notes:": "assessment_notes",
    }
    buckets: dict[str, list[str]] = {
        "symptoms": [],
        "clinical_observations": [],
        "assessment_notes": [],
    }
    current_key: str | None = None
    matched_any_label = False

    for line in note_text.splitlines():
        stripped = line.strip()
        if stripped in labels:
            current_key = labels[stripped]
            matched_any_label = True
            continue
        if current_key is not None:
            buckets[current_key].append(line)

    if not matched_any_label:
        return None, None, None

    def _clean(key: str) -> str | None:
        joined = "\n".join(buckets[key]).strip()
        return joined or None

    return (
        _clean("symptoms"),
        _clean("clinical_observations"),
        _clean("assessment_notes"),
    )


class _ClinicalNoteSectionsMixin(BaseModel):
    """Shared validation for labeled clinical note sections or raw note text."""

    model_config = ConfigDict(extra="forbid")

    symptoms: str | None = Field(default=None, max_length=MAX_NOTE_SECTION_LENGTH)
    clinical_observations: str | None = Field(default=None, max_length=MAX_NOTE_SECTION_LENGTH)
    assessment_notes: str | None = Field(default=None, max_length=MAX_NOTE_SECTION_LENGTH)
    note_text: str | None = Field(default=None, max_length=MAX_TOTAL_NOTE_LENGTH)


class DoctorConsultationStartRequest(_ClinicalNoteSectionsMixin):
    """Payload for starting a consultation from an eligible Booked appointment."""

    appointment_id: int = Field(gt=0)


class DoctorConsultationNoteCreateRequest(_ClinicalNoteSectionsMixin):
    """Payload for appending a new immutable versioned clinical note."""

    @model_validator(mode="after")
    def require_clinical_content(self) -> "DoctorConsultationNoteCreateRequest":
        combined = format_consultation_note_text(
            symptoms=self.symptoms,
            clinical_observations=self.clinical_observations,
            assessment_notes=self.assessment_notes,
            note_text=self.note_text,
        )
        if not combined:
            raise ValueError(
                "Enter symptoms, clinical observations, or clinical notes before saving."
            )
        return self


class DoctorConsultationCompleteRequest(BaseModel):
    """Optional summary payload when marking an Open consultation Completed."""

    model_config = ConfigDict(extra="forbid")

    completion_summary: str | None = Field(default=None, max_length=300)


class ConsultationNoteItem(BaseModel):
    """Immutable versioned clinical note belonging to a consultation."""

    note_id: int
    consultation_id: int
    version_no: int
    author_doctor_id: int
    author_doctor_name: str
    note_text: str
    symptoms: str | None = None
    clinical_observations: str | None = None
    assessment_notes: str | None = None
    created_at: datetime


class EligibleConsultationAppointmentItem(BaseModel):
    """Booked appointment owned by the doctor that has not yet opened a consultation."""

    appointment_id: int
    slot_id: int
    slot_date: date
    start_time: time
    end_time: time
    start_at: datetime
    end_at: datetime
    patient_id: int
    patient_name: str
    medical_record_number: str | None = None
    date_of_birth: date | None = None
    appointment_mode: str
    appointment_status: str


class DoctorConsultationSummary(BaseModel):
    """Doctor-scoped consultation summary (strictly omits patient contact PII)."""

    consultation_id: int
    appointment_id: int
    patient_id: int
    patient_name: str
    medical_record_number: str | None = None
    date_of_birth: date | None = None
    doctor_id: int
    doctor_name: str
    hospital_id: int
    hospital_name: str
    appointment_mode: str
    appointment_status: str
    slot_date: date
    start_time: time
    end_time: time
    consultation_status: str
    started_at: datetime
    completed_at: datetime | None = None
    note_count: int = 0
    latest_note_version: int | None = None
    latest_note_preview: str | None = None


class DoctorConsultationStatusCounts(BaseModel):
    """Hospital-scoped consultation status summary counts for the doctor."""

    open: int = 0
    completed: int = 0


class DoctorConsultationListResponse(BaseModel):
    """Paginated list of consultations owned by the authenticated doctor."""

    items: list[DoctorConsultationSummary] = Field(default_factory=list)
    total: int
    page: int
    page_size: int
    total_pages: int
    status_counts: DoctorConsultationStatusCounts


class DoctorConsultationDetailResponse(DoctorConsultationSummary):
    """Detailed consultation view with full immutable note history and prior consultations."""

    notes: list[ConsultationNoteItem] = Field(default_factory=list)
    previous_consultations: list[DoctorConsultationSummary] = Field(default_factory=list)
