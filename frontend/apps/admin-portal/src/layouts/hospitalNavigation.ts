import type { AdminNavGroup, AdminNavItem, PlatformBreadcrumbSegment } from "./platformNavigation";

export const HOSPITAL_NAV_GROUPS: readonly AdminNavGroup[] = [
  {
    label: "Operations",
    items: [
      {
        label: "Overview",
        to: "/hospital/dashboard",
        icon: "dashboard",
        description: "Live hospital operational metrics, clinician availability, and pending tasks.",
      },
    ],
  },
  {
    label: "Clinical Setup",
    items: [
      {
        label: "Departments",
        to: "/hospital/departments",
        icon: "building",
        description: "Manage clinical departments, status, and doctor coverage.",
      },
      {
        label: "Doctors",
        to: "/hospital/doctors",
        icon: "stethoscope",
        description: "Doctor directory, credentials, departments, specializations, and status.",
      },
      {
        label: "Doctor Credentials",
        to: "/hospital/credentials",
        icon: "shieldCheck",
        description: "Review and verify doctor qualification and medical registration documents.",
      },
      {
        label: "Staff & Access",
        to: "/hospital/staff",
        icon: "userCheck",
        description: "Invite hospital staff via Entra ID and manage hospital-scoped roles.",
      },
      {
        label: "Specializations",
        to: "/hospital/specializations",
        icon: "layers",
        description: "Enable or disable canonical clinical specializations for this hospital.",
      },
    ],
  },
  {
    label: "Patient Care",
    items: [
      {
        label: "Doctor Schedules",
        to: "/hospital/schedules",
        icon: "clock",
        description: "Weekly & monthly working hours, conflict validation, leaves, holidays, and slots.",
      },
      {
        label: "Appointments",
        to: "/hospital/appointments",
        icon: "calendarCheck",
        description: "Hospital appointment queue with date, doctor, department, and status controls.",
      },
      {
        label: "Patients",
        to: "/hospital/patients",
        icon: "users",
        description: "Hospital-enrolled patient directory with MRN and privacy-protected records.",
      },
      {
        label: "Waiting List",
        to: "/hospital/waiting-list",
        icon: "hourglass",
        description: "Manage patient waiting list requests and slot-opening notifications.",
      },
    ],
  },
  {
    label: "Insights & Governance",
    items: [
      {
        label: "Reports & Analytics",
        to: "/hospital/reports",
        icon: "chart",
        description: "Hospital appointment analytics, department performance, and doctor utilization.",
      },
      {
        label: "Hospital Profile & Location",
        to: "/hospital/profile",
        icon: "building",
        description: "Facility identity, address, emergency contacts, and interactive map location.",
      },
      {
        label: "Hospital Configuration",
        to: "/hospital/configuration",
        icon: "sliders",
        description: "Operating hours, scheduling rules, notifications, security, and preferences.",
      },
      {
        label: "Audit Logs",
        to: "/hospital/audit-logs",
        icon: "shieldCheck",
        description: "Append-only administrative activity scoped strictly to this hospital.",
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
      label: "Overview",
      to: "/hospital/dashboard",
      icon: "dashboard",
      description: "Live hospital operational metrics, clinician availability, and pending tasks.",
    }
  );
}

export function resolveHospitalBreadcrumbs(
  pathname: string,
  hospitalName: string | null,
): readonly PlatformBreadcrumbSegment[] {
  const item = resolveHospitalNavItem(pathname);
  const rootLabel = hospitalName ?? "Hospital Operations";
  if (item.to === "/hospital/dashboard") {
    return [
      { label: rootLabel, to: "/hospital/dashboard" },
      { label: "Overview" },
    ];
  }
  return [
    { label: rootLabel, to: "/hospital/dashboard" },
    { label: item.label },
  ];
}
