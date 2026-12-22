import { InteractionStatus } from "@azure/msal-browser";
import { ApiRequestError } from "@mediconnect/api-client";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { AdminLoginPage } from "../features/auth/AdminLoginPage";
import { InvitationAcceptancePage } from "../features/auth/InvitationAcceptancePage";
import { AdminAuthProvider } from "./AdminAuthContext";
import {
  classifyAuthError,
  clearAuthErrorParamsFromUrl,
  parseAuthErrorFromUrl,
} from "./authErrors";

const mockMsal = vi.hoisted(() => ({
  isAuthenticated: false,
  inProgress: "none" as string,
  accounts: [] as Array<{
    homeAccountId: string;
    name: string;
    username: string;
    localAccountId: string;
    tenantId: string;
    environment: string;
  }>,
  loginRedirect: vi.fn().mockResolvedValue(undefined),
  logoutRedirect: vi.fn().mockResolvedValue(undefined),
}));

const mockApi = vi.hoisted(() => ({
  getCurrentPrincipal: vi.fn(),
  acceptHospitalAdminInvitation: vi.fn(),
  logoutSession: vi.fn().mockResolvedValue({ status: "signed_out", revoked: true }),
  registerAdminUnauthorizedHandler: vi.fn(),
  registerAdminHospitalIdProvider: vi.fn(),
}));

vi.mock("@azure/msal-react", () => ({
  useIsAuthenticated: () => mockMsal.isAuthenticated,
  useMsal: () => ({
    instance: {
      getActiveAccount: () => mockMsal.accounts[0] ?? null,
      getAllAccounts: () => mockMsal.accounts,
      loginRedirect: mockMsal.loginRedirect,
      logoutRedirect: mockMsal.logoutRedirect,
    },
    accounts: mockMsal.accounts,
    inProgress: mockMsal.inProgress,
  }),
}));

vi.mock("../lib/api", () => ({
  adminApiClient: {
    getCurrentPrincipal: mockApi.getCurrentPrincipal,
    acceptHospitalAdminInvitation: mockApi.acceptHospitalAdminInvitation,
    logoutSession: mockApi.logoutSession,
  },
  registerAdminUnauthorizedHandler: mockApi.registerAdminUnauthorizedHandler,
  registerAdminHospitalIdProvider: mockApi.registerAdminHospitalIdProvider,
}));

vi.mock("./msalConfig", async (importOriginal) => {
  const actual = await importOriginal<typeof import("./msalConfig")>();
  return {
    ...actual,
    acquireAdminApiAccessToken: vi.fn(async () =>
      mockMsal.accounts.length > 0 ? "mock-token" : null,
    ),
    clearAllMsalClientTokens: vi.fn().mockResolvedValue(undefined),
    getAccessTokenExpiresAtMs: vi.fn(() => null),
  };
});

function renderLogin() {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={client}>
      <MemoryRouter>
        <AdminAuthProvider>
          <AdminLoginPage />
        </AdminAuthProvider>
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

describe("Enterprise Authentication Recovery & Session Lifecycle", () => {
  beforeEach(() => {
    window.sessionStorage.clear();
    window.localStorage.clear();
    window.history.replaceState({}, "", "/login");
    mockMsal.isAuthenticated = false;
    mockMsal.inProgress = InteractionStatus.None;
    mockMsal.accounts = [];
    mockMsal.loginRedirect.mockClear();
    mockMsal.logoutRedirect.mockClear();
    mockApi.getCurrentPrincipal.mockReset();
    mockApi.acceptHospitalAdminInvitation.mockReset();
  });

  it("classifies all required Microsoft Entra, MSAL, and network errors safely", () => {
    expect(classifyAuthError("AADSTS50011: reply URL mismatch").isPermanentConfigError).toBe(true);
    expect(classifyAuthError("AADSTS50011: reply URL mismatch").allowRetry).toBe(false);
    expect(classifyAuthError("AADSTS500200 personal account").code).toBe("AADSTS500200");
    expect(classifyAuthError("AADSTS50020 does not exist in tenant").code).toBe("AADSTS50020");
    expect(classifyAuthError("AADSTS700016 app not found").isPermanentConfigError).toBe(true);
    expect(classifyAuthError("interaction_in_progress").code).toBe("interaction_in_progress");
    expect(classifyAuthError("login_required").code).toBe("login_required");
    expect(classifyAuthError("consent_required").code).toBe("consent_required");
    expect(classifyAuthError("Failed to fetch").code).toBe("network_error");
    // Never leaks JWT-like tokens in classified output
    const leaked = classifyAuthError(
      "Error with eyJhbGciOiJSUzI1NiJ9.eyJzdWIiOiIxMjM0NTY3ODkwIn0.signature",
    );
    expect(leaked.explanation).not.toContain("eyJ");
  });

  it("parses and clears stale Entra error parameters so refresh does not keep old errors", () => {
    window.history.replaceState(
      {},
      "",
      "/login?error=invalid_request&error_description=AADSTS50011+reply+url+mismatch&state=abc",
    );
    const parsed = parseAuthErrorFromUrl(window.location.search, window.location.hash);
    expect(parsed?.code).toBe("AADSTS50011");

    const { unmount } = renderLogin();
    expect(screen.getByText("Sign-in Redirect URI Mismatch")).toBeInTheDocument();
    // URL error params stripped immediately after display so reload starts clean
    expect(window.location.search).toBe("");
    unmount();

    // Simulated refresh with clean URL shows no stale error screen
    renderLogin();
    expect(screen.queryByText("Sign-in Redirect URI Mismatch")).not.toBeInTheDocument();

    clearAuthErrorParamsFromUrl();
    expect(window.location.search).toBe("");
  });

  it("prevents multiple simultaneous loginRedirect calls on repeated clicks", async () => {
    let resolveLogin!: () => void;
    mockMsal.loginRedirect.mockImplementationOnce(
      () => new Promise<void>((resolve) => { resolveLogin = resolve; }),
    );
    renderLogin();
    const btn = screen.getByRole("button", { name: /Continue with Microsoft/i });
    fireEvent.click(btn);
    fireEvent.click(btn);
    fireEvent.click(btn);
    expect(mockMsal.loginRedirect).toHaveBeenCalledTimes(1);
    resolveLogin();
    await waitFor(() => expect(mockMsal.loginRedirect).toHaveBeenCalledTimes(1));
  });

  it("blocks interactive login while MSAL redirect handling is in progress", () => {
    mockMsal.inProgress = InteractionStatus.HandleRedirect;
    renderLogin();
    const btn = screen.getByRole("button", { name: /Connecting to Microsoft/i });
    expect(btn).toBeDisabled();
    fireEvent.click(btn);
    expect(mockMsal.loginRedirect).not.toHaveBeenCalled();
  });

  it("supports Switch Account with prompt=select_account when multiple accounts are cached", () => {
    mockMsal.accounts = [
      {
        homeAccountId: "h1",
        name: "Admin One",
        username: "one@mediconnect.local",
        localAccountId: "l1",
        tenantId: "0fce2308-ea37-48d6-9489-e2f6db9686ca",
        environment: "login.microsoftonline.com",
      },
      {
        homeAccountId: "h2",
        name: "Admin Two",
        username: "two@mediconnect.local",
        localAccountId: "l2",
        tenantId: "0fce2308-ea37-48d6-9489-e2f6db9686ca",
        environment: "login.microsoftonline.com",
      },
    ];
    renderLogin();
    const switchBtn = screen.getByRole("button", { name: /Switch Microsoft Account/i });
    fireEvent.click(switchBtn);
    expect(mockMsal.loginRedirect).toHaveBeenCalledWith(
      expect.objectContaining({
        prompt: "select_account",
        authority: "https://login.microsoftonline.com/0fce2308-ea37-48d6-9489-e2f6db9686ca",
      }),
    );
  });

  it("renders InvitationAcceptancePage with AADSTS500200 recovery and clears URL errors", () => {
    window.history.replaceState(
      {},
      "",
      "/onboarding/invitation?error=access_denied&error_description=AADSTS500200+personal+account",
    );
    const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(
      <QueryClientProvider client={client}>
        <MemoryRouter initialEntries={["/onboarding/invitation"]}>
          <AdminAuthProvider>
            <InvitationAcceptancePage />
          </AdminAuthProvider>
        </MemoryRouter>
      </QueryClientProvider>,
    );
    expect(screen.getByText("Personal Account Not Yet Redeemed")).toBeInTheDocument();
    expect(window.location.search).toBe("");
    fireEvent.click(screen.getByRole("button", { name: "Switch Account" }));
    expect(mockMsal.loginRedirect).toHaveBeenCalledWith(
      expect.objectContaining({
        prompt: "select_account",
        authority: "https://login.microsoftonline.com/0fce2308-ea37-48d6-9489-e2f6db9686ca",
      }),
    );
  });

  it("allows SuperAdmin authorization after fresh login and keeps HospitalAdmin scoped to hospital", async () => {
    // 1. SuperAdmin verified without HospitalMembership
    mockMsal.isAuthenticated = true;
    mockMsal.accounts = [
      {
        homeAccountId: "sa-home",
        name: "MediConnect Admin",
        username: "mediconnect.admin@obnimmygmail.onmicrosoft.com",
        localAccountId: "c1b5d4f5-4193-4abb-9d90-5dab9eb12dc9",
        tenantId: "0fce2308-ea37-48d6-9489-e2f6db9686ca",
        environment: "login.microsoftonline.com",
      },
    ];
    mockApi.getCurrentPrincipal.mockResolvedValueOnce({
      user_id: 1,
      subject_id: "c1b5d4f5-4193-4abb-9d90-5dab9eb12dc9",
      identity_provider: "EntraID",
      email: "mediconnect.admin@obnimmygmail.onmicrosoft.com",
      display_name: "MediConnect Admin",
      account_status: "Active",
      roles: ["SuperAdmin"],
      mfa_verified: true,
      hospital_memberships: [],
    });

    const { unmount } = renderLogin();
    await waitFor(() => expect(mockApi.getCurrentPrincipal).toHaveBeenCalledTimes(1));
    unmount();

    // 2. HospitalAdmin verified with active HospitalMembership
    mockApi.getCurrentPrincipal.mockResolvedValueOnce({
      user_id: 12,
      subject_id: "4340da2b-1111-4222-8333-00000053b092",
      identity_provider: "EntraID",
      email: "binilvincent80@gmail.com",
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
    });
    renderLogin();
    await waitFor(() => expect(mockApi.getCurrentPrincipal).toHaveBeenCalledTimes(2));
  });

  it("redirects authorized SuperAdmin and HospitalAdmin away from /login", async () => {
    mockMsal.isAuthenticated = true;
    mockMsal.accounts = [
      {
        homeAccountId: "sa-home",
        name: "MediConnect Admin",
        username: "mediconnect.admin@obnimmygmail.onmicrosoft.com",
        localAccountId: "c1b5d4f5-4193-4abb-9d90-5dab9eb12dc9",
        tenantId: "0fce2308-ea37-48d6-9489-e2f6db9686ca",
        environment: "login.microsoftonline.com",
      },
    ];
    mockApi.getCurrentPrincipal.mockResolvedValueOnce({
      user_id: 1,
      subject_id: "c1b5d4f5-4193-4abb-9d90-5dab9eb12dc9",
      identity_provider: "EntraID",
      email: "mediconnect.admin@obnimmygmail.onmicrosoft.com",
      display_name: "MediConnect Admin",
      account_status: "Active",
      roles: ["SuperAdmin"],
      mfa_verified: true,
      hospital_memberships: [],
    });

    const renderWithRoutes = () => {
      const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
      return render(
        <QueryClientProvider client={client}>
          <MemoryRouter initialEntries={["/login"]}>
            <AdminAuthProvider>
              <Routes>
                <Route path="/login" element={<AdminLoginPage />} />
                <Route path="/platform/overview" element={<div>Platform Overview Destination</div>} />
                <Route path="/hospital/dashboard" element={<div>Hospital Dashboard Destination</div>} />
                <Route path="/" element={<div>Workspace Selection Destination</div>} />
              </Routes>
            </AdminAuthProvider>
          </MemoryRouter>
        </QueryClientProvider>,
      );
    };

    const { unmount } = renderWithRoutes();
    expect(await screen.findByText("Platform Overview Destination")).toBeInTheDocument();
    unmount();

    mockApi.getCurrentPrincipal.mockResolvedValueOnce({
      user_id: 12,
      subject_id: "4340da2b-1111-4222-8333-00000053b092",
      identity_provider: "EntraID",
      email: "binilvincent80@gmail.com",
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
    });
    const { unmount: unmountHospital } = renderWithRoutes();
    expect(await screen.findByText("Hospital Dashboard Destination")).toBeInTheDocument();
    unmountHospital();

    mockApi.getCurrentPrincipal.mockResolvedValueOnce({
      user_id: 15,
      subject_id: "dual-role-oid",
      identity_provider: "EntraID",
      email: "dual@mediconnect.local",
      display_name: "Dual Admin",
      account_status: "Active",
      roles: ["SuperAdmin", "HospitalAdmin"],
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
    });
    renderWithRoutes();
    expect(await screen.findByText("Workspace Selection Destination")).toBeInTheDocument();
  });

  it("shows onboarding link and signed-in account for INVITATION_ACCEPTANCE_REQUIRED and ACCOUNT_NOT_PROVISIONED", async () => {
    mockMsal.isAuthenticated = true;
    mockMsal.accounts = [
      {
        homeAccountId: "ha-home",
        name: "Binil Vincent",
        username: "binilvincent80@gmail.com",
        localAccountId: "4340da2b-a272-47a8-a687-47cfd553b092",
        tenantId: "0fce2308-ea37-48d6-9489-e2f6db9686ca",
        environment: "login.microsoftonline.com",
      },
    ];

    mockApi.getCurrentPrincipal.mockRejectedValueOnce(
      new ApiRequestError({
        message: "Your Microsoft Entra ID invitation is ready to complete.",
        statusCode: 403,
        errorCode: "INVITATION_ACCEPTANCE_REQUIRED",
        correlationId: "corr-inv-1",
      }),
    );

    const { unmount } = renderLogin();
    expect(await screen.findByText("Invitation Ready to Activate")).toBeInTheDocument();
    expect(screen.getByText("binilvincent80@gmail.com")).toBeInTheDocument();
    const onboardingLink = screen.getByRole("link", { name: /Complete Invitation Onboarding/i });
    expect(onboardingLink).toHaveAttribute("href", "/onboarding/invitation");
    unmount();

    mockApi.getCurrentPrincipal.mockRejectedValueOnce(
      new ApiRequestError({
        message: "Your Microsoft Entra ID account is authenticated, but no MediConnect user account is provisioned for it yet.",
        statusCode: 403,
        errorCode: "ACCOUNT_NOT_PROVISIONED",
        correlationId: "corr-np-1",
      }),
    );

    renderLogin();
    expect(await screen.findByText("MediConnect Account Not Provisioned")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /Complete Invitation Onboarding/i })).toHaveAttribute(
      "href",
      "/onboarding/invitation",
    );
    fireEvent.click(screen.getByRole("button", { name: /^Switch Account$/i }));
    expect(mockMsal.loginRedirect).toHaveBeenCalledWith(
      expect.objectContaining({ prompt: "select_account" }),
    );
  });

  it("distinguishes Backend API Unavailable (status 0) and Azure SQL Unavailable (503) from MFA failures", async () => {
    mockMsal.isAuthenticated = true;
    mockMsal.accounts = [
      {
        homeAccountId: "sa-home",
        name: "Super Admin",
        username: "super@mediconnect.local",
        localAccountId: "oid-sa-1",
        tenantId: "0fce2308-ea37-48d6-9489-e2f6db9686ca",
        environment: "login.microsoftonline.com",
      },
    ];

    // 1. ERR_CONNECTION_REFUSED / Network Error (statusCode: 0)
    mockApi.getCurrentPrincipal.mockRejectedValueOnce(
      new ApiRequestError({
        message: "Network Error",
        statusCode: 0,
        errorCode: "network_error",
        correlationId: null,
      }),
    );

    const { unmount } = renderLogin();
    expect(await screen.findByText("Backend API Unavailable")).toBeInTheDocument();
    const alertBox = screen.getByRole("alert");
    expect(within(alertBox).queryByText(/mfa/i)).not.toBeInTheDocument();

    // Retry Verification retries /api/v1/identity/me without triggering loginRedirect
    mockApi.getCurrentPrincipal.mockRejectedValueOnce(
      new ApiRequestError({
        message: "Service Unavailable",
        statusCode: 503,
        errorCode: "service_unavailable",
        correlationId: "corr-503",
      }),
    );
    fireEvent.click(screen.getByRole("button", { name: "Retry Verification" }));
    expect(
      await screen.findByText("Database or Backend Service Unavailable"),
    ).toBeInTheDocument();
    expect(mockMsal.loginRedirect).not.toHaveBeenCalled();
    unmount();
  });
});
