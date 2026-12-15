import axios, { type AxiosError, type AxiosInstance } from "axios";
import type { ApiHealthResponse, CurrentPrincipal, ErrorEnvelope } from "@mediconnect/shared-types";

export interface ApiClientConfig {
  baseUrl: string;
  getAccessToken?: () => Promise<string | null> | string | null;
  timeoutMs?: number;
}

export class ApiRequestError extends Error {
  readonly statusCode: number;
  readonly errorCode: string;
  readonly correlationId: string | null;

  constructor(params: {
    message: string;
    statusCode: number;
    errorCode: string;
    correlationId: string | null;
  }) {
    super(params.message);
    this.name = "ApiRequestError";
    this.statusCode = params.statusCode;
    this.errorCode = params.errorCode;
    this.correlationId = params.correlationId;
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
    });
  }
  return new ApiRequestError({
    message: error instanceof Error ? error.message : "Unexpected client error.",
    statusCode: 0,
    errorCode: "unexpected_error",
    correlationId: null,
  });
}

export interface MediConnectApiClient {
  readonly http: AxiosInstance;
  getApiHealth: () => Promise<ApiHealthResponse>;
  getCurrentPrincipal: () => Promise<CurrentPrincipal>;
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
    (error: unknown) => Promise.reject(normalizeAxiosError(error)),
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
  };
}
