import { InteractionStatus, type IPublicClientApplication } from "@azure/msal-browser";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import { StrictMode } from "react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { AdminAuthProvider } from "../../auth/AdminAuthContext";
import { adminApiClient } from "../../lib/api";
import { AdminOverviewPage } from "../overview/AdminOverviewPage";
import { HospitalConfigurationPage } from "../configuration/HospitalConfigurationPage";
import { HospitalAuditLogsPage } from "../master-data/HospitalAuditLogsPage";
import { HospitalDoctorsPage } from "./HospitalDoctorsPage";
import { ToastProvider } from "../platform/components/ToastProvider";
import { AdminRouteGuard } from "../../routes/AdminRouteGuard";

const mockMsalAccount = {
  homeAccountId: "home-binil",
  environment: "login.microsoftonline.com",
  tenantId: "tenant-1",
  username: "binil@example.com",
  localAccountId: "oid-binil",
  name: "Binil Vincent",
};

const mockMsalInstance = {
  initialize: vi.fn().mockResolvedValue(undefined),
  getAllAccounts: vi.fn(() => [mockMsalAccount]),
  getActiveAccount: vi.fn(() => mockMsalAccount),
  setActiveAccount: vi.fn(),
  addEventCallback: vi.fn(() => "cb-1"),
  removeEventCallback: vi.fn(),
  enableAccountStorageEvents: vi.fn(),
  disableAccountStorageEvents: vi.fn(),
  acquireTokenSilent: vi.fn().mockResolvedValue({ accessToken: "fake-entra-jwt" }),
  getLogger: vi.fn(() => ({
    clone: () => ({
      info: vi.fn(),
      warning: vi.fn(),
      error: vi.fn(),
      verbose: vi.fn(),
      infoPii: vi.fn(),
      warningPii: vi.fn(),
      errorPii: vi.fn(),
      verbosePii: vi.fn(),
    }),
  })),
  getConfiguration: vi.fn(() => ({ auth: { clientId: "client-1" } })),
} as unknown as IPublicClientApplication;

let mockInProgress: InteractionStatus = InteractionStatus.None;

vi.mock("@azure/msal-react", async (importOriginal) => {
  const actual = await importOriginal<typeof import("@azure/msal-react")>();
  return {
    ...actual,
    MsalProvider: ({ children }: { children: React.ReactNode }) => <>{children}</>,
    useIsAuthenticated: () => true,
    useMsal: () => ({
      instance: mockMsalInstance,
      accounts: [mockMsalAccount],
      inProgress: mockInProgress,
    }),
  };
});

vi.mock("../../auth/msalConfig", () => ({
  adminMsalEnv: { authority: "https://login.microsoftonline.com/tenant-1" },
  adminLoginRequest: { scopes: ["api://mediconnect/access_as_user"] },
  acquireAdminApiAccessToken: vi.fn().mockResolvedValue("fake-entra-jwt"),
  clearAllMsalClientTokens: vi.fn().mockResolvedValue(undefined),
  getAccessTokenExpiresAtMs: vi.fn(() => Date.now() + 600_000),
}));

describe("StrictMode TenantContext & X-Hospital-ID propagation", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
    window.sessionStorage.clear();
    mockInProgress = InteractionStatus.None;
  });

  it("injects X-Hospital-ID before dashboard & doctors queries fire in StrictMode", async () => {
    const seenHeaders: Array<{ url: string; hospitalId: string | undefined }> = [];

    // Spy on real Axios adapter on adminApiClient.http
    adminApiClient.http.defaults.adapter = async (config) => {
      const url = config.url ?? "";
      const xHospitalId =
        typeof config.headers?.["X-Hospital-ID"] === "string"
          ? config.headers["X-Hospital-ID"]
          : undefined;
      seenHeaders.push({ url, hospitalId: xHospitalId });

      if (url.includes("/api/v1/identity/me")) {
        if (url.includes("/api/v1/hospital/preferences")) {
        return {
          status: 200,
          statusText: "OK",
          headers: {},
          config,
          data: {
            hospital_id: 1,
            timezone: "Asia/Kolkata",
            locale: "en-IN",
            date_format: "YYYY-MM-DD",
            opening_time: "08:00",
            closing_time: "20:00",
            working_days: ["Mon", "Tue", "Wed", "Thu", "Fri"],
            default_slot_minutes: 30,
            max_advance_days: 30,
            cancellation_window_hours: 24,
            allow_online_booking: true,
            allow_waiting_list: true,
            buffer_minutes: 0,
            reminder_24h_enabled: true,
            reminder_1h_enabled: true,
            waiting_list_alerts_enabled: true,
            session_idle_minutes: 30,
            primary_color: "#06272E",
            accent_color: "#0D9488",
            updated_at: null,
          },
        };
      }
      return {
          status: 200,
          statusText: "OK",
          headers: {},
          config,
          data: {
            user_id: 12,
            subject_id: "oid-binil",
            identity_provider: "EntraID",
            email: "binil@example.com",
            display_name: "Binil Vincent",
            account_status: "Active",
            roles: ["HospitalAdmin"],
            mfa_verified: true,
            hospital_memberships: [
              {
                hospital_id: 1,
                hospital_code: "MC_APOLLO_KTM",
                hospital_name: "Apollo Medical Centre, Kottayam",
                hospital_status: "Active",
                role: "HospitalAdmin",
                is_active: true,
              },
            ],
          },
        };
      }
      if (url.includes("/api/v1/health")) {
        if (url.includes("/api/v1/hospital/preferences")) {
        return {
          status: 200,
          statusText: "OK",
          headers: {},
          config,
          data: {
            hospital_id: 1,
            timezone: "Asia/Kolkata",
            locale: "en-IN",
            date_format: "YYYY-MM-DD",
            opening_time: "08:00",
            closing_time: "20:00",
            working_days: ["Mon", "Tue", "Wed", "Thu", "Fri"],
            default_slot_minutes: 30,
            max_advance_days: 30,
            cancellation_window_hours: 24,
            allow_online_booking: true,
            allow_waiting_list: true,
            buffer_minutes: 0,
            reminder_24h_enabled: true,
            reminder_1h_enabled: true,
            waiting_list_alerts_enabled: true,
            session_idle_minutes: 30,
            primary_color: "#06272E",
            accent_color: "#0D9488",
            updated_at: null,
          },
        };
      }
      return {
          status: 200,
          statusText: "OK",
          headers: {},
          config,
          data: { status: "ok", service: "mediconnect-api", version: "0.1.0", environment: "local" },
        };
      }
      if (url.includes("/api/v1/reporting/admin-dashboard")) {
        if (url.includes("/api/v1/hospital/preferences")) {
        return {
          status: 200,
          statusText: "OK",
          headers: {},
          config,
          data: {
            hospital_id: 1,
            timezone: "Asia/Kolkata",
            locale: "en-IN",
            date_format: "YYYY-MM-DD",
            opening_time: "08:00",
            closing_time: "20:00",
            working_days: ["Mon", "Tue", "Wed", "Thu", "Fri"],
            default_slot_minutes: 30,
            max_advance_days: 30,
            cancellation_window_hours: 24,
            allow_online_booking: true,
            allow_waiting_list: true,
            buffer_minutes: 0,
            reminder_24h_enabled: true,
            reminder_1h_enabled: true,
            waiting_list_alerts_enabled: true,
            session_idle_minutes: 30,
            primary_color: "#06272E",
            accent_color: "#0D9488",
            updated_at: null,
          },
        };
      }
      return {
          status: 200,
          statusText: "OK",
          headers: {},
          config,
          data: {
            generated_at_utc: "2026-12-21T07:00:00Z",
            kpis: {
              total_doctors: 4,
              active_doctors: 3,
              total_departments: 2,
              total_specializations: 3,
              upcoming_appointments: 5,
              todays_appointments: 2,
            },
            doctors_by_department: [],
            appointment_trends: [],
            operational_overview: {
              total_slots: 10,
              available_slots: 6,
              reserved_slots: 4,
              blocked_slots: 0,
              pending_doctors: 1,
              active_departments: 2,
              active_specializations: 3,
              waiting_list_entries: 1,
            },
          },
        };
      }
      if (url.includes("/api/v1/hospital/overview")) {
        if (url.includes("/api/v1/hospital/preferences")) {
        return {
          status: 200,
          statusText: "OK",
          headers: {},
          config,
          data: {
            hospital_id: 1,
            timezone: "Asia/Kolkata",
            locale: "en-IN",
            date_format: "YYYY-MM-DD",
            opening_time: "08:00",
            closing_time: "20:00",
            working_days: ["Mon", "Tue", "Wed", "Thu", "Fri"],
            default_slot_minutes: 30,
            max_advance_days: 30,
            cancellation_window_hours: 24,
            allow_online_booking: true,
            allow_waiting_list: true,
            buffer_minutes: 0,
            reminder_24h_enabled: true,
            reminder_1h_enabled: true,
            waiting_list_alerts_enabled: true,
            session_idle_minutes: 30,
            primary_color: "#06272E",
            accent_color: "#0D9488",
            updated_at: null,
          },
        };
      }
      return {
          status: 200,
          statusText: "OK",
          headers: {},
          config,
          data: {
            hospital_id: 1,
            hospital_code: "MC_APOLLO_KTM",
            hospital_name: "Apollo Medical Centre, Kottayam",
            registered_patients: 8,
            pending_staff_invitations: 0,
            available_doctors_today: 3,
            doctors_with_schedules: 3,
            upcoming_holidays_count: 0,
            active_leaves_count: 0,
            configuration_complete: true,
            upcoming_appointments: [],
            doctor_availability: [],
            recent_activity: [],
            pending_tasks: [],
            generated_at_utc: "2026-12-21T07:00:00Z",
          },
        };
      }
      if (url.includes("/api/v1/hospital/doctors")) {
        if (url.includes("/api/v1/hospital/preferences")) {
        return {
          status: 200,
          statusText: "OK",
          headers: {},
          config,
          data: {
            hospital_id: 1,
            timezone: "Asia/Kolkata",
            locale: "en-IN",
            date_format: "YYYY-MM-DD",
            opening_time: "08:00",
            closing_time: "20:00",
            working_days: ["Mon", "Tue", "Wed", "Thu", "Fri"],
            default_slot_minutes: 30,
            max_advance_days: 30,
            cancellation_window_hours: 24,
            allow_online_booking: true,
            allow_waiting_list: true,
            buffer_minutes: 0,
            reminder_24h_enabled: true,
            reminder_1h_enabled: true,
            waiting_list_alerts_enabled: true,
            session_idle_minutes: 30,
            primary_color: "#06272E",
            accent_color: "#0D9488",
            updated_at: null,
          },
        };
      }
      return {
          status: 200,
          statusText: "OK",
          headers: {},
          config,
          data: {
            items: [
              {
                doctor_id: 10,
                user_id: 20,
                hospital_doctor_id: 1,
                first_name: "Ravi",
                last_name: "Menon",
                full_name: "Dr. Ravi Menon",
                professional_registration_no: "KMC-1001",
                profile_summary: null,
                email: "ravi@apollo.org",
                account_status: "Active",
                identity_linked: true,
                doctor_status: "Active",
                is_online_enabled: true,
                joined_at: "2026-12-01T00:00:00Z",
                departments: [],
                specializations: [],
                working_hours_count: 2,
                upcoming_appointments_count: 1,
              },
            ],
            total: 1,
            page: 1,
            page_size: 15,
            total_pages: 1,
          },
        };
      }
      if (url.includes("/api/v1/hospital/preferences")) {
        return {
          status: 200,
          statusText: "OK",
          headers: {},
          config,
          data: {
            hospital_id: 1,
            timezone: "Asia/Kolkata",
            locale: "en-IN",
            date_format: "YYYY-MM-DD",
            opening_time: "08:00",
            closing_time: "20:00",
            working_days: ["Mon", "Tue", "Wed", "Thu", "Fri"],
            default_slot_minutes: 30,
            max_advance_days: 30,
            cancellation_window_hours: 24,
            allow_online_booking: true,
            allow_waiting_list: true,
            buffer_minutes: 0,
            reminder_24h_enabled: true,
            reminder_1h_enabled: true,
            waiting_list_alerts_enabled: true,
            session_idle_minutes: 30,
            primary_color: "#06272E",
            accent_color: "#0D9488",
            updated_at: null,
          },
        };
      }
      return { status: 200, statusText: "OK", headers: {}, config, data: { items: [], total: 0, page: 1, page_size: 100, total_pages: 1 } };
    };

    const qc = new QueryClient({
      defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
    });

    render(
      <StrictMode>
        <QueryClientProvider client={qc}>
          <AdminAuthProvider>
            <ToastProvider>
              <MemoryRouter initialEntries={["/hospital/dashboard"]}>
                <Routes>
                  <Route
                    path="/hospital/dashboard"
                    element={
                      <AdminRouteGuard requiredWorkspace="hospital">
                        <AdminOverviewPage />
                      </AdminRouteGuard>
                    }
                  />
                  <Route
                    path="/hospital/doctors"
                    element={
                      <AdminRouteGuard requiredWorkspace="hospital">
                        <HospitalDoctorsPage />
                      </AdminRouteGuard>
                    }
                  />
                </Routes>
              </MemoryRouter>
            </ToastProvider>
          </AdminAuthProvider>
        </QueryClientProvider>
      </StrictMode>,
    );

    await waitFor(() => {
      expect(seenHeaders.some((r) => r.url.includes("/api/v1/reporting/admin-dashboard"))).toBe(true);
    });

    const dashCall = seenHeaders.find((r) => r.url.includes("/api/v1/reporting/admin-dashboard"));
    expect(dashCall?.hospitalId).toBe("1");
    expect(await screen.findByText("Total Doctors")).toBeInTheDocument();
  });

  it("propagates X-Hospital-ID for HospitalConfigurationPage & HospitalAuditLogsPage even across background identity refetch", async () => {
    const seenHeaders: Array<{ url: string; hospitalId: string | undefined }> = [];

    adminApiClient.http.defaults.adapter = async (config) => {
      const url = config.url ?? "";
      const xHospitalId =
        typeof config.headers?.["X-Hospital-ID"] === "string"
          ? config.headers["X-Hospital-ID"]
          : undefined;
      seenHeaders.push({ url, hospitalId: xHospitalId });

      if (url.includes("/api/v1/identity/me")) {
        if (url.includes("/api/v1/hospital/preferences")) {
        return {
          status: 200,
          statusText: "OK",
          headers: {},
          config,
          data: {
            hospital_id: 1,
            timezone: "Asia/Kolkata",
            locale: "en-IN",
            date_format: "YYYY-MM-DD",
            opening_time: "08:00",
            closing_time: "20:00",
            working_days: ["Mon", "Tue", "Wed", "Thu", "Fri"],
            default_slot_minutes: 30,
            max_advance_days: 30,
            cancellation_window_hours: 24,
            allow_online_booking: true,
            allow_waiting_list: true,
            buffer_minutes: 0,
            reminder_24h_enabled: true,
            reminder_1h_enabled: true,
            waiting_list_alerts_enabled: true,
            session_idle_minutes: 30,
            primary_color: "#06272E",
            accent_color: "#0D9488",
            updated_at: null,
          },
        };
      }
      return {
          status: 200,
          statusText: "OK",
          headers: {},
          config,
          data: {
            user_id: 12,
            subject_id: "oid-binil",
            identity_provider: "EntraID",
            email: "binil@example.com",
            display_name: "Binil Vincent",
            account_status: "Active",
            roles: ["HospitalAdmin"],
            mfa_verified: true,
            hospital_memberships: [
              {
                hospital_id: 1,
                hospital_code: "MC_APOLLO_KTM",
                hospital_name: "Apollo Medical Centre, Kottayam",
                hospital_status: "Active",
                role: "HospitalAdmin",
                is_active: true,
              },
            ],
          },
        };
      }
      if (url.includes("/api/v1/hospital/configuration")) {
        if (url.includes("/api/v1/hospital/preferences")) {
        return {
          status: 200,
          statusText: "OK",
          headers: {},
          config,
          data: {
            hospital_id: 1,
            timezone: "Asia/Kolkata",
            locale: "en-IN",
            date_format: "YYYY-MM-DD",
            opening_time: "08:00",
            closing_time: "20:00",
            working_days: ["Mon", "Tue", "Wed", "Thu", "Fri"],
            default_slot_minutes: 30,
            max_advance_days: 30,
            cancellation_window_hours: 24,
            allow_online_booking: true,
            allow_waiting_list: true,
            buffer_minutes: 0,
            reminder_24h_enabled: true,
            reminder_1h_enabled: true,
            waiting_list_alerts_enabled: true,
            session_idle_minutes: 30,
            primary_color: "#06272E",
            accent_color: "#0D9488",
            updated_at: null,
          },
        };
      }
      return {
          status: 200,
          statusText: "OK",
          headers: {},
          config,
          data: {
            is_configured: false,
            is_active: false,
            is_complete: false,
            completion_percentage: 20,
            missing_required_fields: ["hospital.contact.email"],
            hospital_identity: {
              hospital_id: 1,
              hospital_code: "MC_APOLLO_KTM",
              hospital_name: "Apollo Medical Centre, Kottayam",
              registration_number: "HOSP-2026-001",
              hospital_status: "Active",
            },
            profile: {
              name: "Apollo Medical Centre, Kottayam",
              registration_number: "HOSP-2026-001",
            },
            contact: null,
            address: null,
            last_updated_at: null,
          },
        };
      }
      if (url.includes("/api/v1/hospital/audit-logs")) {
        if (url.includes("/api/v1/hospital/preferences")) {
        return {
          status: 200,
          statusText: "OK",
          headers: {},
          config,
          data: {
            hospital_id: 1,
            timezone: "Asia/Kolkata",
            locale: "en-IN",
            date_format: "YYYY-MM-DD",
            opening_time: "08:00",
            closing_time: "20:00",
            working_days: ["Mon", "Tue", "Wed", "Thu", "Fri"],
            default_slot_minutes: 30,
            max_advance_days: 30,
            cancellation_window_hours: 24,
            allow_online_booking: true,
            allow_waiting_list: true,
            buffer_minutes: 0,
            reminder_24h_enabled: true,
            reminder_1h_enabled: true,
            waiting_list_alerts_enabled: true,
            session_idle_minutes: 30,
            primary_color: "#06272E",
            accent_color: "#0D9488",
            updated_at: null,
          },
        };
      }
      return {
          status: 200,
          statusText: "OK",
          headers: {},
          config,
          data: {
            items: [],
            total: 0,
            page: 1,
            page_size: 20,
            total_pages: 1,
            available_event_types: [],
            available_entity_names: [],
          },
        };
      }
      if (url.includes("/api/v1/hospital/preferences")) {
        return {
          status: 200,
          statusText: "OK",
          headers: {},
          config,
          data: {
            hospital_id: 1,
            timezone: "Asia/Kolkata",
            locale: "en-IN",
            date_format: "YYYY-MM-DD",
            opening_time: "08:00",
            closing_time: "20:00",
            working_days: ["Mon", "Tue", "Wed", "Thu", "Fri"],
            default_slot_minutes: 30,
            max_advance_days: 30,
            cancellation_window_hours: 24,
            allow_online_booking: true,
            allow_waiting_list: true,
            buffer_minutes: 0,
            reminder_24h_enabled: true,
            reminder_1h_enabled: true,
            waiting_list_alerts_enabled: true,
            session_idle_minutes: 30,
            primary_color: "#06272E",
            accent_color: "#0D9488",
            updated_at: null,
          },
        };
      }
      return {
        status: 200,
        statusText: "OK",
        headers: {},
        config,
        data: { items: [], total: 0, page: 1, page_size: 20, total_pages: 1 },
      };
    };

    const qc = new QueryClient({
      defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
    });

    render(
      <StrictMode>
        <QueryClientProvider client={qc}>
          <AdminAuthProvider>
            <ToastProvider>
              <MemoryRouter initialEntries={["/hospital/configuration"]}>
                <Routes>
                  <Route
                    path="/hospital/configuration"
                    element={
                      <AdminRouteGuard requiredWorkspace="hospital">
                        <>
                          <HospitalConfigurationPage />
                          <HospitalAuditLogsPage />
                        </>
                      </AdminRouteGuard>
                    }
                  />
                </Routes>
              </MemoryRouter>
            </ToastProvider>
          </AdminAuthProvider>
        </QueryClientProvider>
      </StrictMode>,
    );

    await waitFor(() => {
      expect(seenHeaders.some((r) => r.url.includes("/api/v1/hospital/configuration"))).toBe(true);
      expect(seenHeaders.some((r) => r.url.includes("/api/v1/hospital/audit-logs"))).toBe(true);
    });

    // Trigger a background /api/v1/identity/me refetch while configuration/audit queries are active
    await qc.invalidateQueries({ queryKey: ["admin-identity-me"] });
    await qc.invalidateQueries({ queryKey: ["hospital-configuration"] });

    await waitFor(() => {
      const configCalls = seenHeaders.filter((r) => r.url.includes("/api/v1/hospital/configuration"));
      expect(configCalls.length).toBeGreaterThanOrEqual(2);
      expect(configCalls.every((c) => c.hospitalId === "1")).toBe(true);
      const auditCalls = seenHeaders.filter((r) => r.url.includes("/api/v1/hospital/audit-logs"));
      expect(auditCalls.every((c) => c.hospitalId === "1")).toBe(true);
    });
  });

  it("preserves principal and X-Hospital-ID during MSAL AcquireToken and transient identity refetch failure", async () => {
    const seenHeaders: Array<{ url: string; hospitalId: string | undefined }> = [];
    let failIdentity = false;

    adminApiClient.http.defaults.adapter = async (config) => {
      const url = config.url ?? "";
      const xHospitalId =
        typeof config.headers?.["X-Hospital-ID"] === "string"
          ? config.headers["X-Hospital-ID"]
          : undefined;
      seenHeaders.push({ url, hospitalId: xHospitalId });

      if (url.includes("/api/v1/identity/me")) {
        if (failIdentity) {
          return Promise.reject({
            isAxiosError: true,
            response: { status: 503, data: { message: "Transient unavailable", error: "service_unavailable" } },
            config,
          });
        }
        return {
          status: 200,
          statusText: "OK",
          headers: {},
          config,
          data: {
            user_id: 12,
            subject_id: "oid-binil",
            identity_provider: "EntraID",
            email: "binil@example.com",
            display_name: "Binil Vincent",
            account_status: "Active",
            roles: ["HospitalAdmin"],
            mfa_verified: true,
            hospital_memberships: [
              {
                hospital_id: 1,
                hospital_code: "MC_APOLLO_KTM",
                hospital_name: "Apollo Medical Centre, Kottayam",
                hospital_status: "Active",
                role: "HospitalAdmin",
                is_active: true,
              },
            ],
          },
        };
      }
      if (url.includes("/api/v1/hospital/preferences")) {
        return {
          status: 200,
          statusText: "OK",
          headers: {},
          config,
          data: {
            hospital_id: 1,
            timezone: "Asia/Kolkata",
            locale: "en-IN",
            date_format: "YYYY-MM-DD",
            opening_time: "08:00",
            closing_time: "20:00",
            working_days: ["Mon", "Tue", "Wed", "Thu", "Fri"],
            default_slot_minutes: 30,
            max_advance_days: 30,
            cancellation_window_hours: 24,
            allow_online_booking: true,
            allow_waiting_list: true,
            buffer_minutes: 0,
            reminder_24h_enabled: true,
            reminder_1h_enabled: true,
            waiting_list_alerts_enabled: true,
            session_idle_minutes: 30,
            primary_color: "#06272E",
            accent_color: "#0D9488",
            updated_at: null,
          },
        };
      }
      return {
        status: 200,
        statusText: "OK",
        headers: {},
        config,
        data: { items: [], total: 0, page: 1, page_size: 20, total_pages: 1 },
      };
    };

    const qc = new QueryClient({
      defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
    });

    const tree = (
      <StrictMode>
        <QueryClientProvider client={qc}>
          <AdminAuthProvider>
            <ToastProvider>
              <MemoryRouter initialEntries={["/hospital/audit-logs"]}>
                <Routes>
                  <Route
                    path="/hospital/audit-logs"
                    element={
                      <AdminRouteGuard requiredWorkspace="hospital">
                        <HospitalAuditLogsPage />
                      </AdminRouteGuard>
                    }
                  />
                </Routes>
              </MemoryRouter>
            </ToastProvider>
          </AdminAuthProvider>
        </QueryClientProvider>
      </StrictMode>
    );

    const { rerender } = render(tree);

    await waitFor(() => {
      expect(seenHeaders.some((r) => r.url.includes("/api/v1/hospital/audit-logs"))).toBe(true);
    });

    // Simulate MSAL silent token acquisition (InteractionStatus.AcquireToken) + transient 503 identity refetch
    mockInProgress = InteractionStatus.AcquireToken;
    failIdentity = true;
    rerender(tree);

    await qc.invalidateQueries({ queryKey: ["admin-identity-me"] });
    await qc.invalidateQueries({ queryKey: ["admin", "hospital", 1, "audit-logs"] });

    await waitFor(() => {
      const auditCalls = seenHeaders.filter((r) => r.url.includes("/api/v1/hospital/audit-logs"));
      expect(auditCalls.length).toBeGreaterThanOrEqual(2);
      expect(auditCalls.every((c) => c.hospitalId === "1")).toBe(true);
    });
    expect(screen.queryByText(/An active authorized hospital must be selected/i)).toBeNull();
    expect(screen.queryByText(/Verifying Administrator Session/i)).toBeNull();
  });
});
