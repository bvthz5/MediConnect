"""SuperAdmin Clinical Directory routes (/api/v1/platform/clinical/*)."""

from typing import Annotated

from fastapi import APIRouter, Body, Depends, Query, Response, status
from sqlalchemy.orm import Session

from app.core.dependencies import get_correlation_id
from app.database.session import get_db_session
from app.modules.identity.dependencies import require_super_admin_mfa
from app.modules.identity.schemas import AuthenticatedPrincipal
from app.modules.platform.clinical_schemas import (
    DepartmentSortField,
    DoctorSortField,
    PlatformDepartmentCreateRequest,
    PlatformDepartmentDetailResponse,
    PlatformDepartmentItem,
    PlatformDepartmentListResponse,
    PlatformDepartmentUpdateRequest,
    PlatformDoctorAffiliationCreateRequest,
    PlatformDoctorAffiliationUpdateRequest,
    PlatformDoctorCreateRequest,
    PlatformDoctorDepartmentsReplaceRequest,
    PlatformDoctorDetailResponse,
    PlatformDoctorListResponse,
    PlatformDoctorSpecializationsReplaceRequest,
    PlatformDoctorSummary,
    PlatformDoctorUpdateRequest,
    PlatformHospitalSpecializationAdoptionItem,
    PlatformHospitalSpecializationAdoptionResponse,
    PlatformHospitalSpecializationToggleRequest,
    SortDirection,
)
from app.modules.platform.clinical_service import (
    PlatformClinicalRepository,
    PlatformClinicalService,
)
from app.modules.platform.schemas import PlatformUserActionReasonRequest

router = APIRouter(prefix="/clinical", tags=["Platform Clinical Directory"])


def get_platform_clinical_service(
    session: Annotated[Session, Depends(get_db_session)],
) -> PlatformClinicalService:
    return PlatformClinicalService(PlatformClinicalRepository(session))


# ---------------------------------------------------------------------------
# Departments
# ---------------------------------------------------------------------------


@router.get("/departments", response_model=PlatformDepartmentListResponse)
def list_clinical_departments(
    principal: Annotated[AuthenticatedPrincipal, Depends(require_super_admin_mfa)],
    service: Annotated[PlatformClinicalService, Depends(get_platform_clinical_service)],
    hospital_id: Annotated[int | None, Query(ge=1)] = None,
    search: Annotated[str | None, Query(max_length=100)] = None,
    is_active: Annotated[bool | None, Query()] = None,
    sort_by: Annotated[DepartmentSortField, Query()] = "department_name",
    sort_dir: Annotated[SortDirection, Query()] = "asc",
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 20,
) -> PlatformDepartmentListResponse:
    return service.list_departments(
        principal,
        hospital_id=hospital_id,
        search=search,
        is_active=is_active,
        sort_by=sort_by,
        sort_dir=sort_dir,
        page=page,
        page_size=page_size,
    )


@router.get("/departments/{department_id}", response_model=PlatformDepartmentDetailResponse)
def get_clinical_department_detail(
    department_id: int,
    principal: Annotated[AuthenticatedPrincipal, Depends(require_super_admin_mfa)],
    service: Annotated[PlatformClinicalService, Depends(get_platform_clinical_service)],
) -> PlatformDepartmentDetailResponse:
    return service.get_department_detail(principal, department_id)


@router.post(
    "/departments",
    response_model=PlatformDepartmentItem,
    status_code=status.HTTP_201_CREATED,
)
def create_clinical_department(
    payload: PlatformDepartmentCreateRequest,
    principal: Annotated[AuthenticatedPrincipal, Depends(require_super_admin_mfa)],
    service: Annotated[PlatformClinicalService, Depends(get_platform_clinical_service)],
    correlation_id: Annotated[str, Depends(get_correlation_id)],
) -> PlatformDepartmentItem:
    return service.create_department(principal, payload, correlation_id)


@router.patch("/departments/{department_id}", response_model=PlatformDepartmentItem)
def update_clinical_department(
    department_id: int,
    payload: PlatformDepartmentUpdateRequest,
    principal: Annotated[AuthenticatedPrincipal, Depends(require_super_admin_mfa)],
    service: Annotated[PlatformClinicalService, Depends(get_platform_clinical_service)],
    correlation_id: Annotated[str, Depends(get_correlation_id)],
) -> PlatformDepartmentItem:
    return service.update_department(principal, department_id, payload, correlation_id)


@router.post("/departments/{department_id}/activate", response_model=PlatformDepartmentItem)
def activate_clinical_department(
    department_id: int,
    principal: Annotated[AuthenticatedPrincipal, Depends(require_super_admin_mfa)],
    service: Annotated[PlatformClinicalService, Depends(get_platform_clinical_service)],
    correlation_id: Annotated[str, Depends(get_correlation_id)],
) -> PlatformDepartmentItem:
    return service.set_department_status(
        principal, department_id, is_active=True, correlation_id=correlation_id
    )


@router.post("/departments/{department_id}/deactivate", response_model=PlatformDepartmentItem)
def deactivate_clinical_department(
    department_id: int,
    principal: Annotated[AuthenticatedPrincipal, Depends(require_super_admin_mfa)],
    service: Annotated[PlatformClinicalService, Depends(get_platform_clinical_service)],
    correlation_id: Annotated[str, Depends(get_correlation_id)],
) -> PlatformDepartmentItem:
    return service.set_department_status(
        principal, department_id, is_active=False, correlation_id=correlation_id
    )


@router.post("/departments/{department_id}/archive", response_model=PlatformDepartmentItem)
def archive_clinical_department(
    department_id: int,
    principal: Annotated[AuthenticatedPrincipal, Depends(require_super_admin_mfa)],
    service: Annotated[PlatformClinicalService, Depends(get_platform_clinical_service)],
    correlation_id: Annotated[str, Depends(get_correlation_id)],
) -> PlatformDepartmentItem:
    return service.set_department_status(
        principal, department_id, is_active=False, archived=True, correlation_id=correlation_id
    )


@router.delete("/departments/{department_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_clinical_department(
    department_id: int,
    principal: Annotated[AuthenticatedPrincipal, Depends(require_super_admin_mfa)],
    service: Annotated[PlatformClinicalService, Depends(get_platform_clinical_service)],
    correlation_id: Annotated[str, Depends(get_correlation_id)],
) -> Response:
    service.delete_department(principal, department_id, correlation_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# ---------------------------------------------------------------------------
# Doctors
# ---------------------------------------------------------------------------


@router.get("/doctors", response_model=PlatformDoctorListResponse)
def list_clinical_doctors(
    principal: Annotated[AuthenticatedPrincipal, Depends(require_super_admin_mfa)],
    service: Annotated[PlatformClinicalService, Depends(get_platform_clinical_service)],
    hospital_id: Annotated[int | None, Query(ge=1)] = None,
    department_id: Annotated[int | None, Query(ge=1)] = None,
    specialization_id: Annotated[int | None, Query(ge=1)] = None,
    doctor_status: Annotated[str | None, Query(max_length=20)] = None,
    account_status: Annotated[str | None, Query(max_length=20)] = None,
    search: Annotated[str | None, Query(max_length=100)] = None,
    sort_by: Annotated[DoctorSortField, Query()] = "last_name",
    sort_dir: Annotated[SortDirection, Query()] = "asc",
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 20,
) -> PlatformDoctorListResponse:
    return service.list_doctors(
        principal,
        hospital_id=hospital_id,
        department_id=department_id,
        specialization_id=specialization_id,
        doctor_status=doctor_status,
        account_status=account_status,
        search=search,
        sort_by=sort_by,
        sort_dir=sort_dir,
        page=page,
        page_size=page_size,
    )


@router.get("/doctors/{doctor_id}", response_model=PlatformDoctorDetailResponse)
def get_clinical_doctor_detail(
    doctor_id: int,
    principal: Annotated[AuthenticatedPrincipal, Depends(require_super_admin_mfa)],
    service: Annotated[PlatformClinicalService, Depends(get_platform_clinical_service)],
) -> PlatformDoctorDetailResponse:
    return service.get_doctor_detail(principal, doctor_id)


@router.post(
    "/doctors",
    response_model=PlatformDoctorSummary,
    status_code=status.HTTP_201_CREATED,
)
def create_clinical_doctor(
    payload: PlatformDoctorCreateRequest,
    principal: Annotated[AuthenticatedPrincipal, Depends(require_super_admin_mfa)],
    service: Annotated[PlatformClinicalService, Depends(get_platform_clinical_service)],
    correlation_id: Annotated[str, Depends(get_correlation_id)],
) -> PlatformDoctorSummary:
    return service.create_doctor(principal, payload, correlation_id)


@router.patch("/doctors/{doctor_id}", response_model=PlatformDoctorSummary)
def update_clinical_doctor(
    doctor_id: int,
    payload: PlatformDoctorUpdateRequest,
    principal: Annotated[AuthenticatedPrincipal, Depends(require_super_admin_mfa)],
    service: Annotated[PlatformClinicalService, Depends(get_platform_clinical_service)],
    correlation_id: Annotated[str, Depends(get_correlation_id)],
) -> PlatformDoctorSummary:
    return service.update_doctor(principal, doctor_id, payload, correlation_id)


@router.post("/doctors/{doctor_id}/activate", response_model=PlatformDoctorSummary)
def activate_clinical_doctor(
    doctor_id: int,
    principal: Annotated[AuthenticatedPrincipal, Depends(require_super_admin_mfa)],
    service: Annotated[PlatformClinicalService, Depends(get_platform_clinical_service)],
    correlation_id: Annotated[str, Depends(get_correlation_id)],
    hospital_id: Annotated[int | None, Query(ge=1)] = None,
) -> PlatformDoctorSummary:
    return service.set_doctor_lifecycle(
        principal, doctor_id, "activate", correlation_id, hospital_id=hospital_id
    )


@router.post("/doctors/{doctor_id}/deactivate", response_model=PlatformDoctorSummary)
def deactivate_clinical_doctor(
    doctor_id: int,
    principal: Annotated[AuthenticatedPrincipal, Depends(require_super_admin_mfa)],
    service: Annotated[PlatformClinicalService, Depends(get_platform_clinical_service)],
    correlation_id: Annotated[str, Depends(get_correlation_id)],
    hospital_id: Annotated[int | None, Query(ge=1)] = None,
) -> PlatformDoctorSummary:
    return service.set_doctor_lifecycle(
        principal, doctor_id, "deactivate", correlation_id, hospital_id=hospital_id
    )


@router.post("/doctors/{doctor_id}/suspend", response_model=PlatformDoctorSummary)
def suspend_clinical_doctor(
    doctor_id: int,
    principal: Annotated[AuthenticatedPrincipal, Depends(require_super_admin_mfa)],
    service: Annotated[PlatformClinicalService, Depends(get_platform_clinical_service)],
    correlation_id: Annotated[str, Depends(get_correlation_id)],
    payload: Annotated[PlatformUserActionReasonRequest | None, Body()] = None,
) -> PlatformDoctorSummary:
    return service.set_doctor_lifecycle(
        principal,
        doctor_id,
        "suspend",
        correlation_id,
        reason=payload.reason if payload else None,
    )


@router.post("/doctors/{doctor_id}/block-login", response_model=PlatformDoctorSummary)
def block_clinical_doctor_login(
    doctor_id: int,
    principal: Annotated[AuthenticatedPrincipal, Depends(require_super_admin_mfa)],
    service: Annotated[PlatformClinicalService, Depends(get_platform_clinical_service)],
    correlation_id: Annotated[str, Depends(get_correlation_id)],
    payload: Annotated[PlatformUserActionReasonRequest | None, Body()] = None,
) -> PlatformDoctorSummary:
    return service.set_doctor_lifecycle(
        principal,
        doctor_id,
        "block_login",
        correlation_id,
        reason=payload.reason if payload else None,
    )


@router.post("/doctors/{doctor_id}/restore", response_model=PlatformDoctorSummary)
def restore_clinical_doctor(
    doctor_id: int,
    principal: Annotated[AuthenticatedPrincipal, Depends(require_super_admin_mfa)],
    service: Annotated[PlatformClinicalService, Depends(get_platform_clinical_service)],
    correlation_id: Annotated[str, Depends(get_correlation_id)],
) -> PlatformDoctorSummary:
    return service.set_doctor_lifecycle(principal, doctor_id, "restore", correlation_id)


@router.post(
    "/doctors/{doctor_id}/affiliations",
    response_model=PlatformDoctorSummary,
    status_code=status.HTTP_201_CREATED,
)
def add_clinical_doctor_affiliation(
    doctor_id: int,
    payload: PlatformDoctorAffiliationCreateRequest,
    principal: Annotated[AuthenticatedPrincipal, Depends(require_super_admin_mfa)],
    service: Annotated[PlatformClinicalService, Depends(get_platform_clinical_service)],
    correlation_id: Annotated[str, Depends(get_correlation_id)],
) -> PlatformDoctorSummary:
    return service.add_doctor_affiliation(principal, doctor_id, payload, correlation_id)


@router.patch(
    "/doctors/{doctor_id}/affiliations/{hospital_id}",
    response_model=PlatformDoctorSummary,
)
def update_clinical_doctor_affiliation(
    doctor_id: int,
    hospital_id: int,
    payload: PlatformDoctorAffiliationUpdateRequest,
    principal: Annotated[AuthenticatedPrincipal, Depends(require_super_admin_mfa)],
    service: Annotated[PlatformClinicalService, Depends(get_platform_clinical_service)],
    correlation_id: Annotated[str, Depends(get_correlation_id)],
) -> PlatformDoctorSummary:
    return service.update_doctor_affiliation(
        principal, doctor_id, hospital_id, payload, correlation_id
    )


@router.delete(
    "/doctors/{doctor_id}/affiliations/{hospital_id}",
    response_model=PlatformDoctorSummary,
)
def remove_clinical_doctor_affiliation(
    doctor_id: int,
    hospital_id: int,
    principal: Annotated[AuthenticatedPrincipal, Depends(require_super_admin_mfa)],
    service: Annotated[PlatformClinicalService, Depends(get_platform_clinical_service)],
    correlation_id: Annotated[str, Depends(get_correlation_id)],
) -> PlatformDoctorSummary:
    return service.remove_doctor_affiliation(principal, doctor_id, hospital_id, correlation_id)


@router.put(
    "/doctors/{doctor_id}/hospitals/{hospital_id}/departments",
    response_model=PlatformDoctorSummary,
)
def replace_clinical_doctor_departments(
    doctor_id: int,
    hospital_id: int,
    payload: PlatformDoctorDepartmentsReplaceRequest,
    principal: Annotated[AuthenticatedPrincipal, Depends(require_super_admin_mfa)],
    service: Annotated[PlatformClinicalService, Depends(get_platform_clinical_service)],
    correlation_id: Annotated[str, Depends(get_correlation_id)],
) -> PlatformDoctorSummary:
    return service.replace_doctor_departments(
        principal, doctor_id, hospital_id, payload, correlation_id
    )


@router.put(
    "/doctors/{doctor_id}/specializations",
    response_model=PlatformDoctorSummary,
)
def replace_clinical_doctor_specializations(
    doctor_id: int,
    payload: PlatformDoctorSpecializationsReplaceRequest,
    principal: Annotated[AuthenticatedPrincipal, Depends(require_super_admin_mfa)],
    service: Annotated[PlatformClinicalService, Depends(get_platform_clinical_service)],
    correlation_id: Annotated[str, Depends(get_correlation_id)],
) -> PlatformDoctorSummary:
    return service.replace_doctor_specializations(principal, doctor_id, payload, correlation_id)


# ---------------------------------------------------------------------------
# Hospital Specialization Adoption
# ---------------------------------------------------------------------------


@router.get(
    "/hospitals/{hospital_id}/specializations",
    response_model=PlatformHospitalSpecializationAdoptionResponse,
)
def get_hospital_specializations_adoption(
    hospital_id: int,
    principal: Annotated[AuthenticatedPrincipal, Depends(require_super_admin_mfa)],
    service: Annotated[PlatformClinicalService, Depends(get_platform_clinical_service)],
) -> PlatformHospitalSpecializationAdoptionResponse:
    return service.get_hospital_specializations_adoption(principal, hospital_id)


@router.post(
    "/hospitals/{hospital_id}/specializations/{specialization_id}/adopt",
    response_model=PlatformHospitalSpecializationAdoptionItem,
)
def adopt_hospital_specialization(
    hospital_id: int,
    specialization_id: int,
    principal: Annotated[AuthenticatedPrincipal, Depends(require_super_admin_mfa)],
    service: Annotated[PlatformClinicalService, Depends(get_platform_clinical_service)],
    correlation_id: Annotated[str, Depends(get_correlation_id)],
) -> PlatformHospitalSpecializationAdoptionItem:
    return service.set_hospital_specialization_adoption(
        principal,
        hospital_id,
        specialization_id,
        is_active=True,
        correlation_id=correlation_id,
    )


@router.post(
    "/hospitals/{hospital_id}/specializations/{specialization_id}/toggle",
    response_model=PlatformHospitalSpecializationAdoptionItem,
)
def toggle_hospital_specialization(
    hospital_id: int,
    specialization_id: int,
    payload: PlatformHospitalSpecializationToggleRequest,
    principal: Annotated[AuthenticatedPrincipal, Depends(require_super_admin_mfa)],
    service: Annotated[PlatformClinicalService, Depends(get_platform_clinical_service)],
    correlation_id: Annotated[str, Depends(get_correlation_id)],
) -> PlatformHospitalSpecializationAdoptionItem:
    return service.set_hospital_specialization_adoption(
        principal,
        hospital_id,
        specialization_id,
        is_active=payload.is_active,
        correlation_id=correlation_id,
    )
