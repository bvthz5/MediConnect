"""Read-only Patient Doctor Discovery service (M3.17)."""

from __future__ import annotations

from collections import defaultdict

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.exceptions import NotFoundError
from app.modules.doctor.models import Doctor, DoctorDepartment, DoctorSpecialization
from app.modules.hospital.models import Department, Hospital, HospitalDoctor, Specialization
from app.modules.patient.doctor_discovery_schemas import (
    PatientDoctorDetailResponse,
    PatientDoctorDirectoryFilterOptions,
    PatientDoctorDirectoryItem,
    PatientDoctorDirectoryResponse,
    PatientDoctorHospitalAffiliation,
)
from app.modules.patient.hospital_discovery_schemas import (
    PatientHospitalDepartmentSummary,
    PatientHospitalSpecializationSummary,
)
from app.shared.constants.statuses import DoctorStatus, HospitalStatus
from app.shared.utilities.pagination import PageParams, PaginatedResponse


def _clean_text(value: str | None) -> str | None:
    if value is None:
        return None
    normalized = " ".join(value.strip().split())
    return normalized or None


def _split_languages(raw: str | None) -> list[str]:
    if not raw:
        return []
    return [part.strip() for part in raw.split(",") if part.strip()]


def _format_doctor_name(first_name: str, last_name: str) -> str:
    full = f"{first_name.strip()} {last_name.strip()}".strip()
    return full if full.lower().startswith("dr.") else f"Dr. {full}"


class PatientDoctorDiscoveryService:
    """Provides patient-safe read-only doctor directory and detail queries."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def _load_active_affiliations(
        self, doctor_ids: list[int]
    ) -> dict[int, list[PatientDoctorHospitalAffiliation]]:
        if not doctor_ids:
            return {}
        rows = self._session.execute(
            select(HospitalDoctor, Hospital)
            .join(Hospital, Hospital.hospital_id == HospitalDoctor.hospital_id)
            .where(
                HospitalDoctor.doctor_id.in_(doctor_ids),
                HospitalDoctor.doctor_status == DoctorStatus.ACTIVE.value,
                Hospital.hospital_status == HospitalStatus.ACTIVE.value,
            )
            .order_by(Hospital.hospital_name.asc(), Hospital.hospital_id.asc())
        ).all()
        by_doc: dict[int, list[PatientDoctorHospitalAffiliation]] = defaultdict(list)
        for hd, hosp in rows:
            by_doc[hd.doctor_id].append(
                PatientDoctorHospitalAffiliation(
                    hospital_id=hosp.hospital_id,
                    hospital_name=hosp.hospital_name,
                    is_online_enabled=bool(hd.is_online_enabled),
                )
            )
        return by_doc

    def _load_active_departments(
        self, doctor_ids: list[int], active_hospital_ids_by_doc: dict[int, set[int]]
    ) -> dict[int, list[PatientHospitalDepartmentSummary]]:
        if not doctor_ids:
            return {}
        rows = self._session.execute(
            select(DoctorDepartment.doctor_id, DoctorDepartment.hospital_id, Department)
            .join(Department, Department.department_id == DoctorDepartment.department_id)
            .where(
                DoctorDepartment.doctor_id.in_(doctor_ids),
                Department.is_active == True,  # noqa: E712
            )
            .order_by(Department.department_name.asc(), Department.department_id.asc())
        ).all()
        by_doc: dict[int, list[PatientHospitalDepartmentSummary]] = defaultdict(list)
        seen: dict[int, set[int]] = defaultdict(set)
        for did, hid, dept in rows:
            if hid not in active_hospital_ids_by_doc.get(did, set()):
                continue
            if dept.department_id in seen[did]:
                continue
            seen[did].add(dept.department_id)
            by_doc[did].append(
                PatientHospitalDepartmentSummary(
                    department_id=dept.department_id,
                    department_name=dept.department_name,
                    description=_clean_text(dept.description),
                )
            )
        return by_doc

    def _load_active_specializations(
        self, doctor_ids: list[int]
    ) -> dict[int, list[PatientHospitalSpecializationSummary]]:
        if not doctor_ids:
            return {}
        rows = self._session.execute(
            select(DoctorSpecialization.doctor_id, Specialization)
            .join(
                Specialization,
                Specialization.specialization_id == DoctorSpecialization.specialization_id,
            )
            .where(
                DoctorSpecialization.doctor_id.in_(doctor_ids),
                Specialization.is_active == True,  # noqa: E712
            )
            .order_by(
                Specialization.specialization_name.asc(),
                Specialization.specialization_id.asc(),
            )
        ).all()
        by_doc: dict[int, list[PatientHospitalSpecializationSummary]] = defaultdict(list)
        seen: dict[int, set[int]] = defaultdict(set)
        for did, spec in rows:
            if spec.specialization_id in seen[did]:
                continue
            seen[did].add(spec.specialization_id)
            by_doc[did].append(
                PatientHospitalSpecializationSummary(
                    specialization_id=spec.specialization_id,
                    specialization_name=spec.specialization_name,
                    description=_clean_text(spec.description),
                )
            )
        return by_doc

    def list_doctors(
        self,
        *,
        q: str | None = None,
        hospital_id: int | None = None,
        department_id: int | None = None,
        specialization_id: int | None = None,
        online_only: bool = False,
        page: int = 1,
        page_size: int = 12,
    ) -> PatientDoctorDirectoryResponse:
        """List active participating doctors with deterministic filtering and pagination."""
        params = PageParams(page=page, page_size=page_size)
        clean_q = _clean_text(q)
        clean_q_cf = clean_q.casefold() if clean_q else None

        active_doctors = list(
            self._session.execute(
                select(Doctor)
                .where(Doctor.doctor_status == DoctorStatus.ACTIVE.value)
                .order_by(Doctor.first_name.asc(), Doctor.last_name.asc(), Doctor.doctor_id.asc())
            ).scalars()
        )
        all_doctor_ids = [d.doctor_id for d in active_doctors]
        affiliations_map = self._load_active_affiliations(all_doctor_ids)

        # Only doctors with at least one Active affiliation at an Active hospital are discoverable
        eligible_doctors = [d for d in active_doctors if affiliations_map.get(d.doctor_id)]
        eligible_ids = [d.doctor_id for d in eligible_doctors]
        active_hids_by_doc = {
            did: {aff.hospital_id for aff in affiliations_map.get(did, [])}
            for did in eligible_ids
        }
        dept_map = self._load_active_departments(eligible_ids, active_hids_by_doc)
        spec_map = self._load_active_specializations(eligible_ids)

        hospital_options: dict[int, PatientDoctorHospitalAffiliation] = {}
        dept_options: dict[int, PatientHospitalDepartmentSummary] = {}
        spec_options: dict[int, PatientHospitalSpecializationSummary] = {}

        for doc in eligible_doctors:
            for aff in affiliations_map.get(doc.doctor_id, []):
                hospital_options.setdefault(aff.hospital_id, aff)
            for dept in dept_map.get(doc.doctor_id, []):
                dept_options.setdefault(dept.department_id, dept)
            for spec in spec_map.get(doc.doctor_id, []):
                spec_options.setdefault(spec.specialization_id, spec)

        filtered: list[Doctor] = []
        for doc in eligible_doctors:
            did = doc.doctor_id
            full_name = _format_doctor_name(doc.first_name, doc.last_name)
            if clean_q_cf and clean_q_cf not in full_name.casefold():
                continue
            affs = affiliations_map.get(did, [])
            if hospital_id is not None and not any(a.hospital_id == hospital_id for a in affs):
                continue
            if department_id is not None and not any(
                d.department_id == department_id for d in dept_map.get(did, [])
            ):
                continue
            if specialization_id is not None and not any(
                s.specialization_id == specialization_id for s in spec_map.get(did, [])
            ):
                continue
            doc_online = bool(doc.is_online_enabled) or any(a.is_online_enabled for a in affs)
            if online_only and not doc_online:
                continue
            filtered.append(doc)

        total_items = len(filtered)
        page_slice = filtered[params.offset : params.offset + params.page_size]

        items = [
            PatientDoctorDirectoryItem(
                doctor_id=doc.doctor_id,
                full_name=_format_doctor_name(doc.first_name, doc.last_name),
                qualifications=_clean_text(doc.qualifications),
                experience_years=doc.experience_years,
                languages_spoken=_split_languages(doc.languages_spoken),
                profile_summary=_clean_text(doc.profile_summary),
                has_profile_photo=bool(doc.profile_photo_blob_key),
                profile_photo_url=(
                    f"/api/v1/doctors/public/{doc.doctor_id}/photo"
                    if doc.profile_photo_blob_key
                    else None
                ),
                is_online_enabled=bool(doc.is_online_enabled)
                or any(a.is_online_enabled for a in affiliations_map.get(doc.doctor_id, [])),
                hospitals=affiliations_map.get(doc.doctor_id, []),
                departments=dept_map.get(doc.doctor_id, []),
                specializations=spec_map.get(doc.doctor_id, []),
            )
            for doc in page_slice
        ]

        return PatientDoctorDirectoryResponse(
            items=items,
            meta=PaginatedResponse.create(
                items=items,
                total_items=total_items,
                params=params,
            ).meta,
            filters=PatientDoctorDirectoryFilterOptions(
                hospitals=sorted(
                    hospital_options.values(),
                    key=lambda h: (h.hospital_name.casefold(), h.hospital_id),
                ),
                departments=sorted(
                    dept_options.values(),
                    key=lambda d: (d.department_name.casefold(), d.department_id),
                ),
                specializations=sorted(
                    spec_options.values(),
                    key=lambda s: (s.specialization_name.casefold(), s.specialization_id),
                ),
            ),
        )

    def get_doctor_detail(self, doctor_id: int) -> PatientDoctorDetailResponse:
        """Return patient-safe detail for an active participating doctor."""
        if doctor_id <= 0:
            raise NotFoundError("Doctor was not found.")

        doc = self._session.execute(
            select(Doctor).where(
                Doctor.doctor_id == doctor_id,
                Doctor.doctor_status == DoctorStatus.ACTIVE.value,
            )
        ).scalar_one_or_none()
        if doc is None:
            raise NotFoundError("Doctor was not found.")

        affs = self._load_active_affiliations([doc.doctor_id]).get(doc.doctor_id, [])
        if not affs:
            raise NotFoundError("Doctor was not found.")

        active_hids = {doc.doctor_id: {a.hospital_id for a in affs}}
        depts = self._load_active_departments([doc.doctor_id], active_hids).get(doc.doctor_id, [])
        specs = self._load_active_specializations([doc.doctor_id]).get(doc.doctor_id, [])

        return PatientDoctorDetailResponse(
            doctor_id=doc.doctor_id,
            full_name=_format_doctor_name(doc.first_name, doc.last_name),
            qualifications=_clean_text(doc.qualifications),
            experience_years=doc.experience_years,
            languages_spoken=_split_languages(doc.languages_spoken),
            profile_summary=_clean_text(doc.profile_summary),
            has_profile_photo=bool(doc.profile_photo_blob_key),
            profile_photo_url=(
                f"/api/v1/doctors/public/{doc.doctor_id}/photo"
                if doc.profile_photo_blob_key
                else None
            ),
            is_online_enabled=bool(doc.is_online_enabled)
            or any(a.is_online_enabled for a in affs),
            hospitals=affs,
            departments=depts,
            specializations=specs,
        )
