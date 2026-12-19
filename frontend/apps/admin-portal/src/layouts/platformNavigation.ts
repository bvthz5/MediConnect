import type { AdminIconName } from "../components/AdminIcon";

export interface AdminNavItem {
  label: string;
  to: string;
  icon: AdminIconName;
  description?: string;
  badge?: string;
}

export interface AdminNavGroup {
  label: string;
  items: readonly AdminNavItem[];
}

export const PLATFORM_NAV_GROUPS: readonly AdminNavGroup[] = [
  {
    label: "Platform Overview",
    items: [
      {
        label: "Platform Dashboard",
        to: "/platform/dashboard",
        icon: "dashboard",
        description: "Multi-hospital platform health, tenant counts, and governance metrics.",
      },
      {
        label: "Platform Reports",
        to: "/platform/reports",
        icon: "chart",
        description: "Aggregate cross-tenant operational summaries (zero clinical PHI).",
      },
    ],
  },
  {
    label: "Tenants & Identity",
    items: [
      {
        label: "Hospitals",
        to: "/platform/hospitals",
        icon: "building",
        description: "Register, configure, activate, and deactivate hospital tenants.",
      },
      {
        label: "Hospital Admins",
        to: "/platform/hospital-admins",
        icon: "users",
        description: "Assign and manage HospitalAdmin memberships across hospitals.",
      },
      {
        label: "Users",
        to: "/platform/users",
        icon: "users",
        description: "Directory of platform user accounts and role assignments.",
      },
    ],
  },
  {
    label: "Governance",
    items: [
      {
        label: "Global Catalog",
        to: "/platform/master-data",
        icon: "layers",
        description: "Manage shared clinical specialization catalog.",
      },
      {
        label: "Audit Logs",
        to: "/platform/audit-logs",
        icon: "shieldCheck",
        description: "Platform-wide immutable administrative and security audit trail.",
      },
      {
        label: "Platform Settings",
        to: "/platform/settings",
        icon: "sliders",
        description: "Platform identity, RLS, and security posture overview.",
      },
    ],
  },
];

export const PLATFORM_NAV_ITEMS: readonly AdminNavItem[] = PLATFORM_NAV_GROUPS.flatMap(
  (g) => g.items,
);

export function resolvePlatformNavItem(pathname: string): AdminNavItem {
  if (pathname.startsWith("/platform/hospitals/")) {
    return {
      label: "Hospital Details",
      to: pathname,
      icon: "building",
      description: "Hospital tenant metadata, status, and membership counts.",
    };
  }
  return (
    PLATFORM_NAV_ITEMS.find((item) => item.to === pathname) ?? {
      label: "Platform Dashboard",
      to: "/platform/dashboard",
      icon: "dashboard",
    }
  );
}
