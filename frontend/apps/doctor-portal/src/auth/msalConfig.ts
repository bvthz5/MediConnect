import {
  BrowserCacheLocation,
  EventType,
  InteractionRequiredAuthError,
  LogLevel,
  PublicClientApplication,
  type AccountInfo,
  type AuthenticationResult,
  type Configuration,
  type IPublicClientApplication,
  type RedirectRequest,
} from "@azure/msal-browser";

const DEFAULT_STAFF_TENANT_ID = "0fce2308-ea37-48d6-9489-e2f6db9686ca";
const DEFAULT_STAFF_CLIENT_ID = "7816ae89-ed31-482e-8a89-be62d2eb28d8";
const DEFAULT_WORKFORCE_SCOPE = "api://4103395f-96a3-4b31-98ba-3af1b69ddfc8/access_as_user";

export const doctorMsalEnv = {
  tenantId: import.meta.env.VITE_ENTRA_STAFF_TENANT_ID || DEFAULT_STAFF_TENANT_ID,
  clientId: import.meta.env.VITE_ENTRA_DOCTOR_CLIENT_ID || DEFAULT_STAFF_CLIENT_ID,
  authority:
    import.meta.env.VITE_ENTRA_STAFF_AUTHORITY ||
    `https://login.microsoftonline.com/${import.meta.env.VITE_ENTRA_STAFF_TENANT_ID || DEFAULT_STAFF_TENANT_ID}`,
  redirectUri:
    import.meta.env.VITE_ENTRA_REDIRECT_URI ||
    (typeof window !== "undefined" ? window.location.origin : "http://localhost:5174"),
  apiScope: import.meta.env.VITE_ENTRA_API_SCOPE || DEFAULT_WORKFORCE_SCOPE,
} as const;

export const msalConfig: Configuration = {
  auth: {
    clientId: doctorMsalEnv.clientId,
    authority: doctorMsalEnv.authority,
    redirectUri: doctorMsalEnv.redirectUri,
    postLogoutRedirectUri: doctorMsalEnv.redirectUri,
  },
  cache: {
    cacheLocation: BrowserCacheLocation.SessionStorage,
  },
  system: {
    loggerOptions: {
      piiLoggingEnabled: false,
      logLevel: LogLevel.Warning,
      loggerCallback: (level, message, containsPii) => {
        if (containsPii) {
          return;
        }
        if (level === LogLevel.Error) {
          console.error("[MSAL]", message);
        } else if (level === LogLevel.Warning) {
          console.warn("[MSAL]", message);
        }
      },
    },
  },
};

export const doctorLoginRequest: RedirectRequest = {
  scopes: ["openid", "profile", doctorMsalEnv.apiScope],
};

export const msalInstance: PublicClientApplication = new PublicClientApplication(msalConfig);

let initPromise: Promise<IPublicClientApplication> | null = null;
let redirectInFlight = false;

function selectActiveAccount(
  instance: PublicClientApplication,
  result?: AuthenticationResult | null,
): void {
  if (result?.account) {
    instance.setActiveAccount(result.account);
    return;
  }
  const current = instance.getActiveAccount();
  if (!current) {
    const accounts: AccountInfo[] = instance.getAllAccounts();
    if (accounts.length > 0 && accounts[0]) {
      instance.setActiveAccount(accounts[0]);
    }
  }
}

/**
 * Initializes the Doctor Portal MSAL PublicClientApplication and processes any
 * redirect response exactly once before React renders.
 */
export function initializeMsal(): Promise<IPublicClientApplication> {
  if (!initPromise) {
    initPromise = (async () => {
      await msalInstance.initialize();

      msalInstance.addEventCallback((event) => {
        if (
          (event.eventType === EventType.LOGIN_SUCCESS ||
            event.eventType === EventType.ACQUIRE_TOKEN_SUCCESS) &&
          event.payload
        ) {
          const authResult = event.payload as AuthenticationResult;
          if (authResult.account) {
            msalInstance.setActiveAccount(authResult.account);
          }
        }
      });

      const redirectResult = await msalInstance.handleRedirectPromise();
      selectActiveAccount(msalInstance, redirectResult);
      return msalInstance;
    })();
  }
  return initPromise;
}

/**
 * Acquires a delegated Workforce API access token (never an ID token) for FastAPI.
 */
export async function acquireDoctorApiAccessToken(): Promise<string | null> {
  await initializeMsal();

  const account = msalInstance.getActiveAccount() ?? msalInstance.getAllAccounts()[0] ?? null;
  if (!account) {
    return null;
  }

  try {
    const result = await msalInstance.acquireTokenSilent({
      scopes: [doctorMsalEnv.apiScope],
      account,
    });
    return result.accessToken || null;
  } catch (error) {
    if (error instanceof InteractionRequiredAuthError && !redirectInFlight) {
      redirectInFlight = true;
      await msalInstance.acquireTokenRedirect({
        scopes: [doctorMsalEnv.apiScope],
        account,
      });
      return null;
    }
    console.warn("[MSAL] Silent workforce access token acquisition failed.");
    return null;
  }
}
