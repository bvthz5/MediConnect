import type { AdminIconName } from "../components/AdminIcon";

export interface AdminNavItem {
  label: string;
  to: string;
  icon: AdminIconName;
  /** Contextual description shown in the header (omitted where the page has its own hero). */
  description?: string;
  /** Subtle planned-module indicator. */
  badge?: string;
}

export interface AdminNavGroup {
  label: string;
  items: readonly AdminNavItem[];
}

export const ADMIN_NAV_GROUPS: readonly AdminNavGroup[] = [
  {
    label: "Overview",
    items: [{ label: "Dashboard", to: "/", icon: "dashboard" }],
  },
  {
    label: "Hospital Setup",
    items: [
      {
        label: "Departments",
        to: "/departments",
        icon: "building",
        badge: "Phase 4",
        description: "Hospital departments and their availability.",
      },
      {
        label: "Specializations",
        to: "/specializations",
        icon: "layers",
        badge: "Phase 4",
        description: "Clinical specialization catalog used for doctor discovery.",
      },
      {
        label: "Doctors",
        to: "/doctors",
        icon: "users",
        badge: "Phase 4",
        description: "Doctor onboarding, assignments, and activation status.",
      },
    ],
  },
  {
    label: "Operations",
    items: [
      {
        label: "Schedules",
        to: "/schedules",
        icon: "calendar",
        badge: "Phase 4",
        description: "Working hours, leave, holidays, and slot generation.",
      },
      {
        label: "Configuration",
        to: "/configuration",
        icon: "sliders",
        badge: "Phase 4",
        description: "Hospital-level settings such as time zone and reminders.",
      },
      {
        label: "Reporting",
        to: "/reporting",
        icon: "chart",
        badge: "Phase 4+",
        description: "Operational reporting and KPI aggregation.",
      },
    ],
  },
];

export const ADMIN_NAV_ITEMS: readonly AdminNavItem[] = ADMIN_NAV_GROUPS.flatMap(
  (group) => group.items,
);

const DASHBOARD_ITEM: AdminNavItem = { label: "Dashboard", to: "/", icon: "dashboard" };

export function resolveAdminNavItem(pathname: string): AdminNavItem {
  return ADMIN_NAV_ITEMS.find((item) => item.to === pathname) ?? DASHBOARD_ITEM;
}
