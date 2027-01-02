"""Dynamic AI Care Assistant Service grounded in live Azure SQL patient & directory data.

Supports:
1. Live LLM inference (Azure OpenAI, OpenAI, or Google Gemini) when API credentials are present.
2. Dynamic, database-grounded clinical NLP & triage reasoning engine that inspects the patient's
   real appointments, prescriptions, completed consultation notes, allergies, chronic conditions,
   and matches real active doctors/specializations from Azure SQL.
"""

from __future__ import annotations

import json
import os
import re
from collections.abc import Mapping
from datetime import UTC, datetime

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.exceptions import NotFoundError
from app.core.logging import get_logger
from app.modules.appointment.models import Appointment
from app.modules.consultation.models import Consultation, ConsultationNote
from app.modules.doctor.models import Doctor, DoctorSpecialization
from app.modules.hospital.models import Hospital, HospitalDoctor, Specialization
from app.modules.identity.schemas import AuthenticatedPrincipal
from app.modules.patient.ai_schemas import (
    PatientAiChatRequest,
    PatientAiChatResponse,
    PatientAiHealthBriefResponse,
    PatientAiSuggestedAction,
    PatientAiSuggestedDoctor,
)
from app.modules.patient.models import Patient
from app.modules.prescription.models import Prescription, PrescriptionItem
from app.modules.scheduling.models import AppointmentSlot
from app.shared.constants.statuses import DoctorStatus, HospitalStatus

logger = get_logger(__name__)

_DISCLAIMER = (
    "MediConnect AI Care Assistant provides general health navigation based on your records "
    "and hospital directory. It is not a substitute for professional medical diagnosis or care."
)

_EMERGENCY_PATTERNS = (
    r"\bchest pain\b",
    r"\bshortness of breath\b",
    r"\bcan'?t breathe\b",
    r"\bdifficulty breathing\b",
    r"\bstroke\b",
    r"\bslurred speech\b",
    r"\bface drooping\b",
    r"\bsevere bleeding\b",
    r"\bunconscious\b",
    r"\bseizure\b",
    r"\bsuicid",
)

_SPECIALTY_KEYWORDS: dict[str, tuple[str, ...]] = {
    "Cardiology": (
        "heart",
        "chest",
        "palpitation",
        "blood pressure",
        "bp",
        "hypertension",
        "cardiac",
    ),
    "Dermatology": ("skin", "rash", "itch", "acne", "eczema", "allergy skin", "hair"),
    "Pediatrics": ("child", "baby", "infant", "kid", "pediatric"),
    "Orthopedics": (
        "bone",
        "joint",
        "knee",
        "back pain",
        "fracture",
        "shoulder",
        "spine",
        "muscle",
    ),
    "ENT": ("ear", "nose", "throat", "sinus", "sinusitis", "tonsil", "hearing", "pharyngeal"),
    "Neurology": ("headache", "migraine", "dizzy", "dizziness", "numbness", "nerve", "tremor"),
    "Gastroenterology": (
        "stomach",
        "abdomen",
        "acidity",
        "gastric",
        "nausea",
        "vomit",
        "diarrhea",
        "digestion",
    ),
    "Pulmonology": ("cough", "asthma", "lung", "wheezing", "breath", "bronchitis"),
    "Ophthalmology": ("eye", "vision", "blurry", "red eye", "cataract"),
    "Psychiatry": ("anxiety", "stress", "sleep", "insomnia", "depress", "panic", "mental"),
    "General Medicine": (
        "fever",
        "cold",
        "flu",
        "fatigue",
        "weakness",
        "infection",
        "checkup",
        "general",
    ),
}


def _format_doc_name(doc: Doctor) -> str:
    full = f"{doc.first_name.strip()} {doc.last_name.strip()}".strip()
    return full if full.lower().startswith("dr.") else f"Dr. {full}"


class PatientAiService:
    """Grounded AI assistant for patient care navigation, symptom triage, and record summaries."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def _load_patient_context(self, principal: AuthenticatedPrincipal) -> dict[str, object]:
        if principal.patient_id is None or principal.patient_id <= 0:
            raise NotFoundError("Patient profile was not found.")
        patient = self._session.get(Patient, principal.patient_id)
        if patient is None:
            raise NotFoundError("Patient profile was not found.")

        now = datetime.now(UTC).replace(tzinfo=None)
        upcoming_rows = self._session.execute(
            select(Appointment, AppointmentSlot, Doctor, Hospital)
            .join(AppointmentSlot, AppointmentSlot.slot_id == Appointment.slot_id)
            .join(Doctor, Doctor.doctor_id == Appointment.doctor_id)
            .join(Hospital, Hospital.hospital_id == Appointment.hospital_id)
            .where(
                Appointment.patient_id == patient.patient_id,
                Appointment.appointment_status == "Booked",
                AppointmentSlot.start_at >= now,
            )
            .order_by(AppointmentSlot.start_at.asc())
            .limit(5)
        ).all()

        rx_rows = self._session.execute(
            select(Prescription, Doctor, Hospital)
            .join(Doctor, Doctor.doctor_id == Prescription.doctor_id)
            .join(Hospital, Hospital.hospital_id == Prescription.hospital_id)
            .where(
                Prescription.patient_id == patient.patient_id,
                Prescription.prescription_status.in_(("Issued", "Amended")),
            )
            .order_by(Prescription.prescribed_at.desc())
            .limit(5)
        ).all()
        rx_details: list[dict[str, object]] = []
        for rx, doc, hosp in rx_rows:
            items = list(
                self._session.execute(
                    select(PrescriptionItem)
                    .where(PrescriptionItem.prescription_id == rx.prescription_id)
                    .order_by(PrescriptionItem.display_order.asc())
                ).scalars()
            )
            rx_details.append(
                {
                    "prescription_number": rx.prescription_number,
                    "doctor_name": _format_doc_name(doc),
                    "hospital_name": hosp.hospital_name,
                    "prescribed_at": rx.prescribed_at.strftime("%Y-%m-%d"),
                    "items": [
                        f"{it.medication_name} {it.dosage} ({it.frequency}"
                        + (f", {it.duration}" if it.duration else "")
                        + ")"
                        for it in items
                    ],
                }
            )

        consult_rows = self._session.execute(
            select(Consultation, Doctor, Hospital)
            .join(Doctor, Doctor.doctor_id == Consultation.doctor_id)
            .join(Hospital, Hospital.hospital_id == Consultation.hospital_id)
            .where(
                Consultation.patient_id == patient.patient_id,
                Consultation.consultation_status == "Completed",
            )
            .order_by(Consultation.completed_at.desc())
            .limit(3)
        ).all()
        record_details: list[dict[str, str]] = []
        for consult, doc, hosp in consult_rows:
            latest_note = self._session.execute(
                select(ConsultationNote)
                .where(
                    ConsultationNote.consultation_id == consult.consultation_id,
                    ConsultationNote.note_status.in_(("Finalized", "Amended")),
                )
                .order_by(ConsultationNote.version_no.desc())
                .limit(1)
            ).scalar_one_or_none()
            record_details.append(
                {
                    "doctor_name": _format_doc_name(doc),
                    "hospital_name": hosp.hospital_name,
                    "date": (consult.completed_at or consult.started_at).strftime("%Y-%m-%d"),
                    "note": latest_note.note_text if latest_note else "No summary note attached.",
                }
            )

        return {
            "patient": patient,
            "upcoming_appointments": [
                {
                    "appointment_id": int(a.appointment_id),
                    "doctor_id": int(d.doctor_id),
                    "doctor_name": _format_doc_name(d),
                    "hospital_id": int(h.hospital_id),
                    "hospital_name": h.hospital_name,
                    "mode": a.appointment_mode,
                    "start_at": s.start_at.strftime("%a, %b %d at %I:%M %p"),
                }
                for a, s, d, h in upcoming_rows
            ],
            "prescriptions": rx_details,
            "records": record_details,
        }

    def _find_matching_doctors(
        self,
        specialty_hints: list[str],
        *,
        online_only: bool = False,
        limit: int = 3,
    ) -> list[PatientAiSuggestedDoctor]:
        rows = self._session.execute(
            select(Doctor, HospitalDoctor, Hospital)
            .join(HospitalDoctor, HospitalDoctor.doctor_id == Doctor.doctor_id)
            .join(Hospital, Hospital.hospital_id == HospitalDoctor.hospital_id)
            .where(
                Doctor.doctor_status == DoctorStatus.ACTIVE.value,
                HospitalDoctor.doctor_status == DoctorStatus.ACTIVE.value,
                Hospital.hospital_status == HospitalStatus.ACTIVE.value,
            )
            .order_by(Doctor.doctor_id.asc())
        ).all()

        doc_ids = [d.doctor_id for d, _, _ in rows]
        specs_by_doc: dict[int, list[str]] = {}
        if doc_ids:
            spec_rows = self._session.execute(
                select(DoctorSpecialization.doctor_id, Specialization.specialization_name)
                .join(
                    Specialization,
                    Specialization.specialization_id == DoctorSpecialization.specialization_id,
                )
                .where(DoctorSpecialization.doctor_id.in_(doc_ids))
            ).all()
            for doc_id, spec_name in spec_rows:
                specs_by_doc.setdefault(int(doc_id), []).append(str(spec_name))

        scored: list[tuple[int, PatientAiSuggestedDoctor]] = []
        hints_lower = [h.lower() for h in specialty_hints]
        for doc, hd, hosp in rows:
            is_online = bool(doc.is_online_enabled) or bool(hd.is_online_enabled)
            if online_only and not is_online:
                continue
            doc_specs = specs_by_doc.get(int(doc.doctor_id), [])
            score = 0
            for spec in doc_specs:
                if any(h in spec.lower() or spec.lower() in h for h in hints_lower):
                    score += 5
            if doc.profile_summary:
                summary_low = doc.profile_summary.lower()
                if any(h in summary_low for h in hints_lower):
                    score += 2
            if is_online:
                score += 1
            scored.append(
                (
                    score,
                    PatientAiSuggestedDoctor(
                        doctor_id=int(doc.doctor_id),
                        doctor_name=_format_doc_name(doc),
                        qualifications=doc.qualifications,
                        hospital_id=int(hosp.hospital_id),
                        hospital_name=hosp.hospital_name,
                        specialties=doc_specs,
                        is_online_enabled=is_online,
                    ),
                )
            )
        scored.sort(key=lambda item: (-item[0], item[1].doctor_id))
        return [item[1] for item in scored[:limit]]

    def _try_live_llm(
        self,
        *,
        message: str,
        context_summary: Mapping[str, object],
        history: list[dict[str, str]],
    ) -> tuple[str, str] | None:
        """Call Azure OpenAI, OpenAI, or Gemini if configured; return (reply, engine) or None."""
        system_prompt = (
            "You are MediConnect AI Care Assistant for a patient portal. "
            "Use ONLY the provided patient context and doctor directory. "
            "Be warm, concise, plain-language, and never fabricate diagnoses or medications. "
            f"Patient Context JSON: {json.dumps(context_summary, default=str)}"
        )

        azure_endpoint = os.getenv("AZURE_OPENAI_ENDPOINT", "").strip().rstrip("/")
        azure_key = os.getenv("AZURE_OPENAI_API_KEY", "").strip()
        azure_deployment = os.getenv("AZURE_OPENAI_DEPLOYMENT", "").strip()
        if azure_endpoint and azure_key and azure_deployment:
            try:
                url = (
                    f"{azure_endpoint}/openai/deployments/{azure_deployment}"
                    "/chat/completions?api-version=2024-06-01"
                )
                msgs = [
                    {"role": "system", "content": system_prompt},
                    *history[-6:],
                    {"role": "user", "content": message},
                ]
                resp = httpx.post(
                    url,
                    headers={"api-key": azure_key, "Content-Type": "application/json"},
                    json={"messages": msgs, "temperature": 0.3, "max_tokens": 500},
                    timeout=12.0,
                )
                if resp.status_code == 200:
                    text = resp.json()["choices"][0]["message"]["content"].strip()
                    if text:
                        return text, "azure_openai"
            except Exception as exc:
                logger.warning("azure_openai_call_failed", error_type=type(exc).__name__)

        openai_key = os.getenv("OPENAI_API_KEY", "").strip()
        if openai_key:
            try:
                msgs = [
                    {"role": "system", "content": system_prompt},
                    *history[-6:],
                    {"role": "user", "content": message},
                ]
                resp = httpx.post(
                    "https://api.openai.com/v1/chat/completions",
                    headers={
                        "Authorization": f"Bearer {openai_key}",
                        "Content-Type": "application/json",
                    },
                    json={
                        "model": os.getenv("OPENAI_MODEL", "gpt-4o-mini"),
                        "messages": msgs,
                        "temperature": 0.3,
                        "max_tokens": 500,
                    },
                    timeout=12.0,
                )
                if resp.status_code == 200:
                    text = resp.json()["choices"][0]["message"]["content"].strip()
                    if text:
                        return text, "openai"
            except Exception as exc:
                logger.warning("openai_call_failed", error_type=type(exc).__name__)

        gemini_key = os.getenv("GEMINI_API_KEY", "").strip()
        if gemini_key:
            try:
                model = os.getenv("GEMINI_MODEL", "gemini-2.0-flash")
                url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={gemini_key}"
                resp = httpx.post(
                    url,
                    json={
                        "contents": [
                            {"parts": [{"text": f"{system_prompt}\n\nPatient question: {message}"}]}
                        ],
                        "generationConfig": {"temperature": 0.3, "maxOutputTokens": 500},
                    },
                    timeout=12.0,
                )
                if resp.status_code == 200:
                    text = resp.json()["candidates"][0]["content"]["parts"][0]["text"].strip()
                    if text:
                        return text, "gemini"
            except Exception as exc:
                logger.warning("gemini_call_failed", error_type=type(exc).__name__)

        return None

    def chat(
        self,
        principal: AuthenticatedPrincipal,
        payload: PatientAiChatRequest,
    ) -> PatientAiChatResponse:
        ctx = self._load_patient_context(principal)
        patient: Patient = ctx["patient"]  # type: ignore[assignment]
        upcoming: list[dict[str, object]] = ctx["upcoming_appointments"]  # type: ignore[assignment]
        prescriptions: list[dict[str, object]] = ctx["prescriptions"]  # type: ignore[assignment]
        records: list[dict[str, str]] = ctx["records"]  # type: ignore[assignment]

        text = payload.message.strip()
        lower = text.lower()

        # Detect specialty hints from symptoms/query
        matched_specialties = [
            spec for spec, kws in _SPECIALTY_KEYWORDS.items() if any(kw in lower for kw in kws)
        ]
        wants_online = any(w in lower for w in ("video", "online", "telehealth", "call"))

        # Check live LLM first if configured
        llm_context = {
            "name": f"{patient.first_name} {patient.last_name}".strip(),
            "blood_group": patient.blood_group,
            "allergies": patient.known_allergies_note,
            "chronic_conditions": patient.chronic_conditions_note,
            "upcoming_appointments": upcoming,
            "prescriptions": prescriptions,
            "recent_consultations": records,
        }
        llm_res = self._try_live_llm(
            message=text,
            context_summary=llm_context,
            history=[{"role": t.role, "content": t.content} for t in payload.history],
        )

        # 1. Emergency triage check
        if any(re.search(pat, lower) for pat in _EMERGENCY_PATTERNS):
            return PatientAiChatResponse(
                reply=(
                    "Your message mentions symptoms that may require urgent medical attention. "
                    "Please call your local emergency number (e.g., 112 / 108 / 911) or go to the "
                    "nearest hospital emergency department immediately rather than waiting for an "
                    "online appointment."
                ),
                intent="emergency_triage",
                urgency_level="urgent_emergency",
                ai_engine=llm_res[1] if llm_res else "clinical_nlp_grounded",  # type: ignore[arg-type]
                suggested_doctors=[],
                suggested_actions=[
                    PatientAiSuggestedAction(
                        label="View Participating Hospitals", route="/hospitals"
                    ),
                ],
                follow_up_prompts=[],
                disclaimer=_DISCLAIMER,
            )

        suggested_docs = self._find_matching_doctors(
            matched_specialties or ["General Medicine"],
            online_only=wants_online,
        )

        if llm_res is not None:
            return PatientAiChatResponse(
                reply=llm_res[0],
                intent="llm_grounded_care",
                urgency_level="soon" if matched_specialties else "routine",
                ai_engine=llm_res[1],  # type: ignore[arg-type]
                suggested_doctors=suggested_docs,
                suggested_actions=[
                    PatientAiSuggestedAction(label="Find Doctors", route="/doctors"),
                    PatientAiSuggestedAction(label="Telehealth Video Visits", route="/telehealth"),
                ],
                follow_up_prompts=[
                    "Summarize my active prescriptions",
                    "Prepare questions for my next appointment",
                ],
                disclaimer=_DISCLAIMER,
            )

        # 2. Prescriptions & Medications intent
        if any(
            w in lower
            for w in ("prescription", "medicine", "medication", "drug", "rx", "dose", "tablet")
        ):
            if not prescriptions:
                reply = (
                    f"Hi {patient.first_name}, you have no issued prescriptions on file yet. "
                    "Once a doctor completes a consultation and issues a prescription, it will "
                    "appear in your Prescriptions tab with a downloadable PDF."
                )
            else:
                lines = [
                    f"Hi {patient.first_name}, here is a live summary of your issued prescriptions:"
                ]
                for rx in prescriptions:
                    raw_items: list[str] = rx["items"]  # type: ignore[assignment]
                    med_list = "; ".join(raw_items) if raw_items else "No items listed"
                    lines.append(
                        f"• #{rx['prescription_number']} ({rx['prescribed_at']}) "
                        f"by {rx['doctor_name']} at {rx['hospital_name']}: {med_list}"
                    )
                if patient.known_allergies_note:
                    lines.append(f"Allergy note on file: {patient.known_allergies_note}")
                reply = "\n".join(lines)

            return PatientAiChatResponse(
                reply=reply,
                intent="prescription_summary",
                urgency_level="routine",
                suggested_doctors=[],
                suggested_actions=[
                    PatientAiSuggestedAction(
                        label="Open Prescriptions & PDFs", route="/prescriptions"
                    ),
                    PatientAiSuggestedAction(
                        label="Book Follow-up Telehealth", route="/doctors?online_only=true"
                    ),
                ],
                follow_up_prompts=[
                    "What did my last consultation note say?",
                    "When is my next appointment?",
                ],
                disclaimer=_DISCLAIMER,
            )

        # 3. Medical Records / History intent
        if any(
            w in lower
            for w in ("record", "history", "summary", "consultation", "report", "note", "diagnosis")
        ):
            if not records:
                reply = (
                    f"Hi {patient.first_name}, you have no completed consultation summaries yet. "
                    "After your doctor finalizes a visit, your summary will appear in "
                    "Medical Records."
                )
            else:
                lines = [f"Here is your recent finalized clinical history, {patient.first_name}:"]
                for rec in records:
                    snippet = rec["note"].replace("\n", " ")[:220]
                    lines.append(
                        f"• {rec['date']} with {rec['doctor_name']} "
                        f"({rec['hospital_name']}): {snippet}..."
                    )
                reply = "\n".join(lines)
            return PatientAiChatResponse(
                reply=reply,
                intent="medical_record_summary",
                urgency_level="routine",
                suggested_doctors=[],
                suggested_actions=[
                    PatientAiSuggestedAction(
                        label="View Full Medical Records", route="/medical-records"
                    ),
                    PatientAiSuggestedAction(label="View Prescriptions", route="/prescriptions"),
                ],
                follow_up_prompts=[
                    "Summarize my prescriptions",
                    "Help me prepare for my next visit",
                ],
                disclaimer=_DISCLAIMER,
            )

        # 4. Appointments / Telehealth / Visit preparation intent
        if any(
            w in lower
            for w in (
                "appointment",
                "visit",
                "prepare",
                "book",
                "telehealth",
                "video",
                "call",
                "next",
            )
        ):
            if upcoming:
                nxt = upcoming[0]
                reply = (
                    f"Your next visit is with {nxt['doctor_name']} at {nxt['hospital_name']} "
                    f"on {nxt['start_at']} ({nxt['mode']}).\n\n"
                    "To prepare for your visit:\n"
                    "• Note when your symptoms started and what worsens or relieves them.\n"
                    "• Keep your current medications"
                    + (
                        f" (allergies noted: {patient.known_allergies_note})"
                        if patient.known_allergies_note
                        else ""
                    )
                    + " handy.\n"
                    + (
                        "• For this Online Telehealth visit, test your camera and mic and join "
                        "directly from the Telehealth tab."
                        if nxt["mode"] == "Online"
                        else "• Arrive 10-15 minutes early at the hospital reception."
                    )
                )
                actions = [
                    PatientAiSuggestedAction(
                        label="Open Telehealth Video Room"
                        if nxt["mode"] == "Online"
                        else "View My Appointments",
                        route="/telehealth" if nxt["mode"] == "Online" else "/appointments",
                    ),
                    PatientAiSuggestedAction(label="Find Another Doctor", route="/doctors"),
                ]
            else:
                reply = (
                    f"You currently have no upcoming appointments, {patient.first_name}. "
                    "I found active doctors you can book right now (in-person or telehealth):"
                )
                actions = [
                    PatientAiSuggestedAction(label="Browse All Doctors", route="/doctors"),
                    PatientAiSuggestedAction(label="Explore Hospitals", route="/hospitals"),
                ]
            return PatientAiChatResponse(
                reply=reply,
                intent="appointment_navigation",
                urgency_level="routine",
                suggested_doctors=suggested_docs,
                suggested_actions=actions,
                follow_up_prompts=[
                    "I have a fever and sore throat — which doctor should I book?",
                    "Summarize my prescriptions",
                ],
                disclaimer=_DISCLAIMER,
            )

        # 5. Symptom triage & doctor matching intent
        if matched_specialties:
            spec_str = ", ".join(matched_specialties)
            reply = (
                f"Based on what you described, a consultation in **{spec_str}** is a good fit. "
                "I matched active MediConnect doctors below so you can book an in-person or online "
                "telehealth slot right away."
            )
            return PatientAiChatResponse(
                reply=reply,
                intent="symptom_triage",
                urgency_level="soon",
                suggested_doctors=suggested_docs,
                suggested_actions=[
                    PatientAiSuggestedAction(
                        label="Search Online Telehealth Doctors", route="/doctors?online_only=true"
                    ),
                    PatientAiSuggestedAction(label="Open My Appointments", route="/appointments"),
                ],
                follow_up_prompts=[
                    "Can I do an online video consultation for this?",
                    "What should I tell the doctor during my visit?",
                ],
                disclaimer=_DISCLAIMER,
            )

        # 6. General dynamic overview response
        reply = (
            f"Hi {patient.first_name}! I'm connected to your live MediConnect care profile. "
            f"You have {len(upcoming)} upcoming appointment(s), {len(prescriptions)} issued "
            f"prescription(s), and {len(records)} completed consultation record(s).\n\n"
            "You can ask me about symptoms to find a doctor, summarize your prescriptions or "
            "visit history, or prepare for an upcoming telehealth video consultation."
        )
        return PatientAiChatResponse(
            reply=reply,
            intent="care_overview",
            urgency_level="routine",
            suggested_doctors=suggested_docs[:2],
            suggested_actions=[
                PatientAiSuggestedAction(label="Find a Doctor", route="/doctors"),
                PatientAiSuggestedAction(label="Telehealth Video Visits", route="/telehealth"),
                PatientAiSuggestedAction(label="View Prescriptions", route="/prescriptions"),
            ],
            follow_up_prompts=[
                "Summarize my active prescriptions",
                "What did my last consultation note say?",
                "I have a headache and sinus pain — who should I see?",
            ],
            disclaimer=_DISCLAIMER,
        )

    def get_health_brief(self, principal: AuthenticatedPrincipal) -> PatientAiHealthBriefResponse:
        ctx = self._load_patient_context(principal)
        patient: Patient = ctx["patient"]  # type: ignore[assignment]
        upcoming: list[dict[str, object]] = ctx["upcoming_appointments"]  # type: ignore[assignment]
        prescriptions: list[dict[str, object]] = ctx["prescriptions"]  # type: ignore[assignment]
        records: list[dict[str, str]] = ctx["records"]  # type: ignore[assignment]

        highlights: list[str] = []
        actions: list[PatientAiSuggestedAction] = []

        if upcoming:
            nxt = upcoming[0]
            highlights.append(
                f"Next visit: {nxt['doctor_name']} at {nxt['hospital_name']} "
                f"on {nxt['start_at']} ({nxt['mode']})."
            )
            if nxt["mode"] == "Online":
                actions.append(
                    PatientAiSuggestedAction(label="Open Telehealth Room", route="/telehealth")
                )
        else:
            highlights.append("No upcoming visits scheduled - you can book a doctor anytime.")
            actions.append(PatientAiSuggestedAction(label="Find a Doctor", route="/doctors"))

        if prescriptions:
            rx_num = prescriptions[0]["prescription_number"]
            highlights.append(
                f"{len(prescriptions)} issued prescription(s) on file (latest: #{rx_num})."
            )
            actions.append(
                PatientAiSuggestedAction(label="View Prescriptions", route="/prescriptions")
            )

        if records:
            highlights.append(
                f"Latest completed visit: {records[0]['date']} with {records[0]['doctor_name']}."
            )

        summary = (
            f"You have {len(upcoming)} upcoming appointment(s) and {len(prescriptions)} active "
            "prescription(s) ready to review."
        )
        actions.append(
            PatientAiSuggestedAction(label="Ask AI Care Assistant", route="/ai-assistant")
        )

        return PatientAiHealthBriefResponse(
            greeting=f"AI Care Brief for {patient.first_name}",
            summary=summary,
            highlights=highlights,
            recommended_actions=actions[:3],
        )
