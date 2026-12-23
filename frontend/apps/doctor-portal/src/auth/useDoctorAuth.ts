import type { CurrentPrincipal } from "@mediconnect/shared-types";
import { createContext, useContext } from "react";

export type DoctorAuthStatus =
  | "unauthenticated"
  | "loading"
  | "authorized"
  | "password_change_required"
  | "not_provisioned"
  | "forbidden_role"
  | "mfa_required"
  | "inactive_account"
  | "suspended_account"
  | "service_unavailable"
  | "error";

export interface DoctorAuthContextValue {
  status: DoctorAuthStatus;
  principal: CurrentPrincipal | null;
  displayName: string | null;
  errorMessage: string | null;
  isSigningIn: boolean;
  signIn: (loginHint?: string) => Promise<void>;
  signInWithPassword: (email: string, password: string) => Promise<void>;
  completePasswordChange: (newAccessToken: string) => Promise<void>;
  signOut: () => Promise<void>;
  retryVerification: () => void;
}

export const DoctorAuthContext = createContext<DoctorAuthContextValue | null>(null);

export function useDoctorAuth(): DoctorAuthContextValue {
  const ctx = useContext(DoctorAuthContext);
  if (!ctx) {
    throw new Error("useDoctorAuth must be used inside DoctorAuthProvider.");
  }
  return ctx;
}
