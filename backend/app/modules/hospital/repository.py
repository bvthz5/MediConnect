"""Repository protocol and SQLAlchemy 2.x implementation for dbo.HospitalConfiguration."""

import uuid
from dataclasses import dataclass
from datetime import datetime
from typing import Protocol

from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

import app.database.models  # noqa: F401
from app.core.exceptions import ConflictError
from app.modules.audit.models import AuditEvent
from app.modules.hospital.context import validate_hospital_id_value
from app.modules.hospital.models import Hospital, HospitalConfiguration
from app.modules.hospital.registry import (
    ALLOWED_CONFIG_KEYS,
    CANONICAL_CONFIG_REGISTRY,
    KEY_CONFIG_IS_ACTIVE,
    validate_canonical_key_set,
)
from app.shared.utilities.datetime_utils import utc_now


@dataclass(frozen=True, slots=True)
class HospitalIdentityRecord:
    """Authoritative dbo.Hospital identity projection."""

    hospital_id: int
    hospital_code: str
    hospital_name: str
    registration_number: str
    hospital_status: str
    updated_at: datetime


@dataclass(frozen=True, slots=True)
class HospitalConfigurationEntryRecord:
    """Projection of one dbo.HospitalConfiguration row."""

    config_id: int
    config_key: str
    config_value: str
    description: str | None
    updated_at: datetime
    hospital_id: int | None = None


class HospitalRepositoryProtocol(Protocol):
    """Port for transactional dbo.HospitalConfiguration persistence with AuditEvent logging."""

    def get_canonical_entries(
        self, *, hospital_id: int
    ) -> list[HospitalConfigurationEntryRecord]: ...

    def upsert_canonical_entries(
        self,
        *,
        hospital_id: int,
        entries: dict[str, str],
        optional_keys_to_delete: tuple[str, ...],
        actor_user_id: int | None,
        event_type: str,
        event_summary: str,
        correlation_id: str | None = None,
    ) -> list[HospitalConfigurationEntryRecord]: ...

    def set_activation_status(
        self,
        *,
        hospital_id: int,
        is_active: bool,
        actor_user_id: int | None,
        correlation_id: str | None = None,
    ) -> list[HospitalConfigurationEntryRecord]: ...


def _parse_correlation_uuid(correlation_id: str | None) -> uuid.UUID | None:
    if not correlation_id:
        return None
    try:
        return uuid.UUID(correlation_id)
    except ValueError:
        return None


def _to_record(row: HospitalConfiguration) -> HospitalConfigurationEntryRecord:
    return HospitalConfigurationEntryRecord(
        config_id=row.config_id,
        config_key=row.config_key,
        config_value=row.config_value,
        description=row.description,
        updated_at=row.updated_at,
        hospital_id=row.hospital_id,
    )


class SqlHospitalRepository:
    """SQL Server / Azure SQL repository operating strictly on dbo.HospitalConfiguration."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def get_hospital_identity(self, *, hospital_id: int) -> HospitalIdentityRecord | None:
        """Return authoritative dbo.Hospital identity fields for the given hospital."""
        scoped_hospital_id = validate_hospital_id_value(hospital_id)
        row = self._session.execute(
            select(Hospital).where(Hospital.hospital_id == scoped_hospital_id)
        ).scalar_one_or_none()
        if row is None:
            return None
        return HospitalIdentityRecord(
            hospital_id=row.hospital_id,
            hospital_code=row.hospital_code,
            hospital_name=row.hospital_name,
            registration_number=row.registration_number,
            hospital_status=row.hospital_status,
            updated_at=row.updated_at,
        )

    def get_canonical_entries(
        self, *, hospital_id: int
    ) -> list[HospitalConfigurationEntryRecord]:
        scoped_hospital_id = validate_hospital_id_value(hospital_id)
        rows = (
            self._session.execute(
                select(HospitalConfiguration)
                .where(
                    HospitalConfiguration.hospital_id == scoped_hospital_id,
                    HospitalConfiguration.config_key.in_(ALLOWED_CONFIG_KEYS),
                )
                .order_by(HospitalConfiguration.config_key.asc())
            )
            .scalars()
            .all()
        )
        return [_to_record(row) for row in rows]

    def upsert_canonical_entries(
        self,
        *,
        hospital_id: int,
        entries: dict[str, str],
        optional_keys_to_delete: tuple[str, ...],
        actor_user_id: int | None,
        event_type: str,
        event_summary: str,
        correlation_id: str | None = None,
    ) -> list[HospitalConfigurationEntryRecord]:
        scoped_hospital_id = validate_hospital_id_value(hospital_id)
        validate_canonical_key_set(list(entries.keys()) + list(optional_keys_to_delete))
        now = utc_now().replace(tzinfo=None)
        corr_uuid = _parse_correlation_uuid(correlation_id)

        try:
            existing_rows = (
                self._session.execute(
                    select(HospitalConfiguration)
                    .where(
                        HospitalConfiguration.hospital_id == scoped_hospital_id,
                        HospitalConfiguration.config_key.in_(ALLOWED_CONFIG_KEYS),
                    )
                    .with_for_update()
                )
                .scalars()
                .all()
            )
            by_key = {row.config_key: row for row in existing_rows}

            for key, value in entries.items():
                spec = CANONICAL_CONFIG_REGISTRY[key]
                existing = by_key.get(key)
                if existing is not None:
                    existing.config_value = value
                    existing.description = spec.description
                    existing.updated_at = now
                else:
                    self._session.add(
                        HospitalConfiguration(
                            config_key=key,
                            config_value=value,
                            description=spec.description,
                            updated_at=now,
                            hospital_id=scoped_hospital_id,
                        )
                    )

            for opt_key in optional_keys_to_delete:
                if opt_key in by_key:
                    self._session.execute(
                        delete(HospitalConfiguration).where(
                            HospitalConfiguration.hospital_id == scoped_hospital_id,
                            HospitalConfiguration.config_key == opt_key,
                        )
                    )

            self._session.add(
                AuditEvent(
                    actor_user_id=actor_user_id,
                    event_type=event_type,
                    entity_name="HospitalConfiguration",
                    entity_id="hospital.configuration",
                    event_summary=event_summary[:500],
                    correlation_id=corr_uuid,
                    hospital_id=scoped_hospital_id,
                )
            )
            self._session.commit()
        except IntegrityError as exc:
            self._session.rollback()
            raise ConflictError(
                "Concurrent hospital configuration update detected. Please retry."
            ) from exc
        except Exception:
            self._session.rollback()
            raise

        return self.get_canonical_entries(hospital_id=scoped_hospital_id)

    def set_activation_status(
        self,
        *,
        hospital_id: int,
        is_active: bool,
        actor_user_id: int | None,
        correlation_id: str | None = None,
    ) -> list[HospitalConfigurationEntryRecord]:
        scoped_hospital_id = validate_hospital_id_value(hospital_id)
        event_type = (
            "HospitalConfigurationActivated" if is_active else "HospitalConfigurationDeactivated"
        )
        event_summary = (
            "Administrator activated hospital configuration."
            if is_active
            else "Administrator deactivated hospital configuration."
        )
        return self.upsert_canonical_entries(
            hospital_id=scoped_hospital_id,
            entries={KEY_CONFIG_IS_ACTIVE: "true" if is_active else "false"},
            optional_keys_to_delete=(),
            actor_user_id=actor_user_id,
            event_type=event_type,
            event_summary=event_summary,
            correlation_id=correlation_id,
        )
