import { InteractionStatus } from "@azure/msal-browser";
import { useIsAuthenticated, useMsal } from "@azure/msal-react";
import { ApiRequestError } from "@mediconnect/api-client";
import type { CurrentPrincipal } from "@mediconnect/shared-types";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
  type ReactNode,
} from "react";
import { adminApiClient, registerAdminUnauthorizedHandler } from "../lib/api";
import { adminLoginRequest } from "./msalConfig";

export type AdminAuthStatus =
  | "loading"
  | "unauthenticated"
  | "authorized"
  | "forbidden_role"
  | "mfa_required"
  | "inactive_account"
  | "error";

export interface AdminAuthContextValue {
  status: AdminAuthStatus;
  principal: CurrentPrincipal | null;
  displayName: string | null;
  errorMessage: string | null;
  isSigningIn: boolean;
  signIn: () => Promise<void>;
  signOut: () => Promise<void>;
  retryVerification: () => void;
}

const AdminAuthContext = createContext<AdminAuthContextValue | null>(null);

export function AdminAuthProvider({ children }: { children: ReactNode }) {
  const isMsalAuthenticated = useIsAuthenticated();
  const { instance, accounts, inProgress } = useMsal();
  const queryClient = useQueryClient();

  const [authActionError, setAuthActionError] = useState<string | null>(null);
  const [sessionExpired, setSessionExpired] = useState(false);

  const activeAccount = instance.getActiveAccount() ?? accounts[0] ?? null;
  const isMsalBusy = inProgress !== InteractionStatus.None;

  useEffect(() => {
    if (isMsalAuthenticated) {
      setSessionExpired(false);
    }
  }, [isMsalAuthenticated]);

  useEffect(() => {
    registerAdminUnauthorizedHandler(() => {
      setSessionExpired(true);
      setAuthActionError("Your session has expired or is not provisioned. Please sign in again.");
      queryClient.removeQueries({ queryKey: ["admin-identity-me"] });
    });
    return () => {
      registerAdminUnauthorizedHandler(null);
    };
  }, [queryClient]);

  const identityQuery = useQuery({
    queryKey: ["admin-identity-me", activeAccount?.homeAccountId ?? "none"],
    queryFn: () => adminApiClient.getCurrentPrincipal(),
    enabled: isMsalAuthenticated && !isMsalBusy && !sessionExpired,
    retry: false,
  });

  const signIn = useCallback(async () => {
    setAuthActionError(null);
    setSessionExpired(false);
    try {
      await instance.loginRedirect(adminLoginRequest);
    } catch {
      setAuthActionError("Microsoft Entra sign-in was cancelled or could not be started.");
    }
  }, [instance]);

  const signOut = useCallback(async () => {
    setAuthActionError(null);
    setSessionExpired(false);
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

  const value = useMemo<AdminAuthContextValue>(() => {
    const displayName =
      identityQuery.data?.display_name || activeAccount?.name || activeAccount?.username || null;

    if (isMsalBusy) {
      return {
        status: "loading",
        principal: null,
        displayName,
        errorMessage: null,
        isSigningIn: true,
        signIn,
        signOut,
        retryVerification,
      };
    }

    if (!isMsalAuthenticated || sessionExpired) {
      return {
        status: "unauthenticated",
        principal: null,
        displayName: null,
        errorMessage: authActionError,
        isSigningIn: false,
        signIn,
        signOut,
        retryVerification,
      };
    }

    if (identityQuery.isPending || identityQuery.isFetching) {
      return {
        status: "loading",
        principal: null,
        displayName,
        errorMessage: null,
        isSigningIn: false,
        signIn,
        signOut,
        retryVerification,
      };
    }

    if (identityQuery.isError) {
      const err = identityQuery.error;
      const message = err instanceof Error ? err.message : "Unable to verify administrator access.";
      const lower = message.toLowerCase();

      if (err instanceof ApiRequestError && err.statusCode === 403) {
        if (lower.includes("mfa")) {
          return {
            status: "mfa_required",
            principal: null,
            displayName,
            errorMessage: message,
            isSigningIn: false,
            signIn,
            signOut,
            retryVerification,
          };
        }
        if (lower.includes("active") || lower.includes("disabled")) {
          return {
            status: "inactive_account",
            principal: null,
            displayName,
            errorMessage: message,
            isSigningIn: false,
            signIn,
            signOut,
            retryVerification,
          };
        }
        return {
          status: "forbidden_role",
          principal: null,
          displayName,
          errorMessage: message,
          isSigningIn: false,
          signIn,
          signOut,
          retryVerification,
        };
      }

      return {
        status: "error",
        principal: null,
        displayName,
        errorMessage: message,
        isSigningIn: false,
        signIn,
        signOut,
        retryVerification,
      };
    }

    const principal = identityQuery.data ?? null;
    if (!principal) {
      return {
        status: "error",
        principal: null,
        displayName,
        errorMessage: "Identity verification returned no principal.",
        isSigningIn: false,
        signIn,
        signOut,
        retryVerification,
      };
    }

    if ((principal.account_status ?? "Active") !== "Active") {
      return {
        status: "inactive_account",
        principal,
        displayName,
        errorMessage: "Your administrator account is not active.",
        isSigningIn: false,
        signIn,
        signOut,
        retryVerification,
      };
    }

    if (!principal.roles.includes("Admin")) {
      return {
        status: "forbidden_role",
        principal,
        displayName,
        errorMessage:
          "Hospital Administrator role is required. Doctor and Patient accounts cannot access the Admin Portal.",
        isSigningIn: false,
        signIn,
        signOut,
        retryVerification,
      };
    }

    if (!principal.mfa_verified) {
      return {
        status: "mfa_required",
        principal,
        displayName,
        errorMessage: "Multi-factor authentication (MFA) verification is required by the backend.",
        isSigningIn: false,
        signIn,
        signOut,
        retryVerification,
      };
    }

    return {
      status: "authorized",
      principal,
      displayName,
      errorMessage: authActionError,
      isSigningIn: false,
      signIn,
      signOut,
      retryVerification,
    };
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
    retryVerification,
    sessionExpired,
    signIn,
    signOut,
  ]);

  return <AdminAuthContext.Provider value={value}>{children}</AdminAuthContext.Provider>;
}

export function useAdminAuth(): AdminAuthContextValue {
  const ctx = useContext(AdminAuthContext);
  if (!ctx) {
    throw new Error("useAdminAuth must be used within AdminAuthProvider.");
  }
  return ctx;
}
