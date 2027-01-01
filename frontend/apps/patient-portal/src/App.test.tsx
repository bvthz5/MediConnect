import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import App from "./App";

const msalAuthState = vi.hoisted(() => ({
  isAuthenticated: false,
  inProgress: "none",
  accounts: [] as Array<{ name?: string; username: string }>,
  loginRedirect: vi.fn().mockResolvedValue(undefined),
  logoutRedirect: vi.fn().mockResolvedValue(undefined),
}));

const apiMocks = vi.hoisted(() => ({
  getCurrentPrincipal: vi.fn(),
  getMyPatientProfile: vi.fn(),
  getPatientDashboard: vi.fn(),
  getPatientNotifications: vi.fn().mockResolvedValue({ unread_count: 0, items: [] }),
  getPatientGoogleConfig: vi.fn().mockResolvedValue({ enabled: true }),
  registerPatientLocal: vi.fn(),
  loginPatientWithPassword: vi.fn(),
  verifyPatientEmail: vi.fn(),
  requestPatientPasswordReset: vi.fn(),
  resetPatientPassword: vi.fn(),
  logoutSession: vi.fn().mockResolvedValue({ status: "signed_out", revoked: true }),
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
  getStoredPatientLocalToken: () => window.sessionStorage.getItem("mediconnect.patient.local_token"),
  setStoredPatientLocalToken: (token: string | null) => {
    if (token) {
      window.sessionStorage.setItem("mediconnect.patient.local_token", token);
    } else {
      window.sessionStorage.removeItem("mediconnect.patient.local_token");
    }
  },
  getEffectivePatientAccessToken: async () =>
    window.sessionStorage.getItem("mediconnect.patient.local_token"),
  registerPatientHospitalIdProvider: (provider: (() => number | null) | null) => {
    apiMocks.hospitalIdProvider = provider;
  },
  registerPatientUnauthorizedHandler: vi.fn(),
  patientApiClient: apiMocks,
}));

describe("Patient Portal App", () => {
  beforeEach(() => {
    window.sessionStorage.clear();
    msalAuthState.isAuthenticated = false;
    msalAuthState.inProgress = "none";
    msalAuthState.accounts = [];
    apiMocks.getCurrentPrincipal.mockReset();
    apiMocks.getMyPatientProfile.mockReset();
    apiMocks.getPatientDashboard.mockReset();
    apiMocks.registerPatientLocal.mockReset();
    apiMocks.loginPatientWithPassword.mockReset();
    window.history.pushState({}, "", "/");
  });

  it("renders patient-first public landing page with Sign in and Create account links and no ERP jargon", () => {
    render(<App />);
    expect(screen.getByRole("heading", { name: /Your health, connected\./i })).toBeInTheDocument();
    expect(screen.getAllByRole("link", { name: /Sign in/i })[0]).toHaveAttribute("href", "/login");
    expect(screen.getAllByRole("link", { name: /Create account/i })[0]).toHaveAttribute(
      "href",
      "/register",
    );
    expect(screen.queryByText(/Smart ERP/i)).not.toBeInTheDocument();
    expect(screen.queryByText(/Argon2id/i)).not.toBeInTheDocument();
    expect(screen.queryByText(/Consent Shield/i)).not.toBeInTheDocument();
    expect(screen.getByRole("note", { name: /Medical emergency notice/i })).toBeInTheDocument();
  });

  it("supports accessible FAQ accordion and mobile menu on the landing page", () => {
    render(<App />);

    const googleFaq = screen.getByRole("button", {
      name: /How does Continue with Google work for patients\?/i,
    });
    expect(googleFaq).toHaveAttribute("aria-expanded", "false");
    fireEvent.click(googleFaq);
    expect(googleFaq).toHaveAttribute("aria-expanded", "true");

    const menuButton = screen.getByRole("button", { name: /Open navigation menu/i });
    fireEvent.click(menuButton);
    expect(menuButton).toHaveAttribute("aria-expanded", "true");
    fireEvent.keyDown(window, { key: "Escape" });
    expect(menuButton).toHaveAttribute("aria-expanded", "false");
  });

  it("renders Help, Privacy, and Terms public pages", () => {
    window.history.pushState({}, "", "/help");
    const { unmount } = render(<App />);
    expect(screen.getByRole("heading", { name: /How can we help you\?/i })).toBeInTheDocument();
    unmount();

    window.history.pushState({}, "", "/privacy");
    const privacyView = render(<App />);
    expect(
      screen.getByRole("heading", { name: /MediConnect Patient Privacy Policy/i }),
    ).toBeInTheDocument();
    privacyView.unmount();

    window.history.pushState({}, "", "/terms");
    render(<App />);
    expect(
      screen.getByRole("heading", { name: /MediConnect Patient Portal Terms of Use/i }),
    ).toBeInTheDocument();
  });

  it("validates and submits registration form on /register", async () => {
    window.history.pushState({}, "", "/register");
    apiMocks.registerPatientLocal.mockResolvedValue({
      message: "If registration is accepted, please check your email for verification instructions.",
      next_step: "email_verification",
    });

    render(<App />);
    fireEvent.change(screen.getByLabelText("First name"), { target: { value: "Asha" } });
    fireEvent.change(screen.getByLabelText("Last name"), { target: { value: "Nair" } });
    fireEvent.change(screen.getByLabelText("Email address"), {
      target: { value: "asha@example.com" },
    });
    fireEvent.change(screen.getByLabelText("Password"), {
      target: { value: "StrongPassword!2026" },
    });
    fireEvent.change(screen.getByLabelText("Confirm password"), {
      target: { value: "StrongPassword!2026" },
    });
    fireEvent.click(screen.getByRole("checkbox"));
    fireEvent.click(screen.getByRole("button", { name: /Create account/i }));

    expect(await screen.findByText("Check your email")).toBeInTheDocument();
    expect(apiMocks.registerPatientLocal).toHaveBeenCalledTimes(1);
  });

  it("redirects unauthenticated user from protected /dashboard to /login", async () => {
    window.history.pushState({}, "", "/dashboard");
    render(<App />);
    expect(await screen.findByRole("heading", { name: "Welcome back" })).toBeInTheDocument();
    expect(await screen.findByRole("button", { name: "Continue with Google" })).toBeInTheDocument();
  });

  it("renders calm personalized dashboard for authenticated patient with completed onboarding", async () => {
    window.sessionStorage.setItem("mediconnect.patient.local_token", "fake-jwt-token");
    window.history.pushState({}, "", "/dashboard");

    apiMocks.getCurrentPrincipal.mockResolvedValue({
      user_id: 10,
      subject_id: "local-user:10",
      identity_provider: "EntraExternalID",
      roles: ["Patient"],
      email: "asha@example.com",
      display_name: "Asha Nair",
      account_status: "Active",
      mfa_verified: false,
      patient_id: 201,
      hospital_memberships: [],
    });
    apiMocks.getMyPatientProfile.mockResolvedValue({
      patient_id: 201,
      user_id: 10,
      first_name: "Asha",
      last_name: "Nair",
      date_of_birth: "1994-08-15",
      phone: "+91 98765 43210",
      onboarding_completed: true,
      profile_completion: 100,
      is_active: true,
      created_at: "2026-12-30T08:00:00Z",
      updated_at: "2026-12-30T08:00:00Z",
    });
    apiMocks.getPatientDashboard.mockResolvedValue({
      patient: {
        patient_id: 201,
        display_name: "Asha Nair",
        first_name: "Asha",
        last_name: "Nair",
        email: "asha@example.com",
        email_verified: true,
        onboarding_completed: true,
        profile_completion: 100,
      },
      statistics: {
        upcoming_appointments: 0,
        total_appointments: 0,
        prescriptions: 0,
        medical_records: 0,
      },
      next_appointment: null,
      unread_notifications_count: 0,
      recent_notifications: [],
    });

    render(<App />);
    await waitFor(() => {
      expect(screen.getByText(/Good (morning|afternoon|evening), Asha\./i)).toBeInTheDocument();
    });
    expect(screen.getByText("Your next appointment")).toBeInTheDocument();
    expect(screen.getByText("No upcoming appointments")).toBeInTheDocument();
    expect(screen.queryByText("Complete your patient profile")).not.toBeInTheDocument();
  });

  it("blocks Doctor role from accessing Patient Portal protected routes", async () => {
    window.sessionStorage.setItem("mediconnect.patient.local_token", "doctor-token");
    window.history.pushState({}, "", "/dashboard");
    apiMocks.getCurrentPrincipal.mockResolvedValue({
      user_id: 50,
      subject_id: "doc-001",
      identity_provider: "EntraID",
      roles: ["Doctor"],
      email: "doc@hospital.org",
      display_name: "Dr. Rao",
      account_status: "Active",
      mfa_verified: true,
      doctor_id: 5,
      hospital_memberships: [],
    });

    render(<App />);
    expect(await screen.findByText("Patient Access Required")).toBeInTheDocument();
  });

  it("shows friendly cancellation feedback when Google OAuth returns access_denied", async () => {
    window.history.pushState({}, "", "/auth/google/callback?error=access_denied");
    render(<App />);
    expect(await screen.findByText(/You cancelled Google sign-in/i)).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /Back to sign in/i })).toHaveAttribute("href", "/login");
  });

  it("validates login email client-side and surfaces backend error alerts safely", async () => {
    window.history.pushState({}, "", "/login");
    apiMocks.loginPatientWithPassword.mockRejectedValue(new Error("Invalid email or password."));

    render(<App />);
    const emailInput = screen.getByLabelText(/Email address/i);
    const passwordInput = screen.getByLabelText(/^Password$/i);
    const submitBtn = screen.getByRole("button", { name: /^Sign in$/i });

    fireEvent.change(emailInput, { target: { value: "invalid-email" } });
    fireEvent.change(passwordInput, { target: { value: "SomePassword123!" } });
    fireEvent.click(submitBtn);
    expect(await screen.findByRole("alert")).toHaveTextContent(/valid email address/i);
    expect(apiMocks.loginPatientWithPassword).not.toHaveBeenCalled();

    fireEvent.change(emailInput, { target: { value: "patient@example.com" } });
    fireEvent.click(submitBtn);
    expect(await screen.findByRole("alert")).toHaveTextContent("Invalid email or password.");
  });
});
