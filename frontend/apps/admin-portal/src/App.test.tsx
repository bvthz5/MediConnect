import { ApiRequestError } from "@mediconnect/api-client";
import { act, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import App from "./App";

const msalAuthState = vi.hoisted(() => ({
  isAuthenticated: false,
  inProgress: "none",
  accounts: [] as Array<{ homeAccountId?: string; name?: string; username: string }>,
  loginRedirect: vi.fn().mockResolvedValue(undefined),
  logoutRedirect: vi.fn().mockResolvedValue(undefined),
}));

const apiMocks = vi.hoisted(() => ({
  getApiHealth: vi.fn().mockResolvedValue({
    status: "ok",
    service: "MediConnect API",
    version: "0.1.0",
    environment: "local",
    api_version: "v1",
    timestamp_utc: "2026-12-16T00:00:00Z",
    registered_modules: [],
  }),
  getCurrentPrincipal: vi.fn(),
  getAdminDashboard: vi.fn(),
  getHospitalConfiguration: vi.fn().mockResolvedValue({
    is_configured: false,
    is_active: false,
    is_complete: false,
    missing_required_fields: [],
    profile: null,
    contact: null,
    address: null,
    last_updated_at: null,
  }),
  unauthorizedCallback: null as (() => void) | null,
  hospitalIdProvider: null as (() => number | null) | null,
}));

vi.mock("@azure/msal-react", () => ({
  MsalProvider: ({ children }: { children: unknown }) => children,
  useIsAuthenticated: () => msalAuthState.isAuthenticated,
  useMsal: () => ({
    instance: {
      getActiveAccount: () => msalAuthState.accounts[0] ?? null,
      loginRedirect: msalAuthState.loginRedirect,
      logoutRedirect: msalAuthState.logoutRedirect,
    },
    accounts: msalAuthState.accounts,
    inProgress: msalAuthState.inProgress,
  }),
}));

vi.mock("./lib/api", () => ({
  registerAdminUnauthorizedHandler: (handler: (() => void) | null) => {
    apiMocks.unauthorizedCallback = handler;
  },
  registerAdminHospitalIdProvider: (provider: (() => number | null) | null) => {
    apiMocks.hospitalIdProvider = provider;
  },
  adminApiClient: {
    getApiHealth: apiMocks.getApiHealth,
    getCurrentPrincipal: apiMocks.getCurrentPrincipal,
    getAdminDashboard: apiMocks.getAdminDashboard,
    getHospitalConfiguration: apiMocks.getHospitalConfiguration,
    getPlatformDashboard: vi.fn().mockResolvedValue({
      total_hospitals: 2,
      active_hospitals: 2,
      pending_hospitals: 0,
      inactive_hospitals: 0,
      total_users: 5,
      active_users: 5,
      hospital_admin_count: 2,
      active_hospital_memberships: 2,
      global_specializations_count: 4,
      recent_audit_events_count: 10,
      hospital_status_distribution: [],
      hospital_growth: [],
      user_registrations: [],
      recent_hospitals: [],
      recent_audit_events: [],
      recent_security_events: [],
    }),
    getPlatformNotifications: vi.fn().mockResolvedValue({
      items: [],
      total: 0,
    }),
    listDepartments: vi.fn().mockResolvedValue({
      items: [],
      total: 0,
      page: 1,
      page_size: 10,
      total_pages: 1,
      active_count: 0,
      inactive_count: 0,
    }),
    listSpecializations: vi.fn().mockResolvedValue({
      items: [],
      total: 0,
      page: 1,
      page_size: 10,
      total_pages: 1,
      active_count: 0,
      inactive_count: 0,
    }),
    getHospitalOverview: vi.fn().mockResolvedValue({
      hospital_id: 1,
      hospital_code: "HOSP_1",
      hospital_name: "Default Hospital",
      registered_patients: 18,
      pending_staff_invitations: 1,
      available_doctors_today: 5,
      doctors_with_schedules: 6,
      upcoming_holidays_count: 1,
      active_leaves_count: 0,
      configuration_complete: true,
      upcoming_appointments: [],
      doctor_availability: [],
      recent_activity: [],
      pending_tasks: [],
      generated_at_utc: "2026-12-16T00:00:00Z",
    }),
    getHospitalNotifications: vi.fn().mockResolvedValue({ items: [], total: 0 }),
    listHospitalDoctors: vi.fn().mockResolvedValue({
      items: [],
      total: 0,
      page: 1,
      page_size: 15,
      total_pages: 1,
    }),
    listHospitalStaff: vi.fn().mockResolvedValue({
      items: [],
      total: 0,
      page: 1,
      page_size: 15,
      total_pages: 1,
    }),
    getHospitalSchedules: vi.fn().mockResolvedValue({
      working_hours: [],
      leaves: [],
      holidays: [],
      slots: [],
    }),
    listHospitalAppointments: vi.fn().mockResolvedValue({
      items: [],
      total: 0,
      page: 1,
      page_size: 15,
      total_pages: 1,
    }),
    listHospitalPatients: vi.fn().mockResolvedValue({
      items: [],
      total: 0,
      page: 1,
      page_size: 15,
      total_pages: 1,
    }),
    getHospitalReports: vi.fn().mockResolvedValue({
      hospital_id: 1,
      hospital_code: "HOSP_1",
      hospital_name: "Default Hospital",
      days: 30,
      total_appointments: 0,
      completed_appointments: 0,
      cancelled_appointments: 0,
      no_show_appointments: 0,
      completion_rate_pct: 0,
      no_show_rate_pct: 0,
      slot_utilization_pct: 0,
      registered_patients: 0,
      active_doctors: 0,
      status_distribution: [],
      mode_distribution: [],
      daily_volume: [],
      department_performance: [],
      doctor_utilization: [],
      generated_at_utc: "2026-12-16T00:00:00Z",
    }),
    listHospitalAuditLogs: vi.fn().mockResolvedValue({
      items: [],
      total: 0,
      page: 1,
      page_size: 20,
      total_pages: 1,
      available_event_types: [],
      available_entity_names: [],
    }),
  },
}));

function mockAuthorizedAdmin() {
  msalAuthState.isAuthenticated = true;
  msalAuthState.accounts = [
    { homeAccountId: "adm-1", name: "MediConnect Admin", username: "admin@hospital.local" },
  ];
  apiMocks.getCurrentPrincipal.mockResolvedValue({
    user_id: 2,
    subject_id: "adm-001",
    identity_provider: "EntraID",
    roles: ["HospitalAdmin"],
    email: "admin@hospital.local",
    display_name: "MediConnect Admin",
    account_status: "Active",
    mfa_verified: true,
    hospital_memberships: [
      {
        hospital_id: 1,
        hospital_code: "MEDICONNECT_TEST",
        hospital_name: "MediConnect Test Hospital",
        hospital_status: "Active",
        role: "HospitalAdmin",
        is_active: true,
      },
    ],
  });
  apiMocks.getAdminDashboard.mockResolvedValue({
    generated_at_utc: "2026-12-16T12:00:00Z",
    kpis: {
      total_doctors: 15,
      active_doctors: 12,
      total_departments: 5,
      total_specializations: 9,
      upcoming_appointments: 28,
      todays_appointments: 7,
    },
    doctors_by_department: [
      { department_id: 1, department_name: "Cardiology", is_active: true, doctor_count: 5 },
      { department_id: 2, department_name: "General Medicine", is_active: true, doctor_count: 7 },
    ],
    appointment_trends: [
      { trend_date: "2026-12-10", label: "Thu", total_appointments: 4 },
      { trend_date: "2026-12-11", label: "Fri", total_appointments: 6 },
      { trend_date: "2026-12-12", label: "Sat", total_appointments: 2 },
      { trend_date: "2026-12-13", label: "Sun", total_appointments: 1 },
      { trend_date: "2026-12-14", label: "Mon", total_appointments: 8 },
      { trend_date: "2026-12-15", label: "Tue", total_appointments: 5 },
      { trend_date: "2026-12-16", label: "Wed", total_appointments: 7 },
    ],
    operational_overview: {
      total_slots: 50,
      available_slots: 30,
      reserved_slots: 15,
      blocked_slots: 5,
      pending_doctors: 3,
      active_departments: 5,
      active_specializations: 8,
      waiting_list_entries: 4,
    },
  });
}

vi.mock("./auth/msalConfig", async (importOriginal) => {
  const actual = await importOriginal<typeof import("./auth/msalConfig")>();
  return {
    ...actual,
    acquireAdminApiAccessToken: vi.fn(async () =>
      msalAuthState.accounts.length > 0 ? "mock-entra-access-token" : null,
    ),
  };
});

describe("Hospital Admin Portal — Stage A1 & Stage A2", () => {
  beforeEach(() => {
    window.sessionStorage.clear();
    msalAuthState.isAuthenticated = false;
    msalAuthState.inProgress = "none";
    msalAuthState.accounts = [];
    msalAuthState.loginRedirect.mockClear();
    msalAuthState.logoutRedirect.mockClear();
    apiMocks.getCurrentPrincipal.mockReset();
    apiMocks.getAdminDashboard.mockReset();
    apiMocks.unauthorizedCallback = null;
    window.history.pushState({}, "", "/");
  });

  it("renders 3D book-flip Admin login page (SuperAdmin front, HospitalAdmin back) and triggers loginRedirect", () => {
    render(<App />);
    expect(screen.getByText("MEDICONNECT / ADMIN PORTAL")).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "Welcome to MediConnect" })).toBeInTheDocument();
    expect(
      screen.getByText("Sign in to access your hospital administration workspace."),
    ).toBeInTheDocument();
    expect(screen.getByText("Microsoft Entra ID")).toBeInTheDocument();
    expect(screen.getByText("Authorized Admin Account")).toBeInTheDocument();
    expect(screen.getByText("Multi-Factor Authentication Required")).toBeInTheDocument();
    expect(screen.getByText("Protected by Microsoft Entra ID")).toBeInTheDocument();
    expect(
      screen.getByRole("img", { name: /MediConnect modern hospital facility/i }),
    ).toBeInTheDocument();

    const book = screen.getByTestId("admin-login-book");
    expect(book).toHaveAttribute("data-flipped", "false");

    // Flip to Hospital Admin face like turning a book page
    fireEvent.click(screen.getByRole("button", { name: /Switch to Hospital Admin login/i }));
    expect(book).toHaveAttribute("data-flipped", "true");
    expect(screen.getByRole("heading", { name: "Hospital Admin Sign In" })).toBeInTheDocument();
    expect(screen.getByLabelText(/Administrator Email/i)).toBeInTheDocument();
    expect(screen.getByLabelText(/^Password$/i)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Sign In as HospitalAdmin/i })).toBeInTheDocument();
    expect(screen.getByRole("checkbox")).toBeInTheDocument();

    // Flip back to Super Admin face and trigger Microsoft sign-in
    fireEvent.click(screen.getByRole("button", { name: /Switch to Super Admin login/i }));
    expect(book).toHaveAttribute("data-flipped", "false");

    fireEvent.click(screen.getByRole("button", { name: /Continue with Microsoft/i }));
    expect(msalAuthState.loginRedirect).toHaveBeenCalledTimes(1);
  });

  it("shows disabled loading state while MSAL login redirect is in progress", () => {
    msalAuthState.inProgress = "login";
    window.history.pushState({}, "", "/login");
    render(<App />);
    const btn = screen.getByRole("button", { name: /Connecting to Microsoft/i });
    expect(btn).toBeDisabled();
    expect(btn).toHaveAttribute("aria-busy", "true");
  });

  it("protects /departments when unauthenticated by showing login page", () => {
    window.history.pushState({}, "", "/departments");
    render(<App />);
    expect(screen.getByRole("heading", { name: "Welcome to MediConnect" })).toBeInTheDocument();
    expect(screen.queryByText("Planned Capabilities")).not.toBeInTheDocument();
  });

  it("renders Stage A3 live dashboard KPIs, charts, sidebar navigation, and placeholder pages", async () => {
    mockAuthorizedAdmin();
    render(<App />);

    // Dashboard Hero, KPIs & Charts from live API
    expect(await screen.findByText("Hospital Overview", undefined, { timeout: 5000 })).toBeInTheDocument();
    expect(
      screen.getByText("Monitor hospital administration and operational performance."),
    ).toBeInTheDocument();
    expect(await screen.findByText("Live SQL Data")).toBeInTheDocument();
    expect(await screen.findByText("API Connected")).toBeInTheDocument();
    for (const kpi of [
      "Total Doctors",
      "Active Doctors",
      "Total Departments",
      "Total Specializations",
      "Upcoming Appointments",
      "Today's Appointments",
    ]) {
      expect(screen.getByText(kpi)).toBeInTheDocument();
    }
    expect(screen.getByText("15")).toBeInTheDocument();
    expect(screen.getByText("12")).toBeInTheDocument();
    expect(screen.getByText("28")).toBeInTheDocument();
    expect(screen.getByText("Cardiology")).toBeInTheDocument();
    expect(screen.getByText("Doctors by Department")).toBeInTheDocument();
    expect(screen.getByText("Appointment Trends")).toBeInTheDocument();
    expect(screen.getByTestId("appointment-trends-plot")).toBeInTheDocument();
    expect(screen.getByText(/Last 7 days: 33 total/i)).toBeInTheDocument();
    expect(screen.getByText("Operational Overview")).toBeInTheDocument();
    expect(screen.getByText("30 (60%)")).toBeInTheDocument();
    expect(screen.getByText("15 (30%)")).toBeInTheDocument();
    expect(screen.getByText("5 (10%)")).toBeInTheDocument();
    expect(screen.getByText("Operational Readiness & Activity")).toBeInTheDocument();
    expect(screen.getByText("Live Session & Backend Connectivity")).toBeInTheDocument();
    expect(screen.getByText("MediConnect API v0.1.0 · Connected")).toBeInTheDocument();
    expect(screen.getByText("Operations")).toBeInTheDocument();
    expect(screen.getByText("Clinical Setup")).toBeInTheDocument();
    expect(screen.getByText("Patient Care")).toBeInTheDocument();
    expect(screen.getByText("Insights & Governance")).toBeInTheDocument();

    // Navigate via sidebar to Departments page
    const deptLink = screen.getByRole("link", { name: /Departments/i });
    fireEvent.click(deptLink);
    expect(
      await screen.findByText("Hospital Departments", undefined, { timeout: 5000 }),
    ).toBeInTheDocument();
  });

  it("renders loading skeletons, empty database state, and error retry state on dashboard", async () => {
    mockAuthorizedAdmin();
    let resolveDashboard: ((value: unknown) => void) | null = null;
    apiMocks.getAdminDashboard.mockImplementationOnce(
      () =>
        new Promise((resolve) => {
          resolveDashboard = resolve;
        }),
    );

    const { unmount } = render(<App />);
    expect(
      await screen.findByLabelText("Loading operational KPIs", undefined, { timeout: 5000 }),
    ).toBeInTheDocument();
    expect(screen.getByLabelText("Loading operational charts")).toBeInTheDocument();

    act(() => {
      resolveDashboard?.({
        generated_at_utc: "2026-12-16T12:00:00Z",
        kpis: {
          total_doctors: 0,
          active_doctors: 0,
          total_departments: 0,
          total_specializations: 0,
          upcoming_appointments: 0,
          todays_appointments: 0,
        },
        doctors_by_department: [],
        appointment_trends: [
          { trend_date: "2026-12-16", label: "Wed", total_appointments: 0 },
        ],
        operational_overview: {
          total_slots: 0,
          available_slots: 0,
          reserved_slots: 0,
          blocked_slots: 0,
          pending_doctors: 0,
          active_departments: 0,
          active_specializations: 0,
          waiting_list_entries: 0,
        },
      });
    });

    expect(await screen.findByText("No Department Data")).toBeInTheDocument();
    expect(screen.getByText("No Recent Appointments")).toBeInTheDocument();
    expect(screen.getByText("No Upcoming Slots")).toBeInTheDocument();
    unmount();

    apiMocks.getAdminDashboard.mockRejectedValueOnce(
      new ApiRequestError({
        message: "Administrator role is required.",
        statusCode: 403,
        errorCode: "forbidden",
        correlationId: "c-403",
      }),
    );
    render(<App />);
    expect(await screen.findByText("Administrator Authorization Required")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Retry Dashboard Load" })).toBeInTheDocument();
  });

  it("supports sidebar collapse, mobile drawer, user dropdown menu, and Sign Out", async () => {
    mockAuthorizedAdmin();
    render(<App />);
    expect(await screen.findByText("Live SQL Data")).toBeInTheDocument();

    // Desktop sidebar collapse toggle
    const collapseBtn = screen.getByRole("button", { name: "Collapse sidebar" });
    expect(collapseBtn).toHaveAttribute("aria-expanded", "true");
    fireEvent.click(collapseBtn);
    expect(screen.getByRole("button", { name: "Expand sidebar" })).toHaveAttribute(
      "aria-expanded",
      "false",
    );

    // Mobile drawer open/close
    fireEvent.click(screen.getByRole("button", { name: "Open navigation menu" }));
    expect(screen.getByRole("dialog")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Close navigation menu" }));
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();

    // Header user menu dropdown -> Sign Out
    const userMenuBtn = screen.getByRole("button", { name: /MediConnect Admin/i });
    fireEvent.click(userMenuBtn);
    const menuSignOut = screen.getByRole("menuitem", { name: "Sign Out" });
    fireEvent.click(menuSignOut);

    await waitFor(() => {
      expect(msalAuthState.logoutRedirect).toHaveBeenCalledTimes(1);
    });
  });

  it("rejects Doctor and Patient accounts from Admin routes", async () => {
    msalAuthState.isAuthenticated = true;
    msalAuthState.accounts = [{ homeAccountId: "doc-1", username: "doc@hospital.local" }];
    apiMocks.getCurrentPrincipal.mockResolvedValue({
      subject_id: "doc-001",
      identity_provider: "EntraID",
      roles: ["Doctor"],
      email: "doc@hospital.local",
      display_name: "Dr. Test",
      account_status: "Active",
      mfa_verified: true,
    });

    window.history.pushState({}, "", "/departments");
    const { unmount } = render(<App />);
    expect(await screen.findByText("Administrator Access Required")).toBeInTheDocument();
    unmount();

    apiMocks.getCurrentPrincipal.mockResolvedValue({
      subject_id: "pat-001",
      identity_provider: "EntraExternalID",
      roles: ["Patient"],
      email: "pat@example.com",
      display_name: "Patient Test",
      account_status: "Active",
      mfa_verified: false,
    });
    const { unmount: unmountPat } = render(<App />);
    expect(await screen.findByText("Administrator Access Required")).toBeInTheDocument();
    unmountPat();

    // Legacy "Admin" role must fail closed
    apiMocks.getCurrentPrincipal.mockResolvedValue({
      subject_id: "adm-legacy",
      identity_provider: "EntraID",
      roles: ["Admin" as never],
      email: "legacy@hospital.local",
      display_name: "Legacy Admin",
      account_status: "Active",
      mfa_verified: true,
    });
    render(<App />);
    expect(await screen.findByText("Administrator Access Required")).toBeInTheDocument();
  });

  it("authorizes MFA-verified SuperAdmin with distinct pre-M2 boundary without calling HospitalAdmin dashboard", async () => {
    msalAuthState.isAuthenticated = true;
    msalAuthState.accounts = [
      { homeAccountId: "sup-1", name: "Platform Super Admin", username: "super@mediconnect.local" },
    ];
    apiMocks.getCurrentPrincipal.mockResolvedValue({
      user_id: 4,
      subject_id: "sup-001",
      identity_provider: "EntraID",
      roles: ["SuperAdmin"],
      email: "super@mediconnect.local",
      display_name: "Platform Super Admin",
      account_status: "Active",
      mfa_verified: true,
    });

    window.history.pushState({}, "", "/");
    render(<App />);
    expect(await screen.findByText("Platform Overview")).toBeInTheDocument();
    expect(apiMocks.getAdminDashboard).not.toHaveBeenCalled();
  });

  it("rejects inactive accounts and missing MFA assurance", async () => {
    msalAuthState.isAuthenticated = true;
    msalAuthState.accounts = [{ homeAccountId: "adm-2", username: "adm2@hospital.local" }];

    apiMocks.getCurrentPrincipal.mockRejectedValueOnce(
      new ApiRequestError({
        message: "User account is not active.",
        statusCode: 403,
        errorCode: "forbidden",
        correlationId: "c1",
      }),
    );

    window.history.pushState({}, "", "/departments");
    const { unmount } = render(<App />);
    expect(await screen.findByText("Administrator Account Inactive")).toBeInTheDocument();
    unmount();

    apiMocks.getCurrentPrincipal.mockRejectedValueOnce(
      new ApiRequestError({
        message: "Multi-factor authentication (MFA) is required for doctors and administrators.",
        statusCode: 403,
        errorCode: "forbidden",
        correlationId: "c2",
      }),
    );

    render(<App />);
    expect(
      await screen.findByText("Multi-Factor Authentication (MFA) Required"),
    ).toBeInTheDocument();
  });

  it("handles centralized 401 session expiration without infinite redirect loops", async () => {
    mockAuthorizedAdmin();
    render(<App />);
    expect(await screen.findByText("Live SQL Data")).toBeInTheDocument();

    act(() => {
      apiMocks.unauthorizedCallback?.();
    });

    expect(await screen.findByRole("heading", { name: "Welcome to MediConnect" })).toBeInTheDocument();
    expect(screen.getByRole("alert")).toHaveTextContent(/session has expired/i);
    expect(msalAuthState.loginRedirect).not.toHaveBeenCalled();
  });

  it("hides Admin shell and MFA badge when unauthorized or identity API fails", async () => {
    msalAuthState.isAuthenticated = true;
    msalAuthState.accounts = [{ homeAccountId: "doc-1", username: "doc@hospital.local" }];
    apiMocks.getCurrentPrincipal.mockResolvedValueOnce({
      subject_id: "doc-001",
      identity_provider: "EntraID",
      roles: ["Doctor"],
      email: "doc@hospital.local",
      display_name: "Dr. Test",
      account_status: "Active",
      mfa_verified: true,
    });

    window.history.pushState({}, "", "/doctors");
    const { unmount } = render(<App />);
    expect(await screen.findByText("Administrator Access Required")).toBeInTheDocument();
    expect(screen.queryByRole("navigation", { name: "Admin sidebar navigation" })).not.toBeInTheDocument();
    expect(screen.queryByText("MFA Verified")).not.toBeInTheDocument();
    unmount();

    apiMocks.getCurrentPrincipal.mockRejectedValueOnce(new Error("Identity API unreachable"));
    render(<App />);
    expect(await screen.findByText("Identity Verification Failed")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Retry Verification" })).toBeInTheDocument();
    expect(screen.queryByRole("navigation", { name: "Admin sidebar navigation" })).not.toBeInTheDocument();
  });

  it("protects all Admin routes on direct navigation and shows dismissible login error on redirect failure", async () => {
    for (const route of ["/specializations", "/doctors", "/schedules", "/configuration", "/reporting"]) {
      window.history.pushState({}, "", route);
      const { unmount } = render(<App />);
      expect(screen.getByRole("heading", { name: "Welcome to MediConnect" })).toBeInTheDocument();
      unmount();
    }

    msalAuthState.loginRedirect.mockRejectedValueOnce(new Error("Popup/redirect cancelled"));
    render(<App />);
    fireEvent.click(screen.getByRole("button", { name: /Continue with Microsoft/i }));
    expect(await screen.findByRole("alert")).toHaveTextContent(
      /Verification Prompt Cancelled/i,
    );

    fireEvent.keyDown(window, { key: "Escape" });
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
  });

  it("formats large KPI numbers, handles null analytics safely, and closes header menu on Escape", async () => {
    mockAuthorizedAdmin();
    apiMocks.getAdminDashboard.mockResolvedValueOnce({
      generated_at_utc: "2026-12-16T12:00:00Z",
      kpis: {
        total_doctors: 12500,
        active_doctors: 10400,
        total_departments: 120,
        total_specializations: 350,
        upcoming_appointments: 48200,
        todays_appointments: 1350,
      },
      doctors_by_department: null,
      appointment_trends: null,
      operational_overview: {
        total_slots: 0,
        available_slots: 0,
        reserved_slots: 0,
        blocked_slots: 0,
        pending_doctors: 2100,
        active_departments: 110,
        active_specializations: 340,
        waiting_list_entries: 0,
      },
    });

    render(<App />);
    expect(await screen.findByText("12,500")).toBeInTheDocument();
    expect(screen.getByText("48,200")).toBeInTheDocument();
    expect(screen.getByText("No Department Data")).toBeInTheDocument();

    const userMenuBtn = screen.getByRole("button", { name: /MediConnect Admin/i });
    fireEvent.click(userMenuBtn);
    expect(screen.getByRole("menu")).toBeInTheDocument();
    fireEvent.keyDown(userMenuBtn, { key: "Escape" });
    expect(screen.queryByRole("menu")).not.toBeInTheDocument();
  });

  it("navigates across all 11 HospitalAdmin routes and closes mobile drawer on Escape", async () => {
    mockAuthorizedAdmin();
    render(<App />);
    expect(await screen.findByText("Hospital Overview", undefined, { timeout: 5000 })).toBeInTheDocument();

    const hospitalRoutes = [
      { label: "Departments", expectedText: "Hospital Departments" },
      { label: "Doctors", expectedText: "Hospital Doctors" },
      { label: "Staff & Access", expectedText: "Invite Hospital Staff" },
      { label: "Specializations", expectedText: "Clinical Specializations" },
      { label: "Doctor Schedules", expectedText: "Add Working Hours" },
      { label: "Appointments", expectedText: "No appointments scheduled" },
      { label: "Patients", expectedText: "Hospital Patients" },
      { label: "Reports & Analytics", expectedText: "Export Aggregate CSV" },
      { label: "Hospital Configuration", expectedText: "No Hospital Configuration Saved Yet" },
      { label: "Audit Logs", expectedText: "Hospital Audit Logs" },
    ];

    for (const route of hospitalRoutes) {
      fireEvent.click(screen.getByRole("link", { name: new RegExp(`^${route.label}$`, "i") }));
      expect(await screen.findByRole("heading", { level: 1, name: route.label })).toBeInTheDocument();
      expect(
        await screen.findByText(route.expectedText, undefined, { timeout: 5000 }),
      ).toBeInTheDocument();
      expect(screen.getByRole("navigation", { name: "Breadcrumb" })).toHaveTextContent(
        `MediConnect Test Hospital/${route.label}`,
      );
    }

    // Single-hospital HospitalAdmin sees active hospital name but NOT the multi-hospital switcher
    expect(screen.queryByLabelText("Active Hospital")).not.toBeInTheDocument();

    // Return to Overview
    fireEvent.click(screen.getByRole("link", { name: /^Overview$/i }));
    expect(await screen.findByRole("heading", { level: 1, name: "Overview" })).toBeInTheDocument();

    // Mobile drawer Escape-key close
    fireEvent.click(screen.getByRole("button", { name: "Open navigation menu" }));
    const dialog = screen.getByRole("dialog");
    expect(dialog).toBeInTheDocument();
    fireEvent.keyDown(dialog, { key: "Escape" });
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
  });

  it("shows a soft teal cursor glow on the right panel without affecting admin-login-heading", () => {
    render(<App />);
    const main = screen.getByRole("main");
    const heading = screen.getByRole("heading", { name: "Welcome to MediConnect" });
    expect(screen.getByTestId("auth-cursor-glow")).toBeInTheDocument();

    fireEvent.pointerMove(main, { clientX: 80, clientY: 120, pointerType: "mouse" });
    expect(main.style.getPropertyValue("--mc-spot-opacity")).toBe("1");

    // Moving onto the login card / heading softens spotlight to 0 so heading stays untouched
    fireEvent.pointerMove(heading, { clientX: 200, clientY: 220, pointerType: "mouse" });
    expect(main.style.getPropertyValue("--mc-spot-opacity")).toBe("0");

    fireEvent.pointerMove(main, { clientX: 60, clientY: 90, pointerType: "mouse" });
    expect(main.style.getPropertyValue("--mc-spot-opacity")).toBe("1");

    fireEvent.pointerLeave(main);
    expect(main.style.getPropertyValue("--mc-spot-opacity")).toBe("0");
  });

  it("denies SuperAdmin access to hospital-scoped /configuration route", async () => {
    msalAuthState.isAuthenticated = true;
    msalAuthState.accounts = [
      { homeAccountId: "sup-1", name: "Super Admin", username: "super@mediconnect.local" },
    ];
    apiMocks.getCurrentPrincipal.mockResolvedValue({
      user_id: 1,
      subject_id: "sup-001",
      identity_provider: "EntraID",
      roles: ["SuperAdmin"],
      email: "super@mediconnect.local",
      display_name: "Super Admin",
      account_status: "Active",
      mfa_verified: true,
    });
    window.history.pushState({}, "", "/configuration");

    render(<App />);
    expect(await screen.findByText("Hospital Administrator Access Required")).toBeInTheDocument();
  });

  it("prompts for explicit selection and isolates cache when HospitalAdmin switches between two hospitals", async () => {
    msalAuthState.isAuthenticated = true;
    msalAuthState.accounts = [
      { homeAccountId: "adm-multi", name: "Multi Admin", username: "multi@hospital.local" },
    ];
    apiMocks.getCurrentPrincipal.mockResolvedValue({
      user_id: 2,
      subject_id: "adm-multi-001",
      identity_provider: "EntraID",
      roles: ["HospitalAdmin"],
      email: "multi@hospital.local",
      display_name: "Multi Admin",
      account_status: "Active",
      mfa_verified: true,
      hospital_memberships: [
        {
          hospital_id: 1,
          hospital_code: "HOSP_A",
          hospital_name: "Hospital A",
          hospital_status: "Active",
          role: "HospitalAdmin",
          is_active: true,
        },
        {
          hospital_id: 2,
          hospital_code: "HOSP_B",
          hospital_name: "Hospital B",
          hospital_status: "Active",
          role: "HospitalAdmin",
          is_active: true,
        },
      ],
    });
    apiMocks.getAdminDashboard.mockImplementation(async () => {
      const hid = apiMocks.hospitalIdProvider?.();
      return {
        generated_at_utc: "2026-12-19T12:00:00Z",
        kpis: {
          total_doctors: hid === 2 ? 99 : 11,
          active_doctors: hid === 2 ? 88 : 10,
          total_departments: hid === 2 ? 8 : 3,
          total_specializations: 4,
          upcoming_appointments: 5,
          todays_appointments: 2,
        },
        doctors_by_department: [],
        appointment_trends: [],
        operational_overview: {
          pending_doctors: 1,
          active_departments: 3,
          active_specializations: 4,
          total_slots: 12,
          available_slots: 10,
          reserved_slots: 2,
          blocked_slots: 0,
          waiting_list_entries: 0,
        },
      };
    });

    render(<App />);
    const selector = await screen.findByLabelText("Active Hospital");
    expect(apiMocks.hospitalIdProvider?.()).toBeNull();

    fireEvent.change(selector, { target: { value: "1" } });
    await waitFor(() => expect(apiMocks.hospitalIdProvider?.()).toBe(1));
    expect(await screen.findByText("11")).toBeInTheDocument();

    fireEvent.change(await screen.findByLabelText("Active Hospital"), { target: { value: "2" } });
    await waitFor(() => expect(apiMocks.hospitalIdProvider?.()).toBe(2));
    expect(await screen.findByText("99")).toBeInTheDocument();
  });

  it("denies hospital-scoped route when HospitalAdmin has no active hospital memberships", async () => {
    msalAuthState.isAuthenticated = true;
    msalAuthState.accounts = [
      { homeAccountId: "adm-none", name: "No Hosp Admin", username: "none@hospital.local" },
    ];
    apiMocks.getCurrentPrincipal.mockResolvedValue({
      user_id: 3,
      subject_id: "adm-none-001",
      identity_provider: "EntraID",
      roles: ["HospitalAdmin"],
      email: "none@hospital.local",
      display_name: "No Hosp Admin",
      account_status: "Active",
      mfa_verified: true,
      hospital_memberships: [],
    });
    window.history.pushState({}, "", "/configuration");

    render(<App />);
    expect(await screen.findByText("No Active Hospital Membership")).toBeInTheDocument();
  });
});

