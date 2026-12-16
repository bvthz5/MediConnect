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
KEY_CONTACT_EMAIL = "hospital.contact.email"
KEY_CONTACT_PHONE = "hospital.contact.phone"
KEY_ADDRESS_LINE1 = "hospital.address.line1"
KEY_ADDRESS_LINE2 = "hospital.address.line2"
KEY_ADDRESS_CITY = "hospital.address.city"
KEY_ADDRESS_STATE = "hospital.address.state"
KEY_ADDRESS_COUNTRY = "hospital.address.country"
KEY_ADDRESS_POSTAL_CODE = "hospital.address.postal_code"
KEY_CONFIG_IS_ACTIVE = "hospital.configuration.is_active"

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
