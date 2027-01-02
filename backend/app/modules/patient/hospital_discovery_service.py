"""Read-only Patient Hospital Discovery service (M3.16)."""

from __future__ import annotations

from collections import defaultdict
from urllib.parse import urlparse

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.exceptions import NotFoundError
from app.modules.hospital.models import (
    Department,
    Hospital,
    HospitalConfiguration,
    HospitalSpecialization,
    Specialization,
)
from app.modules.hospital.registry import (
    KEY_ADDRESS_CITY,
    KEY_ADDRESS_COUNTRY,
    KEY_ADDRESS_DISTRICT,
    KEY_ADDRESS_LINE1,
    KEY_ADDRESS_LINE2,
    KEY_ADDRESS_POSTAL_CODE,
    KEY_ADDRESS_STATE,
    KEY_CONTACT_EMAIL,
    KEY_CONTACT_EMERGENCY_PHONE,
    KEY_CONTACT_PHONE,
    KEY_CONTACT_WEBSITE,
    KEY_LOCATION_LATITUDE,
    KEY_LOCATION_LONGITUDE,
    KEY_PROFILE_DESCRIPTION,
    KEY_PROFILE_LOGO_URL,
    KEY_PROFILE_TYPE,
    KEY_REGIONAL_TIMEZONE,
)
from app.modules.patient.hospital_discovery_schemas import (
    PatientHospitalDepartmentSummary,
    PatientHospitalDetailResponse,
    PatientHospitalDirectoryFilterOptions,
    PatientHospitalDirectoryItem,
    PatientHospitalDirectoryResponse,
    PatientHospitalSpecializationSummary,
)
from app.shared.constants.statuses import HospitalStatus
from app.shared.utilities.pagination import PageParams, PaginatedResponse

_PUBLIC_CONFIG_KEYS: tuple[str, ...] = (
    KEY_PROFILE_TYPE,
    KEY_PROFILE_DESCRIPTION,
    KEY_PROFILE_LOGO_URL,
    KEY_CONTACT_PHONE,
    KEY_CONTACT_EMAIL,
    KEY_CONTACT_EMERGENCY_PHONE,
    KEY_CONTACT_WEBSITE,
    KEY_ADDRESS_LINE1,
    KEY_ADDRESS_LINE2,
    KEY_ADDRESS_CITY,
    KEY_ADDRESS_DISTRICT,
    KEY_ADDRESS_STATE,
    KEY_ADDRESS_COUNTRY,
    KEY_ADDRESS_POSTAL_CODE,
    KEY_LOCATION_LATITUDE,
    KEY_LOCATION_LONGITUDE,
    KEY_REGIONAL_TIMEZONE,
)


def _clean_float(value: str | None) -> float | None:
    if not value:
        return None
    try:
        num = float(value.strip())
    except ValueError:
        return None
    return num


def _clean_text(value: str | None) -> str | None:
    if value is None:
        return None
    normalized = " ".join(value.strip().split())
    return normalized or None


def _clean_http_url(value: str | None) -> str | None:
    cleaned = (value or "").strip()
    if not cleaned:
        return None
    if cleaned.startswith("/api/v1/hospital/public/"):
        return cleaned
    parsed = urlparse(cleaned)
    if parsed.scheme.lower() in ("http", "https") and parsed.netloc:
        return cleaned
    return None


def _truncate_description(value: str | None, *, limit: int = 200) -> str | None:
    cleaned = _clean_text(value)
    if cleaned is None or len(cleaned) <= limit:
        return cleaned
    return f"{cleaned[: limit - 1].rstrip()}…"


def _escape_like_pattern(term: str) -> str:
    return term.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_").replace("[", "\\[")


class PatientHospitalDiscoveryService:
    """Provides patient-safe read-only hospital directory and detail queries."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def _load_config_map(self, hospital_ids: list[int]) -> dict[int, dict[str, str]]:
        if not hospital_ids:
            return {}
        rows = self._session.execute(
            select(HospitalConfiguration).where(
                HospitalConfiguration.hospital_id.in_(hospital_ids),
                HospitalConfiguration.config_key.in_(_PUBLIC_CONFIG_KEYS),
            )
        ).scalars()
        result: dict[int, dict[str, str]] = defaultdict(dict)
        for row in rows:
            result[row.hospital_id][row.config_key] = row.config_value
        return result

    def _load_active_departments(
        self, hospital_ids: list[int]
    ) -> dict[int, list[PatientHospitalDepartmentSummary]]:
        if not hospital_ids:
            return {}
        rows = self._session.execute(
            select(Department)
            .where(
                Department.hospital_id.in_(hospital_ids),
                Department.is_active == True,  # noqa: E712
            )
            .order_by(Department.department_name.asc(), Department.department_id.asc())
        ).scalars()
        by_hospital: dict[int, list[PatientHospitalDepartmentSummary]] = defaultdict(list)
        for dept in rows:
            by_hospital[dept.hospital_id].append(
                PatientHospitalDepartmentSummary(
                    department_id=dept.department_id,
                    department_name=dept.department_name,
                    description=_clean_text(dept.description),
                )
            )
        return by_hospital

    def _load_active_specializations(
        self, hospital_ids: list[int]
    ) -> dict[int, list[PatientHospitalSpecializationSummary]]:
        if not hospital_ids:
            return {}
        rows = self._session.execute(
            select(HospitalSpecialization.hospital_id, Specialization)
            .join(
                Specialization,
                Specialization.specialization_id == HospitalSpecialization.specialization_id,
            )
            .where(
                HospitalSpecialization.hospital_id.in_(hospital_ids),
                HospitalSpecialization.is_active == True,  # noqa: E712
                Specialization.is_active == True,  # noqa: E712
            )
            .order_by(
                Specialization.specialization_name.asc(),
                Specialization.specialization_id.asc(),
            )
        ).all()
        by_hospital: dict[int, list[PatientHospitalSpecializationSummary]] = defaultdict(list)
        seen_by_hospital: dict[int, set[int]] = defaultdict(set)
        for hid, spec in rows:
            if spec.specialization_id in seen_by_hospital[hid]:
                continue
            seen_by_hospital[hid].add(spec.specialization_id)
            by_hospital[hid].append(
                PatientHospitalSpecializationSummary(
                    specialization_id=spec.specialization_id,
                    specialization_name=spec.specialization_name,
                    description=_clean_text(spec.description),
                )
            )
        return by_hospital

    def list_hospitals(
        self,
        *,
        q: str | None = None,
        city: str | None = None,
        district: str | None = None,
        hospital_type: str | None = None,
        department_id: int | None = None,
        specialization_id: int | None = None,
        page: int = 1,
        page_size: int = 12,
    ) -> PatientHospitalDirectoryResponse:
        """List active participating hospitals with deterministic filtering and pagination."""
        params = PageParams(page=page, page_size=page_size)
        clean_q = _clean_text(q)
        clean_city = _clean_text(city)
        clean_district = _clean_text(district)
        clean_type = _clean_text(hospital_type)

        # Load all Active hospitals deterministically for filter options and exact config filtering.
        all_active_hospitals = list(
            self._session.execute(
                select(Hospital)
                .where(Hospital.hospital_status == HospitalStatus.ACTIVE.value)
                .order_by(Hospital.hospital_name.asc(), Hospital.hospital_id.asc())
            ).scalars()
        )
        all_active_ids = [h.hospital_id for h in all_active_hospitals]
        config_map = self._load_config_map(all_active_ids)
        dept_map = self._load_active_departments(all_active_ids)
        spec_map = self._load_active_specializations(all_active_ids)

        # Build filter options across all eligible hospitals
        cities_set: set[str] = set()
        districts_set: set[str] = set()
        types_set: set[str] = set()
        dept_options_by_id: dict[int, PatientHospitalDepartmentSummary] = {}
        spec_options_by_id: dict[int, PatientHospitalSpecializationSummary] = {}

        for hosp in all_active_hospitals:
            cfg = config_map.get(hosp.hospital_id, {})
            if c := _clean_text(cfg.get(KEY_ADDRESS_CITY)):
                cities_set.add(c)
            if d := _clean_text(cfg.get(KEY_ADDRESS_DISTRICT)):
                districts_set.add(d)
            if t := _clean_text(cfg.get(KEY_PROFILE_TYPE)):
                types_set.add(t)
            for dept in dept_map.get(hosp.hospital_id, []):
                dept_options_by_id.setdefault(dept.department_id, dept)
            for spec in spec_map.get(hosp.hospital_id, []):
                spec_options_by_id.setdefault(spec.specialization_id, spec)

        filtered: list[Hospital] = []
        clean_q_cf = clean_q.casefold() if clean_q else None
        for hosp in all_active_hospitals:
            hid = hosp.hospital_id
            if clean_q_cf and clean_q_cf not in hosp.hospital_name.casefold():
                continue
            cfg = config_map.get(hid, {})
            if (
                clean_city
                and (_clean_text(cfg.get(KEY_ADDRESS_CITY)) or "").casefold()
                != clean_city.casefold()
            ):
                continue
            if (
                clean_district
                and (_clean_text(cfg.get(KEY_ADDRESS_DISTRICT)) or "").casefold()
                != clean_district.casefold()
            ):
                continue
            if (
                clean_type
                and (_clean_text(cfg.get(KEY_PROFILE_TYPE)) or "").casefold()
                != clean_type.casefold()
            ):
                continue
            if department_id is not None and not any(
                d.department_id == department_id for d in dept_map.get(hid, [])
            ):
                continue
            if specialization_id is not None and not any(
                s.specialization_id == specialization_id for s in spec_map.get(hid, [])
            ):
                continue
            filtered.append(hosp)

        total_items = len(filtered)
        page_slice = filtered[params.offset : params.offset + params.page_size]

        items = [
            PatientHospitalDirectoryItem(
                hospital_id=hosp.hospital_id,
                hospital_name=hosp.hospital_name,
                hospital_type=_clean_text(
                    config_map.get(hosp.hospital_id, {}).get(KEY_PROFILE_TYPE)
                ),
                logo_url=_clean_http_url(
                    config_map.get(hosp.hospital_id, {}).get(KEY_PROFILE_LOGO_URL)
                ),
                short_description=_truncate_description(
                    config_map.get(hosp.hospital_id, {}).get(KEY_PROFILE_DESCRIPTION)
                ),
                city=_clean_text(config_map.get(hosp.hospital_id, {}).get(KEY_ADDRESS_CITY)),
                district=_clean_text(
                    config_map.get(hosp.hospital_id, {}).get(KEY_ADDRESS_DISTRICT)
                ),
                state=_clean_text(config_map.get(hosp.hospital_id, {}).get(KEY_ADDRESS_STATE)),
                latitude=_clean_float(
                    config_map.get(hosp.hospital_id, {}).get(KEY_LOCATION_LATITUDE)
                ),
                longitude=_clean_float(
                    config_map.get(hosp.hospital_id, {}).get(KEY_LOCATION_LONGITUDE)
                ),
                departments=dept_map.get(hosp.hospital_id, []),
                specializations=spec_map.get(hosp.hospital_id, []),
            )
            for hosp in page_slice
        ]

        return PatientHospitalDirectoryResponse(
            items=items,
            meta=PaginatedResponse.create(
                items=items,
                total_items=total_items,
                params=params,
            ).meta,
            filters=PatientHospitalDirectoryFilterOptions(
                cities=sorted(cities_set, key=str.casefold),
                districts=sorted(districts_set, key=str.casefold),
                hospital_types=sorted(types_set, key=str.casefold),
                departments=sorted(
                    dept_options_by_id.values(),
                    key=lambda d: (d.department_name.casefold(), d.department_id),
                ),
                specializations=sorted(
                    spec_options_by_id.values(),
                    key=lambda s: (s.specialization_name.casefold(), s.specialization_id),
                ),
            ),
        )

    def get_hospital_detail(self, hospital_id: int) -> PatientHospitalDetailResponse:
        """Return patient-safe detail for an active participating hospital."""
        if hospital_id <= 0:
            raise NotFoundError("Hospital was not found.")

        hosp = self._session.execute(
            select(Hospital).where(
                Hospital.hospital_id == hospital_id,
                Hospital.hospital_status == HospitalStatus.ACTIVE.value,
            )
        ).scalar_one_or_none()
        if hosp is None:
            raise NotFoundError("Hospital was not found.")

        cfg = self._load_config_map([hosp.hospital_id]).get(hosp.hospital_id, {})
        depts = self._load_active_departments([hosp.hospital_id]).get(hosp.hospital_id, [])
        specs = self._load_active_specializations([hosp.hospital_id]).get(hosp.hospital_id, [])

        return PatientHospitalDetailResponse(
            hospital_id=hosp.hospital_id,
            hospital_name=hosp.hospital_name,
            hospital_type=_clean_text(cfg.get(KEY_PROFILE_TYPE)),
            description=_clean_text(cfg.get(KEY_PROFILE_DESCRIPTION)),
            logo_url=_clean_http_url(cfg.get(KEY_PROFILE_LOGO_URL)),
            phone=_clean_text(cfg.get(KEY_CONTACT_PHONE)),
            email=_clean_text(cfg.get(KEY_CONTACT_EMAIL)),
            emergency_phone=_clean_text(cfg.get(KEY_CONTACT_EMERGENCY_PHONE)),
            website=_clean_http_url(cfg.get(KEY_CONTACT_WEBSITE)),
            line1=_clean_text(cfg.get(KEY_ADDRESS_LINE1)),
            line2=_clean_text(cfg.get(KEY_ADDRESS_LINE2)),
            city=_clean_text(cfg.get(KEY_ADDRESS_CITY)),
            district=_clean_text(cfg.get(KEY_ADDRESS_DISTRICT)),
            state=_clean_text(cfg.get(KEY_ADDRESS_STATE)),
            country=_clean_text(cfg.get(KEY_ADDRESS_COUNTRY)),
            postal_code=_clean_text(cfg.get(KEY_ADDRESS_POSTAL_CODE)),
            latitude=_clean_float(cfg.get(KEY_LOCATION_LATITUDE)),
            longitude=_clean_float(cfg.get(KEY_LOCATION_LONGITUDE)),
            timezone=_clean_text(cfg.get(KEY_REGIONAL_TIMEZONE)) or "UTC",
            departments=depts,
            specializations=specs,
        )
