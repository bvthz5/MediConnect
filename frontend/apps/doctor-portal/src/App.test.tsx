import { fireEvent, render, screen } from "@testing-library/react";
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
  registerDoctorHospitalIdProvider: vi.fn(),
  registerDoctorUnauthorizedHandler: vi.fn(),
  doctorApiClient: apiMocks,
}));

describe("Doctor Portal App", () => {
  beforeEach(() => {
    msalAuthState.isAuthenticated = false;
    msalAuthState.inProgress = "none";
    msalAuthState.accounts = [];
    msalAuthState.loginRedirect.mockClear();
    msalAuthState.logoutRedirect.mockClear();
    apiMocks.getCurrentPrincipal.mockReset();
    window.history.pushState({}, "", "/");
  });

  it("protects root / with DoctorRouteGuard when unauthenticated and triggers loginRedirect", async () => {
    render(<App />);
    expect(screen.getByText("Doctor Portal")).toBeInTheDocument();
    expect(screen.getByText(/Staff Sign-in & MFA Required/i)).toBeInTheDocument();
    const signInBtn = screen.getByRole("button", { name: "Sign In" });
    fireEvent.click(signInBtn);
    expect(msalAuthState.loginRedirect).toHaveBeenCalledTimes(1);
  });

  it("enforces DoctorRouteGuard UX and triggers logoutRedirect on Sign Out", async () => {
    window.history.pushState({}, "", "/schedule");
    apiMocks.getCurrentPrincipal.mockResolvedValue({
      subject_id: "doc-001",
      identity_provider: "EntraID",
      roles: ["Doctor"],
      email: "doc-001@hospital.local",
      display_name: "Dr. Synthetic",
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
    expect(screen.getByText(/Staff Sign-in & MFA Required/i)).toBeInTheDocument();

    msalAuthState.isAuthenticated = true;
    msalAuthState.accounts = [{ name: "Dr. Synthetic", username: "doc-001@hospital.local" }];
    rerender(<App />);

    expect(await screen.findByText("Daily Schedule & Availability")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Sign Out" }));
    expect(msalAuthState.logoutRedirect).toHaveBeenCalledTimes(1);
  });

  it("rejects HospitalAdmin, SuperAdmin, Patient, and unverified MFA accounts in DoctorRouteGuard", async () => {
    msalAuthState.isAuthenticated = true;
    msalAuthState.accounts = [{ name: "Staff User", username: "staff@hospital.local" }];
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
      expect(await screen.findByText("Doctor Access Required")).toBeInTheDocument();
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

  it("requires active hospital membership on hospital-scoped doctor routes", async () => {
    msalAuthState.isAuthenticated = true;
    msalAuthState.accounts = [{ name: "Dr. No Hosp", username: "doc@hospital.local" }];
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
