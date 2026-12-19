import { InteractionStatus } from "@azure/msal-browser";
import { useIsAuthenticated, useMsal } from "@azure/msal-react";
import {
  HospitalSelector,
  PortalShell,
  StatusBadge,
  useTenantContext,
  type PortalNavItem,
} from "@mediconnect/ui";
import { useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { Outlet, useLocation, useNavigate } from "react-router-dom";
import { patientLoginRequest, patientSignUpRequest } from "../auth/msalConfig";

const NAV_ITEMS: Omit<PortalNavItem, "active">[] = [
  { label: "Overview", href: "/" },
  { label: "Find Doctors", href: "/doctors", plannedPhase: "Phase 6" },
  { label: "Appointments", href: "/appointments", plannedPhase: "Phase 7" },
  { label: "Prescriptions", href: "/prescriptions", plannedPhase: "Phase 8" },
  { label: "Telehealth", href: "/telehealth", plannedPhase: "Phase 9" },
  { label: "Profile & Consent", href: "/profile" },
];

export function PatientLayout() {
  const location = useLocation();
  const navigate = useNavigate();
  const isAuthenticated = useIsAuthenticated();
  const { instance, accounts, inProgress } = useMsal();
  const queryClient = useQueryClient();
  const { clearTenantContext } = useTenantContext();
  const [authError, setAuthError] = useState<string | null>(null);

  const activeAccount = instance.getActiveAccount() ?? accounts[0] ?? null;
  const isBusy = inProgress !== InteractionStatus.None;

  const handleSignIn = async (mode: "signin" | "signup") => {
    setAuthError(null);
    try {
      await instance.loginRedirect(mode === "signup" ? patientSignUpRequest : patientLoginRequest);
    } catch {
      setAuthError("Authentication was cancelled or could not start. Please try again.");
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

  const items: PortalNavItem[] = NAV_ITEMS.map((item) => ({
    ...item,
    active: location.pathname === item.href,
  }));

  const headerControls = (
    <div className="flex flex-wrap items-center gap-2">
      {isAuthenticated && <HospitalSelector />}
      {isBusy ? (
        <StatusBadge tone="neutral">Authenticating...</StatusBadge>
      ) : isAuthenticated && activeAccount ? (
        <>
          <span className="text-xs font-medium text-slate-700">
            {activeAccount.name || activeAccount.username}
          </span>
          <button
            type="button"
            onClick={() => void handleSignOut()}
            className="rounded-md border border-slate-300 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50"
          >
            Sign Out
          </button>
        </>
      ) : (
        <>
          <button
            type="button"
            onClick={() => void handleSignIn("signin")}
            className="rounded-md bg-[#0f4c5c] px-3 py-1.5 text-xs font-medium text-white hover:bg-[#0c3c49]"
          >
            Sign In
          </button>
          <button
            type="button"
            onClick={() => void handleSignIn("signup")}
            className="rounded-md border border-slate-300 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50"
          >
            Create Account
          </button>
        </>
      )}
    </div>
  );

  return (
    <PortalShell
      portalName="Patient Portal"
      portalRoleLabel="Patient"
      identityProviderLabel="Microsoft Entra External ID"
      navItems={items}
      onNavigate={(href) => navigate(href)}
      headerRight={headerControls}
    >
      {authError && (
        <div
          role="alert"
          className="mb-4 rounded-lg border border-rose-200 bg-rose-50 px-4 py-2 text-sm text-rose-800"
        >
          {authError}
        </div>
      )}
      <Outlet />
    </PortalShell>
  );
}
