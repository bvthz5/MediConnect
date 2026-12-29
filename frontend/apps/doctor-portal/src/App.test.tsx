import { ApiRequestError } from "@mediconnect/api-client";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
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

const localTokenState = vi.hoisted(() => ({
  token: null as string | null,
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
  logoutSession: vi.fn().mockResolvedValue({ status: "signed_out", revoked: true }),
  doctorLoginWithPassword: vi.fn(),
  getDoctorActivationStatus: vi.fn(),
  activateDoctorAccount: vi.fn(),
  changeDoctorPassword: vi.fn(),
  forgotDoctorPassword: vi.fn(),
  resetDoctorPassword: vi.fn(),
  linkDoctorLocalPassword: vi.fn(),
  getDoctorGoogleConfig: vi.fn().mockResolvedValue({ enabled: false }),
  getDoctorGoogleAuthorizeUrl: vi.fn(),
  completeDoctorGoogleCallback: vi.fn(),
  getDoctorMfaStatus: vi.fn().mockResolvedValue({
    mfa_state: "NOT_REQUIRED",
    mfa_verified: false,
    totp_enrolled: false,
    recovery_codes_remaining: 0,
  }),
  enrollDoctorMfa: vi.fn(),
  verifyDoctorMfa: vi.fn(),
  verifyDoctorMfaRecovery: vi.fn(),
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
  DOCTOR_LOCAL_TOKEN_STORAGE_KEY: "mediconnect.doctor.local_token",
  getStoredDoctorLocalToken: () => localTokenState.token,
  setStoredDoctorLocalToken: (token: string | null) => {
    localTokenState.token = token;
  },
  getEffectiveDoctorAccessToken: async () =>
    localTokenState.token ??
    (await msalAuthState.acquireTokenSilent().then((r: { accessToken: string }) => r.accessToken)),
  registerDoctorHospitalIdProvider: vi.fn(),
  registerDoctorUnauthorizedHandler: vi.fn(),
  doctorApiClient: apiMocks,
}));

describe("Doctor Portal Dual Auth, Activation, Password Reset & UI Redesign", () => {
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
    localTokenState.token = null;
    apiMocks.getCurrentPrincipal.mockReset();
    apiMocks.doctorLoginWithPassword.mockReset();
    apiMocks.getDoctorActivationStatus.mockReset();
    apiMocks.activateDoctorAccount.mockReset();
    apiMocks.changeDoctorPassword.mockReset();
    apiMocks.forgotDoctorPassword.mockReset();
    apiMocks.resetDoctorPassword.mockReset();
    window.localStorage.clear();
    window.history.pushState({}, "", "/");
  });

  it("renders redesigned Doctor Login screen with email/password primary form, OR divider, and Entra SSO", () => {
    render(<App />);

    expect(screen.getByText("Care Beyond Boundaries.")).toBeInTheDocument();
    expect(
      screen.getByRole("img", { name: /MediConnect Clinical Care Environment/ }),
    ).toBeInTheDocument();
    expect(screen.getByText("Intelligent Patient Management")).toBeInTheDocument();
    expect(screen.getByText("Seamless Appointment Coordination")).toBeInTheDocument();
    expect(screen.getByText("Secure Healthcare Collaboration")).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "Welcome Back, Doctor" })).toBeInTheDocument();
    expect(screen.getByText("Sign in to access your clinical workspace.")).toBeInTheDocument();
    expect(screen.queryByText("Clinician Sign In")).not.toBeInTheDocument();
    expect(screen.getByRole("separator", { name: "OR" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Sign In to Your Workspace/i })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Sign in with Microsoft Entra ID/i })).toBeInTheDocument();
  });

  it("toggles password visibility and submits email/password credentials", async () => {
    apiMocks.doctorLoginWithPassword.mockResolvedValue({
      access_token: "local-jwt-123",
      token_type: "bearer",
      expires_in: 28800,
      must_change_password: false,
      user_id: 42,
      email: "dr.smith@hospital.org",
      display_name: "Dr. Smith",
      auth_method: "local_password",
    });
    apiMocks.getCurrentPrincipal.mockResolvedValue({
      user_id: 42,
      subject_id: "local-user:42",
      identity_provider: "EntraID",
      roles: ["Doctor"],
      email: "dr.smith@hospital.org",
      display_name: "Dr. Smith",
      account_status: "Active",
      mfa_verified: false,
      auth_method: "local_password",
      must_change_password: false,
      doctor_id: 7,
      hospital_memberships: [
        {
          hospital_id: 1,
          hospital_code: "HOSP-A",
          hospital_name: "Apollo Medical Centre",
          hospital_status: "Active",
          role: "Doctor",
          is_active: true,
        },
      ],
    });

    render(<App />);

    const emailInput = screen.getByLabelText("Clinical Email");
    const pwInput = screen.getByLabelText("Password");
    const toggleBtn = screen.getByRole("button", { name: "Show password" });

    expect(pwInput).toHaveAttribute("type", "password");
    fireEvent.click(toggleBtn);
    expect(pwInput).toHaveAttribute("type", "text");
    expect(screen.getByRole("button", { name: "Hide password" })).toHaveAttribute(
      "aria-pressed",
      "true",
    );

    fireEvent.change(emailInput, { target: { value: "dr.smith@hospital.org" } });
    fireEvent.change(pwInput, { target: { value: "Clinician#Pass2026!" } });
    fireEvent.click(screen.getByLabelText("Remember email"));
    fireEvent.click(screen.getByRole("button", { name: /Sign In to Your Workspace/i }));

    await waitFor(() => {
      expect(apiMocks.doctorLoginWithPassword).toHaveBeenCalledWith({
        email: "dr.smith@hospital.org",
        password: "Clinician#Pass2026!",
      });
    });
    expect(window.localStorage.getItem("mediconnect.doctor.login_hint")).toBe(
      "dr.smith@hospital.org",
    );
  });

  it("triggers Microsoft Entra ID redirect with optional loginHint when Entra button is clicked", async () => {
    render(<App />);
    const emailInput = screen.getByLabelText("Clinical Email");
    fireEvent.change(emailInput, { target: { value: "dr.entra@hospital.org" } });
    fireEvent.click(screen.getByRole("button", { name: /Sign in with Microsoft Entra ID/i }));

    expect(msalAuthState.loginRedirect).toHaveBeenCalledWith(
      expect.objectContaining({ loginHint: "dr.entra@hospital.org" }),
    );
  });

  it("displays clear error banner when email/password login fails", async () => {
    apiMocks.doctorLoginWithPassword.mockRejectedValue(
      new ApiRequestError({
        message: "Invalid email or password.",
        statusCode: 401,
        errorCode: "authentication_failed",
        correlationId: null,
      }),
    );

    render(<App />);
    fireEvent.change(screen.getByLabelText("Clinical Email"), {
      target: { value: "dr.smith@hospital.org" },
    });
    fireEvent.change(screen.getByLabelText("Password"), {
      target: { value: "WrongPass123!" },
    });
    fireEvent.click(screen.getByRole("button", { name: /Sign In to Your Workspace/i }));

    expect(await screen.findByRole("alert")).toHaveTextContent("Invalid email or password.");
  });

  it("renders Doctor Activation page and handles valid & expired tokens", async () => {
    apiMocks.getDoctorActivationStatus.mockResolvedValue({
      status: "valid",
      email_masked: "dr***@hospital.org",
      hospital_name: "Apollo Medical Centre",
      doctor_name: "Dr. Meera Krishnan",
      expires_at: "2026-12-30T00:00:00Z",
      detail: "Invitation is valid.",
    });
    apiMocks.activateDoctorAccount.mockResolvedValue({
      status: "activated",
      email: "dr.meera@hospital.org",
      hospital_name: "Apollo Medical Centre",
      message: "Activated!",
    });

    window.history.pushState({}, "", "/auth/activate?token=valid-token-1234567890");
    render(<App />);

    expect(await screen.findByRole("heading", { name: "Activate Your Account" })).toBeInTheDocument();
    expect(screen.getByText("Apollo Medical Centre")).toBeInTheDocument();

    fireEvent.change(screen.getByLabelText("New Password"), {
      target: { value: "Clinician#Pass2026!" },
    });
    fireEvent.change(screen.getByLabelText("Confirm Password"), {
      target: { value: "Clinician#Pass2026!" },
    });
    fireEvent.click(screen.getByRole("button", { name: /Activate Account & Set Password/i }));

    await waitFor(() => {
      expect(apiMocks.activateDoctorAccount).toHaveBeenCalledWith({
        token: "valid-token-1234567890",
        password: "Clinician#Pass2026!",
        confirm_password: "Clinician#Pass2026!",
      });
    });
  });

  it("enforces first-login password change redirect when must_change_password is true", async () => {
    localTokenState.token = "temp-jwt-token";
    apiMocks.getCurrentPrincipal.mockResolvedValue({
      user_id: 42,
      subject_id: "local-user:42",
      identity_provider: "EntraID",
      roles: ["Doctor"],
      email: "dr.smith@hospital.org",
      display_name: "Dr. Smith",
      account_status: "Active",
      mfa_verified: false,
      auth_method: "local_password",
      must_change_password: true,
      doctor_id: 7,
      hospital_memberships: [],
    });

    render(<App />);
    expect(await screen.findByRole("heading", { name: "Update Your Password" })).toBeInTheDocument();
  });

  it("renders Forgot Password and Reset Password flows", async () => {
    apiMocks.forgotDoctorPassword.mockResolvedValue({
      status: "accepted",
      message: "If an active Doctor Portal account exists, a reset link has been sent.",
    });

    window.history.pushState({}, "", "/auth/forgot-password");
    render(<App />);

    expect(screen.getByRole("heading", { name: "Reset Your Password" })).toBeInTheDocument();
    fireEvent.change(screen.getByLabelText("Clinical Email"), {
      target: { value: "dr.smith@hospital.org" },
    });
    fireEvent.click(screen.getByRole("button", { name: /Send Reset Link/i }));

    expect(await screen.findByRole("status")).toHaveTextContent(/reset link has been sent/i);
  });

  it("deduplicates duplicate Dr. prefix returned by DoctorAuthContext identity response", async () => {
    localTokenState.token = "valid-doctor-jwt";
    apiMocks.getCurrentPrincipal.mockResolvedValue({
      user_id: 47,
      subject_id: "local-user:47",
      identity_provider: "EntraID",
      roles: ["Doctor"],
      email: "justinglory350@gmail.com",
      display_name: "Dr. Dr. Emerin John",
      account_status: "Active",
      mfa_verified: true,
      mfa_required: true,
      auth_method: "local_password",
      must_change_password: false,
      doctor_id: 2,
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

    render(<App />);

    expect(
      await screen.findByRole("heading", { level: 2, name: "Welcome, Dr. Emerin John" }),
    ).toBeInTheDocument();
    expect(screen.getAllByText("Dr. Emerin John")).toHaveLength(2);
    expect(screen.queryByText(/Dr\.\s+Dr\./i)).not.toBeInTheDocument();
  });
});
