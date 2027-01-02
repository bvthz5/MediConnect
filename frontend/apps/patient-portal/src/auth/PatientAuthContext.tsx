import { InteractionStatus } from "@azure/msal-browser";
import { useIsAuthenticated, useMsal } from "@azure/msal-react";
import { ApiRequestError } from "@mediconnect/api-client";
import type {
  CurrentPrincipal,
  PatientLoginResponse,
  PatientProfile,
} from "@mediconnect/shared-types";
import { TenantProvider, useTenantContext } from "@mediconnect/ui";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useLayoutEffect,
  useMemo,
  useRef,
  useState,
  type ReactNode,
} from "react";
import {
  getEffectivePatientAccessToken,
  getStoredPatientLocalToken,
  patientApiClient,
  registerPatientHospitalIdProvider,
  registerPatientUnauthorizedHandler,
  setStoredPatientLocalToken,
} from "../lib/api";

export type PatientAuthStatus =
  | "loading"
  | "unauthenticated"
  | "onboarding_required"
  | "authenticated"
  | "wrong_role"
  | "inactive"
  | "error";

export interface PatientAuthContextValue {
  status: PatientAuthStatus;
  isAuthenticated: boolean;
  principal: CurrentPrincipal | null;
  profile: PatientProfile | null;
  authError: string | null;
  sessionExpired: boolean;
  hasLocalSession: boolean;
  signInWithPassword: (email: string, password: string) => Promise<PatientLoginResponse>;
  completeGoogleLogin: (code: string, state: string) => Promise<PatientLoginResponse>;
  setLocalSessionToken: (token: string) => void;
  refreshSession: () => Promise<void>;
  signOut: () => Promise<void>;
  clearAuthError: () => void;
}

const PatientAuthContext = createContext<PatientAuthContextValue | null>(null);
const PATIENT_TENANT_ROLES = ["Patient"] as const;

function PatientTenantHospitalSync({
  onSyncHospitalContext,
}: {
  onSyncHospitalContext: (hospitalId: number | null) => void;
}) {
  const { selectedHospitalId } = useTenantContext();
  useLayoutEffect(() => {
    onSyncHospitalContext(selectedHospitalId);
  });
  return null;
}

export function PatientAuthProvider({ children }: { children: ReactNode }) {
  const isMsalAuthenticated = useIsAuthenticated();
  const { instance, accounts, inProgress } = useMsal();
  const queryClient = useQueryClient();

  const [localToken, setLocalToken] = useState<string | null>(() =>
    typeof getStoredPatientLocalToken === "function" ? getStoredPatientLocalToken() : null,
  );
  const [authError, setAuthError] = useState<string | null>(null);
  const [sessionExpired, setSessionExpired] = useState(false);
  const activeHospitalIdRef = useRef<number | null>(null);

  const activeAccount = instance.getActiveAccount() ?? accounts[0] ?? null;
  const isMsalBusy = inProgress !== InteractionStatus.None;
  const hasLocalSession = Boolean(localToken);
  const hasAnySession = hasLocalSession || (isMsalAuthenticated && !isMsalBusy && activeAccount !== null);

  useEffect(() => {
    if (isMsalAuthenticated || hasLocalSession) {
      setSessionExpired(false);
    }
  }, [isMsalAuthenticated, hasLocalSession]);

  useLayoutEffect(() => {
    registerPatientHospitalIdProvider?.(() => activeHospitalIdRef.current);
    return () => {
      registerPatientHospitalIdProvider?.(null);
      activeHospitalIdRef.current = null;
    };
  }, []);

  useLayoutEffect(() => {
    registerPatientUnauthorizedHandler?.(() => {
      activeHospitalIdRef.current = null;
      setStoredPatientLocalToken?.(null);
      setLocalToken(null);
      setSessionExpired(true);
      setAuthError("Your session has expired. Please sign in again.");
      queryClient.clear();
    });
    return () => {
      registerPatientUnauthorizedHandler?.(null);
    };
  }, [queryClient]);

  const identityQueryKey = useMemo(
    () => [
      "patient-identity-me",
      hasLocalSession
        ? `local:${localToken?.slice(-12) ?? ""}`
        : (activeAccount?.homeAccountId ?? activeAccount?.username ?? "none"),
    ],
    [hasLocalSession, localToken, activeAccount?.homeAccountId, activeAccount?.username],
  );

  const identityQuery = useQuery({
    queryKey: identityQueryKey,
    queryFn: async () => {
      const token =
        typeof getEffectivePatientAccessToken === "function"
          ? await getEffectivePatientAccessToken()
          : "mock-token";
      if (!token) {
        throw new ApiRequestError({
          message: "Waiting for authentication access token.",
          statusCode: 401,
          errorCode: "token_unavailable",
          correlationId: null,
        });
      }
      return patientApiClient.getCurrentPrincipal();
    },
    enabled: hasAnySession && !sessionExpired,
    retry: false,
  });

  const isPatientRole = Boolean(identityQuery.data?.roles.includes("Patient"));
  const isAccountActive = (identityQuery.data?.account_status ?? "Active") === "Active";

  const profileQuery = useQuery({
    queryKey: ["patient-profile", identityQuery.data?.user_id ?? "none"],
    queryFn: () => patientApiClient.getMyPatientProfile(),
    enabled: hasAnySession && !sessionExpired && isPatientRole && isAccountActive,
    retry: false,
  });

  const setLocalSessionToken = useCallback(
    (token: string) => {
      setStoredPatientLocalToken(token);
      setLocalToken(token);
      setSessionExpired(false);
      setAuthError(null);
      void queryClient.invalidateQueries({ queryKey: ["patient-identity-me"] });
      void queryClient.invalidateQueries({ queryKey: ["patient-profile"] });
    },
    [queryClient],
  );

  const signInWithPassword = useCallback(
    async (email: string, password: string): Promise<PatientLoginResponse> => {
      setAuthError(null);
      const res = await patientApiClient.loginPatientWithPassword({ email, password });
      setStoredPatientLocalToken(res.access_token);
      setLocalToken(res.access_token);
      setSessionExpired(false);
      // Warm dashboard & notifications in parallel instead of blocking navigation
      void queryClient.prefetchQuery({
        queryKey: ["patient-dashboard", res.user_id],
        queryFn: () => patientApiClient.getPatientDashboard(),
      });
      void queryClient.prefetchQuery({
        queryKey: ["patient-notifications", res.user_id],
        queryFn: () => patientApiClient.getPatientNotifications(10),
      });
      return res;
    },
    [queryClient],
  );

  const completeGoogleLogin = useCallback(
    async (code: string, state: string): Promise<PatientLoginResponse> => {
      setAuthError(null);
      const res = await patientApiClient.completePatientGoogleCallback({ code, state });
      setStoredPatientLocalToken(res.access_token);
      setLocalToken(res.access_token);
      setSessionExpired(false);
      void queryClient.prefetchQuery({
        queryKey: ["patient-dashboard", res.user_id],
        queryFn: () => patientApiClient.getPatientDashboard(),
      });
      return res;
    },
    [queryClient],
  );

  const refreshSession = useCallback(async () => {
    await queryClient.invalidateQueries({ queryKey: ["patient-identity-me"] });
    await queryClient.invalidateQueries({ queryKey: ["patient-profile"] });
    await queryClient.invalidateQueries({ queryKey: ["patient-dashboard"] });
  }, [queryClient]);

  const signOut = useCallback(async () => {
    setAuthError(null);
    const hadToken =
      Boolean(typeof getStoredPatientLocalToken === "function" && getStoredPatientLocalToken()) ||
      isMsalAuthenticated;
    if (hadToken) {
      try {
        await patientApiClient.logoutSession();
      } catch {
        // Best-effort server token revocation
      }
    }
    activeHospitalIdRef.current = null;
    setStoredPatientLocalToken?.(null);
    setLocalToken(null);
    setSessionExpired(false);
    queryClient.clear();
    if (isMsalAuthenticated && activeAccount) {
      try {
        await instance.logoutRedirect({ account: activeAccount });
      } catch {
        // Ignore MSAL redirect failure when clearing local state
      }
    }
  }, [activeAccount, instance, isMsalAuthenticated, queryClient]);

  let status: PatientAuthStatus = "unauthenticated";
  if (isMsalBusy && !hasLocalSession) {
    status = "loading";
  } else if (hasAnySession && !sessionExpired) {
    if (identityQuery.isPending) {
      status = "loading";
    } else if (identityQuery.isError) {
      const err = identityQuery.error;
      if (err instanceof ApiRequestError && err.statusCode === 401) {
        status = hasLocalSession ? "unauthenticated" : "onboarding_required";
      } else {
        status = "error";
      }
    } else if (identityQuery.data) {
      if (!isPatientRole) {
        status = "wrong_role";
      } else if (!isAccountActive) {
        status = "inactive";
      } else if (profileQuery.isPending) {
        status = "loading";
      } else if (profileQuery.data && profileQuery.data.onboarding_completed === false) {
        status = "onboarding_required";
      } else {
        status = "authenticated";
      }
    }
  }

  const handleActiveHospitalChange = useCallback((hospitalId: number | null) => {
    activeHospitalIdRef.current = hospitalId;
  }, []);

  const handleHospitalSwitch = useCallback(
    (nextHospitalId: number | null, prevHospitalId: number | null) => {
      activeHospitalIdRef.current = nextHospitalId;
      void queryClient.cancelQueries({ queryKey: ["patient-appointments"] });
      if (prevHospitalId !== null) {
        queryClient.removeQueries({ queryKey: ["patient-appointments", prevHospitalId] });
      }
    },
    [queryClient],
  );

  const value = useMemo<PatientAuthContextValue>(
    () => ({
      status,
      isAuthenticated: status === "authenticated" || status === "onboarding_required",
      principal: identityQuery.data ?? null,
      profile: profileQuery.data ?? null,
      authError:
        authError ??
        (identityQuery.isError && identityQuery.error instanceof Error
          ? identityQuery.error.message
          : null),
      sessionExpired,
      hasLocalSession,
      signInWithPassword,
      completeGoogleLogin,
      setLocalSessionToken,
      refreshSession,
      signOut,
      clearAuthError: () => setAuthError(null),
    }),
    [
      status,
      identityQuery.data,
      identityQuery.isError,
      identityQuery.error,
      profileQuery.data,
      authError,
      sessionExpired,
      hasLocalSession,
      signInWithPassword,
      completeGoogleLogin,
      setLocalSessionToken,
      refreshSession,
      signOut,
    ],
  );

  return (
    <TenantProvider
      principal={identityQuery.data ?? null}
      allowedRoles={PATIENT_TENANT_ROLES}
      onActiveHospitalChange={handleActiveHospitalChange}
      onHospitalSwitch={handleHospitalSwitch}
    >
      <PatientTenantHospitalSync onSyncHospitalContext={handleActiveHospitalChange} />
      <PatientAuthContext.Provider value={value}>{children}</PatientAuthContext.Provider>
    </TenantProvider>
  );
}

export function usePatientAuth(): PatientAuthContextValue {
  const ctx = useContext(PatientAuthContext);
  if (!ctx) {
    throw new Error("usePatientAuth must be used inside PatientAuthProvider.");
  }
  return ctx;
}
