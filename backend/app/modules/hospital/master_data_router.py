"""Hospital-scoped Department and Specialization CRUD endpoints."""

from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.core.dependencies import get_correlation_id
from app.database.session import get_db_session
from app.modules.hospital.context import HospitalContext
from app.modules.hospital.dependencies import require_hospital_admin_context
from app.modules.hospital.master_data import (
    HospitalMasterDataRepository,
    HospitalMasterDataService,
)
from app.modules.hospital.master_data_schemas import (
    DepartmentCreateRequest,
    DepartmentListResponse,
    DepartmentResponse,
    DepartmentSortField,
    DepartmentSpecializationsUpdateRequest,
    DepartmentUpdateRequest,
    GlobalSpecializationCatalogResponse,
    SortDirection,
    SpecializationCreateRequest,
    SpecializationDepartmentsUpdateRequest,
    SpecializationListResponse,
    SpecializationResponse,
    SpecializationSortField,
    SpecializationUpdateRequest,
)
from app.modules.platform.schemas import AuditLogListResponse

router = APIRouter(tags=["Hospital Master Data"])


def get_master_data_service(
    session: Annotated[Session, Depends(get_db_session)],
) -> HospitalMasterDataService:
    return HospitalMasterDataService(HospitalMasterDataRepository(session))


@router.get("/departments", response_model=DepartmentListResponse)
def list_departments(
    context: Annotated[HospitalContext, Depends(require_hospital_admin_context)],
    service: Annotated[HospitalMasterDataService, Depends(get_master_data_service)],
    search: Annotated[str | None, Query(max_length=100)] = None,
    is_active: Annotated[bool | None, Query()] = None,
    sort_by: Annotated[DepartmentSortField, Query()] = "department_name",
    sort_dir: Annotated[SortDirection, Query()] = "asc",
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 20,
) -> DepartmentListResponse:
    return service.list_departments(
        context,
        search=search,
        is_active=is_active,
        sort_by=sort_by,
        sort_dir=sort_dir,
        page=page,
        page_size=page_size,
    )


@router.get("/departments/{department_id}", response_model=DepartmentResponse)
def get_department(
    department_id: int,
    context: Annotated[HospitalContext, Depends(require_hospital_admin_context)],
    service: Annotated[HospitalMasterDataService, Depends(get_master_data_service)],
) -> DepartmentResponse:
    return service.get_department(context, department_id)


@router.post(
    "/departments",
    response_model=DepartmentResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_department(
    payload: DepartmentCreateRequest,
    context: Annotated[HospitalContext, Depends(require_hospital_admin_context)],
    service: Annotated[HospitalMasterDataService, Depends(get_master_data_service)],
    correlation_id: Annotated[str, Depends(get_correlation_id)],
) -> DepartmentResponse:
    return service.create_department(context, payload, correlation_id)


@router.patch("/departments/{department_id}", response_model=DepartmentResponse)
def update_department(
    department_id: int,
    payload: DepartmentUpdateRequest,
    context: Annotated[HospitalContext, Depends(require_hospital_admin_context)],
    service: Annotated[HospitalMasterDataService, Depends(get_master_data_service)],
    correlation_id: Annotated[str, Depends(get_correlation_id)],
) -> DepartmentResponse:
    return service.update_department(context, department_id, payload, correlation_id)


@router.post("/departments/{department_id}/activate", response_model=DepartmentResponse)
def activate_department(
    department_id: int,
    context: Annotated[HospitalContext, Depends(require_hospital_admin_context)],
    service: Annotated[HospitalMasterDataService, Depends(get_master_data_service)],
    correlation_id: Annotated[str, Depends(get_correlation_id)],
) -> DepartmentResponse:
    return service.set_department_active(context, department_id, True, correlation_id)


@router.post("/departments/{department_id}/deactivate", response_model=DepartmentResponse)
def deactivate_department(
    department_id: int,
    context: Annotated[HospitalContext, Depends(require_hospital_admin_context)],
    service: Annotated[HospitalMasterDataService, Depends(get_master_data_service)],
    correlation_id: Annotated[str, Depends(get_correlation_id)],
) -> DepartmentResponse:
    return service.set_department_active(context, department_id, False, correlation_id)


@router.put("/departments/{department_id}/specializations", response_model=DepartmentResponse)
def replace_department_specializations(
    department_id: int,
    payload: DepartmentSpecializationsUpdateRequest,
    context: Annotated[HospitalContext, Depends(require_hospital_admin_context)],
    service: Annotated[HospitalMasterDataService, Depends(get_master_data_service)],
    correlation_id: Annotated[str, Depends(get_correlation_id)],
) -> DepartmentResponse:
    return service.replace_department_specializations(
        context, department_id, payload.specialization_ids, correlation_id
    )


@router.get("/specializations", response_model=SpecializationListResponse)
def list_specializations(
    context: Annotated[HospitalContext, Depends(require_hospital_admin_context)],
    service: Annotated[HospitalMasterDataService, Depends(get_master_data_service)],
    search: Annotated[str | None, Query(max_length=100)] = None,
    is_active: Annotated[bool | None, Query()] = None,
    department_id: Annotated[int | None, Query(ge=1)] = None,
    sort_by: Annotated[SpecializationSortField, Query()] = "specialization_name",
    sort_dir: Annotated[SortDirection, Query()] = "asc",
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 20,
) -> SpecializationListResponse:
    return service.list_specializations(
        context,
        search=search,
        is_active=is_active,
        department_id=department_id,
        sort_by=sort_by,
        sort_dir=sort_dir,
        page=page,
        page_size=page_size,
    )


@router.get("/specializations/catalog", response_model=GlobalSpecializationCatalogResponse)
def list_global_specialization_catalogue(
    context: Annotated[HospitalContext, Depends(require_hospital_admin_context)],
    service: Annotated[HospitalMasterDataService, Depends(get_master_data_service)],
) -> GlobalSpecializationCatalogResponse:
    return service.list_global_specialization_catalogue(context)


@router.put(
    "/specializations/{specialization_id}/departments",
    response_model=SpecializationResponse,
)
def replace_specialization_departments(
    specialization_id: int,
    payload: SpecializationDepartmentsUpdateRequest,
    context: Annotated[HospitalContext, Depends(require_hospital_admin_context)],
    service: Annotated[HospitalMasterDataService, Depends(get_master_data_service)],
    correlation_id: Annotated[str, Depends(get_correlation_id)],
) -> SpecializationResponse:
    return service.replace_specialization_departments(
        context, specialization_id, payload.department_ids, correlation_id
    )


@router.get("/specializations/{specialization_id}", response_model=SpecializationResponse)
def get_specialization(
    specialization_id: int,
    context: Annotated[HospitalContext, Depends(require_hospital_admin_context)],
    service: Annotated[HospitalMasterDataService, Depends(get_master_data_service)],
) -> SpecializationResponse:
    return service.get_specialization(context, specialization_id)


@router.post(
    "/specializations",
    response_model=SpecializationResponse,
    status_code=status.HTTP_201_CREATED,
)
def add_specialization(
    payload: SpecializationCreateRequest,
    context: Annotated[HospitalContext, Depends(require_hospital_admin_context)],
    service: Annotated[HospitalMasterDataService, Depends(get_master_data_service)],
    correlation_id: Annotated[str, Depends(get_correlation_id)],
) -> SpecializationResponse:
    return service.add_specialization(context, payload, correlation_id)


@router.patch("/specializations/{specialization_id}", response_model=SpecializationResponse)
def update_specialization(
    specialization_id: int,
    payload: SpecializationUpdateRequest,
    context: Annotated[HospitalContext, Depends(require_hospital_admin_context)],
    service: Annotated[HospitalMasterDataService, Depends(get_master_data_service)],
    correlation_id: Annotated[str, Depends(get_correlation_id)],
) -> SpecializationResponse:
    return service.update_specialization(context, specialization_id, payload, correlation_id)


@router.post("/specializations/{specialization_id}/activate", response_model=SpecializationResponse)
def activate_specialization(
    specialization_id: int,
    context: Annotated[HospitalContext, Depends(require_hospital_admin_context)],
    service: Annotated[HospitalMasterDataService, Depends(get_master_data_service)],
    correlation_id: Annotated[str, Depends(get_correlation_id)],
) -> SpecializationResponse:
    return service.set_specialization_active(context, specialization_id, True, correlation_id)


@router.post(
    "/specializations/{specialization_id}/deactivate",
    response_model=SpecializationResponse,
)
def deactivate_specialization(
    specialization_id: int,
    context: Annotated[HospitalContext, Depends(require_hospital_admin_context)],
    service: Annotated[HospitalMasterDataService, Depends(get_master_data_service)],
    correlation_id: Annotated[str, Depends(get_correlation_id)],
) -> SpecializationResponse:
    return service.set_specialization_active(context, specialization_id, False, correlation_id)


@router.get("/audit-logs", response_model=AuditLogListResponse)
def list_hospital_audit_logs(
    context: Annotated[HospitalContext, Depends(require_hospital_admin_context)],
    service: Annotated[HospitalMasterDataService, Depends(get_master_data_service)],
    event_type: Annotated[str | None, Query(max_length=60)] = None,
    entity_name: Annotated[str | None, Query(max_length=128)] = None,
    search: Annotated[str | None, Query(max_length=100)] = None,
    date_from: Annotated[datetime | None, Query()] = None,
    date_to: Annotated[datetime | None, Query()] = None,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 20,
) -> AuditLogListResponse:
    return service.list_audit_logs(
        context,
        event_type=event_type,
        entity_name=entity_name,
        search=search,
        date_from=date_from,
        date_to=date_to,
        page=page,
        page_size=page_size,
    )
