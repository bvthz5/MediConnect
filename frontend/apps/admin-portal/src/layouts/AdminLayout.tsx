import { Outlet, useLocation, useNavigate } from "react-router-dom";
import { PortalShell, type PortalNavItem } from "@mediconnect/ui";

const NAV_ITEMS: Omit<PortalNavItem, "active">[] = [
  { label: "Overview", href: "/" },
  { label: "Departments", href: "/departments", plannedPhase: "Phase 4" },
  { label: "Specializations", href: "/specializations", plannedPhase: "Phase 4" },
  { label: "Doctors", href: "/doctors", plannedPhase: "Phase 4" },
  { label: "Schedules & Holidays", href: "/schedules", plannedPhase: "Phase 4" },
  { label: "Hospital Config", href: "/configuration", plannedPhase: "Phase 4" },
  { label: "Reporting", href: "/reporting", plannedPhase: "Phase 4+" },
];

export function AdminLayout() {
  const location = useLocation();
  const navigate = useNavigate();

  const items: PortalNavItem[] = NAV_ITEMS.map((item) => ({
    ...item,
    active: location.pathname === item.href,
  }));

  return (
    <PortalShell
      portalName="Hospital Admin Portal"
      portalRoleLabel="Hospital Administrator"
      identityProviderLabel="Microsoft Entra ID"
      navItems={items}
      onNavigate={(href) => navigate(href)}
    >
      <Outlet />
    </PortalShell>
  );
}
