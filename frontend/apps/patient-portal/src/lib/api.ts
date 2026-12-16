import { createApiClient } from "@mediconnect/api-client";
import { acquirePatientApiAccessToken } from "../auth/msalConfig";

const apiBaseUrl = import.meta.env.VITE_API_BASE_URL || "http://127.0.0.1:8000";

export const patientApiClient = createApiClient({
  baseUrl: apiBaseUrl,
  getAccessToken: acquirePatientApiAccessToken,
});
