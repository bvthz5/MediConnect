import type { ReactNode } from "react";
import { StatePanel } from "@mediconnect/ui";

export interface AdminRouteGuardProps {
  isAuthenticated: boolean;
  children: ReactNode;
}

/**
 * UX-only route guard for Hospital Admin Portal routes.
 * Security Note: Backend JWT verification and Admin RBAC enforce separation of duties
 * (admins cannot edit clinical notes or prescriptions).
 */
export function AdminRouteGuard({ isAuthenticated, children }: AdminRouteGuardProps) {
  if (!isAuthenticated) {
    return (
      <StatePanel
        variant="empty"
        title="Administrator Sign-in Required (Microsoft Entra ID)"
        description="Staff identity sign-in and role enforcement will be wired in Phase 3. Protected API endpoints independently verify Admin permissions."
      />
    );
  }
  return <>{children}</>;
}
