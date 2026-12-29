import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { StrictMode } from "react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { DoctorAuthProvider } from "../../auth/DoctorAuthContext";
import { DoctorLayout } from "../../layouts/DoctorLayout";
import { doctorApiClient, setStoredDoctorLocalToken } from "../../lib/api";
import { DoctorRouteGuard } from "../../routes/DoctorRouteGuard";
import { DoctorPatientsPage } from "./DoctorPatientsPage";

vi.mock("@azure/msal-react", () => ({
  MsalProvider: ({ children }: { children: unknown }) => children,
  useIsAuthenticated: () => false,
  useMsal: () => ({
    instance: {
      getActiveAccount: () => null,
      setActiveAccount: vi.fn(),
      loginRedirect: vi.fn(),
      logoutRedirect: vi.fn(),
    },
    accounts: [],
    inProgress: "none",
  }),
}));

vi.mock("../../auth/msalConfig", () => ({
  msalInstance: {},
  doctorLoginRequest: { scopes: ["openid", "profile", "api://test/access_as_user"] },
  initializeMsal: vi.fn().mockResolvedValue({}),
  acquireDoctorApiAccessToken: vi.fn().mockResolvedValue(null),
}));

interface CapturedCall {
  url: string;
  hospitalHeader: string | undefined;
  authHeader: string | undefined;
}

type ClientAdapter = Extract<
  NonNullable<typeof doctorApiClient.http.defaults.adapter>,
  (...args: never[]) => unknown
>;
type ClientRequestConfig = Parameters<ClientAdapter>[0];

function readHeaderValue(
  headers: ClientRequestConfig["headers"],
  name: string,
): string | undefined {
  if (!headers) return undefined;
  if (typeof (headers as { get?: (k: string) => unknown }).get === "function") {
    const val = (headers as { get: (k: string) => unknown }).get(name);
    return val !== undefined && val !== null ? String(val) : undefined;
  }
  const raw = (headers as Record<string, unknown>)[name];
  return raw !== undefined && raw !== null ? String(raw) : undefined;
}

describe("DoctorPatientsPage + DoctorAuthProvider + TenantContext integration", () => {
  const originalAdapter = doctorApiClient.http.defaults.adapter;

  beforeEach(() => {
    window.sessionStorage.clear();
    setStoredDoctorLocalToken("local-doctor-jwt-token");
  });

  afterEach(() => {
    doctorApiClient.http.defaults.adapter = originalAdapter;
    window.sessionStorage.clear();
  });

  it("attaches X-Hospital-ID for Trinity Specialty Hospital under StrictMode for list & detail requests", async () => {
    const capturedCalls: CapturedCall[] = [];

    const mockAdapter: ClientAdapter = async (config: ClientRequestConfig) => {
      const url = config.url ?? "";
      capturedCalls.push({
        url,
        hospitalHeader: readHeaderValue(config.headers, "X-Hospital-ID"),
        authHeader: readHeaderValue(config.headers, "Authorization"),
      });

      const makeResponse = (data: unknown, status = 200) => ({
        data,
        status,
        statusText: status === 200 ? "OK" : "Error",
        headers: {},
        config,
      });

      if (url === "/api/v1/identity/me") {
        return makeResponse({
          user_id: 10,
          entra_object_id: null,
          email: "emerin.john@trinity.org",
          display_name: "Dr. Emerin John",
          account_status: "Active",
          roles: ["Doctor"],
          identity_provider: "LocalDoctor",
          auth_method: "local_password",
          mfa_verified: true,
          mfa_required: false,
          must_change_password: false,
          hospital_memberships: [
            {
              hospital_id: 7,
              hospital_code: "TRINITY_HOSP",
              hospital_name: "Trinity Specialty Hospital",
              hospital_status: "Active",
              role: "Doctor",
              is_active: true,
            },
          ],
        });
      }

      if (url === "/api/v1/doctors/me/patients") {
        return makeResponse({
          items: [
            {
              patient_id: 201,
              first_name: "Maya",
              last_name: "Alpha",
              full_name: "Maya Alpha",
              medical_record_number: "MRN-A-100",
              date_of_birth: "1990-05-10",
              is_active: true,
              enrolled_at: "2026-12-01T00:00:00Z",
              appointment_count: 1,
              upcoming_appointments_count: 1,
              last_visit_at: "2026-12-28T09:00:00Z",
            },
          ],
          total: 1,
          page: 1,
          page_size: 12,
          total_pages: 1,
        });
      }

      if (url === "/api/v1/doctors/me/patients/201") {
        return makeResponse({
          patient_id: 201,
          first_name: "Maya",
          last_name: "Alpha",
          full_name: "Maya Alpha",
          medical_record_number: "MRN-A-100",
          date_of_birth: "1990-05-10",
          is_active: true,
          enrolled_at: "2026-12-01T00:00:00Z",
          appointment_count: 1,
          upcoming_appointments_count: 1,
          last_visit_at: "2026-12-28T09:00:00Z",
          hospital_id: 7,
          hospital_name: "Trinity Specialty Hospital",
          appointments: [],
          consultations: [],
          prescriptions: [],
          released_documents: [],
          clinical_schema_notes:
            "Dedicated allergy, diagnosis, and problem-list tables are not present in the current database schema.",
        });
      }

      throw new Error(`Unexpected request: ${url}`);
    };

    doctorApiClient.http.defaults.adapter = mockAdapter;

    const qc = new QueryClient({
      defaultOptions: { queries: { retry: false } },
    });

    render(
      <StrictMode>
        <QueryClientProvider client={qc}>
          <DoctorAuthProvider>
            <MemoryRouter initialEntries={["/patients"]}>
              <Routes>
                <Route element={<DoctorLayout />}>
                  <Route
                    path="/patients"
                    element={
                      <DoctorRouteGuard>
                        <DoctorPatientsPage />
                      </DoctorRouteGuard>
                    }
                  />
                </Route>
              </Routes>
            </MemoryRouter>
          </DoctorAuthProvider>
        </QueryClientProvider>
      </StrictMode>,
    );

    await waitFor(() => {
      expect(screen.getByTestId("active-hospital-badge")).toHaveTextContent(
        "Trinity Specialty Hospital",
      );
    });

    await waitFor(() => {
      expect(screen.getByText("Access Audited")).toBeInTheDocument();
    });

    expect(screen.queryByText("Unable to Load Entitled Patients")).not.toBeInTheDocument();

    const patientListCalls = capturedCalls.filter(
      (call) => call.url === "/api/v1/doctors/me/patients",
    );
    const patientDetailCalls = capturedCalls.filter(
      (call) => call.url === "/api/v1/doctors/me/patients/201",
    );

    expect(patientListCalls.length).toBeGreaterThanOrEqual(1);
    expect(patientDetailCalls.length).toBeGreaterThanOrEqual(1);
    for (const call of [...patientListCalls, ...patientDetailCalls]) {
      expect(call.hospitalHeader).toBe("7");
      expect(call.authHeader).toBe("Bearer local-doctor-jwt-token");
    }
  });

  it("updates X-Hospital-ID when switching between multiple authorized hospitals", async () => {
    const capturedCalls: CapturedCall[] = [];

    const mockAdapter: ClientAdapter = async (config: ClientRequestConfig) => {
      const url = config.url ?? "";
      capturedCalls.push({
        url,
        hospitalHeader: readHeaderValue(config.headers, "X-Hospital-ID"),
        authHeader: undefined,
      });

      const makeResponse = (data: unknown) => ({
        data,
        status: 200,
        statusText: "OK",
        headers: {},
        config,
      });

      if (url === "/api/v1/identity/me") {
        return makeResponse({
          user_id: 10,
          entra_object_id: null,
          email: "emerin.john@trinity.org",
          display_name: "Dr. Emerin John",
          account_status: "Active",
          roles: ["Doctor"],
          identity_provider: "LocalDoctor",
          auth_method: "local_password",
          mfa_verified: true,
          mfa_required: false,
          must_change_password: false,
          hospital_memberships: [
            {
              hospital_id: 7,
              hospital_code: "TRINITY_HOSP",
              hospital_name: "Trinity Specialty Hospital",
              hospital_status: "Active",
              role: "Doctor",
              is_active: true,
            },
            {
              hospital_id: 8,
              hospital_code: "MERCY_HOSP",
              hospital_name: "Mercy General Hospital",
              hospital_status: "Active",
              role: "Doctor",
              is_active: true,
            },
          ],
        });
      }

      if (url === "/api/v1/doctors/me/patients") {
        return makeResponse({
          items: [],
          total: 0,
          page: 1,
          page_size: 12,
          total_pages: 1,
        });
      }

      throw new Error(`Unexpected request: ${url}`);
    };

    doctorApiClient.http.defaults.adapter = mockAdapter;
    window.sessionStorage.setItem("mediconnect_active_hospital_id", "7");

    const qc = new QueryClient({
      defaultOptions: { queries: { retry: false } },
    });

    render(
      <StrictMode>
        <QueryClientProvider client={qc}>
          <DoctorAuthProvider>
            <MemoryRouter initialEntries={["/patients"]}>
              <Routes>
                <Route element={<DoctorLayout />}>
                  <Route
                    path="/patients"
                    element={
                      <DoctorRouteGuard>
                        <DoctorPatientsPage />
                      </DoctorRouteGuard>
                    }
                  />
                </Route>
              </Routes>
            </MemoryRouter>
          </DoctorAuthProvider>
        </QueryClientProvider>
      </StrictMode>,
    );

    await waitFor(() => {
      expect(screen.getByText("No Entitled Patients Yet")).toBeInTheDocument();
    });

    const selectEl = screen.getByLabelText("Active Hospital");
    fireEvent.change(selectEl, { target: { value: "8" } });

    await waitFor(() => {
      expect(
        capturedCalls.some(
          (c) => c.url === "/api/v1/doctors/me/patients" && c.hospitalHeader === "8",
        ),
      ).toBe(true);
    });
  });
});
