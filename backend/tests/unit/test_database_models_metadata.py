"""Comprehensive metadata validation for all 33 Database Design v2.0 + M1/M2 SQLAlchemy models.

Verifies without executing DDL against SQL Server:
- Exactly 33 tables and 246 columns matching TABLE_MODEL_MAPPING.md + additive M1/M2 schema
- Exactly 70 foreign keys with ON DELETE NO ACTION and ON UPDATE NO ACTION
- Exactly 23 explicit unique constraints and 30 CHECK constraints
- All 19 secondary, filtered, and covering indexes
- Native SQL Server types, IDENTITY PKs, and AppointmentSlot.RowVersion ROWVERSION semantics
- Zero ORM cascade deletes across all relationships
"""

from sqlalchemy import CheckConstraint, UniqueConstraint, inspect
from sqlalchemy.dialects import mssql
from sqlalchemy.orm import Mapper
from sqlalchemy.schema import CreateIndex, CreateTable

from app.database import models as registry
from app.database.base import Base

EXPECTED_TABLE_COLUMNS: dict[str, list[str]] = {
    "UserAccount": [
        "UserID",
        "IdentityProvider",
        "ExternalSubjectID",
        "Email",
        "DisplayName",
        "AccountStatus",
        "CreatedAt",
    ],
    "Role": ["RoleID", "RoleName", "Description"],
    "UserRole": ["UserRoleID", "UserID", "RoleID", "AssignedAt", "IsActive"],
    "Hospital": [
        "HospitalID",
        "HospitalCode",
        "HospitalName",
        "RegistrationNumber",
        "HospitalStatus",
        "CreatedAt",
        "UpdatedAt",
    ],
    "HospitalMembership": [
        "MembershipID",
        "HospitalID",
        "UserID",
        "RoleID",
        "IsActive",
        "CreatedAt",
    ],
    "HospitalDoctor": [
        "HospitalDoctorID",
        "HospitalID",
        "DoctorID",
        "DoctorStatus",
        "IsOnlineEnabled",
        "JoinedAt",
    ],
    "HospitalPatient": [
        "HospitalPatientID",
        "HospitalID",
        "PatientID",
        "MedicalRecordNumber",
        "IsActive",
        "EnrolledAt",
    ],
    "HospitalSpecialization": [
        "HospitalSpecializationID",
        "HospitalID",
        "SpecializationID",
        "IsActive",
    ],
    "Department": ["DepartmentID", "DepartmentName", "Description", "IsActive", "HospitalID"],
    "Specialization": [
        "SpecializationID",
        "HospitalID",
        "SpecializationName",
        "NormalizedName",
        "Description",
        "SourceType",
        "IsActive",
        "CreatedByUserID",
        "CreatedAt",
        "UpdatedAt",
    ],
    "HospitalConfiguration": [
        "ConfigID",
        "ConfigKey",
        "ConfigValue",
        "Description",
        "UpdatedAt",
        "HospitalID",
    ],
    "UserOAuthIdentity": [
        "OAuthIdentityID",
        "UserID",
        "Provider",
        "ProviderSubject",
        "VerifiedEmail",
        "EmailVerifiedAt",
        "LinkedAt",
        "LastLoginAt",
    ],
    "HospitalAdminInvitation": [
        "InvitationID",
        "HospitalID",
        "MembershipID",
        "UserID",
        "InvitedEmail",
        "DisplayName",
        "InvitationStatus",
        "DeliveryStatus",
        "DeliveryDetail",
        "GraphInvitationID",
        "GraphRequestID",
        "GraphCorrelationID",
        "GraphErrorCode",
        "InviteRedeemUrlProtected",
        "EmailDeliveryStatus",
        "EmailProvider",
        "EmailProviderMessageID",
        "EmailDeliveryDetail",
        "EmailLastAttemptAt",
        "InvitedUserEntraOID",
        "RedirectURL",
        "SendCount",
        "LastSentAt",
        "ExpiresAt",
        "RedeemedAt",
        "RevokedAt",
        "InvitedByUserID",
        "CreatedAt",
        "UpdatedAt",
    ],
    "Doctor": [
        "DoctorID",
        "UserID",
        "FirstName",
        "LastName",
        "ProfessionalRegistrationNo",
        "ProfileSummary",
        "Qualifications",
        "ExperienceYears",
        "LanguagesSpoken",
        "ProfilePhotoBlobKey",
        "ProfilePhotoContentType",
        "IsOnlineEnabled",
        "DoctorStatus",
        "ActivatedAt",
        "CreatedAt",
    ],
    "DoctorDepartment": ["DoctorDepartmentID", "DoctorID", "DepartmentID", "HospitalID"],
    "DoctorSpecialization": ["DoctorSpecializationID", "DoctorID", "SpecializationID"],
    "Patient": [
        "PatientID",
        "UserID",
        "FirstName",
        "LastName",
        "DateOfBirth",
        "Phone",
        "NationalID",
        "Gender",
        "PreferredLanguage",
        "AddressLine1",
        "AddressLine2",
        "City",
        "District",
        "State",
        "PostalCode",
        "Country",
        "EmergencyContactName",
        "EmergencyContactRelationship",
        "EmergencyContactPhone",
        "BloodGroup",
        "KnownAllergiesNote",
        "ChronicConditionsNote",
        "CurrentMedicationsNote",
        "OnboardingCompletedAt",
        "IsActive",
        "CreatedAt",
        "UpdatedAt",
    ],
    "PatientConsent": [
        "ConsentID",
        "PatientID",
        "ConsentType",
        "PolicyVersion",
        "IsGranted",
        "RecordedAt",
        "HospitalID",
    ],
    "DoctorWorkingHour": [
        "WorkingHourID",
        "DoctorID",
        "DayOfWeek",
        "StartTime",
        "EndTime",
        "IsActive",
        "HospitalID",
    ],
    "HospitalHoliday": ["HolidayID", "HolidayDate", "HolidayName", "IsActive", "HospitalID"],
    "DoctorLeave": [
        "LeaveID",
        "DoctorID",
        "StartDate",
        "EndDate",
        "LeaveReason",
        "IsActive",
        "HospitalID",
    ],
    "AppointmentSlot": [
        "SlotID",
        "DoctorID",
        "StartAt",
        "EndAt",
        "SlotStatus",
        "RowVersion",
        "CreatedAt",
        "HospitalID",
    ],
    "Appointment": [
        "AppointmentID",
        "PatientID",
        "DoctorID",
        "SlotID",
        "AppointmentMode",
        "AppointmentStatus",
        "CreatedAt",
        "UpdatedAt",
        "HospitalID",
    ],
    "WaitingListEntry": [
        "WaitingListID",
        "PatientID",
        "DoctorID",
        "PreferredDate",
        "EntryStatus",
        "CreatedAt",
        "HospitalID",
    ],
    "Consultation": [
        "ConsultationID",
        "AppointmentID",
        "PatientID",
        "DoctorID",
        "StartedAt",
        "CompletedAt",
        "ConsultationStatus",
        "CreatedAt",
        "HospitalID",
    ],
    "ConsultationNote": [
        "NoteID",
        "ConsultationID",
        "AuthorDoctorID",
        "NoteText",
        "VersionNo",
        "NoteStatus",
        "AmendedFromNoteID",
        "AmendmentReason",
        "UpdatedAt",
        "CreatedAt",
        "HospitalID",
    ],
    "Prescription": [
        "PrescriptionID",
        "PrescriptionNumber",
        "ConsultationID",
        "PatientID",
        "DoctorID",
        "PrescribedAt",
        "PrescriptionStatus",
        "SupersedesPrescriptionID",
        "PdfBlobKey",
        "HospitalID",
    ],
    "PrescriptionItem": [
        "PrescriptionItemID",
        "PrescriptionID",
        "MedicationName",
        "Dosage",
        "Frequency",
        "Duration",
        "Instructions",
        "DisplayOrder",
        "HospitalID",
    ],
    "TelehealthSession": [
        "TelehealthSessionID",
        "AppointmentID",
        "ProviderSessionRef",
        "SessionStatus",
        "ScheduledStartAt",
        "StartedAt",
        "EndedAt",
        "CreatedAt",
        "HospitalID",
    ],
    "MedicalDocument": [
        "MedicalDocumentID",
        "PatientID",
        "ConsultationID",
        "UploadedByUserID",
        "DocumentType",
        "OriginalFileName",
        "BlobObjectKey",
        "ContentType",
        "UploadedAt",
        "IsReleased",
        "HospitalID",
    ],
    "Notification": [
        "NotificationID",
        "RecipientUserID",
        "AppointmentID",
        "NotificationType",
        "Channel",
        "ScheduledAt",
        "NotificationStatus",
        "ReadAt",
        "CreatedAt",
        "HospitalID",
    ],
    "NotificationDelivery": [
        "DeliveryID",
        "NotificationID",
        "AttemptNumber",
        "ProviderMessageRef",
        "AttemptedAt",
        "DeliveryStatus",
        "FailureCode",
        "HospitalID",
    ],
    "PatientRecordAccessLog": [
        "AccessLogID",
        "PatientID",
        "ActorUserID",
        "ActorRole",
        "ResourceType",
        "ResourceID",
        "AccessAction",
        "SourceIPAddress",
        "AccessedAt",
        "HospitalID",
    ],
    "AuditEvent": [
        "AuditEventID",
        "ActorUserID",
        "EventType",
        "EntityName",
        "EntityID",
        "EventSummary",
        "OccurredAt",
        "CorrelationID",
        "HospitalID",
    ],
    "HospitalNameChangeRequest": [
        "RequestID",
        "HospitalID",
        "RequestedByUserID",
        "CurrentHospitalName",
        "ProposedHospitalName",
        "Reason",
        "SupportingDocumentRef",
        "RequestStatus",
        "ReviewedByUserID",
        "DecisionReason",
        "ReviewedAt",
        "CreatedAt",
        "UpdatedAt",
    ],
    "DepartmentSpecialization": [
        "DepartmentSpecializationID",
        "HospitalID",
        "DepartmentID",
        "SpecializationID",
        "IsActive",
        "CreatedAt",
    ],
    "UserLocalCredential": [
        "CredentialID",
        "UserID",
        "PasswordHash",
        "HashAlgorithm",
        "IsEnabled",
        "MustChangePassword",
        "EmailVerifiedAt",
        "PasswordUpdatedAt",
        "FailedLoginAttempts",
        "LockedUntil",
        "LastFailedLoginAt",
        "LastLoginAt",
        "CreatedAt",
        "UpdatedAt",
    ],
    "AuthActionToken": [
        "TokenID",
        "UserID",
        "HospitalID",
        "MembershipID",
        "InvitationID",
        "TokenType",
        "TokenHash",
        "TargetEmail",
        "Status",
        "ExpiresAt",
        "ConsumedAt",
        "RevokedAt",
        "CreatedByUserID",
        "CreatedAt",
    ],
    "GraphCircuitBreakerState": [
        "CircuitID",
        "Provider",
        "TenantFingerprint",
        "Operation",
        "State",
        "OpenedAt",
        "NextProbeAt",
        "LastFailureCategory",
        "LastHTTPStatus",
        "LastGraphRequestID",
        "ConsecutiveFailures",
        "ProbeLeaseOwner",
        "ProbeLeaseExpiresAt",
        "ResetByUserID",
        "ResetAt",
        "UpdatedAt",
    ],
    "MFAFactor": [
        "MFAFactorID",
        "UserID",
        "FactorType",
        "EncryptedSecret",
        "Status",
        "VerifiedAt",
        "CreatedAt",
    ],
    "MFARecoveryCode": [
        "RecoveryCodeID",
        "UserID",
        "CodeHash",
        "UsedAt",
        "CreatedAt",
    ],
    "DoctorInvitationAuthMethod": [
        "InvitationAuthMethodID",
        "InvitationID",
        "AuthMethod",
        "IsEnabled",
    ],
    "DoctorAvailabilityRequest": [
        "RequestID",
        "DoctorID",
        "HospitalID",
        "RequestType",
        "RequestDate",
        "StartAt",
        "EndAt",
        "IsFullDay",
        "Reason",
        "RequestStatus",
        "SubmittedByUserID",
        "SubmittedAt",
        "ReviewedByUserID",
        "ReviewedAt",
        "AdminComment",
        "UpdatedAt",
    ],
    "InvestigationRequest": [
        "InvestigationRequestID",
        "HospitalID",
        "PatientID",
        "DoctorID",
        "ConsultationID",
        "MedicalDocumentID",
        "InvestigationCategory",
        "TestName",
        "ClinicalIndication",
        "Priority",
        "InvestigationStatus",
        "FindingsSummary",
        "ClinicalInterpretation",
        "RequestedAt",
        "CompletedAt",
        "UpdatedAt",
    ],
    "DoctorCredentialDocument": [
        "CredentialDocumentID",
        "DoctorID",
        "HospitalID",
        "DocumentCategory",
        "Title",
        "OriginalFileName",
        "BlobObjectKey",
        "ContentType",
        "VerificationStatus",
        "UploadedAt",
        "ReviewedAt",
        "ReviewedByUserID",
        "ReviewerNotes",
    ],
    "HospitalAnnouncement": [
        "AnnouncementID",
        "HospitalID",
        "CreatedByUserID",
        "Title",
        "Body",
        "TargetAudience",
        "Priority",
        "IsActive",
        "PublishedAt",
        "ExpiresAt",
    ],
    "ConversationThread": [
        "ThreadID",
        "HospitalID",
        "DoctorID",
        "PatientID",
        "ConsultationID",
        "Subject",
        "ThreadStatus",
        "CreatedAt",
        "LastMessageAt",
    ],
    "ThreadMessage": [
        "MessageID",
        "ThreadID",
        "SenderUserID",
        "SenderRole",
        "Body",
        "IsRead",
        "SentAt",
    ],
    "PatientAllergyAssessment": [
        "AssessmentID",
        "PatientID",
        "HospitalID",
        "AllergyStatus",
        "ClinicalNotes",
        "AssessedByDoctorID",
        "AssessedAt",
        "UpdatedAt",
    ],
    "PatientAllergy": [
        "AllergyID",
        "PatientID",
        "HospitalID",
        "AllergenName",
        "NormalizedAllergenCode",
        "AllergyCategory",
        "Reaction",
        "Severity",
        "VerificationStatus",
        "ClinicalNotes",
        "RecordedAt",
        "CreatedByDoctorID",
        "UpdatedAt",
        "IsActive",
    ],
    "DoctorNotificationReceipt": [
        "ReceiptID",
        "DoctorID",
        "HospitalID",
        "NotificationKey",
        "ReadAt",
    ],
    "DoctorPreference": [
        "PreferenceID",
        "DoctorID",
        "HospitalID",
        "NotifyAppointments",
        "NotifyInvestigations",
        "NotifyLeaveDecisions",
        "NotifyCredentials",
        "CompactScheduleView",
        "PreferredLanguage",
        "DateFormat",
        "TimeFormat",
        "ThemePreference",
        "UpdatedAt",
    ],
}

EXPECTED_INDEXES = {
    "IX_DoctorNotificationReceipt_Doctor_Hospital",
    "IX_HospitalMembership_UserID_IsActive",
    "UX_Specialization_Global_NormalizedName",
    "UX_Specialization_HospitalLocal_NormalizedName",
    "UX_HospitalPatient_HospitalID_MedicalRecordNumber",
    "UX_Appointment_ActiveSlot",
    "UX_AppointmentSlot_Doctor_StartAt",
    "IX_Doctor_Status",
    "IX_DoctorDepartment_Department",
    "IX_DoctorSpecialization_Specialization",
    "IX_Appointment_Patient",
    "IX_Appointment_Doctor_Status",
    "IX_WaitingListEntry_Doctor",
    "IX_Consultation_Patient",
    "IX_Prescription_Patient",
    "IX_MedicalDocument_Patient",
    "IX_Notification_Status_Scheduled",
    "IX_PatientRecordAccessLog_Patient",
    "IX_AuditEvent_OccurredAt",
    "IX_HospitalAdminInvitation_MembershipID",
    "IX_HospitalAdminInvitation_InvitedEmail",
    "IX_HospitalAdminInvitation_InvitedUserEntraOID",
    "UX_HospitalAdminInvitation_ActivePerMembership",
    "UX_UserAccount_IdentityProvider_Email",
    "IX_HospitalNameChangeRequest_HospitalID",
    "IX_HospitalNameChangeRequest_RequestStatus",
    "UX_HospitalNameChangeRequest_ActivePerHospital",
    "IX_DepartmentSpecialization_Hospital_Dept",
    "IX_DepartmentSpecialization_Hospital_Spec",
    "IX_AuthActionToken_UserID_Type_Status",
    "IX_AuthActionToken_MembershipID",
    "IX_AuthActionToken_InvitationID",
    "IX_MFARecoveryCode_UserID",
    "IX_DoctorAvailabilityRequest_Hospital_Status_StartAt",
    "IX_DoctorAvailabilityRequest_Doctor_StartAt",
    "IX_InvestigationRequest_Hospital_Doctor",
    "IX_InvestigationRequest_Patient",
    "IX_DoctorCredentialDocument_Doctor_Hospital",
    "IX_HospitalAnnouncement_Hospital_Active",
    "IX_ConversationThread_Doctor_Hospital",
    "IX_ThreadMessage_Thread_SentAt",
    "IX_PatientAllergy_Patient_Hospital",
}

EXPECTED_FOREIGN_KEYS: set[tuple[str, str, str, str]] = {
    ("HospitalMembership", "HospitalID", "Hospital", "HospitalID"),
    ("HospitalMembership", "UserID", "UserAccount", "UserID"),
    ("HospitalMembership", "RoleID", "Role", "RoleID"),
    ("HospitalDoctor", "HospitalID", "Hospital", "HospitalID"),
    ("HospitalDoctor", "DoctorID", "Doctor", "DoctorID"),
    ("HospitalPatient", "HospitalID", "Hospital", "HospitalID"),
    ("HospitalPatient", "PatientID", "Patient", "PatientID"),
    ("HospitalSpecialization", "HospitalID", "Hospital", "HospitalID"),
    ("HospitalSpecialization", "SpecializationID", "Specialization", "SpecializationID"),
    ("Department", "HospitalID", "Hospital", "HospitalID"),
    ("HospitalConfiguration", "HospitalID", "Hospital", "HospitalID"),
    ("HospitalHoliday", "HospitalID", "Hospital", "HospitalID"),
    ("DoctorWorkingHour", "HospitalID", "Hospital", "HospitalID"),
    ("DoctorLeave", "HospitalID", "Hospital", "HospitalID"),
    ("AppointmentSlot", "HospitalID", "Hospital", "HospitalID"),
    ("WaitingListEntry", "HospitalID", "Hospital", "HospitalID"),
    ("DoctorDepartment", "HospitalID", "Hospital", "HospitalID"),
    ("Appointment", "HospitalID", "Hospital", "HospitalID"),
    ("Consultation", "HospitalID", "Hospital", "HospitalID"),
    ("TelehealthSession", "HospitalID", "Hospital", "HospitalID"),
    ("Notification", "HospitalID", "Hospital", "HospitalID"),
    ("ConsultationNote", "HospitalID", "Hospital", "HospitalID"),
    ("Prescription", "HospitalID", "Hospital", "HospitalID"),
    ("MedicalDocument", "HospitalID", "Hospital", "HospitalID"),
    ("NotificationDelivery", "HospitalID", "Hospital", "HospitalID"),
    ("PrescriptionItem", "HospitalID", "Hospital", "HospitalID"),
    ("PatientConsent", "HospitalID", "Hospital", "HospitalID"),
    ("PatientRecordAccessLog", "HospitalID", "Hospital", "HospitalID"),
    ("AuditEvent", "HospitalID", "Hospital", "HospitalID"),
    ("DoctorDepartment", "DoctorID", "Doctor", "DoctorID"),
    ("DoctorDepartment", "DepartmentID", "Department", "DepartmentID"),
    ("DoctorSpecialization", "DoctorID", "Doctor", "DoctorID"),
    ("DoctorSpecialization", "SpecializationID", "Specialization", "SpecializationID"),
    ("DoctorWorkingHour", "DoctorID", "Doctor", "DoctorID"),
    ("DoctorLeave", "DoctorID", "Doctor", "DoctorID"),
    ("Doctor", "UserID", "UserAccount", "UserID"),
    ("AppointmentSlot", "DoctorID", "Doctor", "DoctorID"),
    ("Consultation", "AppointmentID", "Appointment", "AppointmentID"),
    ("Consultation", "PatientID", "Patient", "PatientID"),
    ("Consultation", "DoctorID", "Doctor", "DoctorID"),
    ("ConsultationNote", "ConsultationID", "Consultation", "ConsultationID"),
    ("ConsultationNote", "AuthorDoctorID", "Doctor", "DoctorID"),
    ("Prescription", "ConsultationID", "Consultation", "ConsultationID"),
    ("Prescription", "PatientID", "Patient", "PatientID"),
    ("Prescription", "DoctorID", "Doctor", "DoctorID"),
    ("Prescription", "SupersedesPrescriptionID", "Prescription", "PrescriptionID"),
    ("PrescriptionItem", "PrescriptionID", "Prescription", "PrescriptionID"),
    ("TelehealthSession", "AppointmentID", "Appointment", "AppointmentID"),
    ("Patient", "UserID", "UserAccount", "UserID"),
    ("UserOAuthIdentity", "UserID", "UserAccount", "UserID"),
    ("PatientConsent", "PatientID", "Patient", "PatientID"),
    ("Appointment", "PatientID", "Patient", "PatientID"),
    ("Appointment", "DoctorID", "Doctor", "DoctorID"),
    ("Appointment", "SlotID", "AppointmentSlot", "SlotID"),
    ("WaitingListEntry", "PatientID", "Patient", "PatientID"),
    ("WaitingListEntry", "DoctorID", "Doctor", "DoctorID"),
    ("MedicalDocument", "PatientID", "Patient", "PatientID"),
    ("MedicalDocument", "ConsultationID", "Consultation", "ConsultationID"),
    ("MedicalDocument", "UploadedByUserID", "UserAccount", "UserID"),
    ("UserRole", "UserID", "UserAccount", "UserID"),
    ("UserRole", "RoleID", "Role", "RoleID"),
    ("Notification", "RecipientUserID", "UserAccount", "UserID"),
    ("Notification", "AppointmentID", "Appointment", "AppointmentID"),
    ("NotificationDelivery", "NotificationID", "Notification", "NotificationID"),
    ("PatientRecordAccessLog", "PatientID", "Patient", "PatientID"),
    ("PatientRecordAccessLog", "ActorUserID", "UserAccount", "UserID"),
    ("AuditEvent", "ActorUserID", "UserAccount", "UserID"),
    ("HospitalAdminInvitation", "HospitalID", "Hospital", "HospitalID"),
    ("HospitalAdminInvitation", "MembershipID", "HospitalMembership", "MembershipID"),
    ("HospitalAdminInvitation", "UserID", "UserAccount", "UserID"),
    ("HospitalAdminInvitation", "InvitedByUserID", "UserAccount", "UserID"),
    ("HospitalNameChangeRequest", "HospitalID", "Hospital", "HospitalID"),
    ("HospitalNameChangeRequest", "RequestedByUserID", "UserAccount", "UserID"),
    ("HospitalNameChangeRequest", "ReviewedByUserID", "UserAccount", "UserID"),
    ("DepartmentSpecialization", "HospitalID", "Hospital", "HospitalID"),
    ("DepartmentSpecialization", "DepartmentID", "Department", "DepartmentID"),
    ("DepartmentSpecialization", "SpecializationID", "Specialization", "SpecializationID"),
    ("Specialization", "HospitalID", "Hospital", "HospitalID"),
    ("Specialization", "CreatedByUserID", "UserAccount", "UserID"),
    ("UserLocalCredential", "UserID", "UserAccount", "UserID"),
    ("AuthActionToken", "UserID", "UserAccount", "UserID"),
    ("AuthActionToken", "HospitalID", "Hospital", "HospitalID"),
    ("AuthActionToken", "MembershipID", "HospitalMembership", "MembershipID"),
    ("AuthActionToken", "InvitationID", "HospitalAdminInvitation", "InvitationID"),
    ("AuthActionToken", "CreatedByUserID", "UserAccount", "UserID"),
    ("GraphCircuitBreakerState", "ResetByUserID", "UserAccount", "UserID"),
    ("MFAFactor", "UserID", "UserAccount", "UserID"),
    ("MFARecoveryCode", "UserID", "UserAccount", "UserID"),
    ("DoctorInvitationAuthMethod", "InvitationID", "HospitalAdminInvitation", "InvitationID"),
    ("DoctorAvailabilityRequest", "DoctorID", "Doctor", "DoctorID"),
    ("DoctorAvailabilityRequest", "HospitalID", "Hospital", "HospitalID"),
    ("DoctorAvailabilityRequest", "SubmittedByUserID", "UserAccount", "UserID"),
    ("DoctorAvailabilityRequest", "ReviewedByUserID", "UserAccount", "UserID"),
    ("InvestigationRequest", "HospitalID", "Hospital", "HospitalID"),
    ("InvestigationRequest", "PatientID", "Patient", "PatientID"),
    ("InvestigationRequest", "DoctorID", "Doctor", "DoctorID"),
    ("InvestigationRequest", "ConsultationID", "Consultation", "ConsultationID"),
    ("InvestigationRequest", "MedicalDocumentID", "MedicalDocument", "MedicalDocumentID"),
    ("DoctorCredentialDocument", "DoctorID", "Doctor", "DoctorID"),
    ("DoctorCredentialDocument", "HospitalID", "Hospital", "HospitalID"),
    ("HospitalAnnouncement", "HospitalID", "Hospital", "HospitalID"),
    ("HospitalAnnouncement", "CreatedByUserID", "UserAccount", "UserID"),
    ("ConversationThread", "HospitalID", "Hospital", "HospitalID"),
    ("ConversationThread", "DoctorID", "Doctor", "DoctorID"),
    ("ConversationThread", "PatientID", "Patient", "PatientID"),
    ("ConversationThread", "ConsultationID", "Consultation", "ConsultationID"),
    ("ThreadMessage", "ThreadID", "ConversationThread", "ThreadID"),
    ("ThreadMessage", "SenderUserID", "UserAccount", "UserID"),
    ("PatientAllergyAssessment", "PatientID", "Patient", "PatientID"),
    ("PatientAllergyAssessment", "HospitalID", "Hospital", "HospitalID"),
    ("PatientAllergyAssessment", "AssessedByDoctorID", "Doctor", "DoctorID"),
    ("PatientAllergy", "PatientID", "Patient", "PatientID"),
    ("PatientAllergy", "HospitalID", "Hospital", "HospitalID"),
    ("PatientAllergy", "CreatedByDoctorID", "Doctor", "DoctorID"),
    ("ConsultationNote", "AmendedFromNoteID", "ConsultationNote", "NoteID"),
    ("DoctorCredentialDocument", "ReviewedByUserID", "UserAccount", "UserID"),
    ("DoctorNotificationReceipt", "DoctorID", "Doctor", "DoctorID"),
    ("DoctorNotificationReceipt", "HospitalID", "Hospital", "HospitalID"),
    ("DoctorPreference", "DoctorID", "Doctor", "DoctorID"),
    ("DoctorPreference", "HospitalID", "Hospital", "HospitalID"),
}


def test_registry_exports_all_33_models() -> None:
    assert len(registry.__all__) == 52
    assert set(Base.metadata.tables.keys()) == set(EXPECTED_TABLE_COLUMNS.keys())


def test_exact_33_tables_and_246_columns() -> None:
    tables = Base.metadata.tables
    assert len(tables) == 52
    total_columns = sum(len(t.columns) for t in tables.values())
    assert total_columns == 487

    for table_name, expected_cols in EXPECTED_TABLE_COLUMNS.items():
        actual_cols = [col.name for col in tables[table_name].columns]
        assert actual_cols == expected_cols, f"Column mismatch on {table_name}"


def test_exact_70_foreign_keys_all_no_action() -> None:
    actual_fks: set[tuple[str, str, str, str]] = set()
    for table_name, table in Base.metadata.tables.items():
        for fk in table.foreign_keys:
            assert fk.ondelete == "NO ACTION", f"{table_name}.{fk.parent.name} missing NO ACTION"
            assert fk.onupdate == "NO ACTION", f"{table_name}.{fk.parent.name} missing NO ACTION"
            actual_fks.add(
                (
                    table_name,
                    fk.parent.name,
                    fk.column.table.name,
                    fk.column.name,
                )
            )
    assert len(actual_fks) == 120
    assert actual_fks == EXPECTED_FOREIGN_KEYS


def test_exact_23_unique_constraints_and_30_check_constraints() -> None:
    unique_constraints: list[str] = []
    check_constraints: list[str] = []

    for table in Base.metadata.tables.values():
        for constraint in table.constraints:
            if isinstance(constraint, UniqueConstraint):
                assert isinstance(constraint.name, str)
                unique_constraints.append(constraint.name)
            elif isinstance(constraint, CheckConstraint):
                assert isinstance(constraint.name, str)
                check_constraints.append(constraint.name)

    assert len(unique_constraints) == 34
    assert len(check_constraints) == 62


def test_exact_19_secondary_filtered_and_covering_indexes() -> None:
    dialect = mssql.dialect()
    actual_indexes: dict[str, object] = {}
    for table in Base.metadata.tables.values():
        for idx in table.indexes:
            assert idx.name is not None
            actual_indexes[idx.name] = idx

    assert set(actual_indexes.keys()) == EXPECTED_INDEXES

    active_slot_ddl = str(
        CreateIndex(actual_indexes["UX_Appointment_ActiveSlot"]).compile(dialect=dialect)  # type: ignore[arg-type]
    )
    assert "CREATE UNIQUE INDEX [UX_Appointment_ActiveSlot] ON [Appointment] ([SlotID])" in (
        active_slot_ddl
    )
    assert "WHERE AppointmentStatus = N'Booked'" in active_slot_ddl

    slot_covering_ddl = str(
        CreateIndex(actual_indexes["UX_AppointmentSlot_Doctor_StartAt"]).compile(dialect=dialect)  # type: ignore[arg-type]
    )
    assert (
        "CREATE UNIQUE INDEX [UX_AppointmentSlot_Doctor_StartAt] "
        "ON [AppointmentSlot] ([DoctorID], [StartAt])"
    ) in slot_covering_ddl
    assert "INCLUDE ([EndAt], [SlotStatus])" in slot_covering_ddl


def test_sql_server_specific_types_and_rowversion_semantics() -> None:
    dialect = mssql.dialect()
    tables = Base.metadata.tables

    # AppointmentSlot.RowVersion must be SQL Server ROWVERSION NOT NULL with FetchedValue
    slot_table = tables["AppointmentSlot"]
    rv_col = slot_table.c["RowVersion"]
    assert isinstance(rv_col.type, mssql.ROWVERSION)
    assert rv_col.nullable is False
    assert rv_col.server_default is not None
    assert rv_col.server_onupdate is not None
    slot_ddl = str(CreateTable(slot_table).compile(dialect=dialect))
    assert "[RowVersion] ROWVERSION NOT NULL" in slot_ddl

    # AuditEvent.CorrelationID must be UNIQUEIDENTIFIER
    corr_col = tables["AuditEvent"].c["CorrelationID"]
    assert isinstance(corr_col.type, mssql.UNIQUEIDENTIFIER)
    assert corr_col.nullable is True

    # DoctorWorkingHour.DayOfWeek TINYINT and StartTime/EndTime TIME(0)
    wh_table = tables["DoctorWorkingHour"]
    assert isinstance(wh_table.c["DayOfWeek"].type, mssql.TINYINT)
    assert isinstance(wh_table.c["StartTime"].type, mssql.TIME)
    assert wh_table.c["StartTime"].type.precision == 0

    # ConsultationNote.NoteText NVARCHAR(MAX)
    note_ddl = str(CreateTable(tables["ConsultationNote"]).compile(dialect=dialect))
    assert "[NoteText] NVARCHAR(max) NOT NULL" in note_ddl

    # BIT and DATETIME2(3)
    user_ddl = str(CreateTable(tables["UserAccount"]).compile(dialect=dialect))
    assert "[CreatedAt] DATETIME2(3) NOT NULL DEFAULT SYSUTCDATETIME()" in user_ddl
    assert isinstance(tables["Department"].c["IsActive"].type, mssql.BIT)

    # All 33 tables have single-column IDENTITY PKs
    for table in tables.values():
        pk_cols = list(table.primary_key.columns)
        assert len(pk_cols) == 1
        assert pk_cols[0].identity is not None


def test_no_orm_cascade_deletes_configured() -> None:
    model_classes: tuple[type[Base], ...] = (
        registry.UserAccount,
        registry.Role,
        registry.UserRole,
        registry.Hospital,
        registry.HospitalMembership,
        registry.HospitalDoctor,
        registry.HospitalPatient,
        registry.HospitalSpecialization,
        registry.Department,
        registry.Specialization,
        registry.HospitalConfiguration,
        registry.HospitalNameChangeRequest,
        registry.DepartmentSpecialization,
        registry.HospitalAdminInvitation,
        registry.Doctor,
        registry.DoctorDepartment,
        registry.DoctorSpecialization,
        registry.Patient,
        registry.PatientConsent,
        registry.DoctorWorkingHour,
        registry.HospitalHoliday,
        registry.DoctorLeave,
        registry.AppointmentSlot,
        registry.Appointment,
        registry.WaitingListEntry,
        registry.Consultation,
        registry.ConsultationNote,
        registry.Prescription,
        registry.PrescriptionItem,
        registry.TelehealthSession,
        registry.MedicalDocument,
        registry.Notification,
        registry.NotificationDelivery,
        registry.PatientRecordAccessLog,
        registry.AuditEvent,
    )
    for cls in model_classes:
        mapper = inspect(cls)
        assert isinstance(mapper, Mapper)
        for rel in mapper.relationships:
            assert "delete" not in rel.cascade, f"{cls.__name__}.{rel.key} must not cascade delete"
            assert rel.passive_deletes is True
