"""Pydantic v2 request and response schemas for Doctor Consultations & Clinical Notes."""

from datetime import date, datetime, time
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

MAX_NOTE_SECTION_LENGTH = 3000
MAX_TOTAL_NOTE_LENGTH = 10000


def format_consultation_note_text(
    *,
    symptoms: str | None = None,
    clinical_observations: str | None = None,
    assessment_notes: str | None = None,
    subjective: str | None = None,
    objective: str | None = None,
    assessment: str | None = None,
    plan: str | None = None,
    note_text: str | None = None,
) -> str:
    """Format labeled SOAP or legacy clinical sections into a single immutable NoteText payload."""
    parts: list[str] = []
    s_text = (subjective if subjective and subjective.strip() else symptoms) or ""
    o_text = (objective if objective and objective.strip() else clinical_observations) or ""
    a_text = (assessment if assessment and assessment.strip() else assessment_notes) or ""
    p_text = (plan or "").strip()
    cleaned_raw = note_text.strip() if note_text else ""

    has_soap = any(v is not None for v in (subjective, objective, assessment, plan))
    if has_soap:
        if s_text.strip():
            parts.append(f"Subjective:\n{s_text.strip()}")
        if o_text.strip():
            parts.append(f"Objective:\n{o_text.strip()}")
        if a_text.strip():
            parts.append(f"Assessment:\n{a_text.strip()}")
        if p_text:
            parts.append(f"Plan:\n{p_text}")
    else:
        if s_text.strip():
            parts.append(f"Symptoms:\n{s_text.strip()}")
        if o_text.strip():
            parts.append(f"Clinical Observations:\n{o_text.strip()}")
        if a_text.strip():
            parts.append(f"Assessment / Clinical Notes:\n{a_text.strip()}")

    combined = "\n\n".join(parts) if parts else cleaned_raw

    if len(combined) > MAX_TOTAL_NOTE_LENGTH:
        raise ValueError(
            f"Combined consultation note must be {MAX_TOTAL_NOTE_LENGTH} characters or fewer."
        )
    return combined


def parse_soap_note_sections(
    note_text: str,
) -> tuple[str | None, str | None, str | None, str | None]:
    """Extract SOAP (Subjective, Objective, Assessment, Plan) or legacy sections."""
    labels = {
        "Subjective:": "subjective",
        "Symptoms:": "subjective",
        "Objective:": "objective",
        "Clinical Observations:": "objective",
        "Assessment:": "assessment",
        "Assessment / Clinical Notes:": "assessment",
        "Plan:": "plan",
    }
    buckets: dict[str, list[str]] = {
        "subjective": [],
        "objective": [],
        "assessment": [],
        "plan": [],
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
        return None, None, None, None

    def _clean(key: str) -> str | None:
        joined = "\n".join(buckets[key]).strip()
        return joined or None

    return (
        _clean("subjective"),
        _clean("objective"),
        _clean("assessment"),
        _clean("plan"),
    )


def parse_consultation_note_sections(
    note_text: str,
) -> tuple[str | None, str | None, str | None]:
    """Extract labeled Symptoms, Clinical Observations, and Assessment sections if present."""
    subjective, objective, assessment, _plan = parse_soap_note_sections(note_text)
    return subjective, objective, assessment


class _ClinicalNoteSectionsMixin(BaseModel):
    """Shared validation for labeled clinical note sections or raw note text."""

    model_config = ConfigDict(extra="forbid")

    symptoms: str | None = Field(default=None, max_length=MAX_NOTE_SECTION_LENGTH)
    clinical_observations: str | None = Field(default=None, max_length=MAX_NOTE_SECTION_LENGTH)
    assessment_notes: str | None = Field(default=None, max_length=MAX_NOTE_SECTION_LENGTH)
    subjective: str | None = Field(default=None, max_length=MAX_NOTE_SECTION_LENGTH)
    objective: str | None = Field(default=None, max_length=MAX_NOTE_SECTION_LENGTH)
    assessment: str | None = Field(default=None, max_length=MAX_NOTE_SECTION_LENGTH)
    plan: str | None = Field(default=None, max_length=MAX_NOTE_SECTION_LENGTH)
    note_text: str | None = Field(default=None, max_length=MAX_TOTAL_NOTE_LENGTH)


class DoctorConsultationStartRequest(_ClinicalNoteSectionsMixin):
    """Payload for starting a consultation from an eligible Booked appointment."""

    appointment_id: int = Field(gt=0)


class DoctorConsultationNoteCreateRequest(_ClinicalNoteSectionsMixin):
    """Payload for appending a new versioned clinical note (Draft or Finalized)."""

    note_status: Literal["Draft", "Finalized"] = "Finalized"

    @model_validator(mode="after")
    def require_clinical_content(self) -> "DoctorConsultationNoteCreateRequest":
        combined = format_consultation_note_text(
            symptoms=self.symptoms,
            clinical_observations=self.clinical_observations,
            assessment_notes=self.assessment_notes,
            subjective=self.subjective,
            objective=self.objective,
            assessment=self.assessment,
            plan=self.plan,
            note_text=self.note_text,
        )
        if not combined:
            raise ValueError(
                "Enter symptoms, clinical observations, or clinical notes before saving."
            )
        return self


class DoctorConsultationNoteDraftUpdateRequest(_ClinicalNoteSectionsMixin):
    """Payload for editing an existing Draft clinical note before finalization."""

    expected_updated_at: datetime | None = None

    @model_validator(mode="after")
    def require_clinical_content(self) -> "DoctorConsultationNoteDraftUpdateRequest":
        combined = format_consultation_note_text(
            symptoms=self.symptoms,
            clinical_observations=self.clinical_observations,
            assessment_notes=self.assessment_notes,
            subjective=self.subjective,
            objective=self.objective,
            assessment=self.assessment,
            plan=self.plan,
            note_text=self.note_text,
        )
        if not combined:
            raise ValueError(
                "Enter symptoms, clinical observations, or clinical notes before saving draft."
            )
        return self


class DoctorConsultationNoteAmendRequest(_ClinicalNoteSectionsMixin):
    """Payload for creating a controlled post-finalization amendment linked to an original note."""

    amendment_reason: str = Field(min_length=5, max_length=500)

    @model_validator(mode="after")
    def require_clinical_content(self) -> "DoctorConsultationNoteAmendRequest":
        if len(self.amendment_reason.strip()) < 5:
            raise ValueError("Provide a clinical amendment reason (at least 5 characters).")
        combined = format_consultation_note_text(
            symptoms=self.symptoms,
            clinical_observations=self.clinical_observations,
            assessment_notes=self.assessment_notes,
            subjective=self.subjective,
            objective=self.objective,
            assessment=self.assessment,
            plan=self.plan,
            note_text=self.note_text,
        )
        if not combined:
            raise ValueError(
                "Enter updated clinical documentation before submitting an amendment."
            )
        return self


class DoctorConsultationCompleteRequest(BaseModel):
    """Optional summary and digital attestation payload when finalizing a consultation."""

    model_config = ConfigDict(extra="forbid")

    completion_summary: str | None = Field(default=None, max_length=300)
    digital_attestation: bool = False
    attestation_statement: str | None = Field(default=None, max_length=250)


class ConsultationNoteItem(BaseModel):
    """Versioned clinical note belonging to a consultation."""

    note_id: int
    consultation_id: int
    version_no: int
    note_status: str = "Finalized"
    amended_from_note_id: int | None = None
    amendment_reason: str | None = None
    author_doctor_id: int
    author_doctor_name: str
    note_text: str
    symptoms: str | None = None
    clinical_observations: str | None = None
    assessment_notes: str | None = None
    subjective: str | None = None
    objective: str | None = None
    assessment: str | None = None
    plan: str | None = None
    created_at: datetime
    updated_at: datetime | None = None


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
