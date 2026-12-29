import { createApiClient } from "@mediconnect/api-client";
import { acquireDoctorApiAccessToken } from "../auth/msalConfig";

const apiBaseUrl = import.meta.env.VITE_API_BASE_URL || "http://127.0.0.1:8000";

export const DOCTOR_LOCAL_TOKEN_STORAGE_KEY = "mediconnect.doctor.local_token";

let unauthorizedHandler: (() => void) | null = null;
let hospitalIdProvider: (() => number | null) | null = null;

export function getStoredDoctorLocalToken(): string | null {
  try {
    const token = window.sessionStorage.getItem(DOCTOR_LOCAL_TOKEN_STORAGE_KEY);
    return token && token.trim() ? token : null;
  } catch {
    return null;
  }
}

export function setStoredDoctorLocalToken(token: string | null): void {
  try {
    if (token && token.trim()) {
      window.sessionStorage.setItem(DOCTOR_LOCAL_TOKEN_STORAGE_KEY, token);
    } else {
      window.sessionStorage.removeItem(DOCTOR_LOCAL_TOKEN_STORAGE_KEY);
      for (let i = window.sessionStorage.length - 1; i >= 0; i -= 1) {
        const key = window.sessionStorage.key(i);
        if (
          key &&
          (key.startsWith("mediconnect.doctor.consult_draft.") ||
            key.startsWith("mediconnect.doctor.rx_draft."))
        ) {
          window.sessionStorage.removeItem(key);
        }
      }
    }
  } catch {
    // Ignore storage access errors in restricted environments
  }
}

export async function getEffectiveDoctorAccessToken(): Promise<string | null> {
  const localToken = getStoredDoctorLocalToken();
  if (localToken) {
    return localToken;
  }
  return acquireDoctorApiAccessToken();
}

export function registerDoctorUnauthorizedHandler(handler: (() => void) | null): void {
  unauthorizedHandler = handler;
}

export function registerDoctorHospitalIdProvider(provider: (() => number | null) | null): void {
  hospitalIdProvider = provider;
}

export const doctorApiClient = createApiClient({
  baseUrl: apiBaseUrl,
  getAccessToken: getEffectiveDoctorAccessToken,
  getHospitalId: () => hospitalIdProvider?.() ?? null,
  onUnauthorized: () => {
    unauthorizedHandler?.();
  },
});
