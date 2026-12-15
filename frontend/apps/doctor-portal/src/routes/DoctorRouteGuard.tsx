import type { ReactNode } from "react";
import { StatePanel } from "@mediconnect/ui";

export interface DoctorRouteGuardProps {
  isAuthenticated: boolean;
  mfaVerified: boolean;
  children: ReactNode;
}

/**
 * UX-only route guard for Doctor Portal routes.
 * Security Note: Backend JWT verification independently enforces Doctor role + MFA (`amr`).
 */
export function DoctorRouteGuard({
  isAuthenticated,
  mfaVerified,
  children,
}: DoctorRouteGuardProps) {
  if (!isAuthenticated || !mfaVerified) {
    return (
      <StatePanel
        variant="empty"
        title="Staff Sign-in & MFA Required (Microsoft Entra ID)"
        description="Doctor authentication with mandatory MFA will be wired in Phase 3. Every clinical API endpoint enforces role, MFA, and care-relationship entitlement on the server."
      />
    );
  }
  return <>{children}</>;
}
