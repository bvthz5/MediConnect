import { InteractionStatus } from "@azure/msal-browser";
import { useIsAuthenticated, useMsal } from "@azure/msal-react";
import { ApiRequestError } from "@mediconnect/api-client";
import type { CurrentPrincipal } from "@mediconnect/shared-types";
import { TenantProvider } from "@mediconnect/ui";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import {
  createContext,
  useCallback,
  useContext,
  useEffect,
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
import { adminLoginRequest } from "./msalConfig";

export type AdminAuthStatus =
  | "loading"
  | "unauthenticated"
  | "authorized"
  | "forbidden_role"
  | "mfa_required"
  | "inactive_account"
  | "error";

export type AdminWorkspace = "platform" | "hospital";

export interface AdminAuthContextValue {
  status: AdminAuthStatus;
  principal: CurrentPrincipal | null;
  displayName: string | null;
  isHospitalAdmin: boolean;
  isSuperAdmin: boolean;
  availableWorkspaces: readonly AdminWorkspace[];
  activeWorkspace: AdminWorkspace | null;
  selectWorkspace: (workspace: AdminWorkspace | null) => void;
  errorMessage: string | null;
  isSigningIn: boolean;
  signIn: () => Promise<void>;
  signOut: () => Promise<void>;
  retryVerification: () => void;
}

const AdminAuthContext = createContext<AdminAuthContextValue | null>(null);

const ADMIN_TENANT_ROLES = ["HospitalAdmin"] as const;

export function AdminAuthProvider({ children }: { children: ReactNode }) {
  const isMsalAuthenticated = useIsAuthenticated();
  const { instance, accounts, inProgress } = useMsal();
  const queryClient = useQueryClient();

  const [authActionError, setAuthActionError] = useState<string | null>(null);
  const [sessionExpired, setSessionExpired] = useState(false);
  const [selectedWorkspace, setSelectedWorkspace] = useState<AdminWorkspace | null>(null);
  const activeHospitalIdRef = useRef<number | null>(null);

  const activeAccount = instance.getActiveAccount() ?? accounts[0] ?? null;
  const isMsalBusy = inProgress !== InteractionStatus.None;

  useEffect(() => {
    if (isMsalAuthenticated) {
      setSessionExpired(false);
    }
  }, [isMsalAuthenticated]);

  useEffect(() => {
    registerAdminHospitalIdProvider?.(() => activeHospitalIdRef.current);
    return () => {
      registerAdminHospitalIdProvider?.(null);
      activeHospitalIdRef.current = null;
    };
  }, []);

  useEffect(() => {
    registerAdminUnauthorizedHandler(() => {
      activeHospitalIdRef.current = null;
      setSelectedWorkspace(null);
      setSessionExpired(true);
      setAuthActionError("Your session has expired or is not provisioned. Please sign in again.");
      queryClient.clear();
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
    activeHospitalIdRef.current = null;
    setSelectedWorkspace(null);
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

    const makeValue = (
      partial: Omit<
        AdminAuthContextValue,
        | "isHospitalAdmin"
        | "isSuperAdmin"
        | "availableWorkspaces"
        | "activeWorkspace"
        | "selectWorkspace"
        | "signIn"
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
      isHospitalAdmin: flags?.isHospitalAdmin ?? false,
      isSuperAdmin: flags?.isSuperAdmin ?? false,
      availableWorkspaces: flags?.availableWorkspaces ?? [],
      activeWorkspace: flags?.activeWorkspace ?? null,
      selectWorkspace: setSelectedWorkspace,
      signIn,
      signOut,
      retryVerification,
    });

    if (isMsalBusy) {
      return makeValue({
        status: "loading",
        principal: null,
        displayName,
        errorMessage: null,
        isSigningIn: true,
      });
    }

    if (!isMsalAuthenticated || sessionExpired) {
      return makeValue({
        status: "unauthenticated",
        principal: null,
        displayName: null,
        errorMessage: authActionError,
        isSigningIn: false,
      });
    }

    if (identityQuery.isPending || identityQuery.isFetching) {
      return makeValue({
        status: "loading",
        principal: null,
        displayName,
        errorMessage: null,
        isSigningIn: false,
      });
    }

    if (identityQuery.isError) {
      const err = identityQuery.error;
      const message = err instanceof Error ? err.message : "Unable to verify administrator access.";
      const lower = message.toLowerCase();

      if (err instanceof ApiRequestError && err.statusCode === 403) {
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

    if (!principal.mfa_verified) {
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
    identityQuery.data,
    identityQuery.error,
    identityQuery.isError,
    identityQuery.isFetching,
    identityQuery.isPending,
    isMsalAuthenticated,
    isMsalBusy,
    retryVerification,
    selectedWorkspace,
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
      void queryClient.cancelQueries({ queryKey: ["admin-dashboard"] });
      void queryClient.cancelQueries({ queryKey: ["hospital-configuration"] });
      void queryClient.cancelQueries({ queryKey: ["admin", "hospital"] });
      if (prevHospitalId !== null) {
        queryClient.removeQueries({ queryKey: ["admin-dashboard", prevHospitalId] });
        queryClient.removeQueries({ queryKey: ["hospital-configuration", prevHospitalId] });
        queryClient.removeQueries({ queryKey: ["admin", "hospital", prevHospitalId] });
      }
    },
    [queryClient],
  );

  return (
    <AdminAuthContext.Provider value={value}>
      <TenantProvider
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

export function useAdminAuth(): AdminAuthContextValue {
  const ctx = useContext(AdminAuthContext);
  if (!ctx) {
    throw new Error("useAdminAuth must be used within AdminAuthProvider.");
  }
  return ctx;
}
