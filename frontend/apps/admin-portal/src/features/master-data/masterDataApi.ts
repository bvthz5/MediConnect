import { ApiRequestError } from "@mediconnect/api-client";
import type {
  DepartmentCreateRequest,
  DepartmentListResponse,
  DepartmentResponse,
  DepartmentUpdateRequest,
  SpecializationCreateRequest,
  SpecializationListResponse,
  SpecializationResponse,
} from "@mediconnect/shared-types";
import { adminApiClient } from "../../lib/api";

export type MasterDataStatusFilter = "all" | "active" | "inactive";
export type DepartmentSortBy = "department_name" | "is_active" | "department_id";
export type SpecializationSortBy = "specialization_name" | "is_active" | "specialization_id";
export type SortDirection = "asc" | "desc";

export interface DepartmentListParams {
  search: string;
  status: MasterDataStatusFilter;
  sortBy: DepartmentSortBy;
  sortDir: SortDirection;
  page: number;
  pageSize: number;
}

export interface SpecializationListParams {
  search: string;
  status: MasterDataStatusFilter;
  sortBy: SpecializationSortBy;
  sortDir: SortDirection;
  page: number;
  pageSize: number;
}

function buildQueryParams(params: {
  search: string;
  status: MasterDataStatusFilter;
  sortBy: string;
  sortDir: SortDirection;
  page: number;
  pageSize: number;
}): Record<string, string> {
  const qs: Record<string, string> = {
    sort_by: params.sortBy,
    sort_dir: params.sortDir,
    page: String(params.page),
    page_size: String(params.pageSize),
  };
  const trimmed = params.search.trim();
  if (trimmed) qs.search = trimmed;
  if (params.status === "active") qs.is_active = "true";
  if (params.status === "inactive") qs.is_active = "false";
  return qs;
}

export function extractApiErrorMessage(err: unknown, fallback: string): string {
  if (err instanceof ApiRequestError) {
    if (err.statusCode === 403) {
      return "Access denied: verified HospitalAdmin MFA and active hospital membership are required.";
    }
    return err.message || fallback;
  }
  if (err instanceof Error && err.message) {
    return err.message;
  }
  return fallback;
}

export const masterDataKeys = {
  departments: (hospitalId: number | null, params: DepartmentListParams) =>
    ["admin", "hospital", hospitalId, "departments", params] as const,
  departmentsAll: (hospitalId: number | null) =>
    ["admin", "hospital", hospitalId, "departments"] as const,
  specializations: (hospitalId: number | null, params: SpecializationListParams) =>
    ["admin", "hospital", hospitalId, "specializations", params] as const,
  specializationsAll: (hospitalId: number | null) =>
    ["admin", "hospital", hospitalId, "specializations"] as const,
};

export function fetchDepartments(params: DepartmentListParams): Promise<DepartmentListResponse> {
  return adminApiClient.listDepartments(buildQueryParams(params));
}

export function createDepartment(payload: DepartmentCreateRequest): Promise<DepartmentResponse> {
  return adminApiClient.createDepartment(payload);
}

export function updateDepartment(
  departmentId: number,
  payload: DepartmentUpdateRequest,
): Promise<DepartmentResponse> {
  return adminApiClient.updateDepartment(departmentId, payload);
}

export function setDepartmentActive(
  departmentId: number,
  active: boolean,
): Promise<DepartmentResponse> {
  return active
    ? adminApiClient.activateDepartment(departmentId)
    : adminApiClient.deactivateDepartment(departmentId);
}

export function fetchSpecializations(
  params: SpecializationListParams,
): Promise<SpecializationListResponse> {
  return adminApiClient.listSpecializations(buildQueryParams(params));
}

export function addSpecialization(
  payload: SpecializationCreateRequest,
): Promise<SpecializationResponse> {
  return adminApiClient.addSpecialization(payload);
}

export function setSpecializationActive(
  specializationId: number,
  active: boolean,
): Promise<SpecializationResponse> {
  return active
    ? adminApiClient.activateSpecialization(specializationId)
    : adminApiClient.deactivateSpecialization(specializationId);
}
