import type { CurrentPrincipal } from "@mediconnect/shared-types";
import { createContext, useContext } from "react";

export type AdminAuthStatus =
  | "loading"
  | "unauthenticated"
  | "authorized"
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

export const AdminAuthContext = createContext<AdminAuthContextValue | null>(null);

export function useAdminAuth(): AdminAuthContextValue {
  const ctx = useContext(AdminAuthContext);
  if (!ctx) {
    throw new Error("useAdminAuth must be used within AdminAuthProvider.");
  }
  return ctx;
}
