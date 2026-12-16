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

  it("renders Doctor Portal shell, sign-in control, and triggers loginRedirect", async () => {
    render(<App />);
    expect(screen.getByText("Doctor Portal")).toBeInTheDocument();
    const signInBtn = screen.getByRole("button", { name: "Sign In" });
    fireEvent.click(signInBtn);
    expect(msalAuthState.loginRedirect).toHaveBeenCalledTimes(1);
    expect(await screen.findByText(/MediConnect API v0\.1\.0 Connected/i)).toBeInTheDocument();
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
    });

    const { rerender } = render(<App />);
    expect(screen.getByText(/Staff Sign-in & MFA Required/i)).toBeInTheDocument();

    msalAuthState.isAuthenticated = true;
    msalAuthState.accounts = [{ name: "Dr. Synthetic", username: "doc-001@hospital.local" }];
    rerender(<App />);

    expect(screen.getByText("Daily Schedule & Availability")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Sign Out" }));
    expect(msalAuthState.logoutRedirect).toHaveBeenCalledTimes(1);
  });
});
