"""Canonical application-level key registry for dbo.HospitalConfiguration (Option A)."""

from dataclasses import dataclass

from app.core.exceptions import DomainValidationError, ErrorDetail


@dataclass(frozen=True, slots=True)
class CanonicalConfigKeySpec:
    """Metadata and constraints for one approved dbo.HospitalConfiguration key."""

    key: str
    required: bool
    max_length: int
    description: str


KEY_PROFILE_NAME = "hospital.profile.name"
KEY_PROFILE_REGISTRATION = "hospital.profile.registration_number"
KEY_PROFILE_TYPE = "hospital.profile.hospital_type"
KEY_PROFILE_DESCRIPTION = "hospital.profile.description"
KEY_PROFILE_LOGO_URL = "hospital.profile.logo_url"
KEY_PROFILE_IMAGE_BLOB_KEY = "hospital.profile.image_blob_key"
KEY_PROFILE_IMAGE_CONTENT_TYPE = "hospital.profile.image_content_type"
KEY_CONTACT_EMAIL = "hospital.contact.email"
KEY_CONTACT_PHONE = "hospital.contact.phone"
KEY_CONTACT_WEBSITE = "hospital.contact.website"
KEY_CONTACT_EMERGENCY_PHONE = "hospital.contact.emergency_phone"
KEY_CONTACT_EMERGENCY_EMAIL = "hospital.contact.emergency_email"
KEY_ADDRESS_LINE1 = "hospital.address.line1"
KEY_ADDRESS_LINE2 = "hospital.address.line2"
KEY_ADDRESS_CITY = "hospital.address.city"
KEY_ADDRESS_DISTRICT = "hospital.address.district"
KEY_ADDRESS_STATE = "hospital.address.state"
KEY_ADDRESS_COUNTRY = "hospital.address.country"
KEY_ADDRESS_POSTAL_CODE = "hospital.address.postal_code"
KEY_LOCATION_LATITUDE = "hospital.location.latitude"
KEY_LOCATION_LONGITUDE = "hospital.location.longitude"
KEY_CONFIG_IS_ACTIVE = "hospital.configuration.is_active"

# Extended Hospital Configuration Preferences (Operations, Appointments, Regional, Security)
KEY_REGIONAL_TIMEZONE = "hospital.regional.timezone"
KEY_REGIONAL_LOCALE = "hospital.regional.locale"
KEY_REGIONAL_DATE_FORMAT = "hospital.regional.date_format"
KEY_OPS_OPENING_TIME = "hospital.operations.opening_time"
KEY_OPS_CLOSING_TIME = "hospital.operations.closing_time"
KEY_OPS_WORKING_DAYS = "hospital.operations.working_days"
KEY_APPT_DEFAULT_SLOT_MINUTES = "hospital.appointments.default_slot_minutes"
KEY_APPT_MAX_ADVANCE_DAYS = "hospital.appointments.max_advance_days"
KEY_APPT_CANCELLATION_WINDOW_HOURS = "hospital.appointments.cancellation_window_hours"
KEY_APPT_ALLOW_ONLINE_BOOKING = "hospital.appointments.allow_online_booking"
KEY_APPT_ALLOW_WAITING_LIST = "hospital.appointments.allow_waiting_list"
KEY_SCHED_BUFFER_MINUTES = "hospital.scheduling.buffer_minutes"
KEY_NOTIF_REMINDER_24H = "hospital.notifications.reminder_24h_enabled"
KEY_NOTIF_REMINDER_1H = "hospital.notifications.reminder_1h_enabled"
KEY_NOTIF_WAITING_LIST_ALERTS = "hospital.notifications.waiting_list_alerts_enabled"
KEY_SEC_SESSION_IDLE_MINUTES = "hospital.security.session_idle_minutes"
KEY_BRAND_PRIMARY_COLOR = "hospital.branding.primary_color"
KEY_BRAND_ACCENT_COLOR = "hospital.branding.accent_color"

CANONICAL_CONFIG_REGISTRY: dict[str, CanonicalConfigKeySpec] = {
    KEY_PROFILE_NAME: CanonicalConfigKeySpec(
        key=KEY_PROFILE_NAME,
        required=True,
        max_length=150,
        description="Official hospital or medical facility name.",
    ),
    KEY_PROFILE_REGISTRATION: CanonicalConfigKeySpec(
        key=KEY_PROFILE_REGISTRATION,
        required=True,
        max_length=80,
        description="Hospital regulatory or facility registration identifier.",
    ),
    KEY_CONTACT_EMAIL: CanonicalConfigKeySpec(
        key=KEY_CONTACT_EMAIL,
        required=True,
        max_length=254,
        description="Primary hospital administrative contact email address.",
    ),
    KEY_CONTACT_PHONE: CanonicalConfigKeySpec(
        key=KEY_CONTACT_PHONE,
        required=True,
        max_length=20,
        description="Primary hospital administrative contact telephone number.",
    ),
    KEY_ADDRESS_LINE1: CanonicalConfigKeySpec(
        key=KEY_ADDRESS_LINE1,
        required=True,
        max_length=250,
        description="Primary street address of the hospital facility.",
    ),
    KEY_ADDRESS_LINE2: CanonicalConfigKeySpec(
        key=KEY_ADDRESS_LINE2,
        required=False,
        max_length=250,
        description="Optional secondary address line (suite, building, wing).",
    ),
    KEY_ADDRESS_CITY: CanonicalConfigKeySpec(
        key=KEY_ADDRESS_CITY,
        required=True,
        max_length=100,
        description="City or municipality of the hospital facility.",
    ),
    KEY_ADDRESS_STATE: CanonicalConfigKeySpec(
        key=KEY_ADDRESS_STATE,
        required=True,
        max_length=100,
        description="State, province, or region of the hospital facility.",
    ),
    KEY_ADDRESS_COUNTRY: CanonicalConfigKeySpec(
        key=KEY_ADDRESS_COUNTRY,
        required=True,
        max_length=100,
        description="Country of the hospital facility.",
    ),
    KEY_ADDRESS_POSTAL_CODE: CanonicalConfigKeySpec(
        key=KEY_ADDRESS_POSTAL_CODE,
        required=True,
        max_length=20,
        description="Postal or ZIP code of the hospital facility.",
    ),
    KEY_CONFIG_IS_ACTIVE: CanonicalConfigKeySpec(
        key=KEY_CONFIG_IS_ACTIVE,
        required=False,
        max_length=5,
        description="Controlled Boolean activation flag ('true' or 'false').",
    ),
    KEY_PROFILE_TYPE: CanonicalConfigKeySpec(
        key=KEY_PROFILE_TYPE,
        required=False,
        max_length=60,
        description="Hospital facility classification (General, Specialty, Clinic, etc.).",
    ),
    KEY_PROFILE_DESCRIPTION: CanonicalConfigKeySpec(
        key=KEY_PROFILE_DESCRIPTION,
        required=False,
        max_length=500,
        description="Public facility overview and clinical scope description.",
    ),
    KEY_PROFILE_LOGO_URL: CanonicalConfigKeySpec(
        key=KEY_PROFILE_LOGO_URL,
        required=False,
        max_length=500,
        description="HTTPS URL for the hospital facility logo.",
    ),
    KEY_PROFILE_IMAGE_BLOB_KEY: CanonicalConfigKeySpec(
        key=KEY_PROFILE_IMAGE_BLOB_KEY,
        required=False,
        max_length=512,
        description="Internal Blob storage key for uploaded hospital facility image.",
    ),
    KEY_PROFILE_IMAGE_CONTENT_TYPE: CanonicalConfigKeySpec(
        key=KEY_PROFILE_IMAGE_CONTENT_TYPE,
        required=False,
        max_length=100,
        description="MIME content type for uploaded hospital facility image.",
    ),
    KEY_CONTACT_WEBSITE: CanonicalConfigKeySpec(
        key=KEY_CONTACT_WEBSITE,
        required=False,
        max_length=250,
        description="Official hospital website URL.",
    ),
    KEY_CONTACT_EMERGENCY_PHONE: CanonicalConfigKeySpec(
        key=KEY_CONTACT_EMERGENCY_PHONE,
        required=False,
        max_length=20,
        description="24/7 emergency desk telephone number.",
    ),
    KEY_CONTACT_EMERGENCY_EMAIL: CanonicalConfigKeySpec(
        key=KEY_CONTACT_EMERGENCY_EMAIL,
        required=False,
        max_length=254,
        description="Emergency or triage desk email address.",
    ),
    KEY_ADDRESS_DISTRICT: CanonicalConfigKeySpec(
        key=KEY_ADDRESS_DISTRICT,
        required=False,
        max_length=100,
        description="District or county of the hospital facility.",
    ),
    KEY_LOCATION_LATITUDE: CanonicalConfigKeySpec(
        key=KEY_LOCATION_LATITUDE,
        required=False,
        max_length=32,
        description="Verified WGS84 latitude coordinate (-90 to 90).",
    ),
    KEY_LOCATION_LONGITUDE: CanonicalConfigKeySpec(
        key=KEY_LOCATION_LONGITUDE,
        required=False,
        max_length=32,
        description="Verified WGS84 longitude coordinate (-180 to 180).",
    ),
    KEY_REGIONAL_TIMEZONE: CanonicalConfigKeySpec(
        key=KEY_REGIONAL_TIMEZONE,
        required=False,
        max_length=64,
        description="IANA timezone identifier for hospital operations.",
    ),
    KEY_REGIONAL_LOCALE: CanonicalConfigKeySpec(
        key=KEY_REGIONAL_LOCALE,
        required=False,
        max_length=20,
        description="Preferred regional locale (e.g. en-US, en-IN).",
    ),
    KEY_REGIONAL_DATE_FORMAT: CanonicalConfigKeySpec(
        key=KEY_REGIONAL_DATE_FORMAT,
        required=False,
        max_length=20,
        description="Preferred display date format.",
    ),
    KEY_OPS_OPENING_TIME: CanonicalConfigKeySpec(
        key=KEY_OPS_OPENING_TIME,
        required=False,
        max_length=10,
        description="Standard daily outpatient opening time (HH:MM).",
    ),
    KEY_OPS_CLOSING_TIME: CanonicalConfigKeySpec(
        key=KEY_OPS_CLOSING_TIME,
        required=False,
        max_length=10,
        description="Standard daily outpatient closing time (HH:MM).",
    ),
    KEY_OPS_WORKING_DAYS: CanonicalConfigKeySpec(
        key=KEY_OPS_WORKING_DAYS,
        required=False,
        max_length=40,
        description="Comma-separated operating weekdays.",
    ),
    KEY_APPT_DEFAULT_SLOT_MINUTES: CanonicalConfigKeySpec(
        key=KEY_APPT_DEFAULT_SLOT_MINUTES,
        required=False,
        max_length=10,
        description="Default consultation slot duration in minutes.",
    ),
    KEY_APPT_MAX_ADVANCE_DAYS: CanonicalConfigKeySpec(
        key=KEY_APPT_MAX_ADVANCE_DAYS,
        required=False,
        max_length=10,
        description="Maximum days in advance appointments may be booked.",
    ),
    KEY_APPT_CANCELLATION_WINDOW_HOURS: CanonicalConfigKeySpec(
        key=KEY_APPT_CANCELLATION_WINDOW_HOURS,
        required=False,
        max_length=10,
        description="Minimum notice in hours for patient appointment cancellation.",
    ),
    KEY_APPT_ALLOW_ONLINE_BOOKING: CanonicalConfigKeySpec(
        key=KEY_APPT_ALLOW_ONLINE_BOOKING,
        required=False,
        max_length=5,
        description="Whether online telehealth appointments are enabled.",
    ),
    KEY_APPT_ALLOW_WAITING_LIST: CanonicalConfigKeySpec(
        key=KEY_APPT_ALLOW_WAITING_LIST,
        required=False,
        max_length=5,
        description="Whether hospital waiting list enrollment is enabled.",
    ),
    KEY_SCHED_BUFFER_MINUTES: CanonicalConfigKeySpec(
        key=KEY_SCHED_BUFFER_MINUTES,
        required=False,
        max_length=10,
        description="Buffer time in minutes between consecutive slots.",
    ),
    KEY_NOTIF_REMINDER_24H: CanonicalConfigKeySpec(
        key=KEY_NOTIF_REMINDER_24H,
        required=False,
        max_length=5,
        description="Send 24-hour appointment reminder notifications.",
    ),
    KEY_NOTIF_REMINDER_1H: CanonicalConfigKeySpec(
        key=KEY_NOTIF_REMINDER_1H,
        required=False,
        max_length=5,
        description="Send 1-hour appointment reminder notifications.",
    ),
    KEY_NOTIF_WAITING_LIST_ALERTS: CanonicalConfigKeySpec(
        key=KEY_NOTIF_WAITING_LIST_ALERTS,
        required=False,
        max_length=5,
        description="Notify waiting list patients when slots open.",
    ),
    KEY_SEC_SESSION_IDLE_MINUTES: CanonicalConfigKeySpec(
        key=KEY_SEC_SESSION_IDLE_MINUTES,
        required=False,
        max_length=10,
        description="Portal idle session timeout in minutes.",
    ),
    KEY_BRAND_PRIMARY_COLOR: CanonicalConfigKeySpec(
        key=KEY_BRAND_PRIMARY_COLOR,
        required=False,
        max_length=20,
        description="Primary hex brand color.",
    ),
    KEY_BRAND_ACCENT_COLOR: CanonicalConfigKeySpec(
        key=KEY_BRAND_ACCENT_COLOR,
        required=False,
        max_length=20,
        description="Accent hex brand color.",
    ),
}

REQUIRED_DATA_KEYS: tuple[str, ...] = tuple(
    spec.key
    for spec in CANONICAL_CONFIG_REGISTRY.values()
    if spec.required and spec.key != KEY_CONFIG_IS_ACTIVE
)

ALLOWED_CONFIG_KEYS: frozenset[str] = frozenset(CANONICAL_CONFIG_REGISTRY.keys())


def validate_canonical_key_set(keys: list[str]) -> None:
    """Reject unknown or duplicate canonical configuration keys."""
    seen: set[str] = set()
    duplicates: list[str] = []
    unknown: list[str] = []

    for key in keys:
        if key in seen and key not in duplicates:
            duplicates.append(key)
        seen.add(key)
        if key not in ALLOWED_CONFIG_KEYS and key not in unknown:
            unknown.append(key)

    details: list[ErrorDetail] = []
    for key in unknown:
        details.append(
            ErrorDetail(
                field="config_key",
                message=f"Unknown hospital configuration key '{key}'.",
                code="unknown_config_key",
            )
        )
    for key in duplicates:
        details.append(
            ErrorDetail(
                field="config_key",
                message=f"Duplicate hospital configuration key '{key}'.",
                code="duplicate_config_key",
            )
        )
    if details:
        raise DomainValidationError("Invalid hospital configuration keys.", details=details)
