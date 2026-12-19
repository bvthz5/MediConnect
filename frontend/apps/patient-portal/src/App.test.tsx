import { ApiRequestError } from "@mediconnect/api-client";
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
  registerPatient: vi.fn(),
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
  registerPatientHospitalIdProvider: (provider: (() => number | null) | null) => {
    apiMocks.hospitalIdProvider = provider;
  },
  registerPatientUnauthorizedHandler: vi.fn(),
  patientApiClient: apiMocks,
}));

describe("Patient Portal App", () => {
  beforeEach(() => {
    msalAuthState.isAuthenticated = false;
    msalAuthState.inProgress = "none";
    msalAuthState.accounts = [];
    apiMocks.getCurrentPrincipal.mockReset();
    apiMocks.registerPatient.mockReset();
    window.history.pushState({}, "", "/");
  });

  it("renders Patient Portal shell, sign-in controls, and live API health status", async () => {
    render(<App />);
    expect(screen.getByText("Patient Portal")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Sign In" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Create Account" })).toBeInTheDocument();
    expect(await screen.findByText(/MediConnect API v0\.1\.0 Connected/i)).toBeInTheDocument();
  });

  it("blocks unauthenticated navigation on protected routes and allows authenticated patients", async () => {
    window.history.pushState({}, "", "/appointments");
    apiMocks.getCurrentPrincipal.mockResolvedValue({
      subject_id: "pat-001",
      identity_provider: "EntraExternalID",
      roles: ["Patient"],
      email: "pat-001@mediconnect.local",
      display_name: "Synthetic Patient",
      mfa_verified: false,
      patient_id: 201,
    });

    const { rerender } = render(<App />);
    expect(screen.getByText(/Sign-in Required \(Microsoft Entra External ID\)/i)).toBeInTheDocument();

    msalAuthState.isAuthenticated = true;
    msalAuthState.accounts = [{ name: "Synthetic Patient", username: "pat-001@mediconnect.local" }];
    rerender(<App />);

    expect(await screen.findByRole("button", { name: "Sign Out" })).toBeInTheDocument();
    expect(await screen.findByText("Appointments & Waiting List")).toBeInTheDocument();
  });

  it("shows onboarding form on 401 unprovisioned response and provisions patient on submit", async () => {
    msalAuthState.isAuthenticated = true;
    msalAuthState.accounts = [{ name: "Asha Nair", username: "asha@example.com" }];

    apiMocks.getCurrentPrincipal
      .mockRejectedValueOnce(
        new ApiRequestError({
          message: "User account is not provisioned.",
          statusCode: 401,
          errorCode: "authentication_failed",
          correlationId: "corr-1",
        }),
      )
      .mockResolvedValueOnce({
        user_id: 10,
        subject_id: "pat-new-001",
        identity_provider: "EntraExternalID",
        roles: ["Patient"],
        email: "asha@example.com",
        display_name: "Asha Nair",
        account_status: "Active",
        mfa_verified: false,
        patient_id: 501,
      });

    apiMocks.registerPatient.mockResolvedValue({
      user_id: 10,
      patient_id: 501,
      subject_id: "pat-new-001",
      identity_provider: "EntraExternalID",
      email: "asha@example.com",
      display_name: "Asha Nair",
      account_status: "Active",
      roles: ["Patient"],
      already_registered: false,
    });

    render(<App />);

    expect(
      await screen.findByText(/Complete Your MediConnect Patient Profile/i),
    ).toBeInTheDocument();

    fireEvent.change(screen.getByLabelText(/First name/i), { target: { value: "Asha" } });
    fireEvent.change(screen.getByLabelText(/Last name/i), { target: { value: "Nair" } });
    fireEvent.click(screen.getByLabelText(/I acknowledge the MediConnect Privacy Notice/i));
    fireEvent.click(screen.getByRole("button", { name: /Complete Registration/i }));

    await waitFor(() => {
      expect(apiMocks.registerPatient).toHaveBeenCalledWith({
        first_name: "Asha",
        last_name: "Nair",
        privacy_notice_accepted: true,
        sms_reminders_consent: false,
        email_reminders_consent: false,
      });
    });

    expect(await screen.findByText(/Patient Identity Provisioned \(Asha Nair\)/i)).toBeInTheDocument();
  });

  it("rejects non-Patient roles and inactive Patient accounts in PatientRouteGuard", async () => {
    msalAuthState.isAuthenticated = true;
    msalAuthState.accounts = [{ name: "Staff User", username: "staff@hospital.local" }];
    window.history.pushState({}, "", "/appointments");

    apiMocks.getCurrentPrincipal.mockResolvedValueOnce({
      subject_id: "doc-001",
      identity_provider: "EntraID",
      roles: ["Doctor"],
      email: "doc@hospital.local",
      display_name: "Dr. Staff",
      account_status: "Active",
      mfa_verified: true,
    });
    const { unmount } = render(<App />);
    expect(await screen.findByText("Patient Access Required")).toBeInTheDocument();
    unmount();

    apiMocks.getCurrentPrincipal.mockResolvedValueOnce({
      subject_id: "pat-disabled",
      identity_provider: "EntraExternalID",
      roles: ["Patient"],
      email: "pat@mediconnect.local",
      display_name: "Disabled Patient",
      account_status: "Disabled",
      mfa_verified: false,
      patient_id: 99,
    });
    render(<App />);
    expect(await screen.findByText("Patient Account Inactive")).toBeInTheDocument();
  });

  it("switches patient hospital context cleanly without blocking global self-service overview", async () => {
    msalAuthState.isAuthenticated = true;
    msalAuthState.accounts = [{ name: "Multi Patient", username: "multi-pat@mediconnect.local" }];
    window.history.pushState({}, "", "/");
    apiMocks.getCurrentPrincipal.mockResolvedValue({
      user_id: 25,
      patient_id: 300,
      subject_id: "pat-multi",
      identity_provider: "EntraExternalID",
      roles: ["Patient"],
      email: "multi-pat@mediconnect.local",
      display_name: "Multi Patient",
      account_status: "Active",
      mfa_verified: false,
      hospital_memberships: [
        {
          hospital_id: 1,
          hospital_code: "HOSP_A",
          hospital_name: "Hospital A",
          hospital_status: "Active",
          role: "Patient",
          is_active: true,
        },
        {
          hospital_id: 2,
          hospital_code: "HOSP_B",
          hospital_name: "Hospital B",
          hospital_status: "Active",
          role: "Patient",
          is_active: true,
        },
      ],
    });

    render(<App />);
    expect(await screen.findByText(/Patient Identity Provisioned \(Multi Patient\)/i)).toBeInTheDocument();
    const selector = await screen.findByLabelText("Active Hospital");
    expect(apiMocks.hospitalIdProvider?.()).toBeNull();

    fireEvent.change(selector, { target: { value: "1" } });
    await waitFor(() => expect(apiMocks.hospitalIdProvider?.()).toBe(1));

    fireEvent.change(selector, { target: { value: "2" } });
    await waitFor(() => expect(apiMocks.hospitalIdProvider?.()).toBe(2));
  });
});
