import { useMsal } from "@azure/msal-react";
import {
  HospitalSelector,
  PortalShell,
  StatusBadge,
  type PortalNavItem,
} from "@mediconnect/ui";
import { Outlet, useLocation, useNavigate } from "react-router-dom";
import { useDoctorAuth } from "../auth/useDoctorAuth";

const NAV_ITEMS: Omit<PortalNavItem, "active">[] = [
  { label: "Overview", href: "/" },
  { label: "Daily Schedule", href: "/schedule", plannedPhase: "Phase 5" },
  { label: "Entitled Patients", href: "/patients", plannedPhase: "Phase 5" },
  { label: "Consultations", href: "/consultations", plannedPhase: "Phase 8" },
  { label: "Prescriptions", href: "/prescriptions", plannedPhase: "Phase 8" },
  { label: "Telehealth", href: "/telehealth", plannedPhase: "Phase 9" },
  { label: "Profile & Leave", href: "/profile", plannedPhase: "Phase 5" },
];

export function DoctorLayout() {
  const location = useLocation();
  const navigate = useNavigate();
  const { instance, accounts } = useMsal();
  const { status, displayName, errorMessage, isSigningIn, signIn, signOut } = useDoctorAuth();

  const activeAccount = instance.getActiveAccount() ?? accounts[0] ?? null;
  const isAuthorized = status === "authorized";

  // Render full-screen login / verification / auth-error pages without the authenticated PortalShell.
  if (!isAuthorized) {
    return <Outlet />;
  }

  const items: PortalNavItem[] = NAV_ITEMS.map((item) => ({
    ...item,
    active: location.pathname === item.href,
  }));

  const headerControls = (
    <div className="flex flex-wrap items-center gap-2">
      <HospitalSelector />
      {isSigningIn ? (
        <StatusBadge tone="neutral">Authenticating...</StatusBadge>
      ) : activeAccount ? (
        <>
          <span className="text-xs font-medium text-slate-700">
            {displayName || activeAccount.name || activeAccount.username}
          </span>
          <button
            type="button"
            onClick={() => void signOut()}
            className="rounded-md border border-slate-300 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50"
          >
            Sign Out
          </button>
        </>
      ) : (
        <button
          type="button"
          onClick={() => void signIn()}
          className="rounded-md bg-[#10243A] px-3 py-1.5 text-xs font-medium text-white hover:bg-[#173352]"
        >
          Sign In
        </button>
      )}
    </div>
  );

  return (
    <PortalShell
      portalName="Doctor Portal"
      portalRoleLabel="Doctor (MFA Required)"
      identityProviderLabel="Microsoft Entra ID"
      navItems={items}
      onNavigate={(href) => navigate(href)}
      headerRight={headerControls}
    >
      {errorMessage && (
        <div
          role="alert"
          className="mb-4 rounded-lg border border-rose-200 bg-rose-50 px-4 py-2 text-sm text-rose-800"
        >
          {errorMessage}
        </div>
      )}
      <Outlet />
    </PortalShell>
  );
}
