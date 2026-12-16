import { InteractionStatus } from "@azure/msal-browser";
import { useIsAuthenticated, useMsal } from "@azure/msal-react";
import { useState, type ReactNode } from "react";
import { StatePanel } from "@mediconnect/ui";
import { doctorLoginRequest } from "../auth/msalConfig";

export interface DoctorRouteGuardProps {
  children: ReactNode;
}

/**
 * UX-only route guard backed by MSAL authentication state.
 * Security Note: Backend JWT verification independently enforces Doctor role + MFA (`amr`).
 */
export function DoctorRouteGuard({ children }: DoctorRouteGuardProps) {
  const isAuthenticated = useIsAuthenticated();
  const { instance, inProgress } = useMsal();
  const [authError, setAuthError] = useState<string | null>(null);

  const handleSignIn = async () => {
    setAuthError(null);
    try {
      await instance.loginRedirect(doctorLoginRequest);
    } catch {
      setAuthError("Staff sign-in was cancelled or could not start. Please try again.");
    }
  };

  if (inProgress !== InteractionStatus.None) {
    return (
      <StatePanel
        variant="loading"
        title="Verifying Workforce Session..."
        description="Completing Microsoft Entra ID sign-in."
      />
    );
  }

  if (!isAuthenticated) {
    return (
      <div className="space-y-4">
        <StatePanel
          variant="empty"
          title="Staff Sign-in & MFA Required (Microsoft Entra ID)"
          description="Sign in with your hospital workforce account. Multi-Factor Authentication (MFA) and Doctor role entitlement are independently verified by FastAPI."
        />
        {authError && (
          <p role="alert" className="text-sm text-rose-700">
            {authError}
          </p>
        )}
        <button
          type="button"
          onClick={() => void handleSignIn()}
          className="rounded-lg bg-[#0f4c5c] px-4 py-2 text-sm font-medium text-white hover:bg-[#0c3c49]"
        >
          Sign In with Entra ID
        </button>
      </div>
    );
  }

  return <>{children}</>;
}
