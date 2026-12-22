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
  doctorApiClient,
  registerDoctorHospitalIdProvider,
  registerDoctorUnauthorizedHandler,
} from "../lib/api";
import { acquireDoctorApiAccessToken, doctorLoginRequest } from "./msalConfig";
import {
  DoctorAuthContext,
  type DoctorAuthContextValue,
  type DoctorAuthStatus,
} from "./useDoctorAuth";

export type { DoctorAuthContextValue, DoctorAuthStatus };

const DOCTOR_TENANT_ROLES = ["Doctor"] as const;

export function DoctorAuthProvider({ children }: { children: ReactNode }) {
  const isMsalAuthenticated = useIsAuthenticated();
  const { instance, accounts, inProgress } = useMsal();
  const queryClient = useQueryClient();

  const [authActionError, setAuthActionError] = useState<string | null>(null);
  const [sessionExpired, setSessionExpired] = useState(false);
  const [isRedirecting, setIsRedirecting] = useState(false);
  const activeHospitalIdRef = useRef<number | null>(null);

  const activeAccount = instance.getActiveAccount() ?? accounts[0] ?? null;
  const isMsalBusy = inProgress !== InteractionStatus.None;

  useEffect(() => {
    if (isMsalAuthenticated) {
      setSessionExpired(false);
    }
  }, [isMsalAuthenticated]);

  useLayoutEffect(() => {
    registerDoctorHospitalIdProvider?.(() => activeHospitalIdRef.current);
    return () => {
      registerDoctorHospitalIdProvider?.(null);
      activeHospitalIdRef.current = null;
    };
  }, []);

  useLayoutEffect(() => {
    registerDoctorUnauthorizedHandler?.(() => {
      activeHospitalIdRef.current = null;
      setSessionExpired(true);
      setAuthActionError("Your Microsoft Entra session has expired. Please sign in again.");
      queryClient.clear();
    });
    return () => {
      registerDoctorUnauthorizedHandler?.(null);
    };
  }, [queryClient]);

  const identityQuery = useQuery({
    queryKey: [
      "doctor-identity-me",
      activeAccount?.homeAccountId ?? activeAccount?.username ?? "none",
    ],
    queryFn: async () => {
      const token = await acquireDoctorApiAccessToken();
      if (!token) {
        throw new ApiRequestError({
          message: "Waiting for Microsoft Entra access token acquisition.",
          statusCode: 401,
          errorCode: "token_unavailable",
          correlationId: null,
        });
      }
      return doctorApiClient.getCurrentPrincipal();
    },
    enabled: isMsalAuthenticated && !isMsalBusy && !sessionExpired && activeAccount !== null,
    retry: false,
  });

  const signIn = useCallback(
    async (loginHint?: string) => {
      setAuthActionError(null);
      setSessionExpired(false);
      setIsRedirecting(true);
      const trimmedHint = loginHint?.trim();
      try {
        await instance.loginRedirect({
          ...doctorLoginRequest,
          ...(trimmedHint ? { loginHint: trimmedHint } : {}),
        });
      } catch {
        setIsRedirecting(false);
        setAuthActionError(
          "Microsoft Entra sign-in was cancelled or could not start. Please try again.",
        );
      }
    },
    [instance],
  );

  const signOut = useCallback(async () => {
    activeHospitalIdRef.current = null;
    setAuthActionError(null);
    setSessionExpired(false);
    setIsRedirecting(false);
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
    setSessionExpired(false);
    void identityQuery.refetch();
  }, [identityQuery]);

  const value = useMemo<DoctorAuthContextValue>(() => {
    const displayName =
      identityQuery.data?.display_name || activeAccount?.name || activeAccount?.username || null;

    const makeValue = (
      partial: DoctorAuthContextValue,
    ): DoctorAuthContextValue => partial;

    if (isMsalBusy || isRedirecting) {
      return makeValue({
        status: "loading",
        principal: null,
        displayName,
        errorMessage: null,
        isSigningIn: true,
        signIn,
        signOut,
        retryVerification,
      });
    }

    if (!isMsalAuthenticated || sessionExpired) {
      return makeValue({
        status: "unauthenticated",
        principal: null,
        displayName: null,
        errorMessage: authActionError,
        isSigningIn: false,
        signIn,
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
            signOut,
            retryVerification,
          });
        }

        if (err.statusCode === 403) {
          if (err.errorCode === "ACCOUNT_NOT_PROVISIONED") {
            return makeValue({
              status: "not_provisioned",
              principal: null,
              displayName,
              errorMessage: message,
              isSigningIn: false,
              signIn,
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
        signOut,
        retryVerification,
      });
    }

    if ((principal.account_status ?? "Active") !== "Active") {
      return makeValue({
        status: "inactive_account",
        principal,
        displayName,
        errorMessage: "Your doctor account is deactivated or pending activation.",
        isSigningIn: false,
        signIn,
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
        signOut,
        retryVerification,
      });
    }

    if (!principal.mfa_verified) {
      return makeValue({
        status: "mfa_required",
        principal,
        displayName,
        errorMessage:
          "Verified Multi-Factor Authentication (MFA) is mandatory for Doctors. Sign out and re-authenticate with MFA.",
        isSigningIn: false,
        signIn,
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
      signOut,
      retryVerification,
    });
  }, [
    activeAccount,
    authActionError,
    identityQuery.data,
    identityQuery.error,
    identityQuery.isError,
    identityQuery.isFetching,
    identityQuery.isPending,
    isMsalAuthenticated,
    isMsalBusy,
    isRedirecting,
    retryVerification,
    sessionExpired,
    signIn,
    signOut,
  ]);

  const handleActiveHospitalChange = useCallback((hospitalId: number | null) => {
    activeHospitalIdRef.current = hospitalId;
  }, []);

  const handleHospitalSwitch = useCallback(
    (nextHospitalId: number | null, prevHospitalId: number | null) => {
      activeHospitalIdRef.current = nextHospitalId;
      void queryClient.cancelQueries({ queryKey: ["doctor-schedule"] });
      void queryClient.cancelQueries({ queryKey: ["doctor-patients"] });
      if (prevHospitalId !== null) {
        queryClient.removeQueries({ queryKey: ["doctor-schedule", prevHospitalId] });
        queryClient.removeQueries({ queryKey: ["doctor-patients", prevHospitalId] });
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
        {children}
      </TenantProvider>
    </DoctorAuthContext.Provider>
  );
}
