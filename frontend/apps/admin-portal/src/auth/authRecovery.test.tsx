import { InteractionStatus } from "@azure/msal-browser";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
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
});
