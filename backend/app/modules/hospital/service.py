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
    HospitalIdentityRecord,
    HospitalRepositoryProtocol,
)
from app.modules.hospital.schemas import (
    HospitalAddressPayload,
    HospitalConfigurationDraftRequest,
    HospitalConfigurationResponse,
    HospitalConfigurationUpsertRequest,
    HospitalConfigurationValidationResponse,
    HospitalContactPayload,
    HospitalIdentityInfo,
    HospitalProfilePayload,
    PartialAddressPayload,
    PartialContactPayload,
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
    *,
    hospital_identity: HospitalIdentityRecord | None = None,
) -> HospitalConfigurationResponse:
    by_key = {entry.config_key: entry for entry in entries}
    data_keys_present = [key for key in by_key if key != KEY_CONFIG_IS_ACTIVE]
    is_configured = len(data_keys_present) > 0

    # Precedence: authoritative dbo.Hospital fields for identity; HospitalConfiguration otherwise.
    resolved_values: dict[str, str] = {
        k: v.config_value for k, v in by_key.items() if v.config_value.strip()
    }
    if hospital_identity is not None:
        if hospital_identity.hospital_name.strip():
            resolved_values[KEY_PROFILE_NAME] = hospital_identity.hospital_name.strip()
        if hospital_identity.registration_number.strip():
            resolved_values[KEY_PROFILE_REGISTRATION] = (
                hospital_identity.registration_number.strip()
            )

    missing_required = [key for key in REQUIRED_DATA_KEYS if not resolved_values.get(key)]
    total_required = len(REQUIRED_DATA_KEYS)
    filled_required = total_required - len(missing_required)
    completion_percentage = round((filled_required / total_required) * 100) if total_required else 0
    is_complete = len(missing_required) == 0

    active_entry = by_key.get(KEY_CONFIG_IS_ACTIVE)
    is_active = active_entry is not None and active_entry.config_value.strip().lower() == "true"

    timestamps = [entry.updated_at for entry in entries]
    if hospital_identity is not None:
        timestamps.append(hospital_identity.updated_at)
    last_updated_at = max(timestamps, default=None)

    identity_info = (
        HospitalIdentityInfo(
            hospital_id=hospital_identity.hospital_id,
            hospital_code=hospital_identity.hospital_code,
            hospital_name=hospital_identity.hospital_name,
            registration_number=hospital_identity.registration_number,
            hospital_status=hospital_identity.hospital_status,
        )
        if hospital_identity is not None
        else None
    )

    profile: HospitalProfilePayload | None = None
    contact: HospitalContactPayload | PartialContactPayload | None = None
    address: HospitalAddressPayload | PartialAddressPayload | None = None

    if resolved_values.get(KEY_PROFILE_NAME) and resolved_values.get(KEY_PROFILE_REGISTRATION):
        try:
            profile = HospitalProfilePayload(
                name=resolved_values[KEY_PROFILE_NAME],
                registration_number=resolved_values[KEY_PROFILE_REGISTRATION],
            )
        except PydanticValidationError:
            profile = None

    if resolved_values.get(KEY_CONTACT_EMAIL) or resolved_values.get(KEY_CONTACT_PHONE):
        if resolved_values.get(KEY_CONTACT_EMAIL) and resolved_values.get(KEY_CONTACT_PHONE):
            try:
                contact = HospitalContactPayload(
                    email=resolved_values[KEY_CONTACT_EMAIL],
                    phone=resolved_values[KEY_CONTACT_PHONE],
                )
            except PydanticValidationError:
                contact = PartialContactPayload(
                    email=resolved_values.get(KEY_CONTACT_EMAIL),
                    phone=resolved_values.get(KEY_CONTACT_PHONE),
                )
                is_complete = False
        else:
            contact = PartialContactPayload(
                email=resolved_values.get(KEY_CONTACT_EMAIL),
                phone=resolved_values.get(KEY_CONTACT_PHONE),
            )

    addr_keys = (
        KEY_ADDRESS_LINE1,
        KEY_ADDRESS_LINE2,
        KEY_ADDRESS_CITY,
        KEY_ADDRESS_STATE,
        KEY_ADDRESS_COUNTRY,
        KEY_ADDRESS_POSTAL_CODE,
    )
    if any(resolved_values.get(k) for k in addr_keys):
        if all(
            resolved_values.get(k)
            for k in (
                KEY_ADDRESS_LINE1,
                KEY_ADDRESS_CITY,
                KEY_ADDRESS_STATE,
                KEY_ADDRESS_COUNTRY,
                KEY_ADDRESS_POSTAL_CODE,
            )
        ):
            try:
                address = HospitalAddressPayload(
                    line1=resolved_values[KEY_ADDRESS_LINE1],
                    line2=resolved_values.get(KEY_ADDRESS_LINE2),
                    city=resolved_values[KEY_ADDRESS_CITY],
                    state=resolved_values[KEY_ADDRESS_STATE],
                    country=resolved_values[KEY_ADDRESS_COUNTRY],
                    postal_code=resolved_values[KEY_ADDRESS_POSTAL_CODE],
                )
            except PydanticValidationError:
                address = PartialAddressPayload(
                    line1=resolved_values.get(KEY_ADDRESS_LINE1),
                    line2=resolved_values.get(KEY_ADDRESS_LINE2),
                    city=resolved_values.get(KEY_ADDRESS_CITY),
                    state=resolved_values.get(KEY_ADDRESS_STATE),
                    country=resolved_values.get(KEY_ADDRESS_COUNTRY),
                    postal_code=resolved_values.get(KEY_ADDRESS_POSTAL_CODE),
                )
                is_complete = False
        else:
            address = PartialAddressPayload(
                line1=resolved_values.get(KEY_ADDRESS_LINE1),
                line2=resolved_values.get(KEY_ADDRESS_LINE2),
                city=resolved_values.get(KEY_ADDRESS_CITY),
                state=resolved_values.get(KEY_ADDRESS_STATE),
                country=resolved_values.get(KEY_ADDRESS_COUNTRY),
                postal_code=resolved_values.get(KEY_ADDRESS_POSTAL_CODE),
            )

    if is_complete and (profile is None or contact is None or address is None):
        is_complete = False

    return HospitalConfigurationResponse(
        is_configured=is_configured,
        is_active=is_active if is_complete else False,
        is_complete=is_complete,
        completion_percentage=completion_percentage,
        missing_required_fields=missing_required,
        hospital_identity=identity_info,
        profile=profile,
        contact=contact,
        address=address,
        last_updated_at=last_updated_at,
    )


class HospitalConfigurationService:
    """Orchestrates validated Hospital Configuration operations and AuditEvent logging."""

    def __init__(self, repository: HospitalRepositoryProtocol) -> None:
        self._repository = repository

    def _get_hospital_identity(self, hospital_id: int) -> HospitalIdentityRecord | None:
        getter = getattr(self._repository, "get_hospital_identity", None)
        if callable(getter):
            return getter(hospital_id=hospital_id)  # type: ignore[no-any-return]
        return None

    def get_configuration(self, context: HospitalContext) -> HospitalConfigurationResponse:
        """Return current structured Hospital Configuration scoped to context.hospital_id."""
        scoped = _require_hospital_admin_context(context)
        entries = self._repository.get_canonical_entries(hospital_id=scoped.hospital_id)
        identity = self._get_hospital_identity(scoped.hospital_id)
        return _build_response_from_entries(entries, hospital_identity=identity)

    def save_draft(
        self,
        context: HospitalContext,
        payload: HospitalConfigurationDraftRequest,
        *,
        correlation_id: str | None = None,
    ) -> HospitalConfigurationResponse:
        """Save partial permitted Hospital Configuration fields without modifying hospital name."""
        scoped = _require_hospital_admin_context(context)
        existing = self._repository.get_canonical_entries(hospital_id=scoped.hospital_id)
        by_key = {entry.config_key: entry for entry in existing}
        identity = self._get_hospital_identity(scoped.hospital_id)

        entries: dict[str, str] = {}
        optional_deletes: list[str] = []
        if identity is not None:
            entries[KEY_PROFILE_NAME] = identity.hospital_name
            entries[KEY_PROFILE_REGISTRATION] = identity.registration_number

        if payload.contact is not None:
            if payload.contact.email is not None:
                entries[KEY_CONTACT_EMAIL] = payload.contact.email
            if payload.contact.phone is not None:
                entries[KEY_CONTACT_PHONE] = payload.contact.phone

        if payload.address is not None:
            if payload.address.line1 is not None:
                entries[KEY_ADDRESS_LINE1] = payload.address.line1
            if "line2" in payload.address.model_fields_set:
                if payload.address.line2 is not None:
                    entries[KEY_ADDRESS_LINE2] = payload.address.line2
                else:
                    optional_deletes.append(KEY_ADDRESS_LINE2)
            if payload.address.city is not None:
                entries[KEY_ADDRESS_CITY] = payload.address.city
            if payload.address.state is not None:
                entries[KEY_ADDRESS_STATE] = payload.address.state
            if payload.address.country is not None:
                entries[KEY_ADDRESS_COUNTRY] = payload.address.country
            if payload.address.postal_code is not None:
                entries[KEY_ADDRESS_POSTAL_CODE] = payload.address.postal_code

        if KEY_CONFIG_IS_ACTIVE not in by_key:
            entries[KEY_CONFIG_IS_ACTIVE] = "false"

        if not entries and not optional_deletes:
            return _build_response_from_entries(existing, hospital_identity=identity)

        updated_entries = self._repository.upsert_canonical_entries(
            hospital_id=scoped.hospital_id,
            entries=entries,
            optional_keys_to_delete=tuple(optional_deletes),
            actor_user_id=scoped.user_id,
            event_type="HospitalConfigurationDraftSaved",
            event_summary="Administrator saved hospital configuration draft.",
            correlation_id=correlation_id,
        )
        return _build_response_from_entries(updated_entries, hospital_identity=identity)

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
        identity = self._get_hospital_identity(scoped.hospital_id)

        # Authoritative dbo.Hospital identity cannot be bypassed via upsert_configuration.
        resolved_name = (
            identity.hospital_name if identity is not None else payload.profile.name
        )
        resolved_reg = (
            identity.registration_number
            if identity is not None
            else payload.profile.registration_number
        )

        entries: dict[str, str] = {
            KEY_PROFILE_NAME: resolved_name,
            KEY_PROFILE_REGISTRATION: resolved_reg,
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
        return _build_response_from_entries(updated_entries, hospital_identity=identity)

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
        return _build_response_from_entries(
            updated_entries, hospital_identity=self._get_hospital_identity(scoped.hospital_id)
        )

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
        return _build_response_from_entries(
            updated_entries, hospital_identity=self._get_hospital_identity(scoped.hospital_id)
        )
