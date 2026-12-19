"""Business logic for Hospital Configuration using canonical dbo.HospitalConfiguration keys."""

from pydantic import ValidationError as PydanticValidationError

from app.core.exceptions import (
    AuthorizationError,
    DomainValidationError,
    ErrorDetail,
    NotFoundError,
)
from app.modules.hospital.context import HospitalContext, validate_hospital_id_value
from app.modules.hospital.registry import (
    KEY_ADDRESS_CITY,
    KEY_ADDRESS_COUNTRY,
    KEY_ADDRESS_LINE1,
    KEY_ADDRESS_LINE2,
    KEY_ADDRESS_POSTAL_CODE,
    KEY_ADDRESS_STATE,
    KEY_CONFIG_IS_ACTIVE,
    KEY_CONTACT_EMAIL,
    KEY_CONTACT_PHONE,
    KEY_PROFILE_NAME,
    KEY_PROFILE_REGISTRATION,
    REQUIRED_DATA_KEYS,
)
from app.modules.hospital.repository import (
    HospitalConfigurationEntryRecord,
    HospitalRepositoryProtocol,
)
from app.modules.hospital.schemas import (
    HospitalAddressPayload,
    HospitalConfigurationResponse,
    HospitalConfigurationUpsertRequest,
    HospitalConfigurationValidationResponse,
    HospitalContactPayload,
    HospitalProfilePayload,
)
from app.shared.constants.roles import RoleName


def _require_hospital_admin_context(context: HospitalContext) -> HospitalContext:
    if not isinstance(context, HospitalContext):
        raise AuthorizationError("Trusted HospitalContext is required.")
    validate_hospital_id_value(context.hospital_id)
    if context.effective_role != RoleName.HOSPITAL_ADMIN:
        raise AuthorizationError("HospitalAdmin role within active hospital context is required.")
    return context


def _build_response_from_entries(
    entries: list[HospitalConfigurationEntryRecord],
) -> HospitalConfigurationResponse:
    by_key = {entry.config_key: entry for entry in entries}
    data_keys_present = [key for key in by_key if key != KEY_CONFIG_IS_ACTIVE]
    is_configured = len(data_keys_present) > 0

    missing_required = [
        key
        for key in REQUIRED_DATA_KEYS
        if key not in by_key or not by_key[key].config_value.strip()
    ]
    is_complete = is_configured and len(missing_required) == 0

    active_entry = by_key.get(KEY_CONFIG_IS_ACTIVE)
    is_active = active_entry is not None and active_entry.config_value.strip().lower() == "true"

    last_updated_at = max((entry.updated_at for entry in entries), default=None)

    profile: HospitalProfilePayload | None = None
    contact: HospitalContactPayload | None = None
    address: HospitalAddressPayload | None = None

    if is_complete:
        try:
            validated = HospitalConfigurationUpsertRequest(
                profile=HospitalProfilePayload(
                    name=by_key[KEY_PROFILE_NAME].config_value,
                    registration_number=by_key[KEY_PROFILE_REGISTRATION].config_value,
                ),
                contact=HospitalContactPayload(
                    email=by_key[KEY_CONTACT_EMAIL].config_value,
                    phone=by_key[KEY_CONTACT_PHONE].config_value,
                ),
                address=HospitalAddressPayload(
                    line1=by_key[KEY_ADDRESS_LINE1].config_value,
                    line2=by_key[KEY_ADDRESS_LINE2].config_value
                    if KEY_ADDRESS_LINE2 in by_key
                    else None,
                    city=by_key[KEY_ADDRESS_CITY].config_value,
                    state=by_key[KEY_ADDRESS_STATE].config_value,
                    country=by_key[KEY_ADDRESS_COUNTRY].config_value,
                    postal_code=by_key[KEY_ADDRESS_POSTAL_CODE].config_value,
                ),
            )
            profile = validated.profile
            contact = validated.contact
            address = validated.address
        except PydanticValidationError:
            is_complete = False

    return HospitalConfigurationResponse(
        is_configured=is_configured,
        is_active=is_active if is_complete else False,
        is_complete=is_complete,
        missing_required_fields=missing_required,
        profile=profile,
        contact=contact,
        address=address,
        last_updated_at=last_updated_at,
    )


class HospitalConfigurationService:
    """Orchestrates validated Hospital Configuration operations and AuditEvent logging."""

    def __init__(self, repository: HospitalRepositoryProtocol) -> None:
        self._repository = repository

    def get_configuration(self, context: HospitalContext) -> HospitalConfigurationResponse:
        """Return current structured Hospital Configuration scoped to context.hospital_id."""
        scoped = _require_hospital_admin_context(context)
        entries = self._repository.get_canonical_entries(hospital_id=scoped.hospital_id)
        return _build_response_from_entries(entries)

    def upsert_configuration(
        self,
        context: HospitalContext,
        payload: HospitalConfigurationUpsertRequest,
        *,
        correlation_id: str | None = None,
    ) -> HospitalConfigurationResponse:
        """Create or atomically update Hospital Configuration and log an AuditEvent."""
        scoped = _require_hospital_admin_context(context)
        existing = self._repository.get_canonical_entries(hospital_id=scoped.hospital_id)
        by_key = {entry.config_key: entry for entry in existing}
        was_configured = any(key != KEY_CONFIG_IS_ACTIVE for key in by_key)

        entries: dict[str, str] = {
            KEY_PROFILE_NAME: payload.profile.name,
            KEY_PROFILE_REGISTRATION: payload.profile.registration_number,
            KEY_CONTACT_EMAIL: payload.contact.email,
            KEY_CONTACT_PHONE: payload.contact.phone,
            KEY_ADDRESS_LINE1: payload.address.line1,
            KEY_ADDRESS_CITY: payload.address.city,
            KEY_ADDRESS_STATE: payload.address.state,
            KEY_ADDRESS_COUNTRY: payload.address.country,
            KEY_ADDRESS_POSTAL_CODE: payload.address.postal_code,
        }
        optional_deletes: tuple[str, ...] = ()
        if payload.address.line2 is not None:
            entries[KEY_ADDRESS_LINE2] = payload.address.line2
        else:
            optional_deletes = (KEY_ADDRESS_LINE2,)

        if KEY_CONFIG_IS_ACTIVE not in by_key:
            entries[KEY_CONFIG_IS_ACTIVE] = "false"

        event_type = (
            "HospitalConfigurationUpdated" if was_configured else "HospitalConfigurationCreated"
        )
        event_summary = (
            "Administrator updated hospital configuration."
            if was_configured
            else "Administrator created initial hospital configuration."
        )

        updated_entries = self._repository.upsert_canonical_entries(
            hospital_id=scoped.hospital_id,
            entries=entries,
            optional_keys_to_delete=optional_deletes,
            actor_user_id=scoped.user_id,
            event_type=event_type,
            event_summary=event_summary,
            correlation_id=correlation_id,
        )
        return _build_response_from_entries(updated_entries)

    def validate_configuration(
        self,
        payload: HospitalConfigurationUpsertRequest,
    ) -> HospitalConfigurationValidationResponse:
        """Validate a proposed Hospital Configuration payload without persisting."""
        _ = payload
        return HospitalConfigurationValidationResponse(
            valid=True,
            is_complete=True,
            errors=[],
        )

    def activate_configuration(
        self,
        context: HospitalContext,
        *,
        correlation_id: str | None = None,
    ) -> HospitalConfigurationResponse:
        """Activate Hospital Configuration only if all mandatory fields pass validation."""
        scoped = _require_hospital_admin_context(context)
        current = self.get_configuration(scoped)
        if not current.is_configured:
            raise DomainValidationError(
                "Cannot activate hospital configuration before it is created.",
                details=[
                    ErrorDetail(
                        field="configuration",
                        message="Hospital configuration has not been created yet.",
                        code="configuration_missing",
                    )
                ],
            )
        if not current.is_complete:
            raise DomainValidationError(
                "Cannot activate incomplete or invalid hospital configuration.",
                details=[
                    ErrorDetail(
                        field=field,
                        message=f"Required configuration key '{field}' is missing or invalid.",
                        code="configuration_incomplete",
                    )
                    for field in current.missing_required_fields
                ],
            )

        updated_entries = self._repository.set_activation_status(
            hospital_id=scoped.hospital_id,
            is_active=True,
            actor_user_id=scoped.user_id,
            correlation_id=correlation_id,
        )
        return _build_response_from_entries(updated_entries)

    def deactivate_configuration(
        self,
        context: HospitalContext,
        *,
        correlation_id: str | None = None,
    ) -> HospitalConfigurationResponse:
        """Deactivate Hospital Configuration using the controlled Boolean key."""
        scoped = _require_hospital_admin_context(context)
        current = self.get_configuration(scoped)
        if not current.is_configured:
            raise NotFoundError("Hospital configuration has not been created yet.")

        updated_entries = self._repository.set_activation_status(
            hospital_id=scoped.hospital_id,
            is_active=False,
            actor_user_id=scoped.user_id,
            correlation_id=correlation_id,
        )
        return _build_response_from_entries(updated_entries)
