"""Service layer for Patient Profile & Consent Management."""

from collections.abc import Callable
from typing import TYPE_CHECKING, TypeVar

from app.core.exceptions import AuthorizationError
from app.modules.identity.schemas import AuthenticatedPrincipal
from app.modules.patient.repository import (
    PatientConsentRecord,
    PatientProfileRecord,
    PatientRepositoryProtocol,
)
from app.modules.patient.schemas import (
    ConsentRecordResponse,
    PatientConsentsResponse,
    PatientConsentUpdateRequest,
    PatientProfileResponse,
    PatientProfileUpdateRequest,
)
from app.shared.constants.roles import RoleName
from app.shared.constants.statuses import IdentityProvider

if TYPE_CHECKING:
    from sqlalchemy.orm import Session

_T = TypeVar("_T")


def _require_owned_patient_id(principal: AuthenticatedPrincipal) -> int:
    if (
        principal.identity_provider != IdentityProvider.ENTRA_EXTERNAL_ID
        or not principal.has_role(RoleName.PATIENT)
        or principal.patient_id is None
    ):
        raise AuthorizationError("Authenticated patient profile is required.")
    return principal.patient_id


def _build_consents_response(
    *, patient_id: int, records: list[PatientConsentRecord]
) -> PatientConsentsResponse:
    # Records are ordered newest-first; first seen per ConsentType is the latest preference.
    effective: dict[str, bool] = {}
    for rec in records:
        if rec.consent_type not in effective:
            effective[rec.consent_type] = rec.is_granted

    history = [
        ConsentRecordResponse(
            consent_id=rec.consent_id,
            patient_id=rec.patient_id,
            consent_type=rec.consent_type,  # type: ignore[arg-type]
            policy_version=rec.policy_version,
            is_granted=rec.is_granted,
            recorded_at=rec.recorded_at,
        )
        for rec in records
    ]
    return PatientConsentsResponse(
        patient_id=patient_id,
        current_preferences=effective,
        history=history,
    )


def _to_profile_response(rec: PatientProfileRecord) -> PatientProfileResponse:
    return PatientProfileResponse(
        patient_id=rec.patient_id,
        user_id=rec.user_id,
        first_name=rec.first_name,
        last_name=rec.last_name,
        date_of_birth=rec.date_of_birth,
        phone=rec.phone,
        is_active=rec.is_active,
        created_at=rec.created_at,
        updated_at=rec.updated_at,
    )


class PatientService:
    """Enforces patient ownership, append-only consent semantics, and audit logging."""

    def __init__(
        self,
        repository: PatientRepositoryProtocol,
        session: "Session | None" = None,
        *,
        manage_transactions: bool = True,
    ) -> None:
        self._repository = repository
        self._session = session
        self._manage_transactions = manage_transactions

    def _run_in_transaction(self, fn: Callable[[], _T]) -> _T:
        try:
            result = fn()
        except Exception:
            if self._manage_transactions and self._session is not None:
                self._session.rollback()
            raise
        if self._manage_transactions and self._session is not None:
            self._session.commit()
        return result

    def get_my_profile(
        self,
        principal: AuthenticatedPrincipal,
        *,
        source_ip: str,
    ) -> PatientProfileResponse:
        patient_id = _require_owned_patient_id(principal)
        record = self._run_in_transaction(
            lambda: self._repository.get_profile_and_log_view(
                patient_id=patient_id,
                actor_user_id=principal.user_id,
                actor_role=RoleName.PATIENT.value,
                source_ip=source_ip,
            )
        )
        return _to_profile_response(record)

    def update_my_profile(
        self,
        principal: AuthenticatedPrincipal,
        payload: PatientProfileUpdateRequest,
        *,
        source_ip: str,
        correlation_id: str | None,
    ) -> PatientProfileResponse:
        patient_id = _require_owned_patient_id(principal)
        fields_to_update: dict[str, object] = {}
        for field_name in payload.model_fields_set:
            fields_to_update[field_name] = getattr(payload, field_name)

        record = self._run_in_transaction(
            lambda: self._repository.update_profile_and_log(
                patient_id=patient_id,
                actor_user_id=principal.user_id,
                actor_role=RoleName.PATIENT.value,
                source_ip=source_ip,
                correlation_id=correlation_id,
                fields_to_update=fields_to_update,
            )
        )
        return _to_profile_response(record)

    def get_my_consents(
        self,
        principal: AuthenticatedPrincipal,
        *,
        source_ip: str,
    ) -> PatientConsentsResponse:
        patient_id = _require_owned_patient_id(principal)
        records = self._run_in_transaction(
            lambda: self._repository.get_consents_and_log_view(
                patient_id=patient_id,
                actor_user_id=principal.user_id,
                actor_role=RoleName.PATIENT.value,
                source_ip=source_ip,
            )
        )
        return _build_consents_response(patient_id=patient_id, records=records)

    def update_my_consents(
        self,
        principal: AuthenticatedPrincipal,
        payload: PatientConsentUpdateRequest,
        *,
        source_ip: str,
        correlation_id: str | None,
    ) -> PatientConsentsResponse:
        patient_id = _require_owned_patient_id(principal)
        updates: list[tuple[str, bool]] = []
        if payload.sms_reminders_consent is not None:
            updates.append(("SmsReminders", payload.sms_reminders_consent))
        if payload.email_reminders_consent is not None:
            updates.append(("EmailReminders", payload.email_reminders_consent))

        records = self._run_in_transaction(
            lambda: self._repository.append_consents_and_log(
                patient_id=patient_id,
                actor_user_id=principal.user_id,
                actor_role=RoleName.PATIENT.value,
                source_ip=source_ip,
                correlation_id=correlation_id,
                policy_version=payload.policy_version,
                consent_updates=updates,
            )
        )
        return _build_consents_response(patient_id=patient_id, records=records)
