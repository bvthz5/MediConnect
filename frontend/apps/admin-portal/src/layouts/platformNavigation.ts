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

export interface PlatformBreadcrumbSegment {
  label: string;
  to?: string;
}

export const PLATFORM_NAV_GROUPS: readonly AdminNavGroup[] = [
  {
    label: "PLATFORM",
    items: [
      {
        label: "Overview",
        to: "/platform/overview",
        icon: "dashboard",
        description: "Platform-wide operational metrics, onboarding readiness, and security posture.",
      },
      {
        label: "Hospitals",
        to: "/platform/hospitals",
        icon: "building",
        description: "Multi-hospital tenant directory, lifecycle status, and operational profiles.",
      },
      {
        label: "People & Access",
        to: "/platform/people",
        icon: "users",
        description: "Unified user accounts, Entra ID identity linkage, and HospitalAdmin onboarding.",
      },
      {
        label: "Clinical Directory",
        to: "/platform/clinical",
        icon: "stethoscope",
        description: "Hospital-aware departments, doctors, affiliations, and canonical specializations.",
      },
      {
        label: "Reports & Analytics",
        to: "/platform/reports",
        icon: "chart",
        description: "Cross-tenant adoption analytics, onboarding funnel, and authorized exports.",
      },
    ],
  },
  {
    label: "GOVERNANCE",
    items: [
      {
        label: "Roles & Permissions",
        to: "/platform/roles",
        icon: "lock",
        description: "Canonical RBAC roles, permission matrix, scope boundaries, and assignments.",
      },
      {
        label: "Audit & Security Logs",
        to: "/platform/audit-logs",
        icon: "shieldCheck",
        description: "Append-only platform security, access control, and administrative audit trail.",
      },
      {
        label: "System Health",
        to: "/platform/system-health",
        icon: "server",
        description: "Live API, database, migration, auth provider, and integration readiness.",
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
      label: "Hospital Profile",
      to: pathname,
      icon: "building",
      description: "Hospital tenant overview, departments, doctors, administrators, and audit history.",
    };
  }
  return (
    PLATFORM_NAV_ITEMS.find(
      (item) => pathname === item.to || pathname.startsWith(`${item.to}/`),
    ) ?? {
      label: "Overview",
      to: "/platform/overview",
      icon: "dashboard",
      description: "Platform-wide operational metrics, onboarding readiness, and security posture.",
    }
  );
}

export function resolvePlatformBreadcrumbs(pathname: string): PlatformBreadcrumbSegment[] {
  if (pathname.startsWith("/platform/hospitals/")) {
    return [
      { label: "Platform", to: "/platform/overview" },
      { label: "Hospitals", to: "/platform/hospitals" },
      { label: "Hospital Profile" },
    ];
  }
  const current = resolvePlatformNavItem(pathname);
  return [
    { label: "Platform", to: "/platform/overview" },
    { label: current.label },
  ];
}
