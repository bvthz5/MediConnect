"""Deterministic synthetic clinical and operational records for all 17 strict tenant tables."""

from dataclasses import dataclass
from datetime import date, time

STRICT_TENANT_TABLES: tuple[str, ...] = (
    "Department",
    "DoctorDepartment",
    "DoctorWorkingHour",
    "DoctorLeave",
    "AppointmentSlot",
    "Appointment",
    "WaitingListEntry",
    "Consultation",
    "ConsultationNote",
    "Prescription",
    "PrescriptionItem",
    "TelehealthSession",
    "MedicalDocument",
    "Notification",
    "NotificationDelivery",
    "HospitalConfiguration",
    "HospitalHoliday",
)


@dataclass(frozen=True, slots=True)
class DepartmentSpec:
    fixture_key: str
    hospital_key: str
    department_name: str


@dataclass(frozen=True, slots=True)
class DoctorDepartmentSpec:
    fixture_key: str
    hospital_key: str
    doctor_identity_key: str
    department_key: str


@dataclass(frozen=True, slots=True)
class DoctorWorkingHourSpec:
    fixture_key: str
    hospital_key: str
    doctor_identity_key: str
    day_of_week: int
    start_time: time
    end_time: time


@dataclass(frozen=True, slots=True)
class DoctorLeaveSpec:
    fixture_key: str
    hospital_key: str
    doctor_identity_key: str
    leave_date: date
    reason: str


@dataclass(frozen=True, slots=True)
class AppointmentSlotSpec:
    fixture_key: str
    hospital_key: str
    doctor_identity_key: str
    slot_date: date
    start_time: time
    end_time: time


@dataclass(frozen=True, slots=True)
class AppointmentSpec:
    fixture_key: str
    hospital_key: str
    patient_identity_key: str
    doctor_identity_key: str
    slot_key: str
    status: str


@dataclass(frozen=True, slots=True)
class WaitingListEntrySpec:
    fixture_key: str
    hospital_key: str
    patient_identity_key: str
    doctor_identity_key: str
    department_key: str
    preferred_date: date


@dataclass(frozen=True, slots=True)
class ConsultationSpec:
    fixture_key: str
    hospital_key: str
    appointment_key: str
    doctor_identity_key: str
    patient_identity_key: str
    status: str


@dataclass(frozen=True, slots=True)
class ConsultationNoteSpec:
    fixture_key: str
    hospital_key: str
    consultation_key: str
    author_identity_key: str
    note_summary: str


@dataclass(frozen=True, slots=True)
class PrescriptionSpec:
    fixture_key: str
    hospital_key: str
    consultation_key: str
    doctor_identity_key: str
    patient_identity_key: str


@dataclass(frozen=True, slots=True)
class PrescriptionItemSpec:
    fixture_key: str
    hospital_key: str
    prescription_key: str
    medication_name: str
    dosage: str


@dataclass(frozen=True, slots=True)
class TelehealthSessionSpec:
    fixture_key: str
    hospital_key: str
    appointment_key: str
    session_status: str


@dataclass(frozen=True, slots=True)
class MedicalDocumentSpec:
    fixture_key: str
    hospital_key: str
    patient_identity_key: str
    uploaded_by_identity_key: str
    document_type: str


@dataclass(frozen=True, slots=True)
class NotificationSpec:
    fixture_key: str
    hospital_key: str
    recipient_identity_key: str
    notification_type: str


@dataclass(frozen=True, slots=True)
class NotificationDeliverySpec:
    fixture_key: str
    hospital_key: str
    notification_key: str
    channel: str
    delivery_status: str


@dataclass(frozen=True, slots=True)
class HospitalConfigurationSpec:
    fixture_key: str
    hospital_key: str
    config_key: str
    config_value: str


@dataclass(frozen=True, slots=True)
class HospitalHolidaySpec:
    fixture_key: str
    hospital_key: str
    holiday_date: date
    holiday_name: str


@dataclass(frozen=True, slots=True)
class ClinicalDatasetSpec:
    """Complete two-hospital dataset covering all 17 strict tenant-owned tables."""

    departments: tuple[DepartmentSpec, ...]
    doctor_departments: tuple[DoctorDepartmentSpec, ...]
    doctor_working_hours: tuple[DoctorWorkingHourSpec, ...]
    doctor_leaves: tuple[DoctorLeaveSpec, ...]
    appointment_slots: tuple[AppointmentSlotSpec, ...]
    appointments: tuple[AppointmentSpec, ...]
    waiting_list_entries: tuple[WaitingListEntrySpec, ...]
    consultations: tuple[ConsultationSpec, ...]
    consultation_notes: tuple[ConsultationNoteSpec, ...]
    prescriptions: tuple[PrescriptionSpec, ...]
    prescription_items: tuple[PrescriptionItemSpec, ...]
    telehealth_sessions: tuple[TelehealthSessionSpec, ...]
    medical_documents: tuple[MedicalDocumentSpec, ...]
    notifications: tuple[NotificationSpec, ...]
    notification_deliveries: tuple[NotificationDeliverySpec, ...]
    hospital_configurations: tuple[HospitalConfigurationSpec, ...]
    hospital_holidays: tuple[HospitalHolidaySpec, ...]


def _build_hospital_slice(
    *,
    suffix: str,
    hospital_key: str,
    doctor_key: str,
    patient_key: str,
    admin_key: str,
) -> dict[str, object]:
    dept_key = f"DEPT_{suffix}"
    slot_key = f"SLOT_{suffix}"
    appt_key = f"APPT_{suffix}"
    cons_key = f"CONS_{suffix}"
    rx_key = f"RX_{suffix}"
    notif_key = f"NOTIF_{suffix}"
    return {
        "department": DepartmentSpec(
            fixture_key=dept_key,
            hospital_key=hospital_key,
            department_name=f"Synthetic Cardiology {suffix}",
        ),
        "doctor_department": DoctorDepartmentSpec(
            fixture_key=f"DOC_DEPT_{suffix}",
            hospital_key=hospital_key,
            doctor_identity_key=doctor_key,
            department_key=dept_key,
        ),
        "doctor_working_hour": DoctorWorkingHourSpec(
            fixture_key=f"WORK_HR_{suffix}",
            hospital_key=hospital_key,
            doctor_identity_key=doctor_key,
            day_of_week=1,
            start_time=time(9, 0),
            end_time=time(17, 0),
        ),
        "doctor_leave": DoctorLeaveSpec(
            fixture_key=f"LEAVE_{suffix}",
            hospital_key=hospital_key,
            doctor_identity_key=doctor_key,
            leave_date=date(2027, 1, 15),
            reason=f"Synthetic Leave {suffix}",
        ),
        "appointment_slot": AppointmentSlotSpec(
            fixture_key=slot_key,
            hospital_key=hospital_key,
            doctor_identity_key=doctor_key,
            slot_date=date(2027, 1, 20),
            start_time=time(10, 0),
            end_time=time(10, 30),
        ),
        "appointment": AppointmentSpec(
            fixture_key=appt_key,
            hospital_key=hospital_key,
            patient_identity_key=patient_key,
            doctor_identity_key=doctor_key,
            slot_key=slot_key,
            status="Scheduled",
        ),
        "waiting_list_entry": WaitingListEntrySpec(
            fixture_key=f"WAIT_{suffix}",
            hospital_key=hospital_key,
            patient_identity_key=patient_key,
            doctor_identity_key=doctor_key,
            department_key=dept_key,
            preferred_date=date(2027, 1, 21),
        ),
        "consultation": ConsultationSpec(
            fixture_key=cons_key,
            hospital_key=hospital_key,
            appointment_key=appt_key,
            doctor_identity_key=doctor_key,
            patient_identity_key=patient_key,
            status="Completed",
        ),
        "consultation_note": ConsultationNoteSpec(
            fixture_key=f"NOTE_{suffix}",
            hospital_key=hospital_key,
            consultation_key=cons_key,
            author_identity_key=doctor_key,
            note_summary=f"Synthetic clinical note {suffix}",
        ),
        "prescription": PrescriptionSpec(
            fixture_key=rx_key,
            hospital_key=hospital_key,
            consultation_key=cons_key,
            doctor_identity_key=doctor_key,
            patient_identity_key=patient_key,
        ),
        "prescription_item": PrescriptionItemSpec(
            fixture_key=f"RX_ITEM_{suffix}",
            hospital_key=hospital_key,
            prescription_key=rx_key,
            medication_name=f"SyntheticMed-{suffix}",
            dosage="10mg once daily",
        ),
        "telehealth_session": TelehealthSessionSpec(
            fixture_key=f"TELE_{suffix}",
            hospital_key=hospital_key,
            appointment_key=appt_key,
            session_status="Scheduled",
        ),
        "medical_document": MedicalDocumentSpec(
            fixture_key=f"DOC_{suffix}",
            hospital_key=hospital_key,
            patient_identity_key=patient_key,
            uploaded_by_identity_key=admin_key,
            document_type="LabReport",
        ),
        "notification": NotificationSpec(
            fixture_key=notif_key,
            hospital_key=hospital_key,
            recipient_identity_key=patient_key,
            notification_type="AppointmentReminder",
        ),
        "notification_delivery": NotificationDeliverySpec(
            fixture_key=f"NOTIF_DEL_{suffix}",
            hospital_key=hospital_key,
            notification_key=notif_key,
            channel="Email",
            delivery_status="Queued",
        ),
        "hospital_configuration": HospitalConfigurationSpec(
            fixture_key=f"CFG_{suffix}",
            hospital_key=hospital_key,
            config_key=f"synthetic.rls.test.{suffix.lower()}",
            config_value=f"value-{suffix}",
        ),
        "hospital_holiday": HospitalHolidaySpec(
            fixture_key=f"HOL_{suffix}",
            hospital_key=hospital_key,
            holiday_date=date(2027, 1, 26),
            holiday_name=f"Synthetic Holiday {suffix}",
        ),
    }


def build_synthetic_clinical_dataset() -> ClinicalDatasetSpec:
    """Return deterministic two-hospital synthetic dataset across all 17 strict tables."""
    a = _build_hospital_slice(
        suffix="A",
        hospital_key="HOSP_A",
        doctor_key="DOCTOR_A",
        patient_key="PATIENT_A",
        admin_key="HOSP_ADMIN_A",
    )
    b = _build_hospital_slice(
        suffix="B",
        hospital_key="HOSP_B",
        doctor_key="DOCTOR_B",
        patient_key="PATIENT_B",
        admin_key="HOSP_ADMIN_B",
    )
    return ClinicalDatasetSpec(
        departments=(a["department"], b["department"]),  # type: ignore[arg-type]
        doctor_departments=(a["doctor_department"], b["doctor_department"]),  # type: ignore[arg-type]
        doctor_working_hours=(a["doctor_working_hour"], b["doctor_working_hour"]),  # type: ignore[arg-type]
        doctor_leaves=(a["doctor_leave"], b["doctor_leave"]),  # type: ignore[arg-type]
        appointment_slots=(a["appointment_slot"], b["appointment_slot"]),  # type: ignore[arg-type]
        appointments=(a["appointment"], b["appointment"]),  # type: ignore[arg-type]
        waiting_list_entries=(a["waiting_list_entry"], b["waiting_list_entry"]),  # type: ignore[arg-type]
        consultations=(a["consultation"], b["consultation"]),  # type: ignore[arg-type]
        consultation_notes=(a["consultation_note"], b["consultation_note"]),  # type: ignore[arg-type]
        prescriptions=(a["prescription"], b["prescription"]),  # type: ignore[arg-type]
        prescription_items=(a["prescription_item"], b["prescription_item"]),  # type: ignore[arg-type]
        telehealth_sessions=(a["telehealth_session"], b["telehealth_session"]),  # type: ignore[arg-type]
        medical_documents=(a["medical_document"], b["medical_document"]),  # type: ignore[arg-type]
        notifications=(a["notification"], b["notification"]),  # type: ignore[arg-type]
        notification_deliveries=(a["notification_delivery"], b["notification_delivery"]),  # type: ignore[arg-type]
        hospital_configurations=(a["hospital_configuration"], b["hospital_configuration"]),  # type: ignore[arg-type]
        hospital_holidays=(a["hospital_holiday"], b["hospital_holiday"]),  # type: ignore[arg-type]
    )
