import axios, { type AxiosError, type AxiosInstance } from "axios";
import type {
  AdminDashboardResponse,
  ApiHealthResponse,
  AuditLogListResponse,
  CurrentPrincipal,
  DepartmentCreateRequest,
  DepartmentListResponse,
  DepartmentResponse,
  DepartmentUpdateRequest,
  ErrorDetail,
  ErrorEnvelope,
  HospitalConfigurationResponse,
  HospitalConfigurationUpsertRequest,
  HospitalConfigurationValidationResponse,
  PatientConsentsResponse,
  PatientConsentUpdateRequest,
  PatientProfile,
  PatientProfileUpdateRequest,
  PatientRegistrationRequest,
  PatientRegistrationResponse,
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
  PlatformNotificationsResponse,
  PlatformReportsResponse,
  PlatformRolesResponse,
  PlatformSettingsResponse,
  PlatformSpecializationCreateRequest,
  PlatformSpecializationItem,
  PlatformSpecializationListResponse,
  PlatformSpecializationUpdateRequest,
  PlatformSystemHealthResponse,
  PlatformUserDetailResponse,
  PlatformUserListResponse,
  PlatformUserSummary,
  SpecializationCreateRequest,
  SpecializationListResponse,
  SpecializationResponse,
} from "@mediconnect/shared-types";

export interface ApiClientConfig {
  baseUrl: string;
  getAccessToken?: () => Promise<string | null> | string | null;
  getHospitalId?: () => number | null;
  onUnauthorized?: () => void;
  timeoutMs?: number;
}

const GLOBAL_OR_SELF_SCOPED_PREFIXES = [
  "/health/live",
  "/health/ready",
  "/api/v1/health",
  "/api/v1/identity/me",
  "/api/v1/identity/register/patient",
  "/api/v1/patients/me",
] as const;

export function normalizeApiPath(url: string | undefined): string {
  if (!url) {
    return "";
  }
  const trimmed = url.trim();
  if (!trimmed) {
    return "";
  }
  const withoutFragment = trimmed.split("#")[0] ?? "";
  const withoutQuery = withoutFragment.split("?")[0] ?? "";
  let pathPart = withoutQuery;

  if (/^[a-zA-Z][a-zA-Z0-9+.-]*:\/\//.test(withoutQuery)) {
    try {
      pathPart = new URL(withoutQuery).pathname;
    } catch {
      return "";
    }
  }

  const withLeadingSlash = pathPart.startsWith("/") ? pathPart : `/${pathPart}`;
  const collapsed = withLeadingSlash.replace(/\/{2,}/g, "/");
  return collapsed.length > 1 ? collapsed.replace(/\/+$/, "") : collapsed;
}

export function isHospitalScopedApiPath(url: string | undefined): boolean {
  const normalized = normalizeApiPath(url);
  if (!normalized || normalized === "/") {
    return false;
  }
  return !GLOBAL_OR_SELF_SCOPED_PREFIXES.some(
    (prefix) => normalized === prefix || normalized.startsWith(`${prefix}/`),
  );
}

export class ApiRequestError extends Error {
  readonly statusCode: number;
  readonly errorCode: string;
  readonly correlationId: string | null;
  readonly details: ErrorDetail[];

  constructor(params: {
    message: string;
    statusCode: number;
    errorCode: string;
    correlationId: string | null;
    details?: ErrorDetail[];
  }) {
    super(params.message);
    this.name = "ApiRequestError";
    this.statusCode = params.statusCode;
    this.errorCode = params.errorCode;
    this.correlationId = params.correlationId;
    this.details = params.details ?? [];
  }
}

export function normalizeAxiosError(error: unknown): ApiRequestError {
  if (error instanceof ApiRequestError) {
    return error;
  }
  if (axios.isAxiosError(error)) {
    const axiosErr = error as AxiosError<Partial<ErrorEnvelope>>;
    const statusCode = axiosErr.response?.status ?? 0;
    const data = axiosErr.response?.data;
    return new ApiRequestError({
      message: data?.message ?? axiosErr.message ?? "API request failed.",
      statusCode,
      errorCode: data?.error ?? (statusCode === 0 ? "network_error" : "api_error"),
      correlationId: data?.correlation_id ?? null,
      details: Array.isArray(data?.details) ? data.details : [],
    });
  }
  return new ApiRequestError({
    message: error instanceof Error ? error.message : "Unexpected client error.",
    statusCode: 0,
    errorCode: "unexpected_error",
    correlationId: null,
    details: [],
  });
}

export interface MediConnectApiClient {
  readonly http: AxiosInstance;
  getApiHealth: () => Promise<ApiHealthResponse>;
  getCurrentPrincipal: () => Promise<CurrentPrincipal>;
  registerPatient: (payload: PatientRegistrationRequest) => Promise<PatientRegistrationResponse>;
  getMyPatientProfile: () => Promise<PatientProfile>;
  updateMyPatientProfile: (payload: PatientProfileUpdateRequest) => Promise<PatientProfile>;
  getMyPatientConsents: () => Promise<PatientConsentsResponse>;
  updateMyPatientConsents: (
    payload: PatientConsentUpdateRequest,
  ) => Promise<PatientConsentsResponse>;
  getAdminDashboard: () => Promise<AdminDashboardResponse>;
  getHospitalConfiguration: () => Promise<HospitalConfigurationResponse>;
  upsertHospitalConfiguration: (
    payload: HospitalConfigurationUpsertRequest,
  ) => Promise<HospitalConfigurationResponse>;
  validateHospitalConfiguration: (
    payload: HospitalConfigurationUpsertRequest,
  ) => Promise<HospitalConfigurationValidationResponse>;
  activateHospitalConfiguration: () => Promise<HospitalConfigurationResponse>;
  deactivateHospitalConfiguration: () => Promise<HospitalConfigurationResponse>;
  listDepartments: (params?: Record<string, string>) => Promise<DepartmentListResponse>;
  getDepartment: (departmentId: number) => Promise<DepartmentResponse>;
  createDepartment: (payload: DepartmentCreateRequest) => Promise<DepartmentResponse>;
  updateDepartment: (
    departmentId: number,
    payload: DepartmentUpdateRequest,
  ) => Promise<DepartmentResponse>;
  activateDepartment: (departmentId: number) => Promise<DepartmentResponse>;
  deactivateDepartment: (departmentId: number) => Promise<DepartmentResponse>;
  listSpecializations: (params?: Record<string, string>) => Promise<SpecializationListResponse>;
  getSpecialization: (specializationId: number) => Promise<SpecializationResponse>;
  addSpecialization: (payload: SpecializationCreateRequest) => Promise<SpecializationResponse>;
  activateSpecialization: (specializationId: number) => Promise<SpecializationResponse>;
  deactivateSpecialization: (specializationId: number) => Promise<SpecializationResponse>;
  listHospitalAuditLogs: (params?: Record<string, string>) => Promise<AuditLogListResponse>;
  getPlatformDashboard: (params?: Record<string, string>) => Promise<PlatformDashboardResponse>;
  listPlatformHospitals: (params?: Record<string, string>) => Promise<PlatformHospitalListResponse>;
  getPlatformHospitalDetail: (hospitalId: number) => Promise<PlatformHospitalDetailResponse>;
  createPlatformHospital: (
    payload: PlatformHospitalCreateRequest,
  ) => Promise<PlatformHospitalSummary>;
  updatePlatformHospital: (
    hospitalId: number,
    payload: PlatformHospitalUpdateRequest,
  ) => Promise<PlatformHospitalSummary>;
  activatePlatformHospital: (hospitalId: number) => Promise<PlatformHospitalSummary>;
  deactivatePlatformHospital: (hospitalId: number) => Promise<PlatformHospitalSummary>;
  suspendPlatformHospital: (hospitalId: number) => Promise<PlatformHospitalSummary>;
  listPlatformUsers: (params?: Record<string, string>) => Promise<PlatformUserListResponse>;
  getPlatformUserDetail: (userId: number) => Promise<PlatformUserDetailResponse>;
  activatePlatformUser: (userId: number) => Promise<PlatformUserSummary>;
  deactivatePlatformUser: (userId: number) => Promise<PlatformUserSummary>;
  listPlatformHospitalAdmins: (
    params?: Record<string, string>,
  ) => Promise<PlatformHospitalAdminListResponse>;
  assignPlatformHospitalAdmin: (
    payload: PlatformAssignHospitalAdminRequest,
  ) => Promise<PlatformHospitalAdminMembershipItem>;
  invitePlatformHospitalAdmin: (
    payload: PlatformHospitalAdminInviteRequest,
  ) => Promise<PlatformHospitalAdminInviteResponse>;
  linkPlatformHospitalAdminIdentity: (
    membershipId: number,
    payload: PlatformLinkAdminIdentityRequest,
  ) => Promise<PlatformHospitalAdminMembershipItem>;
  resendPlatformHospitalAdminInvitation: (
    membershipId: number,
  ) => Promise<PlatformHospitalAdminInviteResponse>;
  activatePlatformHospitalAdminMembership: (
    membershipId: number,
  ) => Promise<PlatformHospitalAdminMembershipItem>;
  deactivatePlatformHospitalAdminMembership: (
    membershipId: number,
  ) => Promise<PlatformHospitalAdminMembershipItem>;
  revokePlatformHospitalAdminMembership: (
    membershipId: number,
  ) => Promise<PlatformHospitalAdminMembershipItem>;
  listPlatformSpecializations: (
    params?: Record<string, string>,
  ) => Promise<PlatformSpecializationListResponse>;
  createPlatformSpecialization: (
    payload: PlatformSpecializationCreateRequest,
  ) => Promise<PlatformSpecializationItem>;
  updatePlatformSpecialization: (
    specializationId: number,
    payload: PlatformSpecializationUpdateRequest,
  ) => Promise<PlatformSpecializationItem>;
  listPlatformAuditLogs: (params?: Record<string, string>) => Promise<AuditLogListResponse>;
  getPlatformRoles: () => Promise<PlatformRolesResponse>;
  getPlatformReports: (params?: Record<string, string>) => Promise<PlatformReportsResponse>;
  getPlatformSettings: () => Promise<PlatformSettingsResponse>;
  getPlatformNotifications: () => Promise<PlatformNotificationsResponse>;
  getPlatformSystemHealth: () => Promise<PlatformSystemHealthResponse>;
}

/**
 * Creates a centralized Axios client configured for MediConnect /api/v1/ endpoints.
 * Injects Entra bearer tokens via `getAccessToken` and normalizes API error envelopes.
 */
export function createApiClient(config: ApiClientConfig): MediConnectApiClient {
  const http = axios.create({
    baseURL: config.baseUrl.replace(/\/+$/, ""),
    timeout: config.timeoutMs ?? 15_000,
    headers: {
      Accept: "application/json",
      "Content-Type": "application/json",
    },
  });

  http.interceptors.request.use(async (reqConfig) => {
    let token: string | null = null;
    if (config.getAccessToken) {
      token = await config.getAccessToken();
      if (token) {
        reqConfig.headers.Authorization = `Bearer ${token}`;
      }
    }

    if (reqConfig.headers["X-Hospital-ID"] !== undefined) {
      delete reqConfig.headers["X-Hospital-ID"];
    }

    if (isHospitalScopedApiPath(reqConfig.url) && (!config.getAccessToken || Boolean(token))) {
      const hospitalId = config.getHospitalId?.() ?? null;
      if (hospitalId !== null) {
        if (!Number.isInteger(hospitalId) || hospitalId <= 0) {
          return Promise.reject(
            new ApiRequestError({
              message: "Invalid active hospital context.",
              statusCode: 400,
              errorCode: "invalid_hospital_context",
              correlationId: null,
            }),
          );
        }
        reqConfig.headers["X-Hospital-ID"] = String(hospitalId);
      } else if (config.getHospitalId) {
        return Promise.reject(
          new ApiRequestError({
            message: "An active authorized hospital must be selected before this request.",
            statusCode: 400,
            errorCode: "missing_hospital_context",
            correlationId: null,
          }),
        );
      }
    }

    return reqConfig;
  });

  http.interceptors.response.use(
    (response) => response,
    (error: unknown) => {
      const normalized = normalizeAxiosError(error);
      if (normalized.statusCode === 401) {
        config.onUnauthorized?.();
      }
      return Promise.reject(normalized);
    },
  );

  return {
    http,
    async getApiHealth(): Promise<ApiHealthResponse> {
      const response = await http.get<ApiHealthResponse>("/api/v1/health");
      return response.data;
    },
    async getCurrentPrincipal(): Promise<CurrentPrincipal> {
      const response = await http.get<CurrentPrincipal>("/api/v1/identity/me");
      return response.data;
    },
    async registerPatient(
      payload: PatientRegistrationRequest,
    ): Promise<PatientRegistrationResponse> {
      const response = await http.post<PatientRegistrationResponse>(
        "/api/v1/identity/register/patient",
        payload,
      );
      return response.data;
    },
    async getMyPatientProfile(): Promise<PatientProfile> {
      const response = await http.get<PatientProfile>("/api/v1/patients/me");
      return response.data;
    },
    async updateMyPatientProfile(payload: PatientProfileUpdateRequest): Promise<PatientProfile> {
      const response = await http.patch<PatientProfile>("/api/v1/patients/me", payload);
      return response.data;
    },
    async getMyPatientConsents(): Promise<PatientConsentsResponse> {
      const response = await http.get<PatientConsentsResponse>("/api/v1/patients/me/consents");
      return response.data;
    },
    async updateMyPatientConsents(
      payload: PatientConsentUpdateRequest,
    ): Promise<PatientConsentsResponse> {
      const response = await http.put<PatientConsentsResponse>(
        "/api/v1/patients/me/consents",
        payload,
      );
      return response.data;
    },
    async getAdminDashboard(): Promise<AdminDashboardResponse> {
      const response = await http.get<AdminDashboardResponse>("/api/v1/reporting/admin-dashboard");
      return response.data;
    },
    async getHospitalConfiguration(): Promise<HospitalConfigurationResponse> {
      const response = await http.get<HospitalConfigurationResponse>(
        "/api/v1/hospital/configuration",
      );
      return response.data;
    },
    async upsertHospitalConfiguration(
      payload: HospitalConfigurationUpsertRequest,
    ): Promise<HospitalConfigurationResponse> {
      const response = await http.put<HospitalConfigurationResponse>(
        "/api/v1/hospital/configuration",
        payload,
      );
      return response.data;
    },
    async validateHospitalConfiguration(
      payload: HospitalConfigurationUpsertRequest,
    ): Promise<HospitalConfigurationValidationResponse> {
      const response = await http.post<HospitalConfigurationValidationResponse>(
        "/api/v1/hospital/configuration/validate",
        payload,
      );
      return response.data;
    },
    async activateHospitalConfiguration(): Promise<HospitalConfigurationResponse> {
      const response = await http.post<HospitalConfigurationResponse>(
        "/api/v1/hospital/configuration/activate",
      );
      return response.data;
    },
    async deactivateHospitalConfiguration(): Promise<HospitalConfigurationResponse> {
      const response = await http.post<HospitalConfigurationResponse>(
        "/api/v1/hospital/configuration/deactivate",
      );
      return response.data;
    },
    async listDepartments(params?: Record<string, string>): Promise<DepartmentListResponse> {
      const response = await http.get<DepartmentListResponse>("/api/v1/hospital/departments", {
        params,
      });
      return response.data;
    },
    async getDepartment(departmentId: number): Promise<DepartmentResponse> {
      const response = await http.get<DepartmentResponse>(
        `/api/v1/hospital/departments/${departmentId}`,
      );
      return response.data;
    },
    async createDepartment(payload: DepartmentCreateRequest): Promise<DepartmentResponse> {
      const response = await http.post<DepartmentResponse>("/api/v1/hospital/departments", payload);
      return response.data;
    },
    async updateDepartment(
      departmentId: number,
      payload: DepartmentUpdateRequest,
    ): Promise<DepartmentResponse> {
      const response = await http.patch<DepartmentResponse>(
        `/api/v1/hospital/departments/${departmentId}`,
        payload,
      );
      return response.data;
    },
    async activateDepartment(departmentId: number): Promise<DepartmentResponse> {
      const response = await http.post<DepartmentResponse>(
        `/api/v1/hospital/departments/${departmentId}/activate`,
      );
      return response.data;
    },
    async deactivateDepartment(departmentId: number): Promise<DepartmentResponse> {
      const response = await http.post<DepartmentResponse>(
        `/api/v1/hospital/departments/${departmentId}/deactivate`,
      );
      return response.data;
    },
    async listSpecializations(
      params?: Record<string, string>,
    ): Promise<SpecializationListResponse> {
      const response = await http.get<SpecializationListResponse>(
        "/api/v1/hospital/specializations",
        { params },
      );
      return response.data;
    },
    async getSpecialization(specializationId: number): Promise<SpecializationResponse> {
      const response = await http.get<SpecializationResponse>(
        `/api/v1/hospital/specializations/${specializationId}`,
      );
      return response.data;
    },
    async addSpecialization(
      payload: SpecializationCreateRequest,
    ): Promise<SpecializationResponse> {
      const response = await http.post<SpecializationResponse>(
        "/api/v1/hospital/specializations",
        payload,
      );
      return response.data;
    },
    async activateSpecialization(specializationId: number): Promise<SpecializationResponse> {
      const response = await http.post<SpecializationResponse>(
        `/api/v1/hospital/specializations/${specializationId}/activate`,
      );
      return response.data;
    },
    async deactivateSpecialization(specializationId: number): Promise<SpecializationResponse> {
      const response = await http.post<SpecializationResponse>(
        `/api/v1/hospital/specializations/${specializationId}/deactivate`,
      );
      return response.data;
    },
    async listHospitalAuditLogs(params?: Record<string, string>): Promise<AuditLogListResponse> {
      const response = await http.get<AuditLogListResponse>("/api/v1/hospital/audit-logs", {
        params,
      });
      return response.data;
    },
    async getPlatformDashboard(
      params?: Record<string, string>,
    ): Promise<PlatformDashboardResponse> {
      const response = await http.get<PlatformDashboardResponse>("/api/v1/platform/dashboard", {
        params,
      });
      return response.data;
    },
    async listPlatformHospitals(
      params?: Record<string, string>,
    ): Promise<PlatformHospitalListResponse> {
      const response = await http.get<PlatformHospitalListResponse>("/api/v1/platform/hospitals", {
        params,
      });
      return response.data;
    },
    async getPlatformHospitalDetail(hospitalId: number): Promise<PlatformHospitalDetailResponse> {
      const response = await http.get<PlatformHospitalDetailResponse>(
        `/api/v1/platform/hospitals/${hospitalId}`,
      );
      return response.data;
    },
    async createPlatformHospital(
      payload: PlatformHospitalCreateRequest,
    ): Promise<PlatformHospitalSummary> {
      const response = await http.post<PlatformHospitalSummary>(
        "/api/v1/platform/hospitals",
        payload,
      );
      return response.data;
    },
    async updatePlatformHospital(
      hospitalId: number,
      payload: PlatformHospitalUpdateRequest,
    ): Promise<PlatformHospitalSummary> {
      const response = await http.patch<PlatformHospitalSummary>(
        `/api/v1/platform/hospitals/${hospitalId}`,
        payload,
      );
      return response.data;
    },
    async activatePlatformHospital(hospitalId: number): Promise<PlatformHospitalSummary> {
      const response = await http.post<PlatformHospitalSummary>(
        `/api/v1/platform/hospitals/${hospitalId}/activate`,
      );
      return response.data;
    },
    async deactivatePlatformHospital(hospitalId: number): Promise<PlatformHospitalSummary> {
      const response = await http.post<PlatformHospitalSummary>(
        `/api/v1/platform/hospitals/${hospitalId}/deactivate`,
      );
      return response.data;
    },
    async suspendPlatformHospital(hospitalId: number): Promise<PlatformHospitalSummary> {
      const response = await http.post<PlatformHospitalSummary>(
        `/api/v1/platform/hospitals/${hospitalId}/suspend`,
      );
      return response.data;
    },
    async listPlatformUsers(params?: Record<string, string>): Promise<PlatformUserListResponse> {
      const response = await http.get<PlatformUserListResponse>("/api/v1/platform/users", {
        params,
      });
      return response.data;
    },
    async getPlatformUserDetail(userId: number): Promise<PlatformUserDetailResponse> {
      const response = await http.get<PlatformUserDetailResponse>(
        `/api/v1/platform/users/${userId}`,
      );
      return response.data;
    },
    async activatePlatformUser(userId: number): Promise<PlatformUserSummary> {
      const response = await http.post<PlatformUserSummary>(
        `/api/v1/platform/users/${userId}/activate`,
      );
      return response.data;
    },
    async deactivatePlatformUser(userId: number): Promise<PlatformUserSummary> {
      const response = await http.post<PlatformUserSummary>(
        `/api/v1/platform/users/${userId}/deactivate`,
      );
      return response.data;
    },
    async listPlatformHospitalAdmins(
      params?: Record<string, string>,
    ): Promise<PlatformHospitalAdminListResponse> {
      const response = await http.get<PlatformHospitalAdminListResponse>(
        "/api/v1/platform/hospital-admins",
        { params },
      );
      return response.data;
    },
    async assignPlatformHospitalAdmin(
      payload: PlatformAssignHospitalAdminRequest,
    ): Promise<PlatformHospitalAdminMembershipItem> {
      const response = await http.post<PlatformHospitalAdminMembershipItem>(
        "/api/v1/platform/hospital-admins/memberships",
        payload,
      );
      return response.data;
    },
    async invitePlatformHospitalAdmin(
      payload: PlatformHospitalAdminInviteRequest,
    ): Promise<PlatformHospitalAdminInviteResponse> {
      const response = await http.post<PlatformHospitalAdminInviteResponse>(
        "/api/v1/platform/hospital-admins/invitations",
        payload,
      );
      return response.data;
    },
    async linkPlatformHospitalAdminIdentity(
      membershipId: number,
      payload: PlatformLinkAdminIdentityRequest,
    ): Promise<PlatformHospitalAdminMembershipItem> {
      const response = await http.post<PlatformHospitalAdminMembershipItem>(
        `/api/v1/platform/hospital-admins/memberships/${membershipId}/link-identity`,
        payload,
      );
      return response.data;
    },
    async resendPlatformHospitalAdminInvitation(
      membershipId: number,
    ): Promise<PlatformHospitalAdminInviteResponse> {
      const response = await http.post<PlatformHospitalAdminInviteResponse>(
        `/api/v1/platform/hospital-admins/memberships/${membershipId}/resend-invitation`,
      );
      return response.data;
    },
    async activatePlatformHospitalAdminMembership(
      membershipId: number,
    ): Promise<PlatformHospitalAdminMembershipItem> {
      const response = await http.post<PlatformHospitalAdminMembershipItem>(
        `/api/v1/platform/hospital-admins/memberships/${membershipId}/activate`,
      );
      return response.data;
    },
    async deactivatePlatformHospitalAdminMembership(
      membershipId: number,
    ): Promise<PlatformHospitalAdminMembershipItem> {
      const response = await http.post<PlatformHospitalAdminMembershipItem>(
        `/api/v1/platform/hospital-admins/memberships/${membershipId}/deactivate`,
      );
      return response.data;
    },
    async revokePlatformHospitalAdminMembership(
      membershipId: number,
    ): Promise<PlatformHospitalAdminMembershipItem> {
      const response = await http.post<PlatformHospitalAdminMembershipItem>(
        `/api/v1/platform/hospital-admins/memberships/${membershipId}/revoke`,
      );
      return response.data;
    },
    async listPlatformSpecializations(
      params?: Record<string, string>,
    ): Promise<PlatformSpecializationListResponse> {
      const response = await http.get<PlatformSpecializationListResponse>(
        "/api/v1/platform/specializations",
        { params },
      );
      return response.data;
    },
    async createPlatformSpecialization(
      payload: PlatformSpecializationCreateRequest,
    ): Promise<PlatformSpecializationItem> {
      const response = await http.post<PlatformSpecializationItem>(
        "/api/v1/platform/specializations",
        payload,
      );
      return response.data;
    },
    async updatePlatformSpecialization(
      specializationId: number,
      payload: PlatformSpecializationUpdateRequest,
    ): Promise<PlatformSpecializationItem> {
      const response = await http.patch<PlatformSpecializationItem>(
        `/api/v1/platform/specializations/${specializationId}`,
        payload,
      );
      return response.data;
    },
    async listPlatformAuditLogs(params?: Record<string, string>): Promise<AuditLogListResponse> {
      const response = await http.get<AuditLogListResponse>("/api/v1/platform/audit-logs", {
        params,
      });
      return response.data;
    },
    async getPlatformRoles(): Promise<PlatformRolesResponse> {
      const response = await http.get<PlatformRolesResponse>("/api/v1/platform/roles");
      return response.data;
    },
    async getPlatformReports(
      params?: Record<string, string>,
    ): Promise<PlatformReportsResponse> {
      const response = await http.get<PlatformReportsResponse>("/api/v1/platform/reports", {
        params,
      });
      return response.data;
    },
    async getPlatformSettings(): Promise<PlatformSettingsResponse> {
      const response = await http.get<PlatformSettingsResponse>("/api/v1/platform/settings");
      return response.data;
    },
    async getPlatformNotifications(): Promise<PlatformNotificationsResponse> {
      const response = await http.get<PlatformNotificationsResponse>(
        "/api/v1/platform/notifications",
      );
      return response.data;
    },
    async getPlatformSystemHealth(): Promise<PlatformSystemHealthResponse> {
      const response = await http.get<PlatformSystemHealthResponse>(
        "/api/v1/platform/system-health",
      );
      return response.data;
    },
  };
}
