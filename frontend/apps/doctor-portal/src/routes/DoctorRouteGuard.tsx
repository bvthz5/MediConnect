import type { ReactNode } from "react";
import { Navigate } from "react-router-dom";
import { HospitalSelector, StatePanel, useTenantContext } from "@mediconnect/ui";
import { useDoctorAuth } from "../auth/useDoctorAuth";
import { getStoredDoctorLocalToken } from "../lib/api";
import { DoctorLoginLoading } from "../features/auth/DoctorLoginLoading";
import { DoctorLoginPage } from "../features/auth/DoctorLoginPage";

export interface DoctorRouteGuardProps {
  children: ReactNode;
  requireHospitalContext?: boolean;
}

/**
 * UX-only route guard backed by MSAL + MediConnect local auth state and FastAPI /api/v1/identity/me.
 * Security Note: Backend JWT verification, Doctor role, AccountStatus, MFA (`amr`), and X-Hospital-ID membership are the sole security boundary.
 */
export function DoctorRouteGuard({
  children,
  requireHospitalContext = true,
}: DoctorRouteGuardProps) {
  const { status, isSigningIn, signOut } = useDoctorAuth();
  const {
    authorizedHospitals,
    selectedHospitalId,
    hasMembershipContract,
    requiresExplicitSelection,
  } = useTenantContext();

  if (status === "loading" && !isSigningIn) {
    return <DoctorLoginLoading />;
  }

  if (status === "password_change_required") {
    return <Navigate to="/auth/change-password" replace />;
  }

  if (status === "mfa_required" && getStoredDoctorLocalToken()) {
    return <Navigate to="/auth/mfa" replace />;
  }

  if (status !== "authorized") {
    return <DoctorLoginPage />;
  }

  if (requireHospitalContext && selectedHospitalId === null) {
    if (requiresExplicitSelection) {
      return (
        <StatePanel
          variant="empty"
          title="Select Active Hospital"
          description="Your account holds active Doctor memberships across multiple hospitals. Choose the hospital you want to work in."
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
            ? "No active Doctor hospital membership was confirmed by the backend for your account. Contact your Hospital Administrator to activate your affiliation."
            : "Unable to resolve an active hospital context."
        }
        action={
          <button
            type="button"
            onClick={() => void signOut()}
            className="rounded-md border border-rose-300 bg-white px-3 py-1.5 text-xs font-medium text-rose-800 hover:bg-rose-50"
          >
            Sign Out &amp; Switch Account
          </button>
        }
      />
    );
  }

  return <>{children}</>;
}
