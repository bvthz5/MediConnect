"""Canonical status enums aligned with Database Design v2.0 CHECK constraints."""

from enum import StrEnum


class IdentityProvider(StrEnum):
    ENTRA_ID = "EntraID"
    ENTRA_EXTERNAL_ID = "EntraExternalID"


class AccountStatus(StrEnum):
    ACTIVE = "Active"
    DISABLED = "Disabled"
    PENDING = "Pending"
    SUSPENDED = "Suspended"
    DEPROVISIONED = "Deprovisioned"


class HospitalStatus(StrEnum):
    PENDING = "Pending"
    ACTIVE = "Active"
    SUSPENDED = "Suspended"
    INACTIVE = "Inactive"


class DoctorStatus(StrEnum):
    PENDING = "Pending"
    ACTIVE = "Active"
    INACTIVE = "Inactive"


class SlotStatus(StrEnum):
    AVAILABLE = "Available"
    RESERVED = "Reserved"
    BLOCKED = "Blocked"


class AppointmentMode(StrEnum):
    IN_PERSON = "InPerson"
    ONLINE = "Online"


class AppointmentStatus(StrEnum):
    BOOKED = "Booked"
    COMPLETED = "Completed"
    CANCELLED = "Cancelled"
    NO_SHOW = "NoShow"


class WaitingListStatus(StrEnum):
    WAITING = "Waiting"
    NOTIFIED = "Notified"
    FULFILLED = "Fulfilled"
    CANCELLED = "Cancelled"


class ConsultationStatus(StrEnum):
    OPEN = "Open"
    COMPLETED = "Completed"


class PrescriptionStatus(StrEnum):
    ISSUED = "Issued"
    AMENDED = "Amended"
    WITHDRAWN = "Withdrawn"


class TelehealthSessionStatus(StrEnum):
    SCHEDULED = "Scheduled"
    STARTED = "Started"
    COMPLETED = "Completed"
    FAILED = "Failed"


class ConsentType(StrEnum):
    PRIVACY_NOTICE = "PrivacyNotice"
    SMS_REMINDERS = "SmsReminders"
    EMAIL_REMINDERS = "EmailReminders"


class NotificationType(StrEnum):
    CONFIRMATION = "Confirmation"
    REMINDER_24H = "Reminder24h"
    REMINDER_1H = "Reminder1h"
    CANCELLATION = "Cancellation"
    WAITING_LIST = "WaitingList"


class NotificationChannel(StrEnum):
    SMS = "SMS"
    EMAIL = "Email"


class NotificationStatus(StrEnum):
    QUEUED = "Queued"
    SENT = "Sent"
    FAILED = "Failed"
    CANCELLED = "Cancelled"


class AvailabilityRequestType(StrEnum):
    PLANNED_UNAVAILABILITY = "PlannedUnavailability"
    EMERGENCY_UNAVAILABILITY = "EmergencyUnavailability"
    TEMPORARY_SCHEDULE_CHANGE = "TemporaryScheduleChange"


class AvailabilityRequestStatus(StrEnum):
    PENDING = "Pending"
    APPROVED = "Approved"
    REJECTED = "Rejected"
    EMERGENCY_REPORTED = "EmergencyReported"
    RESOLVED = "Resolved"
    WITHDRAWN = "Withdrawn"


class DeliveryStatus(StrEnum):
    ACCEPTED = "Accepted"
    DELIVERED = "Delivered"
    FAILED = "Failed"


class AccessAction(StrEnum):
    VIEW = "View"
    CREATE = "Create"
    UPDATE = "Update"
