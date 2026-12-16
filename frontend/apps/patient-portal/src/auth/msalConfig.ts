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

const DEFAULT_TENANT_ID = "a6536979-d559-45c5-818b-b32da3566514";
const DEFAULT_SUBDOMAIN = "mediconnectpatients";
const DEFAULT_CLIENT_ID = "d26daa28-8ef1-46b4-97f5-1e165879450d";
const DEFAULT_API_SCOPE = "api://7be26783-f53c-4e83-953e-6cfde6760474/access_as_user";

export const patientMsalEnv = {
  tenantId: import.meta.env.VITE_ENTRA_EXTERNAL_TENANT_ID || DEFAULT_TENANT_ID,
  subdomain: import.meta.env.VITE_ENTRA_EXTERNAL_TENANT_SUBDOMAIN || DEFAULT_SUBDOMAIN,
  clientId: import.meta.env.VITE_ENTRA_EXTERNAL_CLIENT_ID || DEFAULT_CLIENT_ID,
  authority:
    import.meta.env.VITE_ENTRA_EXTERNAL_AUTHORITY ||
    `https://${import.meta.env.VITE_ENTRA_EXTERNAL_TENANT_SUBDOMAIN || DEFAULT_SUBDOMAIN}.ciamlogin.com/${import.meta.env.VITE_ENTRA_EXTERNAL_TENANT_ID || DEFAULT_TENANT_ID}`,
  redirectUri:
    import.meta.env.VITE_ENTRA_EXTERNAL_REDIRECT_URI ||
    (typeof window !== "undefined" ? window.location.origin : "http://localhost:5173"),
  apiScope: import.meta.env.VITE_ENTRA_API_SCOPE || DEFAULT_API_SCOPE,
} as const;

export const knownAuthorityHost = `${patientMsalEnv.subdomain}.ciamlogin.com`;

export const msalConfig: Configuration = {
  auth: {
    clientId: patientMsalEnv.clientId,
    authority: patientMsalEnv.authority,
    knownAuthorities: [knownAuthorityHost],
    redirectUri: patientMsalEnv.redirectUri,
    postLogoutRedirectUri: patientMsalEnv.redirectUri,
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

export const patientLoginRequest: RedirectRequest = {
  scopes: ["openid", "profile", patientMsalEnv.apiScope],
};

export const patientSignUpRequest: RedirectRequest = {
  scopes: ["openid", "profile", patientMsalEnv.apiScope],
  prompt: "create",
};

export const msalInstance: PublicClientApplication = new PublicClientApplication(msalConfig);

let initPromise: Promise<IPublicClientApplication> | null = null;
let redirectInFlight = false;

function selectActiveAccount(instance: PublicClientApplication, result?: AuthenticationResult | null): void {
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
 * Initializes the singleton MSAL PublicClientApplication and processes any pending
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
 * Acquires a delegated API access token (never an ID token) for the MediConnect Patient API.
 */
export async function acquirePatientApiAccessToken(): Promise<string | null> {
  await initializeMsal();

  const account = msalInstance.getActiveAccount() ?? msalInstance.getAllAccounts()[0] ?? null;
  if (!account) {
    return null;
  }

  try {
    const result = await msalInstance.acquireTokenSilent({
      scopes: [patientMsalEnv.apiScope],
      account,
    });
    return result.accessToken || null;
  } catch (error) {
    if (error instanceof InteractionRequiredAuthError && !redirectInFlight) {
      redirectInFlight = true;
      await msalInstance.acquireTokenRedirect({
        scopes: [patientMsalEnv.apiScope],
        account,
      });
      return null;
    }
    console.warn("[MSAL] Silent access token acquisition failed.");
    return null;
  }
}
