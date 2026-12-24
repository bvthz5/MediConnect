import { ApiRequestError } from "@mediconnect/api-client";
import { fireEvent, render, screen } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import App from "../../App";

const msalState = vi.hoisted(() => ({
  isAuthenticated: true,
  accounts: [{ homeAccountId: "user-1", name: "Test Admin", username: "admin@mediconnect.local" }],
  accessToken: "mock-entra-access-token" as string | null,
}));

const apiMocks = vi.hoisted(() => ({
  getCurrentPrincipal: vi.fn(),
  getPlatformDashboard: vi.fn().mockResolvedValue({
    total_hospitals: 2,
    active_hospitals: 2,
    pending_hospitals: 1,
    inactive_hospitals: 1,
    suspended_hospitals: 0,
    total_users: 10,
    active_users: 9,
    super_admin_count: 1,
    hospital_admin_count: 3,
    active_hospital_memberships: 3,
    total_doctors: 4,
    total_patients: 12,
    global_specializations_count: 6,
    recent_audit_events_count: 25,
    hospital_status_distribution: [
      { status: "Active", count: 2 },
      { status: "Pending", count: 1 },
      { status: "Suspended", count: 0 },
      { status: "Inactive", count: 1 },
    ],
    hospital_growth: [{ label: "2026-12-19", count: 1 }],
    user_registrations: [{ label: "2026-12-19", count: 2 }],
    recent_hospitals: [],
    recent_audit_events: [],
    recent_security_events: [],
  }),
  getPlatformNotifications: vi.fn().mockResolvedValue({
    items: [],
    total: 0,
  }),
  getAdminDashboard: vi.fn().mockResolvedValue({
    generated_at_utc: "2026-12-19T00:00:00Z",
    kpis: {
      total_doctors: 4,
      active_doctors: 4,
      total_patients: 12,
      total_departments: 2,
      total_specializations: 3,
      appointments_today: 5,
      appointments_next_7_days: 14,
      pending_or_booked_appointments: 6,
      completed_appointments_last_30_days: 20,
      cancelled_or_no_show_last_30_days: 1,
    },
    doctors_by_department: [],
    appointment_trends: [],
    operational_overview: {
      total_slots: 20,
      available_slots: 10,
      reserved_slots: 10,
      blocked_slots: 0,
      pending_doctors: 0,
      active_departments: 2,
      active_specializations: 3,
      waiting_list_entries: 0,
    },
  }),
  getApiHealth: vi.fn().mockResolvedValue({
    status: "ok",
    service: "MediConnect API",
    version: "0.1.0",
    environment: "local",
    api_version: "v1",
    timestamp_utc: "2026-12-19T00:00:00Z",
    registered_modules: [],
  }),
}));

vi.mock("@azure/msal-react", () => ({
  MsalProvider: ({ children }: { children: unknown }) => children,
  useIsAuthenticated: () => msalState.isAuthenticated,
  useMsal: () => ({
    instance: {
      getActiveAccount: () => msalState.accounts[0] ?? null,
      loginRedirect: vi.fn(),
      logoutRedirect: vi.fn(),
    },
    accounts: msalState.accounts,
    inProgress: "none",
  }),
}));

vi.mock("../../auth/msalConfig", async (importOriginal) => {
  const actual = await importOriginal<typeof import("../../auth/msalConfig")>();
  return {
    ...actual,
    acquireAdminApiAccessToken: vi.fn(async () => msalState.accessToken),
  };
});

vi.mock("../../lib/api", () => ({
  registerAdminUnauthorizedHandler: vi.fn(),
  registerAdminHospitalIdProvider: vi.fn(),
  adminApiClient: {
    getApiHealth: apiMocks.getApiHealth,
    getCurrentPrincipal: apiMocks.getCurrentPrincipal,
    getPlatformDashboard: apiMocks.getPlatformDashboard,
    getPlatformNotifications: apiMocks.getPlatformNotifications,
    getAdminDashboard: apiMocks.getAdminDashboard,
    getHospitalOverview: vi.fn().mockResolvedValue({
      hospital_id: 1,
      hospital_code: "HOSP_A",
      hospital_name: "Hospital A",
      registered_patients: 12,
      pending_staff_invitations: 0,
      available_doctors_today: 4,
      doctors_with_schedules: 4,
      upcoming_holidays_count: 0,
      active_leaves_count: 0,
      configuration_complete: true,
      upcoming_appointments: [],
      doctor_availability: [],
      recent_activity: [],
      pending_tasks: [],
      generated_at_utc: "2026-12-19T00:00:00Z",
    }),
    getHospitalNotifications: vi.fn().mockResolvedValue({ items: [], total: 0 }),
  },
}));

describe("Dual-Workspace RBAC & Routing", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    msalState.isAuthenticated = true;
    msalState.accessToken = "mock-entra-access-token";
  });

  it("routes SuperAdmin-only users to Platform Workspace and blocks Hospital routes", async () => {
    apiMocks.getCurrentPrincipal.mockResolvedValue({
      user_id: 1,
      subject_id: "sup-001",
      identity_provider: "MicrosoftEntraID",
      roles: ["SuperAdmin"],
      email: "super@mediconnect.local",
      display_name: "Platform SuperAdmin",
      account_status: "Active",
      mfa_verified: true,
      hospital_memberships: [],
    });

    window.history.pushState({}, "", "/");
    const { unmount } = render(<App />);
    expect(await screen.findByText("Platform Overview", {}, { timeout: 5000 })).toBeInTheDocument();
    expect(screen.queryByRole("combobox", { name: /hospital/i })).not.toBeInTheDocument();
    // Verify simplified 8-area SuperAdmin navigation and absence of removed legacy items
    for (const label of [
      "Overview",
      "Hospitals",
      "People & Access",
      "Clinical Directory",
      "Reports & Analytics",
      "Roles & Permissions",
      "Audit & Security Logs",
      "System Health",
    ]) {
      expect(screen.getByRole("link", { name: new RegExp(`^${label}$`, "i") })).toBeInTheDocument();
    }
    expect(screen.queryByRole("link", { name: /Global Master Data/i })).not.toBeInTheDocument();
    expect(screen.queryByRole("link", { name: /Platform Settings/i })).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Notifications/i })).toBeInTheDocument();
    unmount();

    // Direct navigation to HospitalAdmin route must be blocked
    window.history.pushState({}, "", "/hospital/departments");
    render(<App />);
    expect(await screen.findByText("Hospital Administrator Access Required")).toBeInTheDocument();
  });

  it("routes HospitalAdmin-only users to Hospital Workspace and blocks Platform routes", async () => {
    apiMocks.getCurrentPrincipal.mockResolvedValue({
      user_id: 2,
      subject_id: "adm-001",
      identity_provider: "MicrosoftEntraID",
      roles: ["HospitalAdmin"],
      email: "admin@hospital.local",
      display_name: "Hospital Admin",
      account_status: "Active",
      mfa_verified: true,
      hospital_memberships: [
        {
          hospital_id: 1,
          hospital_code: "MC_A",
          hospital_name: "Alpha Hospital",
          hospital_status: "Active",
          role: "HospitalAdmin",
          is_active: true,
        },
      ],
    });

    window.history.pushState({}, "", "/");
    const { unmount } = render(<App />);
    expect(
      await screen.findByText("Hospital Overview", undefined, { timeout: 5000 }),
    ).toBeInTheDocument();
    unmount();

    // Direct navigation to SuperAdmin platform route must be blocked
    window.history.pushState({}, "", "/platform/hospitals");
    render(<App />);
    expect(await screen.findByText("Platform SuperAdmin Access Required")).toBeInTheDocument();
  });

  it("shows Workspace Selection for SuperAdmin + HospitalAdmin and supports switching", async () => {
    apiMocks.getCurrentPrincipal.mockResolvedValue({
      user_id: 9,
      subject_id: "dual-009",
      identity_provider: "MicrosoftEntraID",
      roles: ["SuperAdmin", "HospitalAdmin"],
      email: "dual@mediconnect.local",
      display_name: "Dual Role Admin",
      account_status: "Active",
      mfa_verified: true,
      hospital_memberships: [
        {
          hospital_id: 1,
          hospital_code: "MC_A",
          hospital_name: "Alpha Hospital",
          hospital_status: "Active",
          role: "HospitalAdmin",
          is_active: true,
        },
        {
          hospital_id: 2,
          hospital_code: "MC_B",
          hospital_name: "Beta Hospital",
          hospital_status: "Active",
          role: "HospitalAdmin",
          is_active: true,
        },
      ],
    });

    window.history.pushState({}, "", "/");
    render(<App />);

    expect(await screen.findByText("Select Administration Workspace")).toBeInTheDocument();

    // Enter Platform Workspace
    fireEvent.click(screen.getByRole("button", { name: "Enter Platform Workspace" }));
    expect(await screen.findByText("Platform Overview", {}, { timeout: 5000 })).toBeInTheDocument();

    // Switch back to Workspace Selection
    fireEvent.click(screen.getByRole("button", { name: "Switch Workspace" }));
    expect(await screen.findByText("Select Administration Workspace")).toBeInTheDocument();

    // Hospital entry requires explicit selection when >1 memberships exist
    const enterHospitalBtn = screen.getByRole("button", { name: "Select a Hospital Above" });
    expect(enterHospitalBtn).toBeDisabled();
  });

  it("rejects Patient role on Admin Portal", async () => {
    apiMocks.getCurrentPrincipal.mockResolvedValue({
      user_id: 50,
      subject_id: "pat-050",
      identity_provider: "MicrosoftEntraExternalID",
      roles: ["Patient"],
      email: "patient@example.com",
      display_name: "Patient User",
      account_status: "Active",
      mfa_verified: false,
      hospital_memberships: [],
    });

    window.history.pushState({}, "", "/");
    render(<App />);
    expect(await screen.findByText("Administrator Access Required")).toBeInTheDocument();
  });

  it("shows MediConnect Account Not Provisioned on 403 ACCOUNT_NOT_PROVISIONED", async () => {
    apiMocks.getCurrentPrincipal.mockRejectedValue(
      new ApiRequestError({
        message: "Your Microsoft Entra ID account is authenticated, but no MediConnect user account is provisioned for it yet.",
        statusCode: 403,
        errorCode: "ACCOUNT_NOT_PROVISIONED",
        correlationId: "corr-1",
      }),
    );

    window.history.pushState({}, "", "/platform/dashboard");
    render(<App />);
    expect(await screen.findByText("MediConnect Account Not Provisioned")).toBeInTheDocument();
    expect(screen.queryByText(/session has expired/i)).not.toBeInTheDocument();
  });

  it("does not call /api/v1/identity/me when access token acquisition returns null", async () => {
    msalState.accessToken = null;
    window.history.pushState({}, "", "/platform/dashboard");
    render(<App />);
    await screen.findByText("Identity Verification Failed");
    expect(apiMocks.getCurrentPrincipal).not.toHaveBeenCalled();
  });
});
