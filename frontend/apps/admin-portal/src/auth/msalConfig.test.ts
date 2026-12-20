import { BrowserCacheLocation, InteractionRequiredAuthError } from "@azure/msal-browser";
import { afterEach, describe, expect, it, vi } from "vitest";
import {
  acquireAdminApiAccessToken,
  adminLoginRequest,
  adminMsalEnv,
  clearAllMsalClientTokens,
  msalConfig,
  msalInstance,
} from "./msalConfig";

describe("Admin Portal MSAL Configuration & Token Acquisition", () => {
  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("configures Workforce Entra ID authority, client ID, port 5175 redirect, sessionStorage, and scope", () => {
    expect(msalConfig.auth.clientId).toBe("7816ae89-ed31-482e-8a89-be62d2eb28d8");
    expect(msalConfig.auth.authority).toBe(
      "https://login.microsoftonline.com/0fce2308-ea37-48d6-9489-e2f6db9686ca",
    );
    expect(msalConfig.auth.authority).not.toMatch(/\/(common|consumers|organizations)$/i);
    expect(msalConfig.auth.redirectUri).toBe("http://localhost:5175");
    expect(msalConfig.cache?.cacheLocation).toBe(BrowserCacheLocation.SessionStorage);
    expect(msalConfig.system?.loggerOptions?.piiLoggingEnabled).toBe(false);
    expect(adminMsalEnv.apiScope).toBe(
      "api://4103395f-96a3-4b31-98ba-3af1b69ddfc8/access_as_user",
    );
    expect(adminLoginRequest.scopes).toContain(adminMsalEnv.apiScope);
    expect(adminLoginRequest.scopes).toContain("offline_access");
  });

  it("forces refresh-token exchange when requested and purges all client tokens on clear", async () => {
    vi.spyOn(msalInstance, "initialize").mockResolvedValue(undefined);
    vi.spyOn(msalInstance, "handleRedirectPromise").mockResolvedValue(null);
    vi.spyOn(msalInstance, "addEventCallback").mockReturnValue("cb-2");

    const mockAccount = {
      homeAccountId: "home-adm-2",
      environment: "login.microsoftonline.com",
      tenantId: "0fce2308-ea37-48d6-9489-e2f6db9686ca",
      username: "superadmin@hospital.local",
      localAccountId: "local-adm-2",
    };

    vi.spyOn(msalInstance, "getActiveAccount").mockReturnValue(mockAccount);
    const silentSpy = vi.spyOn(msalInstance, "acquireTokenSilent").mockResolvedValue({
      accessToken: "fresh-rotated-access-token",
      expiresOn: new Date(Date.now() + 3600_000),
    } as never);

    const token = await acquireAdminApiAccessToken({ forceRefresh: true });
    expect(token).toBe("fresh-rotated-access-token");
    expect(silentSpy).toHaveBeenCalledWith({
      scopes: ["api://4103395f-96a3-4b31-98ba-3af1b69ddfc8/access_as_user"],
      account: mockAccount,
      forceRefresh: true,
    });

    window.sessionStorage.setItem("msal.token.keys.test", "secret-token");
    window.sessionStorage.setItem("mediconnect.activeHospitalId", "10");
    window.sessionStorage.setItem("mc_admin_signed_out", "1");
    await clearAllMsalClientTokens({ preserveLoggedOutFlag: true });
    expect(window.sessionStorage.getItem("msal.token.keys.test")).toBeNull();
    expect(window.sessionStorage.getItem("mediconnect.activeHospitalId")).toBeNull();
    expect(window.sessionStorage.getItem("mc_admin_signed_out")).toBe("1");

    await clearAllMsalClientTokens();
    expect(window.sessionStorage.getItem("mc_admin_signed_out")).toBeNull();
  });

  it("returns accessToken (never idToken) and handles missing account and InteractionRequiredAuthError", async () => {
    vi.spyOn(msalInstance, "initialize").mockResolvedValue(undefined);
    vi.spyOn(msalInstance, "handleRedirectPromise").mockResolvedValue(null);
    vi.spyOn(msalInstance, "addEventCallback").mockReturnValue("cb-1");

    vi.spyOn(msalInstance, "getActiveAccount").mockReturnValue(null);
    vi.spyOn(msalInstance, "getAllAccounts").mockReturnValue([]);
    expect(await acquireAdminApiAccessToken()).toBeNull();

    const mockAccount = {
      homeAccountId: "home-adm-1",
      environment: "login.microsoftonline.com",
      tenantId: "0fce2308-ea37-48d6-9489-e2f6db9686ca",
      username: "admin@hospital.local",
      localAccountId: "local-adm-1",
    };

    vi.spyOn(msalInstance, "getActiveAccount").mockReturnValue(mockAccount);
    const silentSpy = vi.spyOn(msalInstance, "acquireTokenSilent").mockResolvedValue({
      accessToken: "workforce-admin-access-token",
      idToken: "id-token-must-not-be-sent",
    } as never);

    const token = await acquireAdminApiAccessToken();
    expect(token).toBe("workforce-admin-access-token");
    expect(silentSpy).toHaveBeenCalledWith({
      scopes: ["api://4103395f-96a3-4b31-98ba-3af1b69ddfc8/access_as_user"],
      account: mockAccount,
    });

    silentSpy.mockRejectedValueOnce(
      new InteractionRequiredAuthError("interaction_required", "MFA required"),
    );
    const redirectSpy = vi.spyOn(msalInstance, "acquireTokenRedirect").mockResolvedValue(undefined);
    expect(await acquireAdminApiAccessToken()).toBeNull();
    expect(redirectSpy).toHaveBeenCalledTimes(1);
  });
});
