import { Outlet, useLocation, useNavigate } from "react-router-dom";
import { PortalShell, type PortalNavItem } from "@mediconnect/ui";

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

  const items: PortalNavItem[] = NAV_ITEMS.map((item) => ({
    ...item,
    active: location.pathname === item.href,
  }));

  return (
    <PortalShell
      portalName="Doctor Portal"
      portalRoleLabel="Doctor (MFA Required)"
      identityProviderLabel="Microsoft Entra ID"
      navItems={items}
      onNavigate={(href) => navigate(href)}
    >
      <Outlet />
    </PortalShell>
  );
}
