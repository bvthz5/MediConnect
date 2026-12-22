import { ApiRequestError } from "@mediconnect/api-client";
import { fireEvent, render, screen } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import App from "./App";

const msalAuthState = vi.hoisted(() => ({
  isAuthenticated: false,
  inProgress: "none",
  accounts: [] as Array<{ name?: string; username: string; homeAccountId?: string }>,
  loginRedirect: vi.fn().mockResolvedValue(undefined),
  logoutRedirect: vi.fn().mockResolvedValue(undefined),
  acquireTokenSilent: vi.fn().mockResolvedValue({ accessToken: "mock-doctor-token" }),
}));

const apiMocks = vi.hoisted(() => ({
  getApiHealth: vi.fn().mockResolvedValue({
    status: "ok",
    service: "MediConnect API",
    version: "0.1.0",
    environment: "local",
    api_version: "v1",
    timestamp_utc: "2026-12-15T00:00:00Z",
    registered_modules: [],
  }),
  getCurrentPrincipal: vi.fn(),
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

vi.mock("./auth/msalConfig", () => ({
  msalInstance: {},
  doctorLoginRequest: { scopes: ["openid", "profile", "api://test/access_as_user"] },
  initializeMsal: vi.fn().mockResolvedValue({}),
  acquireDoctorApiAccessToken: () =>
    msalAuthState.acquireTokenSilent().then((r: { accessToken: string }) => r.accessToken),
}));

vi.mock("./lib/api", () => ({
  registerDoctorHospitalIdProvider: vi.fn(),
  registerDoctorUnauthorizedHandler: vi.fn(),
  doctorApiClient: apiMocks,
}));

describe("Doctor Portal App & Doctor Login Experience", () => {
  beforeEach(() => {
    if (!window.localStorage || typeof window.localStorage.clear !== "function") {
      const store = new Map<string, string>();
      Object.defineProperty(window, "localStorage", {
        configurable: true,
        value: {
          getItem: (k: string) => store.get(k) ?? null,
          setItem: (k: string, v: string) => store.set(k, String(v)),
          removeItem: (k: string) => store.delete(k),
          clear: () => store.clear(),
        },
      });
    }
    msalAuthState.isAuthenticated = false;
    msalAuthState.inProgress = "none";
    msalAuthState.accounts = [];
    msalAuthState.loginRedirect.mockClear();
    msalAuthState.logoutRedirect.mockClear();
    msalAuthState.acquireTokenSilent.mockResolvedValue({ accessToken: "mock-doctor-token" });
    apiMocks.getCurrentPrincipal.mockReset();
    window.localStorage.clear();
    window.history.pushState({}, "", "/");
  });

  it("renders the premium split-screen DoctorLoginPage when unauthenticated and passes loginHint on submit", async () => {
    render(<App />);

    expect(screen.getByText("Care Beyond Boundaries.")).toBeInTheDocument();
    expect(screen.getByText("Intelligent Patient Management")).toBeInTheDocument();
    expect(screen.getByText("Seamless Appointment Coordination")).toBeInTheDocument();
    expect(screen.getByText("Secure Healthcare Collaboration")).toBeInTheDocument();
    expect(
      screen.getAllByText("Empowering healthcare professionals through connected care.").length,
    ).toBeGreaterThanOrEqual(1);
    expect(screen.getByRole("heading", { name: "Welcome Back, Doctor" })).toBeInTheDocument();

    const emailInput = screen.getByLabelText("Workforce Email Address");
    fireEvent.change(emailInput, { target: { value: "dr.smith@hospital.org" } });
    fireEvent.click(screen.getByLabelText("Remember my email"));
    fireEvent.click(screen.getByRole("button", { name: /Sign In to Your Workspace/i }));

    expect(msalAuthState.loginRedirect).toHaveBeenCalledTimes(1);
    expect(msalAuthState.loginRedirect).toHaveBeenCalledWith(
      expect.objectContaining({ loginHint: "dr.smith@hospital.org" }),
    );
    expect(window.localStorage.getItem("mediconnect.doctor.login_hint")).toBe(
      "dr.smith@hospital.org",
    );
  });

  it("validates invalid email format before triggering Entra redirect", async () => {
    render(<App />);
    const emailInput = screen.getByLabelText("Workforce Email Address");
    fireEvent.change(emailInput, { target: { value: "not-an-email" } });
    fireEvent.click(screen.getByRole("button", { name: /Sign In to Your Workspace/i }));

    expect(await screen.findByRole("alert")).toHaveTextContent(/valid hospital email address/i);
    expect(msalAuthState.loginRedirect).not.toHaveBeenCalled();
  });

  it("toggles Forgot password help with Microsoft Account Recovery link", () => {
    render(<App />);
    const forgotBtn = screen.getByRole("button", { name: "Forgot password?" });
    expect(forgotBtn).toHaveAttribute("aria-expanded", "false");
    fireEvent.click(forgotBtn);
    expect(forgotBtn).toHaveAttribute("aria-expanded", "true");
    expect(screen.getByRole("link", { name: /Microsoft Account Recovery/i })).toHaveAttribute(
      "href",
      "https://passwordreset.microsoftonline.com/",
    );
  });

  it("authorizes active Doctor with MFA and redirects /login to Dashboard, and supports Sign Out", async () => {
    window.history.pushState({}, "", "/login");
    apiMocks.getCurrentPrincipal.mockResolvedValue({
      subject_id: "doc-001",
      identity_provider: "EntraID",
      roles: ["Doctor"],
      email: "doc-001@hospital.local",
      display_name: "Dr. Synthetic",
      account_status: "Active",
      mfa_verified: true,
      hospital_memberships: [
        {
          hospital_id: 1,
          hospital_code: "HOSP_A",
          hospital_name: "Hospital A",
          hospital_status: "Active",
          role: "Doctor",
          is_active: true,
        },
      ],
    });

    const { rerender } = render(<App />);
    expect(screen.getByRole("heading", { name: "Welcome Back, Doctor" })).toBeInTheDocument();

    msalAuthState.isAuthenticated = true;
    msalAuthState.accounts = [
      { name: "Dr. Synthetic", username: "doc-001@hospital.local", homeAccountId: "doc-001" },
    ];
    rerender(<App />);

    expect(await screen.findByText("Doctor Portal")).toBeInTheDocument();
    expect(window.location.pathname).toBe("/");
    fireEvent.click(screen.getByRole("button", { name: "Sign Out" }));
    expect(msalAuthState.logoutRedirect).toHaveBeenCalledTimes(1);
  });

  it("blocks HospitalAdmin, SuperAdmin, Patient, Admin, and unverified MFA accounts", async () => {
    msalAuthState.isAuthenticated = true;
    msalAuthState.accounts = [
      { name: "Staff User", username: "staff@hospital.local", homeAccountId: "staff-1" },
    ];
    window.history.pushState({}, "", "/schedule");

    for (const nonDoctorRole of ["HospitalAdmin", "SuperAdmin", "Patient", "Admin"]) {
      apiMocks.getCurrentPrincipal.mockResolvedValueOnce({
        subject_id: "non-doc",
        identity_provider: "EntraID",
        roles: [nonDoctorRole as never],
        email: "staff@hospital.local",
        display_name: "Staff User",
        account_status: "Active",
        mfa_verified: true,
      });
      const { unmount } = render(<App />);
      expect(await screen.findByText("Doctor Role Required")).toBeInTheDocument();
      expect(screen.getByRole("button", { name: /Sign Out & Switch Account/i })).toBeInTheDocument();
      unmount();
    }

    apiMocks.getCurrentPrincipal.mockResolvedValueOnce({
      subject_id: "doc-no-mfa",
      identity_provider: "EntraID",
      roles: ["Doctor"],
      email: "doc@hospital.local",
      display_name: "Dr. No MFA",
      account_status: "Active",
      mfa_verified: false,
    });
    render(<App />);
    expect(
      await screen.findByText("Multi-Factor Authentication (MFA) Required"),
    ).toBeInTheDocument();
  });

  it("handles unprovisioned (invitation pending), inactive account, and backend unavailable errors", async () => {
    msalAuthState.isAuthenticated = true;
    msalAuthState.accounts = [
      { name: "Pending Doc", username: "pending@hospital.local", homeAccountId: "pending-1" },
    ];

    apiMocks.getCurrentPrincipal.mockRejectedValueOnce(
      new ApiRequestError({
        message: "No MediConnect user account is provisioned yet.",
        statusCode: 403,
        errorCode: "ACCOUNT_NOT_PROVISIONED",
        correlationId: null,
      }),
    );
    const { unmount } = render(<App />);
    expect(await screen.findByText("Doctor Account Pending Activation")).toBeInTheDocument();
    unmount();

    apiMocks.getCurrentPrincipal.mockResolvedValueOnce({
      subject_id: "doc-inactive",
      identity_provider: "EntraID",
      roles: ["Doctor"],
      email: "inactive@hospital.local",
      display_name: "Dr. Inactive",
      account_status: "Inactive",
      mfa_verified: true,
    });
    const { unmount: unmount2 } = render(<App />);
    expect(await screen.findByText("Doctor Account Deactivated or Pending")).toBeInTheDocument();
    unmount2();

    apiMocks.getCurrentPrincipal.mockRejectedValueOnce(
      new ApiRequestError({
        message: "Service Unavailable",
        statusCode: 503,
        errorCode: "SERVICE_UNAVAILABLE",
        correlationId: null,
      }),
    );
    render(<App />);
    expect(await screen.findByText("Authentication Service Unavailable")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Retry Verification" })).toBeInTheDocument();
  });

  it("requires active hospital membership on hospital-scoped doctor routes", async () => {
    msalAuthState.isAuthenticated = true;
    msalAuthState.accounts = [
      { name: "Dr. No Hosp", username: "doc@hospital.local", homeAccountId: "doc-no-hosp" },
    ];
    window.history.pushState({}, "", "/schedule");
    apiMocks.getCurrentPrincipal.mockResolvedValue({
      subject_id: "doc-no-hosp",
      identity_provider: "EntraID",
      roles: ["Doctor"],
      email: "doc@hospital.local",
      display_name: "Dr. No Hosp",
      account_status: "Active",
      mfa_verified: true,
      hospital_memberships: [],
    });

    render(<App />);
    expect(await screen.findByText("No Active Hospital Membership")).toBeInTheDocument();
  });
});
