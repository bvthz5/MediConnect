import { createApiClient } from "@mediconnect/api-client";
import { acquireAdminApiAccessToken } from "../auth/msalConfig";

const apiBaseUrl = import.meta.env.VITE_API_BASE_URL || "http://127.0.0.1:8000";

let unauthorizedHandler: (() => void) | null = null;
let hospitalIdProvider: (() => number | null) | null = null;

export function registerAdminUnauthorizedHandler(handler: (() => void) | null): void {
  unauthorizedHandler = handler;
}

export function registerAdminHospitalIdProvider(provider: (() => number | null) | null): void {
  hospitalIdProvider = provider;
}

export const adminApiClient = createApiClient({
  baseUrl: apiBaseUrl,
  getAccessToken: () => acquireAdminApiAccessToken(),
  refreshAccessToken: () => acquireAdminApiAccessToken({ forceRefresh: true }),
  getHospitalId: () => hospitalIdProvider?.() ?? null,
  onUnauthorized: () => {
    unauthorizedHandler?.();
  },
});
