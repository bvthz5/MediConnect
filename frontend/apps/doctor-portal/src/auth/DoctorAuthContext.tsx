import { InteractionStatus } from "@azure/msal-browser";
import { useIsAuthenticated, useMsal } from "@azure/msal-react";
import { ApiRequestError } from "@mediconnect/api-client";
import { TenantProvider, useTenantContext } from "@mediconnect/ui";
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
  doctorApiClient,
  getEffectiveDoctorAccessToken,
  getStoredDoctorLocalToken,
  registerDoctorHospitalIdProvider,
  registerDoctorUnauthorizedHandler,
  setStoredDoctorLocalToken,
} from "../lib/api";
import { formatDoctorDisplayName } from "../utils/doctorName";
import { doctorLoginRequest } from "./msalConfig";
import {
  DoctorAuthContext,
  type DoctorAuthContextValue,
  type DoctorAuthStatus,
} from "./useDoctorAuth";

export type { DoctorAuthContextValue, DoctorAuthStatus };

const DOCTOR_TENANT_ROLES = ["Doctor"] as const;

function DoctorTenantHospitalSync({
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

export function DoctorAuthProvider({ children }: { children: ReactNode }) {
  const isMsalAuthenticated = useIsAuthenticated();
  const { instance, accounts, inProgress } = useMsal();
  const queryClient = useQueryClient();

  const [localToken, setLocalToken] = useState<string | null>(() => getStoredDoctorLocalToken());
  const [authActionError, setAuthActionError] = useState<string | null>(null);
  const [authOverrideStatus, setAuthOverrideStatus] = useState<DoctorAuthStatus | null>(null);
  const [sessionExpired, setSessionExpired] = useState(false);
  const [isRedirecting, setIsRedirecting] = useState(false);
  const [isPasswordSigningIn, setIsPasswordSigningIn] = useState(false);
  const activeHospitalIdRef = useRef<number | null>(null);
  const hospitalIdProviderRef = useRef<() => number | null>(() => activeHospitalIdRef.current);

  const activeAccount = instance.getActiveAccount() ?? accounts[0] ?? null;
  const isMsalBusy = inProgress !== InteractionStatus.None;
  const hasLocalSession = Boolean(localToken);

  useEffect(() => {
    if (isMsalAuthenticated || hasLocalSession) {
      setSessionExpired(false);
    }
  }, [isMsalAuthenticated, hasLocalSession]);

  useLayoutEffect(() => {
    const provider = hospitalIdProviderRef.current;
    registerDoctorHospitalIdProvider?.(provider);
    return () => {
      registerDoctorHospitalIdProvider?.(null);
    };
  }, []);

  useLayoutEffect(() => {
    registerDoctorUnauthorizedHandler?.(() => {
      activeHospitalIdRef.current = null;
      setStoredDoctorLocalToken(null);
      setLocalToken(null);
      setSessionExpired(true);
      setAuthOverrideStatus(null);
      setAuthActionError("Your authentication session has expired. Please sign in again.");
      queryClient.clear();
    });
    return () => {
      registerDoctorUnauthorizedHandler?.(null);
    };
  }, [queryClient]);

  const identityQuery = useQuery({
    queryKey: [
      "doctor-identity-me",
      hasLocalSession
        ? `local:${localToken?.slice(-12) ?? ""}`
        : (activeAccount?.homeAccountId ?? activeAccount?.username ?? "none"),
    ],
    queryFn: async () => {
      const token = await getEffectiveDoctorAccessToken();
      if (!token) {
        throw new ApiRequestError({
          message: "Waiting for authentication access token.",
          statusCode: 401,
          errorCode: "token_unavailable",
          correlationId: null,
        });
      }
      return doctorApiClient.getCurrentPrincipal();
    },
    enabled:
      (hasLocalSession || (isMsalAuthenticated && !isMsalBusy && activeAccount !== null)) &&
      !sessionExpired,
    retry: false,
  });

  const signIn = useCallback(
    async (loginHint?: string) => {
      setAuthActionError(null);
      setAuthOverrideStatus(null);
      setSessionExpired(false);
      setIsRedirecting(true);
      const trimmedHint = loginHint?.trim();
      try {
        await instance.loginRedirect({
          ...doctorLoginRequest,
          ...(trimmedHint ? { loginHint: trimmedHint } : { prompt: "select_account" }),
        });
      } catch (err) {
        setIsRedirecting(false);
        const code =
          typeof err === "object" && err !== null && "errorCode" in err
            ? String((err as { errorCode?: unknown }).errorCode ?? "")
            : "";
        const msg = err instanceof Error ? err.message : "";
        if (code === "user_cancelled") {
          setAuthActionError(
            "Microsoft Entra sign-in was cancelled. You can try again or use another sign-in method.",
          );
        } else if (code === "interaction_in_progress") {
          setAuthActionError(
            "A Microsoft sign-in prompt is already in progress. Complete or close it and try again.",
          );
        } else if (msg.includes("AADSTS50011") || code.includes("redirect_uri")) {
          setAuthActionError(
            "Microsoft Entra redirect URI mismatch. Verify http://localhost:5174 is registered in Entra.",
          );
        } else if (msg.includes("AADSTS50020")) {
          setAuthActionError(
            "This Microsoft account was not found in the hospital's Entra directory. Accept your guest invitation first or choose another account.",
          );
        } else {
          setAuthActionError(
            "Unable to complete Microsoft Entra sign-in. Verify your directory account or try another sign-in method.",
          );
        }
      }
    },
    [instance],
  );

  const signInWithPassword = useCallback(
    async (email: string, password: string) => {
      setAuthActionError(null);
      setAuthOverrideStatus(null);
      setSessionExpired(false);
      setIsPasswordSigningIn(true);
      try {
        const res = await doctorApiClient.doctorLoginWithPassword({ email, password });
        if (typeof instance.setActiveAccount === "function") {
          instance.setActiveAccount(null);
        }
        setStoredDoctorLocalToken(res.access_token);
        setLocalToken(res.access_token);
        queryClient.removeQueries({ queryKey: ["doctor-identity-me"] });
        await queryClient.invalidateQueries({ queryKey: ["doctor-identity-me"] });
      } catch (err) {
        setStoredDoctorLocalToken(null);
        setLocalToken(null);
        if (err instanceof ApiRequestError) {
          if (err.errorCode === "ACCOUNT_PENDING_ACTIVATION") {
            setAuthOverrideStatus("not_provisioned");
          } else if (err.errorCode === "ACCOUNT_SUSPENDED") {
            setAuthOverrideStatus("suspended_account");
          } else if (err.errorCode === "ACCOUNT_INACTIVE" || err.errorCode === "DOCTOR_INACTIVE") {
            setAuthOverrideStatus("inactive_account");
          }
          setAuthActionError(err.message);
        } else {
          setAuthActionError("Unable to sign in. Please check your credentials and try again.");
        }
      } finally {
        setIsPasswordSigningIn(false);
      }
    },
    [instance, queryClient],
  );

  const completePasswordChange = useCallback(
    async (newAccessToken: string) => {
      if (typeof instance.setActiveAccount === "function") {
        instance.setActiveAccount(null);
      }
      setStoredDoctorLocalToken(newAccessToken);
      setLocalToken(newAccessToken);
      setAuthActionError(null);
      setAuthOverrideStatus(null);
      queryClient.removeQueries({ queryKey: ["doctor-identity-me"] });
      await queryClient.invalidateQueries({ queryKey: ["doctor-identity-me"] });
    },
    [instance, queryClient],
  );

  const signOut = useCallback(async () => {
    activeHospitalIdRef.current = null;
    setAuthActionError(null);
    setAuthOverrideStatus(null);
    setSessionExpired(false);
    setIsRedirecting(false);

    const wasLocal = Boolean(getStoredDoctorLocalToken());
    if (wasLocal) {
      try {
        await doctorApiClient.logoutSession();
      } catch {
        // Ignore network errors during sign-out cleanup
      }
      if (typeof instance.setActiveAccount === "function") {
        instance.setActiveAccount(null);
      }
      setStoredDoctorLocalToken(null);
      setLocalToken(null);
      queryClient.clear();
      return;
    }

    queryClient.clear();
    try {
      await instance.logoutRedirect({
        account: activeAccount ?? undefined,
      });
    } catch {
      setAuthActionError("Unable to complete sign-out. Please refresh and try again.");
    }
  }, [activeAccount, instance, queryClient]);

  const retryVerification = useCallback(() => {
    setAuthActionError(null);
    setAuthOverrideStatus(null);
    setSessionExpired(false);
    void identityQuery.refetch();
  }, [identityQuery]);

  const value = useMemo<DoctorAuthContextValue>(() => {
    const displayName = formatDoctorDisplayName(
      identityQuery.data?.display_name || activeAccount?.name || activeAccount?.username,
    );

    const makeValue = (partial: DoctorAuthContextValue): DoctorAuthContextValue => partial;

    if (isMsalBusy || isRedirecting || isPasswordSigningIn) {
      return makeValue({
        status: "loading",
        principal: null,
        displayName,
        errorMessage: null,
        isSigningIn: true,
        signIn,
        signInWithPassword,
        completePasswordChange,
        signOut,
        retryVerification,
      });
    }

    if ((!isMsalAuthenticated && !hasLocalSession) || sessionExpired) {
      return makeValue({
        status: authOverrideStatus ?? "unauthenticated",
        principal: null,
        displayName: null,
        errorMessage: authActionError,
        isSigningIn: false,
        signIn,
        signInWithPassword,
        completePasswordChange,
        signOut,
        retryVerification,
      });
    }

    if (identityQuery.isPending || identityQuery.isFetching) {
      return makeValue({
        status: "loading",
        principal: null,
        displayName,
        errorMessage: null,
        isSigningIn: false,
        signIn,
        signInWithPassword,
        completePasswordChange,
        signOut,
        retryVerification,
      });
    }

    if (identityQuery.isError) {
      const err = identityQuery.error;
      const message = err instanceof Error ? err.message : "Unable to verify doctor access.";
      const lower = message.toLowerCase();

      if (err instanceof ApiRequestError) {
        if (err.statusCode === 401) {
          return makeValue({
            status: "unauthenticated",
            principal: null,
            displayName: null,
            errorMessage:
              err.errorCode === "token_unavailable"
                ? "Your authentication session has expired. Please sign in again."
                : message,
            isSigningIn: false,
            signIn,
            signInWithPassword,
            completePasswordChange,
            signOut,
            retryVerification,
          });
        }

        if (err.statusCode === 403) {
          if (err.errorCode === "PASSWORD_CHANGE_REQUIRED") {
            return makeValue({
              status: "password_change_required",
              principal: null,
              displayName,
              errorMessage: message,
              isSigningIn: false,
              signIn,
              signInWithPassword,
              completePasswordChange,
              signOut,
              retryVerification,
            });
          }
          if (err.errorCode === "ACCOUNT_NOT_PROVISIONED") {
            return makeValue({
              status: "not_provisioned",
              principal: null,
              displayName,
              errorMessage: message,
              isSigningIn: false,
              signIn,
              signInWithPassword,
              completePasswordChange,
              signOut,
              retryVerification,
            });
          }
          if (lower.includes("suspended")) {
            return makeValue({
              status: "suspended_account",
              principal: null,
              displayName,
              errorMessage: message,
              isSigningIn: false,
              signIn,
              signInWithPassword,
              completePasswordChange,
              signOut,
              retryVerification,
            });
          }
          if (lower.includes("mfa")) {
            return makeValue({
              status: "mfa_required",
              principal: null,
              displayName,
              errorMessage: message,
              isSigningIn: false,
              signIn,
              signInWithPassword,
              completePasswordChange,
              signOut,
              retryVerification,
            });
          }
          if (lower.includes("active") || lower.includes("disabled") || lower.includes("pending")) {
            return makeValue({
              status: "inactive_account",
              principal: null,
              displayName,
              errorMessage: message,
              isSigningIn: false,
              signIn,
              signInWithPassword,
              completePasswordChange,
              signOut,
              retryVerification,
            });
          }
          return makeValue({
            status: "forbidden_role",
            principal: null,
            displayName,
            errorMessage: message,
            isSigningIn: false,
            signIn,
            signInWithPassword,
            completePasswordChange,
            signOut,
            retryVerification,
          });
        }

        if (err.statusCode >= 500 || err.statusCode === 0) {
          return makeValue({
            status: "service_unavailable",
            principal: null,
            displayName,
            errorMessage:
              "MediConnect authentication verification service is temporarily unavailable. Please try again.",
            isSigningIn: false,
            signIn,
            signInWithPassword,
            completePasswordChange,
            signOut,
            retryVerification,
          });
        }
      }

      return makeValue({
        status: "error",
        principal: null,
        displayName,
        errorMessage: message,
        isSigningIn: false,
        signIn,
        signInWithPassword,
        completePasswordChange,
        signOut,
        retryVerification,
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
        signIn,
        signInWithPassword,
        completePasswordChange,
        signOut,
        retryVerification,
      });
    }

    if (principal.must_change_password) {
      return makeValue({
        status: "password_change_required",
        principal,
        displayName,
        errorMessage: null,
        isSigningIn: false,
        signIn,
        signInWithPassword,
        completePasswordChange,
        signOut,
        retryVerification,
      });
    }

    if ((principal.account_status ?? "Active") !== "Active") {
      return makeValue({
        status:
          principal.account_status === "Suspended" ? "suspended_account" : "inactive_account",
        principal,
        displayName,
        errorMessage:
          principal.account_status === "Suspended"
            ? "Your doctor account is currently suspended. Contact your Hospital Administrator."
            : "Your doctor account is deactivated or pending activation.",
        isSigningIn: false,
        signIn,
        signInWithPassword,
        completePasswordChange,
        signOut,
        retryVerification,
      });
    }

    if (!principal.roles.includes("Doctor")) {
      return makeValue({
        status: "forbidden_role",
        principal,
        displayName,
        errorMessage:
          "Doctor role is required. Administrator and Patient accounts cannot access the Doctor Portal.",
        isSigningIn: false,
        signIn,
        signInWithPassword,
        completePasswordChange,
        signOut,
        retryVerification,
      });
    }

    const effectiveMfaRequired =
      principal.mfa_required ??
      (principal.auth_method !== "local_password" && principal.auth_method !== "google_oauth");
    if (effectiveMfaRequired && !principal.mfa_verified) {
      const isAppAuth =
        principal.auth_method === "local_password" || principal.auth_method === "google_oauth";
      return makeValue({
        status: "mfa_required",
        principal,
        displayName,
        errorMessage: isAppAuth
          ? "Complete two-factor authentication to continue to your clinical workspace."
          : "Verified Multi-Factor Authentication (MFA) is mandatory for Doctors. Sign out and re-authenticate with MFA.",
        isSigningIn: false,
        signIn,
        signInWithPassword,
        completePasswordChange,
        signOut,
        retryVerification,
      });
    }

    return makeValue({
      status: "authorized",
      principal,
      displayName,
      errorMessage: authActionError,
      isSigningIn: false,
      signIn,
      signInWithPassword,
      completePasswordChange,
      signOut,
      retryVerification,
    });
  }, [
    activeAccount,
    authActionError,
    authOverrideStatus,
    completePasswordChange,
    hasLocalSession,
    identityQuery.data,
    identityQuery.error,
    identityQuery.isError,
    identityQuery.isFetching,
    identityQuery.isPending,
    isMsalAuthenticated,
    isMsalBusy,
    isPasswordSigningIn,
    isRedirecting,
    retryVerification,
    sessionExpired,
    signIn,
    signInWithPassword,
    signOut,
  ]);

  const syncHospitalContext = useCallback((hospitalId: number | null) => {
    activeHospitalIdRef.current = hospitalId;
    registerDoctorHospitalIdProvider?.(hospitalIdProviderRef.current);
  }, []);

  const handleActiveHospitalChange = useCallback((hospitalId: number | null) => {
    activeHospitalIdRef.current = hospitalId;
  }, []);

  const handleHospitalSwitch = useCallback(
    (nextHospitalId: number | null, prevHospitalId: number | null) => {
      activeHospitalIdRef.current = nextHospitalId;
      void queryClient.cancelQueries({ queryKey: ["doctor-schedule"] });
      void queryClient.cancelQueries({ queryKey: ["doctor-availability-requests"] });
      void queryClient.cancelQueries({ queryKey: ["doctor-appointments"] });
      void queryClient.cancelQueries({ queryKey: ["doctor-patients"] });
      void queryClient.cancelQueries({ queryKey: ["doctor-consultations"] });
      void queryClient.cancelQueries({ queryKey: ["doctor-prescriptions"] });
      void queryClient.cancelQueries({ queryKey: ["doctor-profile"] });
      if (prevHospitalId !== null) {
        queryClient.removeQueries({ queryKey: ["doctor-schedule", prevHospitalId] });
        queryClient.removeQueries({
          queryKey: ["doctor-availability-requests", prevHospitalId],
        });
        queryClient.removeQueries({ queryKey: ["doctor-appointments", prevHospitalId] });
        queryClient.removeQueries({ queryKey: ["doctor-patients", prevHospitalId] });
        queryClient.removeQueries({ queryKey: ["doctor-consultations", prevHospitalId] });
        queryClient.removeQueries({ queryKey: ["doctor-prescriptions", prevHospitalId] });
        queryClient.removeQueries({ queryKey: ["doctor-profile", prevHospitalId] });
      }
    },
    [queryClient],
  );

  return (
    <DoctorAuthContext.Provider value={value}>
      <TenantProvider
        principal={value.status === "authorized" ? value.principal : null}
        allowedRoles={DOCTOR_TENANT_ROLES}
        onActiveHospitalChange={handleActiveHospitalChange}
        onHospitalSwitch={handleHospitalSwitch}
      >
        <DoctorTenantHospitalSync onSyncHospitalContext={syncHospitalContext} />
        {children}
      </TenantProvider>
    </DoctorAuthContext.Provider>
  );
}
