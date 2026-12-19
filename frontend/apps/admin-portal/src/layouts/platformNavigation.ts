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
        label: "Dashboard",
        to: "/platform/dashboard",
        icon: "dashboard",
        description: "Multi-hospital platform KPIs, registration trends, and governance feed.",
      },
      {
        label: "Reports & Analytics",
        to: "/platform/reports",
        icon: "chart",
        description: "Cross-tenant operational analytics, onboarding funnel, and CSV exports.",
      },
    ],
  },
  {
    label: "Organization",
    items: [
      {
        label: "Hospitals",
        to: "/platform/hospitals",
        icon: "building",
        description: "Register, inspect, activate, suspend, and deactivate hospital tenants.",
      },
      {
        label: "Hospital Admins",
        to: "/platform/hospital-admins",
        icon: "userCheck",
        description: "Invite, link Entra ID, activate, suspend, and revoke HospitalAdmins.",
      },
      {
        label: "Platform Users",
        to: "/platform/users",
        icon: "users",
        description: "Directory of platform user accounts, roles, and account status.",
      },
    ],
  },
  {
    label: "Platform Governance",
    items: [
      {
        label: "Roles & Permissions",
        to: "/platform/roles",
        icon: "lock",
        description: "Canonical RBAC roles, permission matrix, and role assignment audit.",
      },
      {
        label: "Global Master Data",
        to: "/platform/master-data",
        icon: "layers",
        description: "Shared clinical specialization catalog and hospital adoption counts.",
      },
      {
        label: "Audit Logs",
        to: "/platform/audit-logs",
        icon: "shieldCheck",
        description: "Platform-wide immutable administrative and security audit trail.",
      },
    ],
  },
  {
    label: "System",
    items: [
      {
        label: "Platform Settings",
        to: "/platform/settings",
        icon: "sliders",
        description: "Verified runtime identity, RLS, and security policy posture.",
      },
      {
        label: "Notifications",
        to: "/platform/notifications",
        icon: "activity",
        description: "Pending hospital activations, admin invitations, and security alerts.",
      },
      {
        label: "System Health",
        to: "/platform/system-health",
        icon: "server",
        description: "Live API, database connectivity latency, and environment diagnostics.",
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
