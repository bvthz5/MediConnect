import type { AdminNavGroup, AdminNavItem } from "./platformNavigation";

export const HOSPITAL_NAV_GROUPS: readonly AdminNavGroup[] = [
  {
    label: "Overview",
    items: [
      {
        label: "Dashboard",
        to: "/hospital/dashboard",
        icon: "dashboard",
        description: "Hospital operational KPIs, clinician capacity, and slot utilization.",
      },
    ],
  },
  {
    label: "Hospital Setup",
    items: [
      {
        label: "Departments",
        to: "/hospital/departments",
        icon: "building",
        description: "Hospital departments and their availability.",
      },
      {
        label: "Specializations",
        to: "/hospital/specializations",
        icon: "layers",
        description: "Hospital-level clinical specialization assignments.",
      },
      {
        label: "Doctors",
        to: "/hospital/doctors",
        icon: "users",
        badge: "Planned",
        description: "Doctor onboarding, assignments, and activation status.",
      },
      {
        label: "Patients",
        to: "/hospital/patients",
        icon: "users",
        badge: "Planned",
        description: "Hospital-enrolled patient directory and MRN records.",
      },
    ],
  },
  {
    label: "Operations",
    items: [
      {
        label: "Schedules",
        to: "/hospital/schedules",
        icon: "calendar",
        badge: "Planned",
        description: "Working hours, leave, holidays, and slot generation.",
      },
      {
        label: "Appointments",
        to: "/hospital/appointments",
        icon: "calendar",
        badge: "Planned",
        description: "Hospital appointment queue and operational status.",
      },
      {
        label: "Configuration",
        to: "/hospital/configuration",
        icon: "sliders",
        description: "Hospital identity, contact details, address, and activation status.",
      },
      {
        label: "Reporting",
        to: "/hospital/reports",
        icon: "chart",
        badge: "Planned",
        description: "Operational reporting and KPI aggregation.",
      },
      {
        label: "Audit Logs",
        to: "/hospital/audit-logs",
        icon: "shieldCheck",
        description: "Hospital-scoped administrative audit events.",
      },
    ],
  },
];

export const HOSPITAL_NAV_ITEMS: readonly AdminNavItem[] = HOSPITAL_NAV_GROUPS.flatMap(
  (g) => g.items,
);

export function resolveHospitalNavItem(pathname: string): AdminNavItem {
  return (
    HOSPITAL_NAV_ITEMS.find((item) => item.to === pathname) ?? {
      label: "Dashboard",
      to: "/hospital/dashboard",
      icon: "dashboard",
    }
  );
}
