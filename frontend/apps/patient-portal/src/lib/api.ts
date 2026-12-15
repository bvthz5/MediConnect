import { createApiClient } from "@mediconnect/api-client";

const apiBaseUrl = import.meta.env.VITE_API_BASE_URL || "http://localhost:8000";

export const patientApiClient = createApiClient({
  baseUrl: apiBaseUrl,
  getAccessToken: () => {
    // Phase 3 wires Microsoft Entra External ID (MSAL) bearer token acquisition here.
    return null;
  },
});
