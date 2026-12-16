import { InteractionStatus } from "@azure/msal-browser";
import { useIsAuthenticated, useMsal } from "@azure/msal-react";
import { useState, type ReactNode } from "react";
import { StatePanel } from "@mediconnect/ui";
import { patientLoginRequest, patientSignUpRequest } from "../auth/msalConfig";

export interface RouteGuardProps {
  children: ReactNode;
}

/**
 * UX-only route guard backed by MSAL authentication state.
 * Security Note: Backend FastAPI JWT validation and RBAC are the sole authorization boundary.
 */
export function PatientRouteGuard({ children }: RouteGuardProps) {
  const isAuthenticated = useIsAuthenticated();
  const { instance, inProgress } = useMsal();
  const [authError, setAuthError] = useState<string | null>(null);

  const handleAuthRedirect = async (mode: "signin" | "signup") => {
    setAuthError(null);
    try {
      await instance.loginRedirect(mode === "signup" ? patientSignUpRequest : patientLoginRequest);
    } catch {
      setAuthError("Sign-in was cancelled or could not be started. Please try again.");
    }
  };

  if (inProgress !== InteractionStatus.None) {
    return (
      <StatePanel
        variant="loading"
        title="Verifying Patient Session..."
        description="Completing Microsoft Entra External ID sign-in."
      />
    );
  }

  if (!isAuthenticated) {
    return (
      <div className="space-y-4">
        <StatePanel
          variant="empty"
          title="Sign-in Required (Microsoft Entra External ID)"
          description="Sign in or create a patient account to continue. Protected API endpoints independently enforce JWT verification and database authorization."
        />
        {authError && (
          <p role="alert" className="text-sm text-rose-700">
            {authError}
          </p>
        )}
        <div className="flex flex-wrap gap-3">
          <button
            type="button"
            onClick={() => void handleAuthRedirect("signin")}
            className="rounded-lg bg-[#0f4c5c] px-4 py-2 text-sm font-medium text-white hover:bg-[#0c3c49]"
          >
            Sign In
          </button>
          <button
            type="button"
            onClick={() => void handleAuthRedirect("signup")}
            className="rounded-lg border border-slate-300 bg-white px-4 py-2 text-sm font-medium text-slate-800 hover:bg-slate-50"
          >
            Create Account
          </button>
        </div>
      </div>
    );
  }

  return <>{children}</>;
}
