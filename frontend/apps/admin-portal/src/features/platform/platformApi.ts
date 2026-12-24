import { ApiRequestError } from "@mediconnect/api-client";
import type {
  AuditLogListResponse,
  PlatformAssignHospitalAdminRequest,
  PlatformDashboardResponse,
  PlatformEntraUserStatusResponse,
  PlatformDepartmentCreateRequest,
  PlatformDepartmentDetailResponse,
  PlatformDepartmentItem,
  PlatformDepartmentListResponse,
  PlatformDepartmentUpdateRequest,
  PlatformDoctorAffiliationCreateRequest,
  PlatformDoctorAffiliationUpdateRequest,
  PlatformDoctorCreateRequest,
  PlatformDoctorDetailResponse,
  PlatformDoctorListResponse,
  PlatformDoctorSummary,
  PlatformDoctorUpdateRequest,
  PlatformEmailProviderStatusResponse,
  PlatformEmailTemplatePreviewRequest,
  PlatformEmailTemplatePreviewResponse,
  PlatformEmailTestSendRequest,
  PlatformEmailTestSendResponse,
  PlatformGraphCircuitBreakerStatusResponse,
  PlatformHospitalAdminInviteRequest,
  PlatformHospitalAdminInviteResponse,
  PlatformHospitalAdminListResponse,
  PlatformHospitalAdminMembershipItem,
  PlatformInvitationEmailResendResponse,
  PlatformInvitationRedemptionCheckResponse,
  PlatformHospitalCreateRequest,
  PlatformHospitalDetailResponse,
  PlatformHospitalListResponse,
  PlatformHospitalStatusActionRequest,
  PlatformHospitalSpecializationAdoptionItem,
  PlatformHospitalSpecializationAdoptionResponse,
  PlatformHospitalSummary,
  PlatformHospitalUpdateRequest,
  PlatformLinkAdminIdentityRequest,
  PlatformNotificationsResponse,
  PlatformPendingAccountDeleteResponse,
  PlatformPendingInvitationDeleteRequest,
  PlatformPendingInvitationDeleteResponse,
  PlatformReportsResponse,
  PlatformRolesResponse,
  PlatformSettingsResponse,
  PlatformSpecializationCreateRequest,
  PlatformSpecializationItem,
  PlatformSpecializationListResponse,
  PlatformSpecializationUpdateRequest,
  PlatformSystemHealthResponse,
  PlatformUserActionReasonRequest,
  PlatformUserDeprovisionRequest,
  PlatformUserDetailResponse,
  PlatformUserListResponse,
  PlatformUserRestoreRequest,
  PlatformUserRoleAssignRequest,
  PlatformUserSummary,
  RoleName,
} from "@mediconnect/shared-types";
import { adminApiClient } from "../../lib/api";

export function extractPlatformError(err: unknown, fallback: string): string {
  if (err instanceof ApiRequestError) {
    if (err.statusCode === 403 && !err.message) {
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
  dashboard: (params?: Record<string, string>) =>
    ["platform", "dashboard", params ?? {}] as const,
  dashboardAll: ["platform", "dashboard"] as const,
  hospitals: (params: Record<string, string>) => ["platform", "hospitals", params] as const,
  hospitalsAll: ["platform", "hospitals"] as const,
  hospitalDetail: (hospitalId: number) => ["platform", "hospital-detail", hospitalId] as const,
  users: (params: Record<string, string>) => ["platform", "users", params] as const,
  usersAll: ["platform", "users"] as const,
  userDetail: (userId: number) => ["platform", "user-detail", userId] as const,
  hospitalAdmins: (params: Record<string, string>) =>
    ["platform", "hospital-admins", params] as const,
  hospitalAdminsAll: ["platform", "hospital-admins"] as const,
  specializations: (params: Record<string, string>) =>
    ["platform", "specializations", params] as const,
  specializationsAll: ["platform", "specializations"] as const,
  auditLogs: (params: Record<string, string>) => ["platform", "audit-logs", params] as const,
  auditLogsAll: ["platform", "audit-logs"] as const,
  roles: ["platform", "roles"] as const,
  reports: (params?: Record<string, string>) => ["platform", "reports", params ?? {}] as const,
  settings: ["platform", "settings"] as const,
  notifications: ["platform", "notifications"] as const,
  systemHealth: ["platform", "system-health"] as const,
  emailProviderStatus: ["platform", "email-provider-status"] as const,
  // Clinical Directory keys
  clinicalDepartments: (params: Record<string, string>) =>
    ["platform", "clinical", "departments", params] as const,
  clinicalDepartmentsAll: ["platform", "clinical", "departments"] as const,
  clinicalDepartmentDetail: (departmentId: number) =>
    ["platform", "clinical", "department-detail", departmentId] as const,
  clinicalDoctors: (params: Record<string, string>) =>
    ["platform", "clinical", "doctors", params] as const,
  clinicalDoctorsAll: ["platform", "clinical", "doctors"] as const,
  clinicalDoctorDetail: (doctorId: number) =>
    ["platform", "clinical", "doctor-detail", doctorId] as const,
  hospitalSpecAdoption: (hospitalId: number) =>
    ["platform", "clinical", "hospital-specializations", hospitalId] as const,
  hospitalSpecAdoptionAll: ["platform", "clinical", "hospital-specializations"] as const,
};

// ---------------------------------------------------------------------------
// Dashboard, Hospitals, People & Access, Governance
// ---------------------------------------------------------------------------

export function fetchPlatformDashboard(
  params?: Record<string, string>,
): Promise<PlatformDashboardResponse> {
  return adminApiClient.getPlatformDashboard(params);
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
  payload?: PlatformHospitalStatusActionRequest,
): Promise<PlatformHospitalSummary> {
  return active
    ? adminApiClient.activatePlatformHospital(hospitalId, payload)
    : adminApiClient.deactivatePlatformHospital(hospitalId, payload);
}

export function reactivatePlatformHospital(
  hospitalId: number,
  payload?: PlatformHospitalStatusActionRequest,
): Promise<PlatformHospitalSummary> {
  return adminApiClient.reactivatePlatformHospital(hospitalId, payload);
}

export function suspendPlatformHospital(
  hospitalId: number,
  payload?: PlatformHospitalStatusActionRequest,
): Promise<PlatformHospitalSummary> {
  return adminApiClient.suspendPlatformHospital(hospitalId, payload);
}

export function deletePlatformHospital(hospitalId: number, reason?: string): Promise<void> {
  return adminApiClient.deletePlatformHospital(hospitalId, reason);
}

export function fetchPlatformUsers(
  params: Record<string, string>,
): Promise<PlatformUserListResponse> {
  return adminApiClient.listPlatformUsers(params);
}

export function fetchPlatformUserDetail(userId: number): Promise<PlatformUserDetailResponse> {
  return adminApiClient.getPlatformUserDetail(userId);
}

export function setPlatformUserActive(
  userId: number,
  active: boolean,
): Promise<PlatformUserSummary> {
  return active
    ? adminApiClient.activatePlatformUser(userId)
    : adminApiClient.deactivatePlatformUser(userId);
}

export function reactivatePlatformUser(
  userId: number,
  payload?: PlatformUserActionReasonRequest,
): Promise<PlatformUserSummary> {
  return adminApiClient.reactivatePlatformUser(userId, payload);
}

export function suspendPlatformUser(
  userId: number,
  payload?: PlatformUserActionReasonRequest,
): Promise<PlatformUserSummary> {
  return adminApiClient.suspendPlatformUser(userId, payload);
}

export function fetchPlatformUserEntraStatus(
  userId: number,
): Promise<PlatformEntraUserStatusResponse> {
  return adminApiClient.getPlatformUserEntraStatus(userId);
}

export function deprovisionPlatformUser(
  userId: number,
  payload: PlatformUserDeprovisionRequest,
): Promise<PlatformUserSummary> {
  return adminApiClient.deprovisionPlatformUser(userId, payload);
}

export function restorePlatformUser(
  userId: number,
  payload: PlatformUserRestoreRequest,
): Promise<PlatformUserSummary> {
  return adminApiClient.restorePlatformUser(userId, payload);
}

export function blockPlatformUser(
  userId: number,
  payload?: PlatformUserActionReasonRequest,
): Promise<PlatformUserSummary> {
  return adminApiClient.blockPlatformUser(userId, payload);
}

export function linkPlatformUserIdentity(
  userId: number,
  payload: PlatformLinkAdminIdentityRequest,
): Promise<PlatformUserSummary> {
  return adminApiClient.linkPlatformUserIdentity(userId, payload);
}

export function assignPlatformUserRole(
  userId: number,
  payload: PlatformUserRoleAssignRequest,
): Promise<PlatformUserSummary> {
  return adminApiClient.assignPlatformUserRole(userId, payload);
}

export function revokePlatformUserRole(
  userId: number,
  roleName: RoleName,
): Promise<PlatformUserSummary> {
  return adminApiClient.revokePlatformUserRole(userId, roleName);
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

export function resendPlatformHospitalAdminBrandedEmail(
  membershipId: number,
): Promise<PlatformInvitationEmailResendResponse> {
  return adminApiClient.resendPlatformHospitalAdminBrandedEmail(membershipId);
}

export function checkPlatformHospitalAdminRedemption(
  membershipId: number,
): Promise<PlatformInvitationRedemptionCheckResponse> {
  return adminApiClient.checkPlatformHospitalAdminRedemption(membershipId);
}

export function createNewPlatformHospitalAdminInvitation(
  membershipId: number,
): Promise<PlatformHospitalAdminInviteResponse> {
  return adminApiClient.createNewPlatformHospitalAdminInvitation(membershipId);
}

export function fetchPlatformEmailProviderStatus(): Promise<PlatformEmailProviderStatusResponse> {
  return adminApiClient.getPlatformEmailProviderStatus();
}

export function fetchPlatformInvitationCircuitBreaker(): Promise<PlatformGraphCircuitBreakerStatusResponse> {
  return adminApiClient.getPlatformInvitationCircuitBreaker();
}

export function resetPlatformInvitationCircuitBreaker(): Promise<PlatformGraphCircuitBreakerStatusResponse> {
  return adminApiClient.resetPlatformInvitationCircuitBreaker();
}

export function previewPlatformEmailTemplate(
  payload: PlatformEmailTemplatePreviewRequest,
): Promise<PlatformEmailTemplatePreviewResponse> {
  return adminApiClient.previewPlatformEmailTemplate(payload);
}

export function sendPlatformTestEmail(
  payload: PlatformEmailTestSendRequest,
): Promise<PlatformEmailTestSendResponse> {
  return adminApiClient.sendPlatformTestEmail(payload);
}

export function setPlatformHospitalAdminActive(
  membershipId: number,
  active: boolean,
  payload?: PlatformUserActionReasonRequest,
): Promise<PlatformHospitalAdminMembershipItem> {
  return active
    ? adminApiClient.activatePlatformHospitalAdminMembership(membershipId, payload)
    : adminApiClient.deactivatePlatformHospitalAdminMembership(membershipId, payload);
}

export function revokePlatformHospitalAdmin(
  membershipId: number,
): Promise<PlatformHospitalAdminMembershipItem> {
  return adminApiClient.revokePlatformHospitalAdminMembership(membershipId);
}

export function deletePendingPlatformHospitalAdminInvitation(
  membershipId: number,
  payload: PlatformPendingInvitationDeleteRequest,
): Promise<PlatformPendingInvitationDeleteResponse> {
  return adminApiClient.deletePendingPlatformHospitalAdminInvitation(membershipId, payload);
}

export function deletePendingPlatformUserAccount(
  userId: number,
  payload: PlatformPendingInvitationDeleteRequest,
): Promise<PlatformPendingAccountDeleteResponse> {
  return adminApiClient.deletePendingPlatformUserAccount(userId, payload);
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

export function fetchPlatformRoles(): Promise<PlatformRolesResponse> {
  return adminApiClient.getPlatformRoles();
}

export function fetchPlatformReports(
  params?: Record<string, string>,
): Promise<PlatformReportsResponse> {
  return adminApiClient.getPlatformReports(params);
}

export function fetchPlatformSettings(): Promise<PlatformSettingsResponse> {
  return adminApiClient.getPlatformSettings();
}

export function fetchPlatformNotifications(): Promise<PlatformNotificationsResponse> {
  return adminApiClient.getPlatformNotifications();
}

export function fetchPlatformSystemHealth(): Promise<PlatformSystemHealthResponse> {
  return adminApiClient.getPlatformSystemHealth();
}

// ---------------------------------------------------------------------------
// Clinical Directory API helpers
// ---------------------------------------------------------------------------

export function fetchClinicalDepartments(
  params: Record<string, string>,
): Promise<PlatformDepartmentListResponse> {
  return adminApiClient.listClinicalDepartments(params);
}

export function fetchClinicalDepartmentDetail(
  departmentId: number,
): Promise<PlatformDepartmentDetailResponse> {
  return adminApiClient.getClinicalDepartmentDetail(departmentId);
}

export function createClinicalDepartment(
  payload: PlatformDepartmentCreateRequest,
): Promise<PlatformDepartmentItem> {
  return adminApiClient.createClinicalDepartment(payload);
}

export function updateClinicalDepartment(
  departmentId: number,
  payload: PlatformDepartmentUpdateRequest,
): Promise<PlatformDepartmentItem> {
  return adminApiClient.updateClinicalDepartment(departmentId, payload);
}

export function activateClinicalDepartment(
  departmentId: number,
): Promise<PlatformDepartmentItem> {
  return adminApiClient.activateClinicalDepartment(departmentId);
}

export function deactivateClinicalDepartment(
  departmentId: number,
): Promise<PlatformDepartmentItem> {
  return adminApiClient.deactivateClinicalDepartment(departmentId);
}

export function archiveClinicalDepartment(
  departmentId: number,
): Promise<PlatformDepartmentItem> {
  return adminApiClient.archiveClinicalDepartment(departmentId);
}

export function deleteClinicalDepartment(departmentId: number): Promise<void> {
  return adminApiClient.deleteClinicalDepartment(departmentId);
}

export function fetchClinicalDoctors(
  params: Record<string, string>,
): Promise<PlatformDoctorListResponse> {
  return adminApiClient.listClinicalDoctors(params);
}

export function fetchClinicalDoctorDetail(
  doctorId: number,
): Promise<PlatformDoctorDetailResponse> {
  return adminApiClient.getClinicalDoctorDetail(doctorId);
}

export function createClinicalDoctor(
  payload: PlatformDoctorCreateRequest,
): Promise<PlatformDoctorSummary> {
  return adminApiClient.createClinicalDoctor(payload);
}

export function updateClinicalDoctor(
  doctorId: number,
  payload: PlatformDoctorUpdateRequest,
): Promise<PlatformDoctorSummary> {
  return adminApiClient.updateClinicalDoctor(doctorId, payload);
}

export function activateClinicalDoctor(
  doctorId: number,
  hospitalId?: number,
): Promise<PlatformDoctorSummary> {
  return adminApiClient.activateClinicalDoctor(doctorId, hospitalId);
}

export function deactivateClinicalDoctor(
  doctorId: number,
  hospitalId?: number,
): Promise<PlatformDoctorSummary> {
  return adminApiClient.deactivateClinicalDoctor(doctorId, hospitalId);
}

export function suspendClinicalDoctor(
  doctorId: number,
  payload?: PlatformUserActionReasonRequest,
): Promise<PlatformDoctorSummary> {
  return adminApiClient.suspendClinicalDoctor(doctorId, payload);
}

export function blockClinicalDoctorLogin(
  doctorId: number,
  payload?: PlatformUserActionReasonRequest,
): Promise<PlatformDoctorSummary> {
  return adminApiClient.blockClinicalDoctorLogin(doctorId, payload);
}

export function restoreClinicalDoctor(doctorId: number): Promise<PlatformDoctorSummary> {
  return adminApiClient.restoreClinicalDoctor(doctorId);
}

export function addClinicalDoctorAffiliation(
  doctorId: number,
  payload: PlatformDoctorAffiliationCreateRequest,
): Promise<PlatformDoctorSummary> {
  return adminApiClient.addClinicalDoctorAffiliation(doctorId, payload);
}

export function updateClinicalDoctorAffiliation(
  doctorId: number,
  hospitalId: number,
  payload: PlatformDoctorAffiliationUpdateRequest,
): Promise<PlatformDoctorSummary> {
  return adminApiClient.updateClinicalDoctorAffiliation(doctorId, hospitalId, payload);
}

export function removeClinicalDoctorAffiliation(
  doctorId: number,
  hospitalId: number,
): Promise<PlatformDoctorSummary> {
  return adminApiClient.removeClinicalDoctorAffiliation(doctorId, hospitalId);
}

export function replaceClinicalDoctorDepartments(
  doctorId: number,
  hospitalId: number,
  departmentIds: number[],
): Promise<PlatformDoctorSummary> {
  return adminApiClient.replaceClinicalDoctorDepartments(doctorId, hospitalId, departmentIds);
}

export function replaceClinicalDoctorSpecializations(
  doctorId: number,
  specializationIds: number[],
): Promise<PlatformDoctorSummary> {
  return adminApiClient.replaceClinicalDoctorSpecializations(doctorId, specializationIds);
}

export function fetchHospitalSpecializationsAdoption(
  hospitalId: number,
): Promise<PlatformHospitalSpecializationAdoptionResponse> {
  return adminApiClient.getHospitalSpecializationsAdoption(hospitalId);
}

export function adoptHospitalSpecialization(
  hospitalId: number,
  specializationId: number,
): Promise<PlatformHospitalSpecializationAdoptionItem> {
  return adminApiClient.adoptHospitalSpecialization(hospitalId, specializationId);
}

export function toggleHospitalSpecialization(
  hospitalId: number,
  specializationId: number,
  isActive: boolean,
): Promise<PlatformHospitalSpecializationAdoptionItem> {
  return adminApiClient.toggleHospitalSpecialization(hospitalId, specializationId, isActive);
}
