import type { ReactNode } from "react";
import { Link } from "react-router-dom";
import { HospitalSelector, StatePanel, useTenantContext } from "@mediconnect/ui";
import { type AdminWorkspace, useAdminAuth } from "../auth/useAdminAuth";
import { AdminLoginPage } from "../features/auth/AdminLoginPage";

export interface AdminRouteGuardProps {
  children: ReactNode;
  requireHospitalContext?: boolean;
  requiredWorkspace?: AdminWorkspace;
}

/**
 * UX-only route guard backed by MSAL + FastAPI /api/v1/identity/me verification.
 * Security Note: Backend JWT, Admin role, AccountStatus, MFA (SDR-20), and X-Hospital-ID membership are the sole security boundary.
 */
export function AdminRouteGuard({
  children,
  requireHospitalContext = true,
  requiredWorkspace,
}: AdminRouteGuardProps) {
  const {
    status,
    signedInUsername,
    errorMessage,
    isHospitalAdmin,
    isSuperAdmin,
    switchAccount,
    signOut,
    retryVerification,
  } = useAdminAuth();
  const {
    authorizedHospitals,
    selectedHospitalId,
    hasMembershipContract,
    requiresExplicitSelection,
  } = useTenantContext();

  if (status === "unauthenticated") {
    return <AdminLoginPage />;
  }

  if (status === "loading") {
    return (
      <StatePanel
        variant="loading"
        title="Verifying Administrator Session..."
        description="Validating Microsoft Entra ID token, administrator role, and MFA assurance with FastAPI."
      />
    );
  }

  if (status === "invitation_pending" || status === "not_provisioned") {
    const isPendingInvitation = status === "invitation_pending";
    const accountNote = signedInUsername ? ` (Signed in as ${signedInUsername})` : "";
    return (
      <StatePanel
        variant={isPendingInvitation ? "empty" : "error"}
        title={
          isPendingInvitation
            ? "Complete Your HospitalAdmin Invitation"
            : "MediConnect Account Not Provisioned"
        }
        description={
          (errorMessage ??
            (isPendingInvitation
              ? "Your Microsoft Entra ID invitation is ready to complete. Continue to invitation onboarding to verify MFA and activate your workspace."
              : "Your Microsoft Entra ID sign-in succeeded, but no MediConnect administrator account is provisioned for your Entra Object ID.")) +
          accountNote
        }
        action={
          <div className="flex flex-wrap items-center justify-center gap-2">
            <Link
              to="/onboarding/invitation"
              className="rounded-md bg-indigo-700 px-3 py-1.5 text-xs font-semibold text-white hover:bg-indigo-800"
            >
              Complete Invitation Onboarding
            </Link>
            <button
              type="button"
              onClick={() => void switchAccount()}
              className="rounded-md border border-slate-300 bg-white px-3 py-1.5 text-xs font-medium text-slate-800 hover:bg-slate-50"
            >
              Switch Account
            </button>
            <button
              type="button"
              onClick={() => void signOut()}
              className="rounded-md border border-rose-300 bg-white px-3 py-1.5 text-xs font-medium text-rose-800 hover:bg-rose-50"
            >
              Sign Out &amp; Switch Account
            </button>
          </div>
        }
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
          "Your account does not hold the HospitalAdmin or SuperAdmin role required for this portal."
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

  if (requiredWorkspace === "platform" && !isSuperAdmin) {
    return (
      <StatePanel
        variant="error"
        title="Platform SuperAdmin Access Required"
        description="Hospital Administrator accounts cannot access Platform Administration routes."
      />
    );
  }

  if (requiredWorkspace === "hospital" && !isHospitalAdmin) {
    return (
      <StatePanel
        variant="error"
        title="Hospital Administrator Access Required"
        description="Platform SuperAdmin accounts cannot access hospital-scoped clinical or hospital configuration routes."
      />
    );
  }

  if (requireHospitalContext) {
    if (isSuperAdmin && !isHospitalAdmin) {
      return (
        <StatePanel
          variant="error"
          title="Hospital Administrator Access Required"
          description="Platform SuperAdmin accounts cannot access hospital-scoped clinical or hospital configuration routes."
        />
      );
    }

    if (isHospitalAdmin && selectedHospitalId === null) {
      if (requiresExplicitSelection) {
        return (
          <StatePanel
            variant="empty"
            title="Select Active Hospital"
            description="Your account holds active HospitalAdmin memberships across multiple hospitals. Choose the hospital you want to manage."
            action={<HospitalSelector />}
          />
        );
      }

      return (
        <StatePanel
          variant="error"
          title={
            hasMembershipContract
              ? "No Active Hospital Membership"
              : "Hospital Membership Context Unavailable"
          }
          description={
            hasMembershipContract || authorizedHospitals.length === 0
              ? "No active HospitalAdmin hospital membership was confirmed by the backend for your account."
              : "Unable to resolve an active hospital context."
          }
        />
      );
    }
  }

  return <>{children}</>;
}
