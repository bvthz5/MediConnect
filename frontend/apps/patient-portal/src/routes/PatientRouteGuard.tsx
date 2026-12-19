import { InteractionStatus } from "@azure/msal-browser";
import { useIsAuthenticated, useMsal } from "@azure/msal-react";
import { ApiRequestError } from "@mediconnect/api-client";
import { HospitalSelector, StatePanel, useTenantContext } from "@mediconnect/ui";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useState, type ReactNode } from "react";
import { patientLoginRequest, patientSignUpRequest } from "../auth/msalConfig";
import { patientApiClient } from "../lib/api";

export interface RouteGuardProps {
  children: ReactNode;
  requireHospitalContext?: boolean;
}

/**
 * UX-only route guard backed by MSAL authentication state and FastAPI /api/v1/identity/me.
 * Security Note: Backend FastAPI JWT validation, Patient role, AccountStatus, and RBAC are the sole authorization boundary.
 */
export function PatientRouteGuard({
  children,
  requireHospitalContext = false,
}: RouteGuardProps) {
  const isAuthenticated = useIsAuthenticated();
  const { instance, accounts, inProgress } = useMsal();
  const queryClient = useQueryClient();
  const {
    authorizedHospitals,
    selectedHospitalId,
    hasMembershipContract,
    requiresExplicitSelection,
    clearTenantContext,
  } = useTenantContext();
  const [authError, setAuthError] = useState<string | null>(null);

  const activeAccount = instance.getActiveAccount() ?? accounts[0] ?? null;
  const isMsalBusy = inProgress !== InteractionStatus.None;

  const identityQuery = useQuery({
    queryKey: [
      "patient-identity-me",
      activeAccount?.homeAccountId ?? activeAccount?.username ?? "none",
    ],
    queryFn: () => patientApiClient.getCurrentPrincipal(),
    enabled: isAuthenticated && !isMsalBusy,
    retry: false,
  });

  const handleAuthRedirect = async (mode: "signin" | "signup") => {
    setAuthError(null);
    try {
      await instance.loginRedirect(mode === "signup" ? patientSignUpRequest : patientLoginRequest);
    } catch {
      setAuthError("Sign-in was cancelled or could not start. Please try again.");
    }
  };

  const handleSignOut = async () => {
    setAuthError(null);
    clearTenantContext();
    queryClient.clear();
    try {
      await instance.logoutRedirect({
        account: activeAccount ?? undefined,
      });
    } catch {
      setAuthError("Unable to complete sign-out. Please refresh and try again.");
    }
  };

  if (isMsalBusy) {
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

  if (identityQuery.isPending || identityQuery.isFetching) {
    return (
      <StatePanel
        variant="loading"
        title="Verifying Patient Profile..."
        description="Checking patient registration and account status with FastAPI."
      />
    );
  }

  if (identityQuery.isError) {
    const err = identityQuery.error;
    if (err instanceof ApiRequestError && err.statusCode === 401) {
      return (
        <StatePanel
          variant="empty"
          title="Patient Onboarding Required"
          description="Complete your patient registration on the Overview page before accessing protected patient features."
        />
      );
    }

    return (
      <StatePanel
        variant="error"
        title="Patient Verification Failed"
        description={err instanceof Error ? err.message : "Unable to verify patient identity."}
        action={
          <button
            type="button"
            onClick={() => void handleSignOut()}
            className="rounded-md border border-rose-300 bg-white px-3 py-1.5 text-xs font-medium text-rose-800 hover:bg-rose-50"
          >
            Sign Out
          </button>
        }
      />
    );
  }

  const principal = identityQuery.data;
  if (!principal || !principal.roles.includes("Patient")) {
    return (
      <StatePanel
        variant="error"
        title="Patient Access Required"
        description="Only active Patient accounts can access the Patient Portal."
        action={
          <button
            type="button"
            onClick={() => void handleSignOut()}
            className="rounded-md border border-rose-300 bg-white px-3 py-1.5 text-xs font-medium text-rose-800 hover:bg-rose-50"
          >
            Sign Out
          </button>
        }
      />
    );
  }

  if ((principal.account_status ?? "Active") !== "Active") {
    return (
      <StatePanel
        variant="error"
        title="Patient Account Inactive"
        description="Your patient account is not active."
        action={
          <button
            type="button"
            onClick={() => void handleSignOut()}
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

    return (
      <StatePanel
        variant="error"
        title={
          hasMembershipContract
            ? "No Active Hospital Relationship"
            : "Hospital Membership Context Unavailable"
        }
        description={
          hasMembershipContract || authorizedHospitals.length === 0
            ? "No active hospital relationship was confirmed by the backend for your patient account."
            : "Unable to resolve an active hospital context."
        }
      />
    );
  }

  return <>{children}</>;
}
