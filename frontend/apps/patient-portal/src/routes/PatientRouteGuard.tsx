import type { ReactNode } from "react";
import { StatePanel } from "@mediconnect/ui";

export interface RouteGuardProps {
  isAuthenticated: boolean;
  children: ReactNode;
}

/**
 * UX-only route guard for Patient Portal routes.
 * Security Note: Backend FastAPI JWT validation and RBAC are the sole authorization boundary.
 */
export function PatientRouteGuard({ isAuthenticated, children }: RouteGuardProps) {
  if (!isAuthenticated) {
    return (
      <StatePanel
        variant="empty"
        title="Sign-in Required (Microsoft Entra External ID)"
        description="Patient authentication and self-service registration will be wired in Phase 3. Protected API endpoints independently enforce JWT verification."
      />
    );
  }
  return <>{children}</>;
}
