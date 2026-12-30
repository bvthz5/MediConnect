import { createApiClient } from "@mediconnect/api-client";
import { acquirePatientApiAccessToken } from "../auth/msalConfig";

const apiBaseUrl = import.meta.env.VITE_API_BASE_URL || "http://127.0.0.1:8000";

export const PATIENT_LOCAL_TOKEN_STORAGE_KEY = "mediconnect.patient.local_token";

let unauthorizedHandler: (() => void) | null = null;
let hospitalIdProvider: (() => number | null) | null = null;

export function getStoredPatientLocalToken(): string | null {
  try {
    const token = window.sessionStorage.getItem(PATIENT_LOCAL_TOKEN_STORAGE_KEY);
    return token && token.trim() ? token : null;
  } catch {
    return null;
  }
}

export function setStoredPatientLocalToken(token: string | null): void {
  try {
    if (token && token.trim()) {
      window.sessionStorage.setItem(PATIENT_LOCAL_TOKEN_STORAGE_KEY, token);
    } else {
      window.sessionStorage.removeItem(PATIENT_LOCAL_TOKEN_STORAGE_KEY);
    }
  } catch {
    // Ignore storage access errors in restricted environments
  }
}

export async function getEffectivePatientAccessToken(): Promise<string | null> {
  const localToken = getStoredPatientLocalToken();
  if (localToken) {
    return localToken;
  }
  return acquirePatientApiAccessToken();
}

export function registerPatientUnauthorizedHandler(handler: (() => void) | null): void {
  unauthorizedHandler = handler;
}

export function registerPatientHospitalIdProvider(provider: (() => number | null) | null): void {
  hospitalIdProvider = provider;
}

export const patientApiClient = createApiClient({
  baseUrl: apiBaseUrl,
  getAccessToken: getEffectivePatientAccessToken,
  getHospitalId: () => hospitalIdProvider?.() ?? null,
  onUnauthorized: () => {
    unauthorizedHandler?.();
  },
});
