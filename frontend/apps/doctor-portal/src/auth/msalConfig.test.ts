import { BrowserCacheLocation, InteractionRequiredAuthError } from "@azure/msal-browser";
import { afterEach, describe, expect, it, vi } from "vitest";
import {
  acquireDoctorApiAccessToken,
  doctorLoginRequest,
  doctorMsalEnv,
  msalConfig,
  msalInstance,
} from "./msalConfig";

describe("Doctor Portal MSAL Configuration & Token Acquisition", () => {
  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("configures Workforce Entra ID authority, client ID, port 5174 redirect, sessionStorage, and scope", () => {
    expect(msalConfig.auth.clientId).toBe("7816ae89-ed31-482e-8a89-be62d2eb28d8");
    expect(msalConfig.auth.authority).toBe(
      "https://login.microsoftonline.com/0fce2308-ea37-48d6-9489-e2f6db9686ca",
    );
    expect(msalConfig.auth.redirectUri).toBe("http://localhost:5174");
    expect(msalConfig.cache?.cacheLocation).toBe(BrowserCacheLocation.SessionStorage);
    expect(msalConfig.system?.loggerOptions?.piiLoggingEnabled).toBe(false);
    expect(doctorMsalEnv.apiScope).toBe(
      "api://4103395f-96a3-4b31-98ba-3af1b69ddfc8/access_as_user",
    );
    expect(doctorLoginRequest.scopes).toContain(doctorMsalEnv.apiScope);
  });

  it("returns accessToken (never idToken) and handles missing account and InteractionRequiredAuthError", async () => {
    vi.spyOn(msalInstance, "initialize").mockResolvedValue(undefined);
    vi.spyOn(msalInstance, "handleRedirectPromise").mockResolvedValue(null);
    vi.spyOn(msalInstance, "addEventCallback").mockReturnValue("cb-1");

    // No active account -> returns null
    vi.spyOn(msalInstance, "getActiveAccount").mockReturnValue(null);
    vi.spyOn(msalInstance, "getAllAccounts").mockReturnValue([]);
    expect(await acquireDoctorApiAccessToken()).toBeNull();

    const mockAccount = {
      homeAccountId: "home-doc-1",
      environment: "login.microsoftonline.com",
      tenantId: "0fce2308-ea37-48d6-9489-e2f6db9686ca",
      username: "doctor@hospital.local",
      localAccountId: "local-doc-1",
    };

    vi.spyOn(msalInstance, "getActiveAccount").mockReturnValue(mockAccount);
    const silentSpy = vi.spyOn(msalInstance, "acquireTokenSilent").mockResolvedValue({
      accessToken: "workforce-doctor-access-token",
      idToken: "id-token-must-not-be-sent",
    } as never);

    const token = await acquireDoctorApiAccessToken();
    expect(token).toBe("workforce-doctor-access-token");
    expect(silentSpy).toHaveBeenCalledWith({
      scopes: ["api://4103395f-96a3-4b31-98ba-3af1b69ddfc8/access_as_user"],
      account: mockAccount,
    });

    silentSpy.mockRejectedValueOnce(
      new InteractionRequiredAuthError("interaction_required", "MFA required"),
    );
    const redirectSpy = vi.spyOn(msalInstance, "acquireTokenRedirect").mockResolvedValue(undefined);
    expect(await acquireDoctorApiAccessToken()).toBeNull();
    expect(redirectSpy).toHaveBeenCalledTimes(1);
  });
});
