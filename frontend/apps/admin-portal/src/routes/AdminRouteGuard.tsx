import type { ReactNode } from "react";
import { StatePanel } from "@mediconnect/ui";
import { useAdminAuth } from "../auth/AdminAuthContext";
import { AdminLoginPage } from "../features/auth/AdminLoginPage";

export interface AdminRouteGuardProps {
  children: ReactNode;
}

/**
 * UX-only route guard backed by MSAL + FastAPI /api/v1/identity/me verification.
 * Security Note: Backend JWT, Admin role, AccountStatus, and MFA (SDR-20) are the sole security boundary.
 */
export function AdminRouteGuard({ children }: AdminRouteGuardProps) {
  const { status, errorMessage, signOut, retryVerification } = useAdminAuth();

  if (status === "unauthenticated") {
    return <AdminLoginPage />;
  }

  if (status === "loading") {
    return (
      <StatePanel
        variant="loading"
        title="Verifying Administrator Session..."
        description="Validating Microsoft Entra ID token, Admin role, and MFA assurance with FastAPI."
      />
    );
  }

  if (status === "forbidden_role") {
    return (
      <StatePanel
        variant="error"
        title="Administrator Access Required"
        description={
          errorMessage ??
          "Your account does not hold the Hospital Administrator role required for this portal."
        }
        action={
          <button
            type="button"
            onClick={() => void signOut()}
            className="rounded-md border border-rose-300 bg-white px-3 py-1.5 text-xs font-medium text-rose-800 hover:bg-rose-50"
          >
            Sign Out
          </button>
        }
      />
    );
  }

  if (status === "mfa_required") {
    return (
      <StatePanel
        variant="error"
        title="Multi-Factor Authentication (MFA) Required"
        description={
          errorMessage ??
          "Verified MFA is mandatory for Hospital Administrators. Sign out and re-authenticate with MFA."
        }
        action={
          <button
            type="button"
            onClick={() => void signOut()}
            className="rounded-md border border-rose-300 bg-white px-3 py-1.5 text-xs font-medium text-rose-800 hover:bg-rose-50"
          >
            Sign Out &amp; Re-authenticate
          </button>
        }
      />
    );
  }

  if (status === "inactive_account") {
    return (
      <StatePanel
        variant="error"
        title="Administrator Account Inactive"
        description={
          errorMessage ?? "Your account is disabled or pending activation. Contact an administrator."
        }
        action={
          <button
            type="button"
            onClick={() => void signOut()}
            className="rounded-md border border-rose-300 bg-white px-3 py-1.5 text-xs font-medium text-rose-800 hover:bg-rose-50"
          >
            Sign Out
          </button>
        }
      />
    );
  }

  if (status === "error") {
    return (
      <StatePanel
        variant="error"
        title="Identity Verification Failed"
        description={errorMessage ?? "Unable to verify administrator identity with FastAPI."}
        action={
          <div className="flex flex-wrap gap-2">
            <button
              type="button"
              onClick={retryVerification}
              className="rounded-md bg-[#0b132b] px-3 py-1.5 text-xs font-medium text-white hover:bg-[#1c2541]"
            >
              Retry Verification
            </button>
            <button
              type="button"
              onClick={() => void signOut()}
              className="rounded-md border border-rose-300 bg-white px-3 py-1.5 text-xs font-medium text-rose-800 hover:bg-rose-50"
            >
              Sign Out
            </button>
          </div>
        }
      />
    );
  }

  return <>{children}</>;
}
