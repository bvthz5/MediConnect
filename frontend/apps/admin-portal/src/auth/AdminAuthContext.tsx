import { InteractionStatus } from "@azure/msal-browser";
import { useIsAuthenticated, useMsal } from "@azure/msal-react";
import { ApiRequestError } from "@mediconnect/api-client";
import { TenantProvider } from "@mediconnect/ui";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import {
  useCallback,
  useEffect,
  useLayoutEffect,
  useMemo,
  useRef,
  useState,
  type ReactNode,
} from "react";
import {
  adminApiClient,
  registerAdminHospitalIdProvider,
  registerAdminUnauthorizedHandler,
} from "../lib/api";
import {
  classifyAuthError,
  clearAuthErrorParamsFromUrl,
  parseAuthErrorFromUrl,
  type EntraAuthErrorInfo,
} from "./authErrors";
import {
  clearHospitalAdminSessionToken,
  getHospitalAdminSessionToken,
  setHospitalAdminSessionToken,
} from "./hospitalAdminSession";
import {
  acquireAdminApiAccessToken,
  adminLoginRequest,
  adminMsalEnv,
  clearAllMsalClientTokens,
  getAccessTokenExpiresAtMs,
} from "./msalConfig";
import {
  broadcastSessionEvent,
  clearLoggedOutFlag,
  hasLoggedOutFlag,
  isProtectedAdminPath,
  lockHistoryToLogin,
  markLoggedOutFlag,
  subscribeSessionBroadcast,
} from "./sessionSecurity";
import {
  AdminAuthContext,
  type AdminAuthContextValue,
  type AdminAuthStatus,
  type AdminWorkspace,
} from "./useAdminAuth";

export type { AdminAuthContextValue, AdminAuthStatus, AdminWorkspace };

const ADMIN_TENANT_ROLES = ["HospitalAdmin"] as const;
const PROACTIVE_REFRESH_INTERVAL_MS = 60_000;
const PROACTIVE_REFRESH_LEAD_MS = 180_000;

export function AdminAuthProvider({ children }: { children: ReactNode }) {
  const isMsalAuthenticated = useIsAuthenticated();
  const { instance, accounts, inProgress } = useMsal();
  const queryClient = useQueryClient();

  const [authActionError, setAuthActionError] = useState<string | null>(null);
  const [authErrorInfo, setAuthErrorInfo] = useState<EntraAuthErrorInfo | null>(null);
  const [sessionExpired, setSessionExpired] = useState(false);
  const [explicitlyLoggedOut, setExplicitlyLoggedOut] = useState<boolean>(() =>
    hasLoggedOutFlag(),
  );
  const [selectedWorkspace, setSelectedWorkspace] = useState<AdminWorkspace | null>(null);
  const [localAdminToken, setLocalAdminToken] = useState<string | null>(() =>
    getHospitalAdminSessionToken(),
  );
  const hasLocalAdminSession = Boolean(localAdminToken);
  const isSessionAuthenticated = isMsalAuthenticated || hasLocalAdminSession;
  const activeHospitalIdRef = useRef<number | null>(null);
  const interactiveLoginInFlightRef = useRef(false);

  const activeAccount = instance.getActiveAccount() ?? accounts[0] ?? null;
  const hasMultipleCachedAccounts = accounts.length > 1;
  // Silent token acquisition sets InteractionStatus.AcquireToken; only interactive/startup
  // MSAL transitions should block identity verification or hide an already-verified principal.
  const isMsalInteractiveBusy =
    inProgress !== InteractionStatus.None &&
    inProgress !== InteractionStatus.AcquireToken;
  const isMsalLoggingOut = inProgress === InteractionStatus.Logout;

  // Capture any Entra redirect error once on startup, then strip stale error params from URL
  // so refreshing the page does not permanently preserve an old authentication error screen.
  useEffect(() => {
    if (typeof window === "undefined") {
      return;
    }
    const urlError = parseAuthErrorFromUrl(window.location.search, window.location.hash);
    if (urlError) {
      setAuthErrorInfo(urlError);
      setAuthActionError(urlError.explanation);
      clearAuthErrorParamsFromUrl();
    }
  }, []);

  // Reset interactive lock whenever MSAL completes or returns to idle.
  useEffect(() => {
    if (!isMsalInteractiveBusy) {
      interactiveLoginInFlightRef.current = false;
    }
  }, [isMsalInteractiveBusy]);

  // Reset expired/logged-out markers only when a fresh MSAL session is present without a logout marker
  useEffect(() => {
    if (isMsalAuthenticated && !hasLoggedOutFlag()) {
      setSessionExpired(false);
      setExplicitlyLoggedOut(false);
    }
  }, [isMsalAuthenticated]);

  const purgeLocalSessionState = useCallback(
    (message?: string | null) => {
      activeHospitalIdRef.current = null;
      setSelectedWorkspace(null);
      setSessionExpired(true);
      setExplicitlyLoggedOut(true);
      clearHospitalAdminSessionToken();
      setLocalAdminToken(null);
      if (message !== undefined) {
        setAuthActionError(message);
      }
      if (typeof window !== "undefined") {
        try {
          window.sessionStorage.removeItem("mediconnect_active_hospital_id");
        } catch {
          // Ignore storage errors.
        }
      }
      void queryClient.cancelQueries();
      queryClient.clear();
      markLoggedOutFlag();
      void clearAllMsalClientTokens({ preserveLoggedOutFlag: true });
    },
    [queryClient],
  );

  // Register hospital ID provider before child useEffects (including React Query fetches) run.
  const hospitalIdProviderFnRef = useRef<() => number | null>(() => activeHospitalIdRef.current);
  useLayoutEffect(() => {
    const provider = hospitalIdProviderFnRef.current;
    registerAdminHospitalIdProvider?.(provider);
    return () => {
      registerAdminHospitalIdProvider?.(null);
    };
  }, []);

  // Centralized 401 handler (only invoked after @mediconnect/api-client refresh-token retry fails)
  useEffect(() => {
    registerAdminUnauthorizedHandler(() => {
      const msg = "Your Microsoft Entra session has expired. Please sign in again.";
      purgeLocalSessionState(msg);
      broadcastSessionEvent("session_expired", msg);
    });
    return () => {
      registerAdminUnauthorizedHandler(null);
    };
  }, [purgeLocalSessionState]);

  // Multi-tab session synchronization: logging out in one tab logs out all other open tabs
  useEffect(() => {
    return subscribeSessionBroadcast((event) => {
      const msg =
        event.reason ??
        (event.kind === "logout"
          ? "You have been signed out from another tab. Please sign in again."
          : "Your administrator session ended. Please sign in again.");
      purgeLocalSessionState(msg);
      lockHistoryToLogin();
    });
  }, [purgeLocalSessionState]);

  // Browser Back-button & bfcache protection: never restore dashboard snapshots after logout
  useEffect(() => {
    const enforceLoggedOutBoundary = () => {
      const isSignedOut =
        explicitlyLoggedOut || sessionExpired || !isSessionAuthenticated || hasLoggedOutFlag();
      if (isSignedOut && isProtectedAdminPath(window.location.pathname)) {
        void queryClient.cancelQueries();
        queryClient.clear();
        lockHistoryToLogin();
      }
    };

    const handlePageShow = (event: PageTransitionEvent) => {
      if (event.persisted) {
        // Browser restored page from back-forward cache (bfcache)
        const isSignedOut =
          explicitlyLoggedOut || sessionExpired || !isSessionAuthenticated || hasLoggedOutFlag();
        if (isSignedOut) {
          void clearAllMsalClientTokens();
          queryClient.clear();
          lockHistoryToLogin();
          if (typeof window.location.reload === "function") {
            window.location.reload();
          }
        }
      }
    };

    const handlePopState = () => {
      if (explicitlyLoggedOut || sessionExpired || hasLoggedOutFlag()) {
        enforceLoggedOutBoundary();
      }
    };

    window.addEventListener("pageshow", handlePageShow);
    window.addEventListener("popstate", handlePopState);
    return () => {
      window.removeEventListener("pageshow", handlePageShow);
      window.removeEventListener("popstate", handlePopState);
    };
  }, [explicitlyLoggedOut, isMsalAuthenticated, queryClient, sessionExpired]);

  const identityQuery = useQuery({
    queryKey: [
      "admin-identity-me",
      hasLocalAdminSession ? "local-admin" : (activeAccount?.homeAccountId ?? "none"),
    ],
    queryFn: async () => {
      const token = localAdminToken ?? (await acquireAdminApiAccessToken());
      if (!token) {
        throw new ApiRequestError({
          message: "Waiting for administrator access token acquisition.",
          statusCode: 401,
          errorCode: "token_unavailable",
          correlationId: null,
        });
      }
      return await adminApiClient.getCurrentPrincipal();
    },
    enabled:
      ((isMsalAuthenticated && !isMsalInteractiveBusy && activeAccount !== null) ||
        hasLocalAdminSession) &&
      !sessionExpired &&
      !explicitlyLoggedOut,
    retry: false,
  });

  // Proactive background silent refresh using Entra refresh token before access token expiry
  useEffect(() => {
    if (!isMsalAuthenticated || sessionExpired || explicitlyLoggedOut || !activeAccount) {
      return;
    }

    const timer = window.setInterval(() => {
      const expiresAt = getAccessTokenExpiresAtMs();
      if (expiresAt !== null && Date.now() + PROACTIVE_REFRESH_LEAD_MS >= expiresAt) {
        void acquireAdminApiAccessToken({
          forceRefresh: true,
          allowInteractiveRedirect: false,
        });
      }
    }, PROACTIVE_REFRESH_INTERVAL_MS);

    return () => {
      window.clearInterval(timer);
    };
  }, [activeAccount, explicitlyLoggedOut, isMsalAuthenticated, sessionExpired]);

  const clearAuthError = useCallback(() => {
    setAuthActionError(null);
    setAuthErrorInfo(null);
    clearAuthErrorParamsFromUrl();
  }, []);

  const signIn = useCallback(async () => {
    if (isMsalInteractiveBusy || interactiveLoginInFlightRef.current) {
      return;
    }
    interactiveLoginInFlightRef.current = true;
    setAuthActionError(null);
    setAuthErrorInfo(null);
    setSessionExpired(false);
    setExplicitlyLoggedOut(false);
    clearLoggedOutFlag();
    clearAuthErrorParamsFromUrl();

    try {
      await instance.loginRedirect({
        ...adminLoginRequest,
        authority: adminMsalEnv.authority,
        ...(hasMultipleCachedAccounts ? { prompt: "select_account" } : {}),
      });
    } catch (error) {
      interactiveLoginInFlightRef.current = false;
      const classified = classifyAuthError(error);
      setAuthErrorInfo(classified);
      setAuthActionError(classified.explanation);
    }
  }, [hasMultipleCachedAccounts, instance, isMsalInteractiveBusy]);

  const switchAccount = useCallback(async () => {
    if (isMsalInteractiveBusy || interactiveLoginInFlightRef.current) {
      return;
    }
    interactiveLoginInFlightRef.current = true;
    activeHospitalIdRef.current = null;
    setSelectedWorkspace(null);
    setAuthActionError(null);
    setAuthErrorInfo(null);
    setSessionExpired(false);
    setExplicitlyLoggedOut(false);
    clearLoggedOutFlag();
    clearAuthErrorParamsFromUrl();
    if (typeof window !== "undefined") {
      try {
        window.sessionStorage.removeItem("mediconnect_active_hospital_id");
      } catch {
        // Ignore storage errors.
      }
    }
    void queryClient.cancelQueries();
    queryClient.clear();

    try {
      if (typeof instance.setActiveAccount === "function") {
        instance.setActiveAccount(null);
      }
      await instance.loginRedirect({
        ...adminLoginRequest,
        authority: adminMsalEnv.authority,
        prompt: "select_account",
      });
    } catch (error) {
      interactiveLoginInFlightRef.current = false;
      const classified = classifyAuthError(error);
      setAuthErrorInfo(classified);
      setAuthActionError(classified.explanation);
    }
  }, [instance, isMsalInteractiveBusy, queryClient]);

  const completeLocalAdminLogin = useCallback(
    (token: string) => {
      clearLoggedOutFlag();
      setSessionExpired(false);
      setExplicitlyLoggedOut(false);
      setAuthActionError(null);
      setAuthErrorInfo(null);
      setHospitalAdminSessionToken(token);
      setLocalAdminToken(token);
      void queryClient.invalidateQueries({ queryKey: ["admin-identity-me"] });
    },
    [queryClient],
  );

  const signOut = useCallback(
    async (reason?: string) => {
      // 1. Best-effort server-side token revocation + UserSignedOut audit record
      try {
        if (typeof adminApiClient.logoutSession === "function" && isSessionAuthenticated) {
          await adminApiClient.logoutSession();
        }
      } catch {
        // Never block client-side token wipe or Entra logout if network/token already expired.
      }

      // 2. Purge all client tokens, React Query caches, hospital context, and mark logged out
      const wasMsal = isMsalAuthenticated;
      const accountToLogout = activeAccount ?? undefined;
      purgeLocalSessionState(reason ?? null);

      // 3. Synchronize sign-out across all other open tabs
      broadcastSessionEvent(reason ? "idle_timeout" : "logout", reason);

      // 4. Replace current history entry with /login so Back button cannot return to dashboard
      lockHistoryToLogin();

      // 5. End Microsoft Entra ID SSO session cleanly if signed in via MSAL
      if (wasMsal) {
        try {
          await instance.logoutRedirect({
            account: accountToLogout,
            postLogoutRedirectUri:
              typeof window !== "undefined" ? `${window.location.origin}/login` : undefined,
          });
        } catch {
          setAuthActionError("Unable to complete sign-out. Please refresh and try again.");
        }
      }
    },
    [
      activeAccount,
      instance,
      isMsalAuthenticated,
      isSessionAuthenticated,
      purgeLocalSessionState,
    ],
  );

  const retryVerification = useCallback(() => {
    setAuthActionError(null);
    setSessionExpired(false);
    setExplicitlyLoggedOut(false);
    clearLoggedOutFlag();
    void identityQuery.refetch();
  }, [identityQuery]);

  const value = useMemo<AdminAuthContextValue>(() => {
    const displayName =
      identityQuery.data?.display_name || activeAccount?.name || activeAccount?.username || null;
    const signedInUsername = activeAccount?.username ?? identityQuery.data?.email ?? null;

    const makeValue = (
      partial: Omit<
        AdminAuthContextValue,
        | "signedInUsername"
        | "isHospitalAdmin"
        | "isSuperAdmin"
        | "availableWorkspaces"
        | "activeWorkspace"
        | "selectWorkspace"
        | "authError"
        | "hasMultipleCachedAccounts"
        | "signIn"
        | "completeLocalAdminLogin"
        | "switchAccount"
        | "clearAuthError"
        | "signOut"
        | "retryVerification"
      >,
      flags?: {
        isHospitalAdmin?: boolean;
        isSuperAdmin?: boolean;
        availableWorkspaces?: readonly AdminWorkspace[];
        activeWorkspace?: AdminWorkspace | null;
      },
    ): AdminAuthContextValue => ({
      ...partial,
      signedInUsername,
      isHospitalAdmin: flags?.isHospitalAdmin ?? false,
      isSuperAdmin: flags?.isSuperAdmin ?? false,
      availableWorkspaces: flags?.availableWorkspaces ?? [],
      activeWorkspace: flags?.activeWorkspace ?? null,
      selectWorkspace: setSelectedWorkspace,
      authError: authErrorInfo,
      hasMultipleCachedAccounts,
      signIn,
      completeLocalAdminLogin,
      switchAccount,
      clearAuthError,
      signOut,
      retryVerification,
    });

    if (isMsalLoggingOut) {
      return makeValue({
        status: "loading",
        principal: null,
        displayName,
        errorMessage: null,
        isSigningIn: false,
      });
    }

    if (isMsalInteractiveBusy && !identityQuery.data) {
      return makeValue({
        status: "loading",
        principal: null,
        displayName,
        errorMessage: null,
        isSigningIn: true,
      });
    }

    if (!isSessionAuthenticated || sessionExpired || explicitlyLoggedOut) {
      return makeValue({
        status: "unauthenticated",
        principal: null,
        displayName: null,
        errorMessage: authActionError,
        isSigningIn: false,
      });
    }

    if (identityQuery.isPending || (identityQuery.isFetching && !identityQuery.data)) {
      return makeValue({
        status: "loading",
        principal: null,
        displayName,
        errorMessage: null,
        isSigningIn: false,
      });
    }

    const isTerminalAuthError =
      identityQuery.isError &&
      identityQuery.error instanceof ApiRequestError &&
      (identityQuery.error.statusCode === 401 || identityQuery.error.statusCode === 403);

    if (identityQuery.isError && (!identityQuery.data || isTerminalAuthError)) {
      const err = identityQuery.error;
      const message = err instanceof Error ? err.message : "Unable to verify administrator access.";
      const lower = message.toLowerCase();

      if (err instanceof ApiRequestError && err.statusCode === 0) {
        const backendUnreachable: EntraAuthErrorInfo = {
          code: "backend_unavailable",
          title: "Backend API Unavailable",
          explanation:
            "Unable to reach the MediConnect FastAPI backend. The API server may not be running or the connection was refused.",
          suggestedAction:
            "Start or verify the FastAPI backend service and Azure SQL connectivity, then click Retry Verification.",
          isPermanentConfigError: false,
          allowRetry: true,
          allowSwitchAccount: false,
        };
        return {
          ...makeValue({
            status: "error",
            principal: null,
            displayName,
            errorMessage: backendUnreachable.explanation,
            isSigningIn: false,
          }),
          authError: backendUnreachable,
        };
      }

      if (err instanceof ApiRequestError && err.statusCode === 503) {
        const dbUnavailable: EntraAuthErrorInfo = {
          code: "service_unavailable",
          title: "Database or Backend Service Unavailable",
          explanation:
            "The MediConnect API is reachable, but Azure SQL Database or a required service is temporarily unavailable (HTTP 503).",
          suggestedAction:
            "Check Azure SQL Database status and firewall rules, wait a moment if Serverless is resuming, then click Retry Verification.",
          isPermanentConfigError: false,
          allowRetry: true,
          allowSwitchAccount: false,
        };
        return {
          ...makeValue({
            status: "error",
            principal: null,
            displayName,
            errorMessage: dbUnavailable.explanation,
            isSigningIn: false,
          }),
          authError: dbUnavailable,
        };
      }

      if (err instanceof ApiRequestError && err.statusCode === 401) {
        const invalidToken: EntraAuthErrorInfo = {
          code: "invalid_access_token",
          title: "Invalid or Expired Access Token",
          explanation:
            "The backend rejected your Microsoft Entra access token (HTTP 401). Please sign in again.",
          suggestedAction:
            "Click Continue with Microsoft or Switch Microsoft Account to obtain a fresh access token.",
          isPermanentConfigError: false,
          allowRetry: true,
          allowSwitchAccount: true,
        };
        return {
          ...makeValue({
            status: "error",
            principal: null,
            displayName,
            errorMessage: message || invalidToken.explanation,
            isSigningIn: false,
          }),
          authError: invalidToken,
        };
      }

      if (err instanceof ApiRequestError && err.statusCode === 403) {
        if (err.errorCode === "INVITATION_ACCEPTANCE_REQUIRED") {
          return makeValue({
            status: "invitation_pending",
            principal: null,
            displayName,
            errorMessage: message,
            isSigningIn: false,
          });
        }
        if (err.errorCode === "ACCOUNT_NOT_PROVISIONED") {
          return makeValue({
            status: "not_provisioned",
            principal: null,
            displayName,
            errorMessage: message,
            isSigningIn: false,
          });
        }
        if (lower.includes("mfa")) {
          return makeValue({
            status: "mfa_required",
            principal: null,
            displayName,
            errorMessage: message,
            isSigningIn: false,
          });
        }
        if (lower.includes("active") || lower.includes("disabled")) {
          return makeValue({
            status: "inactive_account",
            principal: null,
            displayName,
            errorMessage: message,
            isSigningIn: false,
          });
        }
        return makeValue({
          status: "forbidden_role",
          principal: null,
          displayName,
          errorMessage: message,
          isSigningIn: false,
        });
      }

      return makeValue({
        status: "error",
        principal: null,
        displayName,
        errorMessage: message,
        isSigningIn: false,
      });
    }

    const principal = identityQuery.data ?? null;
    if (!principal) {
      return makeValue({
        status: "error",
        principal: null,
        displayName,
        errorMessage: "Identity verification returned no principal.",
        isSigningIn: false,
      });
    }

    if ((principal.account_status ?? "Active") !== "Active") {
      return makeValue({
        status: "inactive_account",
        principal,
        displayName,
        errorMessage: "Your administrator account is not active.",
        isSigningIn: false,
      });
    }

    const isHospitalAdmin = principal.roles.includes("HospitalAdmin");
    const isSuperAdmin = principal.roles.includes("SuperAdmin");

    if (!isHospitalAdmin && !isSuperAdmin) {
      return makeValue({
        status: "forbidden_role",
        principal,
        displayName,
        errorMessage:
          "HospitalAdmin or SuperAdmin role is required. Doctor, Patient, and unrecognized roles cannot access the Admin Portal.",
        isSigningIn: false,
      });
    }

    if (!principal.mfa_verified && !hasLocalAdminSession) {
      return makeValue({
        status: "mfa_required",
        principal,
        displayName,
        errorMessage: "Multi-factor authentication (MFA) verification is required by the backend.",
        isSigningIn: false,
      });
    }

    const availableWorkspaces: AdminWorkspace[] = [
      ...(isSuperAdmin ? (["platform"] as const) : []),
      ...(isHospitalAdmin ? (["hospital"] as const) : []),
    ];
    const resolvedWorkspace: AdminWorkspace | null =
      availableWorkspaces.length === 1
        ? availableWorkspaces[0]!
        : selectedWorkspace && availableWorkspaces.includes(selectedWorkspace)
          ? selectedWorkspace
          : null;

    return makeValue(
      {
        status: "authorized",
        principal,
        displayName,
        errorMessage: authActionError,
        isSigningIn: false,
      },
      {
        isHospitalAdmin,
        isSuperAdmin,
        availableWorkspaces,
        activeWorkspace: resolvedWorkspace,
      },
    );
  }, [
    activeAccount,
    authActionError,
    authErrorInfo,
    clearAuthError,
    explicitlyLoggedOut,
    hasMultipleCachedAccounts,
    identityQuery.data,
    identityQuery.error,
    identityQuery.isError,
    identityQuery.isFetching,
    identityQuery.isPending,
    isMsalAuthenticated,
    isMsalInteractiveBusy,
    isMsalLoggingOut,
    retryVerification,
    selectedWorkspace,
    sessionExpired,
    signIn,
    signOut,
    switchAccount,
  ]);

  const handleActiveHospitalChange = useCallback((hospitalId: number | null) => {
    activeHospitalIdRef.current = hospitalId;
  }, []);

  const handleHospitalSwitch = useCallback(
    (nextHospitalId: number | null, prevHospitalId: number | null) => {
      activeHospitalIdRef.current = nextHospitalId;
      const isGlobalKey = (queryKey: readonly unknown[]) => {
        const root = queryKey[0];
        return root === "admin-identity-me" || root === "api-health";
      };
      void queryClient.cancelQueries({ predicate: (query) => !isGlobalKey(query.queryKey) });
      queryClient.removeQueries({ predicate: (query) => !isGlobalKey(query.queryKey) });
      void prevHospitalId;
    },
    [queryClient],
  );

  return (
    <AdminAuthContext.Provider value={value}>
      <TenantProvider
        key={activeAccount?.homeAccountId ?? "none"}
        principal={value.status === "authorized" ? value.principal : null}
        allowedRoles={ADMIN_TENANT_ROLES}
        onActiveHospitalChange={handleActiveHospitalChange}
        onHospitalSwitch={handleHospitalSwitch}
      >
        {children}
      </TenantProvider>
    </AdminAuthContext.Provider>
  );
}
