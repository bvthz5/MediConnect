import { createApiClient } from "@mediconnect/api-client";
import { acquireDoctorApiAccessToken } from "../auth/msalConfig";

const apiBaseUrl = import.meta.env.VITE_API_BASE_URL || "http://127.0.0.1:8000";

export const doctorApiClient = createApiClient({
  baseUrl: apiBaseUrl,
  getAccessToken: acquireDoctorApiAccessToken,
});
