import { describe, expect, it, vi } from "vitest";
import { createApiClient, isHospitalScopedApiPath, normalizeAxiosError } from "./index";

describe("@mediconnect/api-client", () => {
  it("trims trailing slash on baseURL", () => {
    const client = createApiClient({ baseUrl: "http://localhost:8000///" });
    expect(client.http.defaults.baseURL).toBe("http://localhost:8000");
  });

  it("normalizes unknown errors into ApiRequestError", () => {
    const err = normalizeAxiosError(new Error("Connection refused"));
    expect(err.errorCode).toBe("unexpected_error");
    expect(err.message).toBe("Connection refused");
  });

  it("classifies global vs hospital-scoped API paths accurately across relative, absolute, and query forms", () => {
    expect(isHospitalScopedApiPath("/health/live")).toBe(false);
    expect(isHospitalScopedApiPath("/health/ready")).toBe(false);
    expect(isHospitalScopedApiPath("/api/v1/health")).toBe(false);
    expect(isHospitalScopedApiPath("/api/v1/identity/me?include=all")).toBe(false);
    expect(isHospitalScopedApiPath("api/v1/identity/me")).toBe(false);
    expect(isHospitalScopedApiPath("/api/v1/identity/register/patient")).toBe(false);
    expect(isHospitalScopedApiPath("/api/v1/patients/me")).toBe(false);
    expect(isHospitalScopedApiPath("https://api.mediconnect.local/api/v1/patients/me/consents")).toBe(false);
    // SuperAdmin platform-wide endpoints never require hospital selection
    expect(isHospitalScopedApiPath("/api/v1/platform")).toBe(false);
    expect(isHospitalScopedApiPath("/api/v1/platform/dashboard?days=30")).toBe(false);
    expect(isHospitalScopedApiPath("/api/v1/platform/hospitals")).toBe(false);
    expect(isHospitalScopedApiPath("/api/v1/platform/hospitals/42/activate")).toBe(false);
    expect(isHospitalScopedApiPath("/api/v1/platform/hospital-admins")).toBe(false);
    expect(isHospitalScopedApiPath("/api/v1/platform/users")).toBe(false);
    expect(isHospitalScopedApiPath("/api/v1/platform/roles")).toBe(false);
    expect(isHospitalScopedApiPath("/api/v1/platform/specializations")).toBe(false);
    expect(isHospitalScopedApiPath("/api/v1/platform/audit-logs")).toBe(false);
    expect(isHospitalScopedApiPath("/api/v1/platform/reports")).toBe(false);
    expect(isHospitalScopedApiPath("/api/v1/platform/settings")).toBe(false);
    expect(isHospitalScopedApiPath("/api/v1/platform/notifications")).toBe(false);
    expect(isHospitalScopedApiPath("/api/v1/platform/system-health")).toBe(false);
    expect(isHospitalScopedApiPath("/api/v1/platform/clinical/departments")).toBe(false);
    expect(isHospitalScopedApiPath("/api/v1/platform/clinical/doctors")).toBe(false);
    expect(isHospitalScopedApiPath("/api/v1/platform/clinical/hospitals/1/specializations")).toBe(false);
    expect(
      isHospitalScopedApiPath("http://127.0.0.1:8000/api/v1/platform/dashboard?days=7"),
    ).toBe(false);

    expect(isHospitalScopedApiPath("/api/v1/hospital/configuration")).toBe(true);
    expect(isHospitalScopedApiPath("api/v1/hospital/configuration")).toBe(true);
    expect(
      isHospitalScopedApiPath("http://localhost:8000/api/v1/reporting/admin-dashboard?period=7d"),
    ).toBe(true);
    expect(isHospitalScopedApiPath("/api/v1/appointments?date=2026-12-19")).toBe(true);
    // Unknown API paths must not silently classify as global
    expect(isHospitalScopedApiPath("/api/v2/custom-resource")).toBe(true);
    // Empty or malformed URLs return false (non-routable)
    expect(isHospitalScopedApiPath("")).toBe(false);
    expect(isHospitalScopedApiPath(undefined)).toBe(false);
    expect(isHospitalScopedApiPath("http://[")).toBe(false);
  });

  it("attaches X-Hospital-ID for hospital-scoped requests, updates on switch, and omits for global/unauthenticated requests", async () => {
    let activeHospitalId: number | null = 1;
    let activeToken: string | null = "token-user-a";
    const capturedHeaders: Array<{ url: string; hospitalId: unknown; auth: unknown }> = [];

    const client = createApiClient({
      baseUrl: "http://localhost:8000",
      getAccessToken: () => activeToken,
      getHospitalId: () => activeHospitalId,
    });

    client.http.defaults.adapter = vi.fn(async (reqConfig) => {
      capturedHeaders.push({
        url: reqConfig.url ?? "",
        hospitalId: reqConfig.headers["X-Hospital-ID"],
        auth: reqConfig.headers.Authorization,
      });
      return {
        data: {},
        status: 200,
        statusText: "OK",
        headers: {},
        config: reqConfig,
      };
    });

    await client.getHospitalConfiguration();
    expect(capturedHeaders.at(-1)).toEqual({
      url: "/api/v1/hospital/configuration",
      hospitalId: "1",
      auth: "Bearer token-user-a",
    });

    // Switch hospital -> header updates immediately
    activeHospitalId = 2;
    await client.getAdminDashboard();
    expect(capturedHeaders.at(-1)).toEqual({
      url: "/api/v1/reporting/admin-dashboard",
      hospitalId: "2",
      auth: "Bearer token-user-a",
    });

    // Global endpoint never receives X-Hospital-ID
    await client.getCurrentPrincipal();
    expect(capturedHeaders.at(-1)).toEqual({
      url: "/api/v1/identity/me",
      hospitalId: undefined,
      auth: "Bearer token-user-a",
    });

    // Missing hospital context fails closed for hospital-scoped endpoints
    activeHospitalId = null;
    await expect(client.getHospitalConfiguration()).rejects.toMatchObject({
      errorCode: "missing_hospital_context",
      statusCode: 400,
    });

    // SuperAdmin platform endpoints succeed without active hospital selection and omit X-Hospital-ID
    await client.getPlatformDashboard({ days: "30" });
    expect(capturedHeaders.at(-1)).toEqual({
      url: "/api/v1/platform/dashboard",
      hospitalId: undefined,
      auth: "Bearer token-user-a",
    });

    await client.listPlatformHospitals({ page: "1" });
    expect(capturedHeaders.at(-1)).toEqual({
      url: "/api/v1/platform/hospitals",
      hospitalId: undefined,
      auth: "Bearer token-user-a",
    });

    // Even when a hospital is selected (e.g. dual-role user), platform endpoints never send X-Hospital-ID
    activeHospitalId = 2;
    await client.getPlatformSystemHealth();
    expect(capturedHeaders.at(-1)).toEqual({
      url: "/api/v1/platform/system-health",
      hospitalId: undefined,
      auth: "Bearer token-user-a",
    });

    // Unauthenticated requests never receive X-Hospital-ID
    activeHospitalId = 2;
    activeToken = null;
    await client.http.get("/api/v1/hospital/configuration");
    expect(capturedHeaders.at(-1)?.hospitalId).toBeUndefined();
  });
});
