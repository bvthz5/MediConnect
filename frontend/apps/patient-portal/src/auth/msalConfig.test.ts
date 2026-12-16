import { BrowserCacheLocation, InteractionRequiredAuthError } from "@azure/msal-browser";
import { afterEach, describe, expect, it, vi } from "vitest";
import {
  acquirePatientApiAccessToken,
  knownAuthorityHost,
  msalConfig,
  msalInstance,
  patientLoginRequest,
  patientMsalEnv,
} from "./msalConfig";

describe("Patient Portal MSAL Configuration & Token Acquisition", () => {
  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("configures Entra External ID authority, client ID, sessionStorage cache, and no PII logging", () => {
    expect(msalConfig.auth.clientId).toBe("d26daa28-8ef1-46b4-97f5-1e165879450d");
    expect(msalConfig.auth.authority).toBe(
      "https://mediconnectpatients.ciamlogin.com/a6536979-d559-45c5-818b-b32da3566514",
    );
    expect(msalConfig.auth.knownAuthorities).toEqual([knownAuthorityHost]);
    expect(msalConfig.cache?.cacheLocation).toBe(BrowserCacheLocation.SessionStorage);
    expect(msalConfig.system?.loggerOptions?.piiLoggingEnabled).toBe(false);
    expect(patientMsalEnv.apiScope).toBe(
      "api://7be26783-f53c-4e83-953e-6cfde6760474/access_as_user",
    );
    expect(patientLoginRequest.scopes).toContain(patientMsalEnv.apiScope);
  });

  it("returns accessToken (never idToken) via acquireTokenSilent and falls back cleanly", async () => {
    vi.spyOn(msalInstance, "initialize").mockResolvedValue(undefined);
    vi.spyOn(msalInstance, "handleRedirectPromise").mockResolvedValue(null);
    vi.spyOn(msalInstance, "addEventCallback").mockReturnValue("cb-1");

    const mockAccount = {
      homeAccountId: "home-1",
      environment: knownAuthorityHost,
      tenantId: "a6536979-d559-45c5-818b-b32da3566514",
      username: "patient@example.com",
      localAccountId: "local-1",
    };

    vi.spyOn(msalInstance, "getActiveAccount").mockReturnValue(mockAccount);
    const silentSpy = vi.spyOn(msalInstance, "acquireTokenSilent").mockResolvedValue({
      accessToken: "delegated-api-access-token",
      idToken: "id-token-must-not-be-sent",
    } as never);

    const token = await acquirePatientApiAccessToken();
    expect(token).toBe("delegated-api-access-token");
    expect(silentSpy).toHaveBeenCalledWith({
      scopes: ["api://7be26783-f53c-4e83-953e-6cfde6760474/access_as_user"],
      account: mockAccount,
    });

    // InteractionRequiredAuthError triggers redirect once and returns null
    silentSpy.mockRejectedValueOnce(
      new InteractionRequiredAuthError("interaction_required", "Interaction required"),
    );
    const redirectSpy = vi.spyOn(msalInstance, "acquireTokenRedirect").mockResolvedValue(undefined);
    const fallbackToken = await acquirePatientApiAccessToken();
    expect(fallbackToken).toBeNull();
    expect(redirectSpy).toHaveBeenCalledTimes(1);
  });
});
