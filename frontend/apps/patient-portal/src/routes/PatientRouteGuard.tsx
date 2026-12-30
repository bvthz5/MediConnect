import { HospitalSelector, StatePanel, useTenantContext } from "@mediconnect/ui";
import type { ReactNode } from "react";
import { Navigate, useLocation } from "react-router-dom";
import { usePatientAuth } from "../auth/PatientAuthContext";

export interface RouteGuardProps {
  children: ReactNode;
  requireHospitalContext?: boolean;
  allowIncompleteOnboarding?: boolean;
}

/**
 * UX-only route guard backed by PatientAuthContext (/api/v1/identity/me + /api/v1/patients/me).
 * Security Note: Backend FastAPI JWT validation, Patient role, AccountStatus, and RBAC are the sole authorization boundary.
 */
export function PatientRouteGuard({
  children,
  requireHospitalContext = false,
  allowIncompleteOnboarding = false,
}: RouteGuardProps) {
  const location = useLocation();
  const { status, authError, signOut } = usePatientAuth();
  const {
    authorizedHospitals,
    selectedHospitalId,
    hasMembershipContract,
    requiresExplicitSelection,
  } = useTenantContext();

  if (status === "loading") {
    return (
      <StatePanel
        variant="loading"
        title="Verifying Patient Session..."
        description="Checking your MediConnect patient identity and profile status."
      />
    );
  }

  if (status === "unauthenticated") {
    return <Navigate to="/login" state={{ from: location.pathname }} replace />;
  }

  if (status === "onboarding_required" && !allowIncompleteOnboarding) {
    return <Navigate to="/onboarding" replace />;
  }

  if (status === "wrong_role") {
    return (
      <StatePanel
        variant="error"
        title="Patient Access Required"
        description="Only active Patient accounts can access the Patient Portal."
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

  if (status === "inactive") {
    return (
      <StatePanel
        variant="error"
        title="Patient Account Inactive"
        description="Your patient account is not active."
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
        title="Patient Verification Failed"
        description={authError ?? "Unable to verify patient identity."}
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

  if (requireHospitalContext && selectedHospitalId === null) {
    if (requiresExplicitSelection) {
      return (
        <StatePanel
          variant="empty"
          title="Select Active Hospital"
          description="Choose one of your active hospital relationships to continue."
          action={<HospitalSelector />}
        />
      );
    }
    if (hasMembershipContract && authorizedHospitals.length === 0) {
      return (
        <StatePanel
          variant="empty"
          title="No Hospital Relationship Yet"
          description="Your patient account is active, but you do not have an active hospital relationship yet."
        />
      );
    }
  }

  return <>{children}</>;
}
