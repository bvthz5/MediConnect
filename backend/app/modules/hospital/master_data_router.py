"""Hospital-scoped Department and Specialization CRUD endpoints."""

from typing import Annotated

from fastapi import APIRouter, Depends, Response, status
from sqlalchemy.orm import Session

from app.core.dependencies import get_correlation_id
from app.database.session import get_db_session
from app.modules.hospital.dependencies import require_hospital_admin_context
from app.modules.hospital.context import HospitalContext
from app.modules.hospital.master_data import HospitalMasterDataRepository, HospitalMasterDataService
from app.modules.hospital.master_data_schemas import (
    DepartmentCreateRequest,
    DepartmentResponse,
    DepartmentUpdateRequest,
    SpecializationCreateRequest,
    SpecializationResponse,
)

router = APIRouter(prefix="/hospital", tags=["Hospital Master Data"])


def get_master_data_service(
    session: Annotated[Session, Depends(get_db_session)],
) -> HospitalMasterDataService:
    return HospitalMasterDataService(HospitalMasterDataRepository(session))


@router.get("/departments", response_model=list[DepartmentResponse])
def list_departments(
    context: Annotated[HospitalContext, Depends(require_hospital_admin_context)],
    service: Annotated[HospitalMasterDataService, Depends(get_master_data_service)],
) -> list[DepartmentResponse]:
    return service.list_departments(context)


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


@router.get("/specializations", response_model=list[SpecializationResponse])
def list_specializations(
    context: Annotated[HospitalContext, Depends(require_hospital_admin_context)],
    service: Annotated[HospitalMasterDataService, Depends(get_master_data_service)],
) -> list[SpecializationResponse]:
    return service.list_specializations(context)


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
