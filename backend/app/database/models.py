"""Central SQLAlchemy metadata registry importing all 32 models in dependency order.

Importing this module ensures `Base.metadata` discovers every table, column,
foreign key, unique constraint, check constraint, and index for Alembic and tests.
"""

# Wave 1: Identity
# Wave 6: Appointment
from app.modules.appointment.models import Appointment, WaitingListEntry

# Wave 12: Audit
from app.modules.audit.models import AuditEvent, PatientRecordAccessLog

# Wave 7: Consultation
from app.modules.consultation.models import Consultation, ConsultationNote

# Wave 3: Doctor
from app.modules.doctor.models import Doctor, DoctorDepartment, DoctorSpecialization

# Wave 10: Documents
from app.modules.documents.models import (
    DoctorCredentialDocument,
    InvestigationRequest,
    MedicalDocument,
)

# Wave 2: Hospital
from app.modules.hospital.models import (
    Department,
    DepartmentSpecialization,
    GraphCircuitBreakerState,
    Hospital,
    HospitalAdminInvitation,
    HospitalConfiguration,
    HospitalDoctor,
    HospitalMembership,
    HospitalNameChangeRequest,
    HospitalPatient,
    HospitalSpecialization,
    Specialization,
)
from app.modules.identity.models import (
    AuthActionToken,
    DoctorInvitationAuthMethod,
    MFAFactor,
    MFARecoveryCode,
    Role,
    UserAccount,
    UserLocalCredential,
    UserOAuthIdentity,
    UserRole,
)

# Messaging
from app.modules.messaging.models import ConversationThread, ThreadMessage

# Wave 11: Notification
from app.modules.notification.models import (
    DoctorNotificationReceipt,
    DoctorPreference,
    HospitalAnnouncement,
    Notification,
    NotificationDelivery,
)

# Wave 4: Patient
from app.modules.patient.models import (
    Patient,
    PatientAllergy,
    PatientAllergyAssessment,
    PatientConsent,
)

# Wave 8: Prescription
from app.modules.prescription.models import Prescription, PrescriptionItem

# Wave 5: Scheduling
from app.modules.scheduling.models import (
    AppointmentSlot,
    DoctorAvailabilityRequest,
    DoctorLeave,
    DoctorWorkingHour,
    HospitalHoliday,
)

# Wave 9: Telehealth
from app.modules.telehealth.models import TelehealthSession

__all__ = [
    "Appointment",
    "AppointmentSlot",
    "AuditEvent",
    "AuthActionToken",
    "Consultation",
    "ConsultationNote",
    "ConversationThread",
    "Department",
    "DepartmentSpecialization",
    "Doctor",
    "DoctorAvailabilityRequest",
    "DoctorCredentialDocument",
    "DoctorDepartment",
    "DoctorInvitationAuthMethod",
    "DoctorLeave",
    "DoctorNotificationReceipt",
    "DoctorPreference",
    "DoctorSpecialization",
    "DoctorWorkingHour",
    "GraphCircuitBreakerState",
    "Hospital",
    "HospitalAdminInvitation",
    "HospitalAnnouncement",
    "HospitalConfiguration",
    "HospitalDoctor",
    "HospitalHoliday",
    "HospitalMembership",
    "HospitalNameChangeRequest",
    "HospitalPatient",
    "HospitalSpecialization",
    "InvestigationRequest",
    "MFAFactor",
    "MFARecoveryCode",
    "MedicalDocument",
    "Notification",
    "NotificationDelivery",
    "Patient",
    "PatientAllergy",
    "PatientAllergyAssessment",
    "PatientConsent",
    "PatientRecordAccessLog",
    "Prescription",
    "PrescriptionItem",
    "Role",
    "Specialization",
    "TelehealthSession",
    "ThreadMessage",
    "UserAccount",
    "UserLocalCredential",
    "UserOAuthIdentity",
    "UserRole",
    "WaitingListEntry",
]
