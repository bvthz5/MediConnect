import { createApiClient } from "@mediconnect/api-client";
import { acquirePatientApiAccessToken } from "../auth/msalConfig";

const apiBaseUrl = import.meta.env.VITE_API_BASE_URL || "http://127.0.0.1:8000";

let unauthorizedHandler: (() => void) | null = null;
let hospitalIdProvider: (() => number | null) | null = null;

export function registerPatientUnauthorizedHandler(handler: (() => void) | null): void {
  unauthorizedHandler = handler;
}

export function registerPatientHospitalIdProvider(provider: (() => number | null) | null): void {
  hospitalIdProvider = provider;
}

export const patientApiClient = createApiClient({
  baseUrl: apiBaseUrl,
  getAccessToken: acquirePatientApiAccessToken,
  getHospitalId: () => hospitalIdProvider?.() ?? null,
  onUnauthorized: () => {
    unauthorizedHandler?.();
  },
});
