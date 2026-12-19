import { InteractionStatus } from "@azure/msal-browser";
import { useIsAuthenticated, useMsal } from "@azure/msal-react";
import { ApiRequestError } from "@mediconnect/api-client";
import { HospitalSelector, StatePanel, useTenantContext } from "@mediconnect/ui";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useState, type ReactNode } from "react";
import { doctorLoginRequest } from "../auth/msalConfig";
import { doctorApiClient } from "../lib/api";

export interface DoctorRouteGuardProps {
  children: ReactNode;
  requireHospitalContext?: boolean;
}

/**
 * UX-only route guard backed by MSAL authentication state and FastAPI /api/v1/identity/me.
 * Security Note: Backend JWT verification, Doctor role, AccountStatus, MFA (`amr`), and X-Hospital-ID membership are the sole security boundary.
 */
export function DoctorRouteGuard({
  children,
  requireHospitalContext = true,
}: DoctorRouteGuardProps) {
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
    queryKey: ["doctor-identity-me", activeAccount?.homeAccountId ?? activeAccount?.username ?? "none"],
    queryFn: () => doctorApiClient.getCurrentPrincipal(),
    enabled: isAuthenticated && !isMsalBusy,
    retry: false,
  });

  const handleSignIn = async () => {
    setAuthError(null);
    try {
      await instance.loginRedirect(doctorLoginRequest);
    } catch {
      setAuthError("Staff sign-in was cancelled or could not start. Please try again.");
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

  if (identityQuery.isPending || identityQuery.isFetching) {
    return (
      <StatePanel
        variant="loading"
        title="Verifying Doctor Session..."
        description="Validating Microsoft Entra ID token, Doctor role, and MFA assurance with FastAPI."
      />
    );
  }

  if (identityQuery.isError) {
    const err = identityQuery.error;
    const message = err instanceof Error ? err.message : "Unable to verify doctor access.";
    const lower = message.toLowerCase();

    if (err instanceof ApiRequestError && err.statusCode === 403 && lower.includes("mfa")) {
      return (
        <StatePanel
          variant="error"
          title="Multi-Factor Authentication (MFA) Required"
          description={message}
          action={
            <button
              type="button"
              onClick={() => void handleSignOut()}
              className="rounded-md border border-rose-300 bg-white px-3 py-1.5 text-xs font-medium text-rose-800 hover:bg-rose-50"
            >
              Sign Out &amp; Re-authenticate
            </button>
          }
        />
      );
    }

    return (
      <StatePanel
        variant="error"
        title="Doctor Verification Failed"
        description={message}
        action={
          <button
            type="button"
            onClick={() => void identityQuery.refetch()}
            className="rounded-md border border-rose-300 bg-white px-3 py-1.5 text-xs font-medium text-rose-800 hover:bg-rose-50"
          >
            Retry Verification
          </button>
        }
      />
    );
  }

  const principal = identityQuery.data;
  if (!principal || (principal.account_status ?? "Active") !== "Active") {
    return (
      <StatePanel
        variant="error"
        title="Doctor Account Inactive"
        description="Your doctor account is disabled or pending activation."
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

  if (!principal.roles.includes("Doctor")) {
    return (
      <StatePanel
        variant="error"
        title="Doctor Access Required"
        description="Doctor role is required. Administrator and Patient accounts cannot access the Doctor Portal."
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

  if (!principal.mfa_verified) {
    return (
      <StatePanel
        variant="error"
        title="Multi-Factor Authentication (MFA) Required"
        description="Verified MFA is mandatory for Doctors. Sign out and re-authenticate with MFA."
        action={
          <button
            type="button"
            onClick={() => void handleSignOut()}
            className="rounded-md border border-rose-300 bg-white px-3 py-1.5 text-xs font-medium text-rose-800 hover:bg-rose-50"
          >
            Sign Out &amp; Re-authenticate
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
            ? "No active Doctor hospital membership was confirmed by the backend for your account."
            : "Unable to resolve an active hospital context."
        }
      />
    );
  }

  return <>{children}</>;
}
