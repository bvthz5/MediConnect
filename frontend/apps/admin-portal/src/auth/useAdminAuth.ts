import type { CurrentPrincipal } from "@mediconnect/shared-types";
import { createContext, useContext } from "react";
import type { EntraAuthErrorInfo } from "./authErrors";

export type AdminAuthStatus =
  | "loading"
  | "unauthenticated"
  | "authorized"
  | "invitation_pending"
  | "not_provisioned"
  | "forbidden_role"
  | "mfa_required"
  | "inactive_account"
  | "error";

export type AdminWorkspace = "platform" | "hospital";

export interface AdminAuthContextValue {
  status: AdminAuthStatus;
  principal: CurrentPrincipal | null;
  displayName: string | null;
  signedInUsername?: string | null;
  isHospitalAdmin: boolean;
  isSuperAdmin: boolean;
  availableWorkspaces: readonly AdminWorkspace[];
  activeWorkspace: AdminWorkspace | null;
  selectWorkspace: (workspace: AdminWorkspace | null) => void;
  errorMessage: string | null;
  authError: EntraAuthErrorInfo | null;
  hasMultipleCachedAccounts: boolean;
  isSigningIn: boolean;
  signIn: () => Promise<void>;
  completeLocalAdminLogin?: (token: string) => void;
  switchAccount: () => Promise<void>;
  clearAuthError: () => void;
  signOut: (reason?: string) => Promise<void>;
  retryVerification: () => void;
}

export const AdminAuthContext = createContext<AdminAuthContextValue | null>(null);

export function useAdminAuth(): AdminAuthContextValue {
  const ctx = useContext(AdminAuthContext);
  if (!ctx) {
    throw new Error("useAdminAuth must be used within AdminAuthProvider.");
  }
  return ctx;
}
