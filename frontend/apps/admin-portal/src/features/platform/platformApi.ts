import { ApiRequestError } from "@mediconnect/api-client";
import type {
  AuditLogListResponse,
  PlatformAssignHospitalAdminRequest,
  PlatformDashboardResponse,
  PlatformHospitalAdminInviteRequest,
  PlatformHospitalAdminInviteResponse,
  PlatformHospitalAdminListResponse,
  PlatformHospitalAdminMembershipItem,
  PlatformHospitalCreateRequest,
  PlatformHospitalDetailResponse,
  PlatformHospitalListResponse,
  PlatformHospitalSummary,
  PlatformHospitalUpdateRequest,
  PlatformLinkAdminIdentityRequest,
  PlatformSpecializationCreateRequest,
  PlatformSpecializationItem,
  PlatformSpecializationListResponse,
  PlatformSpecializationUpdateRequest,
  PlatformUserListResponse,
} from "@mediconnect/shared-types";
import { adminApiClient } from "../../lib/api";

export function extractPlatformError(err: unknown, fallback: string): string {
  if (err instanceof ApiRequestError) {
    if (err.statusCode === 403) {
      return "Access denied: verified SuperAdmin MFA is required.";
    }
    return err.message || fallback;
  }
  if (err instanceof Error && err.message) {
    return err.message;
  }
  return fallback;
}

export const platformKeys = {
  dashboard: ["platform", "dashboard"] as const,
  hospitals: (params: Record<string, string>) => ["platform", "hospitals", params] as const,
  hospitalsAll: ["platform", "hospitals"] as const,
  hospitalDetail: (hospitalId: number) => ["platform", "hospital-detail", hospitalId] as const,
  users: (params: Record<string, string>) => ["platform", "users", params] as const,
  hospitalAdmins: (params: Record<string, string>) =>
    ["platform", "hospital-admins", params] as const,
  hospitalAdminsAll: ["platform", "hospital-admins"] as const,
  specializations: (params: Record<string, string>) =>
    ["platform", "specializations", params] as const,
  specializationsAll: ["platform", "specializations"] as const,
  auditLogs: (params: Record<string, string>) => ["platform", "audit-logs", params] as const,
};

export function fetchPlatformDashboard(): Promise<PlatformDashboardResponse> {
  return adminApiClient.getPlatformDashboard();
}

export function fetchPlatformHospitals(
  params: Record<string, string>,
): Promise<PlatformHospitalListResponse> {
  return adminApiClient.listPlatformHospitals(params);
}

export function fetchPlatformHospitalDetail(
  hospitalId: number,
): Promise<PlatformHospitalDetailResponse> {
  return adminApiClient.getPlatformHospitalDetail(hospitalId);
}

export function createPlatformHospital(
  payload: PlatformHospitalCreateRequest,
): Promise<PlatformHospitalSummary> {
  return adminApiClient.createPlatformHospital(payload);
}

export function updatePlatformHospital(
  hospitalId: number,
  payload: PlatformHospitalUpdateRequest,
): Promise<PlatformHospitalSummary> {
  return adminApiClient.updatePlatformHospital(hospitalId, payload);
}

export function setPlatformHospitalActive(
  hospitalId: number,
  active: boolean,
): Promise<PlatformHospitalSummary> {
  return active
    ? adminApiClient.activatePlatformHospital(hospitalId)
    : adminApiClient.deactivatePlatformHospital(hospitalId);
}

export function fetchPlatformUsers(
  params: Record<string, string>,
): Promise<PlatformUserListResponse> {
  return adminApiClient.listPlatformUsers(params);
}

export function fetchPlatformHospitalAdmins(
  params: Record<string, string>,
): Promise<PlatformHospitalAdminListResponse> {
  return adminApiClient.listPlatformHospitalAdmins(params);
}

export function assignPlatformHospitalAdmin(
  payload: PlatformAssignHospitalAdminRequest,
): Promise<PlatformHospitalAdminMembershipItem> {
  return adminApiClient.assignPlatformHospitalAdmin(payload);
}

export function invitePlatformHospitalAdmin(
  payload: PlatformHospitalAdminInviteRequest,
): Promise<PlatformHospitalAdminInviteResponse> {
  return adminApiClient.invitePlatformHospitalAdmin(payload);
}

export function linkPlatformHospitalAdminIdentity(
  membershipId: number,
  payload: PlatformLinkAdminIdentityRequest,
): Promise<PlatformHospitalAdminMembershipItem> {
  return adminApiClient.linkPlatformHospitalAdminIdentity(membershipId, payload);
}

export function resendPlatformHospitalAdminInvitation(
  membershipId: number,
): Promise<PlatformHospitalAdminInviteResponse> {
  return adminApiClient.resendPlatformHospitalAdminInvitation(membershipId);
}

export function setPlatformHospitalAdminActive(
  membershipId: number,
  active: boolean,
): Promise<PlatformHospitalAdminMembershipItem> {
  return active
    ? adminApiClient.activatePlatformHospitalAdminMembership(membershipId)
    : adminApiClient.deactivatePlatformHospitalAdminMembership(membershipId);
}

export function fetchPlatformSpecializations(
  params: Record<string, string>,
): Promise<PlatformSpecializationListResponse> {
  return adminApiClient.listPlatformSpecializations(params);
}

export function createPlatformSpecialization(
  payload: PlatformSpecializationCreateRequest,
): Promise<PlatformSpecializationItem> {
  return adminApiClient.createPlatformSpecialization(payload);
}

export function updatePlatformSpecialization(
  specializationId: number,
  payload: PlatformSpecializationUpdateRequest,
): Promise<PlatformSpecializationItem> {
  return adminApiClient.updatePlatformSpecialization(specializationId, payload);
}

export function fetchPlatformAuditLogs(
  params: Record<string, string>,
): Promise<AuditLogListResponse> {
  return adminApiClient.listPlatformAuditLogs(params);
}
