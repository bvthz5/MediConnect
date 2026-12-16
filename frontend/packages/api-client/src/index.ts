import axios, { type AxiosError, type AxiosInstance } from "axios";
import type {
  AdminDashboardResponse,
  ApiHealthResponse,
  CurrentPrincipal,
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
} from "@mediconnect/shared-types";

export interface ApiClientConfig {
  baseUrl: string;
  getAccessToken?: () => Promise<string | null> | string | null;
  onUnauthorized?: () => void;
  timeoutMs?: number;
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
    if (config.getAccessToken) {
      const token = await config.getAccessToken();
      if (token) {
        reqConfig.headers.Authorization = `Bearer ${token}`;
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
  };
}
