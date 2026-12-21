import { act, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import App from "../../App";
import { AdminAuthContext, type AdminAuthContextValue } from "../../auth/useAdminAuth";
import { SessionSecurityGuard } from "./SessionSecurityGuard";

const msalState = vi.hoisted(() => ({
  isAuthenticated: true,
  accounts: [
    { homeAccountId: "sup-1", name: "Super Admin", username: "super@mediconnect.local" },
  ],
  logoutRedirect: vi.fn().mockResolvedValue(undefined),
  loginRedirect: vi.fn().mockResolvedValue(undefined),
  acquireTokenSilent: vi.fn().mockResolvedValue({ accessToken: "fresh-access-token" }),
}));

const apiMocks = vi.hoisted(() => ({
  getCurrentPrincipal: vi.fn(),
  logoutSession: vi.fn().mockResolvedValue({ status: "signed_out", revoked: true }),
  getPlatformDashboard: vi.fn().mockResolvedValue({
    total_hospitals: 1,
    active_hospitals: 1,
    pending_hospitals: 0,
    inactive_hospitals: 0,
    suspended_hospitals: 0,
    total_users: 2,
    active_users: 2,
    super_admin_count: 1,
    hospital_admin_count: 1,
    active_hospital_memberships: 1,
    total_doctors: 0,
    total_patients: 0,
    global_specializations_count: 3,
    recent_audit_events_count: 2,
    hospital_status_distribution: [],
    hospital_growth: [],
    user_registrations: [],
    recent_hospitals: [],
    recent_audit_events: [],
    recent_security_events: [],
  }),
  getPlatformNotifications: vi.fn().mockResolvedValue({ items: [], total: 0 }),
  getApiHealth: vi.fn().mockResolvedValue({
    status: "ok",
    service: "MediConnect API",
    version: "0.1.0",
    environment: "local",
    api_version: "v1",
    timestamp_utc: "2026-12-20T00:00:00Z",
    registered_modules: [],
  }),
}));

vi.mock("@azure/msal-react", () => ({
  MsalProvider: ({ children }: { children: unknown }) => children,
  useIsAuthenticated: () => msalState.isAuthenticated,
  useMsal: () => ({
    instance: {
      getActiveAccount: () => msalState.accounts[0] ?? null,
      loginRedirect: msalState.loginRedirect,
      logoutRedirect: msalState.logoutRedirect,
    },
    accounts: msalState.accounts,
    inProgress: "none",
  }),
}));

vi.mock("../../auth/msalConfig", async (importOriginal) => {
  const actual = await importOriginal<typeof import("../../auth/msalConfig")>();
  return {
    ...actual,
    acquireAdminApiAccessToken: vi.fn(async () => "active-access-token"),
  };
});

vi.mock("../../lib/api", () => ({
  registerAdminUnauthorizedHandler: vi.fn(),
  registerAdminHospitalIdProvider: vi.fn(),
  adminApiClient: {
    getCurrentPrincipal: apiMocks.getCurrentPrincipal,
    logoutSession: apiMocks.logoutSession,
    getPlatformDashboard: apiMocks.getPlatformDashboard,
    getPlatformNotifications: apiMocks.getPlatformNotifications,
    getApiHealth: apiMocks.getApiHealth,
  },
}));

describe("SuperAdmin & Admin Portal Session Security", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    window.sessionStorage.clear();
    window.localStorage.clear();
    msalState.isAuthenticated = true;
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
  });

  afterEach(() => {
    vi.useRealTimers();
    window.sessionStorage.clear();
    window.localStorage.clear();
  });

  it("clears tokens, calls server logout, locks history to /login, and blocks browser Back button", async () => {
    window.sessionStorage.setItem("msal.token.keys.demo", "secret-cached-token");
    window.sessionStorage.setItem("mediconnect.temp", "cached-state");
    window.history.pushState({}, "", "/platform/overview");

    render(<App />);
    expect(
      await screen.findByText("Platform Overview", undefined, { timeout: 5000 }),
    ).toBeInTheDocument();

    // Sign out from sidebar button
    fireEvent.click(screen.getByRole("button", { name: /Sign Out/i }));

    await waitFor(() => {
      expect(apiMocks.logoutSession).toHaveBeenCalledTimes(1);
    });
    await waitFor(() => {
      expect(msalState.logoutRedirect).toHaveBeenCalledTimes(1);
    });

    // Cached MSAL & MediConnect tokens are wiped immediately from storage
    expect(window.sessionStorage.getItem("msal.token.keys.demo")).toBeNull();
    expect(window.sessionStorage.getItem("mediconnect.temp")).toBeNull();

    // Current URL was replaced with /login and login view is displayed
    expect(window.location.pathname).toBe("/login");
    expect(
      await screen.findByRole("heading", { name: "Welcome to MediConnect" }),
    ).toBeInTheDocument();

    // Simulate user pressing browser Back button back onto /platform/overview
    act(() => {
      window.history.pushState({}, "", "/platform/overview");
      window.dispatchEvent(new PopStateEvent("popstate"));
    });

    // Back-button guard immediately locks URL back to /login and keeps dashboard hidden
    expect(window.location.pathname).toBe("/login");
    expect(screen.queryByText("Platform Overview")).not.toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "Welcome to MediConnect" })).toBeInTheDocument();
  });

  it("synchronizes logout across open browser tabs via storage broadcast event", async () => {
    window.history.pushState({}, "", "/platform/overview");
    render(<App />);
    expect(
      await screen.findByText("Platform Overview", undefined, { timeout: 5000 }),
    ).toBeInTheDocument();

    act(() => {
      window.dispatchEvent(
        new StorageEvent("storage", {
          key: "mc_admin_auth_broadcast",
          newValue: JSON.stringify({ kind: "logout", timestamp: Date.now() }),
        }),
      );
    });

    expect(
      await screen.findByRole("heading", { name: "Welcome to MediConnect" }),
    ).toBeInTheDocument();
    expect(screen.getByRole("alert")).toHaveTextContent(/signed out from another tab/i);
  });

  it("shows idle warning countdown and automatically signs out inactive administrators", async () => {
    vi.useFakeTimers();
    const signOutMock = vi.fn().mockResolvedValue(undefined);
    const mockCtx: AdminAuthContextValue = {
      status: "authorized",
      principal: {
        user_id: 1,
        subject_id: "sup-001",
        identity_provider: "EntraID",
        roles: ["SuperAdmin"],
        email: "super@mediconnect.local",
        display_name: "Super Admin",
        account_status: "Active",
        mfa_verified: true,
      },
      displayName: "Super Admin",
      isHospitalAdmin: false,
      isSuperAdmin: true,
      availableWorkspaces: ["platform"],
      activeWorkspace: "platform",
      selectWorkspace: vi.fn(),
      errorMessage: null,
      authError: null,
      hasMultipleCachedAccounts: false,
      isSigningIn: false,
      signIn: vi.fn().mockResolvedValue(undefined),
      switchAccount: vi.fn().mockResolvedValue(undefined),
      clearAuthError: vi.fn(),
      signOut: signOutMock,
      retryVerification: vi.fn(),
    };

    render(
      <AdminAuthContext.Provider value={mockCtx}>
        <SessionSecurityGuard idleTimeoutMs={5_000} warningWindowMs={2_000} />
      </AdminAuthContext.Provider>,
    );

    expect(screen.queryByRole("alertdialog")).not.toBeInTheDocument();

    // Advance into warning window (3.5s elapsed -> 1.5s remaining)
    act(() => {
      vi.advanceTimersByTime(3_500);
    });
    expect(screen.getByRole("alertdialog")).toBeInTheDocument();
    expect(screen.getByText("Administrator Session Expiring Soon")).toBeInTheDocument();

    // Advance past total idle timeout -> automatic sign-out triggered
    act(() => {
      vi.advanceTimersByTime(2_000);
    });
    expect(signOutMock).toHaveBeenCalledTimes(1);
    expect(signOutMock).toHaveBeenCalledWith(expect.stringMatching(/inactivity/i));
  });
});
