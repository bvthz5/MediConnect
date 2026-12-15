import { Outlet, useLocation, useNavigate } from "react-router-dom";
import { PortalShell, type PortalNavItem } from "@mediconnect/ui";

const NAV_ITEMS: Omit<PortalNavItem, "active">[] = [
  { label: "Overview", href: "/" },
  { label: "Find Doctors", href: "/doctors", plannedPhase: "Phase 6" },
  { label: "Appointments", href: "/appointments", plannedPhase: "Phase 7" },
  { label: "Prescriptions", href: "/prescriptions", plannedPhase: "Phase 8" },
  { label: "Telehealth", href: "/telehealth", plannedPhase: "Phase 9" },
  { label: "Profile & Consent", href: "/profile", plannedPhase: "Phase 6" },
];

export function PatientLayout() {
  const location = useLocation();
  const navigate = useNavigate();

  const items: PortalNavItem[] = NAV_ITEMS.map((item) => ({
    ...item,
    active: location.pathname === item.href,
  }));

  return (
    <PortalShell
      portalName="Patient Portal"
      portalRoleLabel="Patient"
      identityProviderLabel="Microsoft Entra External ID"
      navItems={items}
      onNavigate={(href) => navigate(href)}
    >
      <Outlet />
    </PortalShell>
  );
}
