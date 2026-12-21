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

import { clearLoggedOutFlag } from "./sessionSecurity";

const DEFAULT_STAFF_TENANT_ID = "0fce2308-ea37-48d6-9489-e2f6db9686ca";
const DEFAULT_STAFF_CLIENT_ID = "7816ae89-ed31-482e-8a89-be62d2eb28d8";
const DEFAULT_WORKFORCE_SCOPE = "api://4103395f-96a3-4b31-98ba-3af1b69ddfc8/access_as_user";

function resolveEnvValue(value: string | undefined, fallback: string): string {
  const trimmed = value?.trim() ?? "";
  if (!trimmed || (trimmed.startsWith("<") && trimmed.endsWith(">"))) {
    return fallback;
  }
  return trimmed;
}

const resolvedTenantId = resolveEnvValue(
  import.meta.env.VITE_ENTRA_STAFF_TENANT_ID,
  DEFAULT_STAFF_TENANT_ID,
);

/**
 * Ensures the Admin Portal ALWAYS authenticates against MediConnect's single-tenant
 * Entra ID resource authority (never `/common`, `/consumers`, or `/organizations`),
 * which is required for B2B guest redemption and prevents AADSTS500200 misrouting.
 */
function resolveResourceTenantAuthority(rawAuthority: string | undefined, tenantId: string): string {
  const fallback = `https://login.microsoftonline.com/${tenantId}`;
  const candidate = resolveEnvValue(rawAuthority, fallback).replace(/\/+$/, "");
  const lower = candidate.toLowerCase();
  if (
    lower.endsWith("/common") ||
    lower.endsWith("/consumers") ||
    lower.endsWith("/organizations") ||
    !lower.includes(tenantId.toLowerCase())
  ) {
    return fallback;
  }
  return candidate;
}

export const adminMsalEnv = {
  tenantId: resolvedTenantId,
  clientId: resolveEnvValue(import.meta.env.VITE_ENTRA_ADMIN_CLIENT_ID, DEFAULT_STAFF_CLIENT_ID),
  authority: resolveResourceTenantAuthority(
    import.meta.env.VITE_ENTRA_STAFF_AUTHORITY,
    resolvedTenantId,
  ),
  redirectUri: resolveEnvValue(
    import.meta.env.VITE_ENTRA_REDIRECT_URI,
    typeof window !== "undefined" ? window.location.origin : "http://localhost:5175",
  ),
  apiScope: resolveEnvValue(import.meta.env.VITE_ENTRA_API_SCOPE, DEFAULT_WORKFORCE_SCOPE),
} as const;

export const msalConfig: Configuration = {
  auth: {
    clientId: adminMsalEnv.clientId,
    authority: adminMsalEnv.authority,
    redirectUri: adminMsalEnv.redirectUri,
    postLogoutRedirectUri: adminMsalEnv.redirectUri,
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

export const adminLoginRequest: RedirectRequest = {
  scopes: ["openid", "profile", "offline_access", adminMsalEnv.apiScope],
};

export const msalInstance: PublicClientApplication = new PublicClientApplication(msalConfig);

let initPromise: Promise<IPublicClientApplication> | null = null;
let redirectInFlight = false;
let inFlightTokenRequest: Promise<string | null> | null = null;
let lastTokenExpiresAtMs: number | null = null;

/** Proactive silent refresh buffer (2 minutes before access token expiry). */
const TOKEN_EXPIRY_REFRESH_BUFFER_MS = 120_000;

export function getAccessTokenExpiresAtMs(): number | null {
  return lastTokenExpiresAtMs;
}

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
 * Initializes the Admin Portal MSAL PublicClientApplication and processes any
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
      if (redirectResult?.account) {
        // A brand-new interactive Entra login just completed — clear any prior logout marker
        // before React mounts AdminAuthProvider so the new session is never bounced to /login.
        clearLoggedOutFlag();
      }
      selectActiveAccount(msalInstance, redirectResult);
      return msalInstance;
    })();
  }
  return initPromise;
}

export interface AcquireTokenOptions {
  /** Force MSAL to exchange its refresh token for a brand-new access token. */
  forceRefresh?: boolean;
  /** Suppress interactive redirect (used by background proactive refresh). */
  allowInteractiveRedirect?: boolean;
}

/**
 * Acquires a delegated Workforce API access token (never an ID token) for FastAPI.
 * Automatically uses Entra's refresh token (forceRefresh) when the cached access token
 * is near expiry or when an API request receives HTTP 401, deduplicating concurrent calls.
 */
export async function acquireAdminApiAccessToken(
  options: AcquireTokenOptions = {},
): Promise<string | null> {
  await initializeMsal();

  const account = msalInstance.getActiveAccount() ?? msalInstance.getAllAccounts()[0] ?? null;
  if (!account) {
    lastTokenExpiresAtMs = null;
    return null;
  }

  const nearExpiry =
    lastTokenExpiresAtMs !== null &&
    Date.now() + TOKEN_EXPIRY_REFRESH_BUFFER_MS >= lastTokenExpiresAtMs;
  const shouldForceRefresh = Boolean(options.forceRefresh || nearExpiry);
  const allowRedirect = options.allowInteractiveRedirect ?? true;

  if (inFlightTokenRequest && !options.forceRefresh) {
    return inFlightTokenRequest;
  }

  const requestPromise = (async (): Promise<string | null> => {
    try {
      const silentRequest = shouldForceRefresh
        ? { scopes: [adminMsalEnv.apiScope], account, forceRefresh: true }
        : { scopes: [adminMsalEnv.apiScope], account };
      const result = await msalInstance.acquireTokenSilent(silentRequest);
      lastTokenExpiresAtMs = result.expiresOn ? result.expiresOn.getTime() : null;
      return result.accessToken || null;
    } catch (error) {
      if (error instanceof InteractionRequiredAuthError) {
        lastTokenExpiresAtMs = null;
        if (allowRedirect && !redirectInFlight) {
          redirectInFlight = true;
          await msalInstance.acquireTokenRedirect({
            scopes: [adminMsalEnv.apiScope],
            account,
          });
        }
        return null;
      }
      const code =
        error && typeof error === "object" && "errorCode" in error
          ? String((error as { errorCode?: unknown }).errorCode ?? "unknown")
          : "unknown";
      console.warn(`[MSAL] Silent admin workforce access token acquisition failed (code=${code}).`);
      return null;
    } finally {
      inFlightTokenRequest = null;
    }
  })();

  inFlightTokenRequest = requestPromise;
  return requestPromise;
}

/**
 * Purges all cached MSAL tokens, accounts, and MediConnect session entries from browser storage.
 * Invoked immediately upon sign-out, idle timeout, or unrecoverable 401 session termination.
 */
export async function clearAllMsalClientTokens(
  options: { preserveLoggedOutFlag?: boolean } = {},
): Promise<void> {
  inFlightTokenRequest = null;
  lastTokenExpiresAtMs = null;
  redirectInFlight = false;

  try {
    msalInstance.setActiveAccount(null);
  } catch {
    // Instance may not be initialized in unit test environments.
  }

  try {
    const maybeClearable = msalInstance as unknown as {
      clearCache?: () => Promise<void>;
    };
    if (
      typeof maybeClearable.clearCache === "function" &&
      typeof globalThis.indexedDB !== "undefined"
    ) {
      await maybeClearable.clearCache();
    }
  } catch {
    // Fall through to deterministic browser storage scrub below.
  }

  const scrubStorage = (storage: Storage | undefined) => {
    if (!storage) return;
    try {
      const keysToRemove: string[] = [];
      for (let i = 0; i < storage.length; i++) {
        const key = storage.key(i);
        if (!key) continue;
        const lower = key.toLowerCase();
        if (options.preserveLoggedOutFlag && key === "mc_admin_signed_out") {
          continue;
        }
        if (
          lower.includes("msal") ||
          lower.includes("login.windows.net") ||
          lower.includes("login.microsoftonline.com") ||
          lower.startsWith("mediconnect.") ||
          lower.startsWith("mediconnect_") ||
          lower.startsWith("mc_admin_")
        ) {
          keysToRemove.push(key);
        }
      }
      for (const key of keysToRemove) {
        storage.removeItem(key);
      }
    } catch {
      // Storage access may be restricted in hardened browser modes.
    }
  };

  if (typeof window !== "undefined") {
    scrubStorage(window.sessionStorage);
    scrubStorage(window.localStorage);
  }
}
