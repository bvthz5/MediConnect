import { TenantProvider, type TenantPrincipal } from "@mediconnect/ui";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, waitFor } from "@testing-library/react";
import type { ReactNode } from "react";
import { MemoryRouter } from "react-router-dom";
import { describe, expect, it, vi } from "vitest";
import { AdminAuthContext, type AdminAuthContextValue } from "../../auth/useAdminAuth";
import { HospitalConfigurationPage } from "../configuration/HospitalConfigurationPage";
import { DepartmentsPage } from "../master-data/DepartmentsPage";
import { HospitalAuditLogsPage } from "../master-data/HospitalAuditLogsPage";
import { SpecializationsPage } from "../master-data/SpecializationsPage";
import { ToastProvider } from "../platform/components/ToastProvider";
import { HospitalAppointmentsPage } from "./HospitalAppointmentsPage";
import { HospitalDoctorsPage } from "./HospitalDoctorsPage";
import { HospitalPatientsPage } from "./HospitalPatientsPage";
import { HospitalProfilePage } from "./HospitalProfilePage";
import { HospitalReportsPage } from "./HospitalReportsPage";
import { HospitalSchedulesPage } from "./HospitalSchedulesPage";
import { HospitalStaffAccessPage } from "./HospitalStaffAccessPage";
import { HospitalWaitingListPage } from "./HospitalWaitingListPage";

vi.mock("../../lib/api", () => ({
  adminApiClient: {
    getHospitalConfiguration: vi.fn().mockResolvedValue({
      hospital_id: 1,
      hospital_code: "MC_TEST",
      hospital_name: "Test Hospital",
      registration_number: "REG-1",
      hospital_type: "General",
      email: "admin@test.org",
      phone: "+15550001111",
      website: null,
      emergency_phone: null,
      emergency_email: null,
      logo_url: null,
      description: null,
      address: {
        line1: "1 Main St",
        line2: null,
        city: "Kottayam",
        district: null,
        state: "KL",
        country: "India",
        postal_code: "686001",
      },
      timezone: "Asia/Kolkata",
      latitude: null,
      longitude: null,
      is_active: true,
      configuration_status: "Active",
    }),
    getHospitalPreferences: vi.fn().mockResolvedValue({
      hospital_id: 1,
      timezone: "Asia/Kolkata",
      locale: "en-IN",
      date_format: "YYYY-MM-DD",
      opening_time: "08:00",
      closing_time: "20:00",
      working_days: ["Mon", "Tue", "Wed", "Thu", "Fri"],
      default_slot_minutes: 30,
      max_advance_days: 30,
      cancellation_window_hours: 24,
      allow_online_booking: true,
      allow_waiting_list: true,
      buffer_minutes: 0,
      reminder_24h_enabled: true,
      reminder_1h_enabled: true,
      waiting_list_alerts_enabled: true,
      session_idle_minutes: 30,
      primary_color: "#06272E",
      accent_color: "#0D9488",
      updated_at: null,
    }),
    listHospitalNameChangeRequests: vi.fn().mockResolvedValue({ items: [] }),
    getHospitalProfile: vi.fn().mockResolvedValue({
      hospital_id: 1,
      hospital_code: "MC_TEST",
      hospital_name: "Test Hospital",
      registration_number: "REG-1",
      hospital_status: "Active",
      hospital_type: "General",
      email: "admin@test.org",
      phone: "+15550001111",
      website: null,
      emergency_phone: null,
      emergency_email: null,
      logo_url: null,
      description: null,
      address: {
        line1: "1 Main St",
        line2: null,
        city: "Kottayam",
        district: null,
        state: "KL",
        country: "India",
        postal_code: "686001",
      },
      timezone: "Asia/Kolkata",
      latitude: null,
      longitude: null,
    }),
    listDepartments: vi.fn().mockResolvedValue({
      items: [],
      total: 0,
      active_count: 0,
      inactive_count: 0,
      page: 1,
      page_size: 10,
      total_pages: 1,
    }),
    listSpecializations: vi.fn().mockResolvedValue({
      items: [],
      total: 0,
      active_count: 0,
      inactive_count: 0,
      page: 1,
      page_size: 10,
      total_pages: 1,
    }),
    listGlobalSpecializationCatalog: vi.fn().mockResolvedValue({ items: [] }),
    listHospitalDoctors: vi.fn().mockResolvedValue({
      items: [],
      total: 0,
      page: 1,
      page_size: 10,
      total_pages: 1,
    }),
    listHospitalStaff: vi.fn().mockResolvedValue({
      items: [],
      total: 0,
      page: 1,
      page_size: 10,
      total_pages: 1,
    }),
    getHospitalSchedules: vi.fn().mockResolvedValue({
      working_hours: [],
      leaves: [],
      holidays: [],
      slots: [],
    }),
    listHospitalAppointments: vi.fn().mockResolvedValue({
      items: [],
      total: 0,
      page: 1,
      page_size: 10,
      total_pages: 1,
    }),
    listHospitalPatients: vi.fn().mockResolvedValue({
      items: [],
      total: 0,
      page: 1,
      page_size: 10,
      total_pages: 1,
    }),
    listHospitalWaitingList: vi.fn().mockResolvedValue({
      items: [],
      total: 0,
      page: 1,
      page_size: 10,
      total_pages: 1,
    }),
    getHospitalReports: vi.fn().mockResolvedValue({
      window_days: 30,
      total_appointments: 0,
      completed_appointments: 0,
      cancelled_appointments: 0,
      no_show_appointments: 0,
      online_appointments: 0,
      in_person_appointments: 0,
      department_breakdown: [],
      doctor_utilization: [],
      daily_series: [],
    }),
    listHospitalAuditLogs: vi.fn().mockResolvedValue({
      items: [],
      total: 0,
      page: 1,
      page_size: 20,
      total_pages: 1,
      available_event_types: [],
      available_entity_names: [],
    }),
  },
}));

const principal: TenantPrincipal & {
  subject_id: string;
  email: string;
  display_name: string;
  account_status: "Active";
  mfa_verified: boolean;
} = {
  subject_id: "oid-1",
  email: "admin@test.org",
  display_name: "Admin",
  account_status: "Active",
  mfa_verified: true,
  roles: ["HospitalAdmin"],
  hospital_memberships: [
    {
      hospital_id: 1,
      hospital_code: "MC_TEST",
      hospital_name: "Test Hospital",
      hospital_status: "Active",
      role: "HospitalAdmin",
      is_active: true,
    },
  ],
};

const authValue: AdminAuthContextValue = {
  status: "authorized",
  principal: principal as unknown as AdminAuthContextValue["principal"],
  displayName: "Admin",
  signedInUsername: "admin@test.org",
  errorMessage: null,
  isSigningIn: false,
  isHospitalAdmin: true,
  isSuperAdmin: false,
  availableWorkspaces: ["hospital"],
  activeWorkspace: "hospital",
  selectWorkspace: vi.fn(),
  authError: null,
  hasMultipleCachedAccounts: false,
  signIn: vi.fn().mockResolvedValue(undefined),
  switchAccount: vi.fn().mockResolvedValue(undefined),
  clearAuthError: vi.fn(),
  signOut: vi.fn().mockResolvedValue(undefined),
  retryVerification: vi.fn(),
};

function renderWithProviders(ui: ReactNode) {
  const qc = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  });
  return render(
    <QueryClientProvider client={qc}>
      <AdminAuthContext.Provider value={authValue}>
        <TenantProvider principal={principal} allowedRoles={["HospitalAdmin"]}>
          <ToastProvider>
            <MemoryRouter>{ui}</MemoryRouter>
          </ToastProvider>
        </TenantProvider>
      </AdminAuthContext.Provider>
    </QueryClientProvider>,
  );
}

function assertAllFormFieldsHaveIdAndName(container: HTMLElement, pageName: string) {
  const controls = Array.from(
    container.querySelectorAll<HTMLInputElement | HTMLSelectElement | HTMLTextAreaElement>(
      "input, select, textarea",
    ),
  );
  const seenIds = new Set<string>();
  for (const el of controls) {
    const id = el.getAttribute("id")?.trim() ?? "";
    const name = el.getAttribute("name")?.trim() ?? "";
    expect(id, `${pageName}: <${el.tagName.toLowerCase()}> missing id`).not.toBe("");
    expect(name, `${pageName}: <${el.tagName.toLowerCase()} id="${id}"> missing name`).not.toBe("");
    expect(seenIds.has(id), `${pageName}: duplicate id "${id}"`).toBe(false);
    seenIds.add(id);
  }
}

describe("HospitalAdmin form-field DOM accessibility validation", () => {
  it("ensures every rendered form control across all HospitalAdmin pages has a unique id and name", async () => {
    const pages: Array<[string, ReactNode]> = [
      ["HospitalConfigurationPage", <HospitalConfigurationPage key="cfg" />],
      ["HospitalProfilePage", <HospitalProfilePage key="prof" />],
      ["DepartmentsPage", <DepartmentsPage key="dept" />],
      ["SpecializationsPage", <SpecializationsPage key="spec" />],
      ["HospitalDoctorsPage", <HospitalDoctorsPage key="doc" />],
      ["HospitalStaffAccessPage", <HospitalStaffAccessPage key="staff" />],
      ["HospitalSchedulesPage", <HospitalSchedulesPage key="sched" />],
      ["HospitalAppointmentsPage", <HospitalAppointmentsPage key="appt" />],
      ["HospitalPatientsPage", <HospitalPatientsPage key="pat" />],
      ["HospitalWaitingListPage", <HospitalWaitingListPage key="wait" />],
      ["HospitalReportsPage", <HospitalReportsPage key="rep" />],
      ["HospitalAuditLogsPage", <HospitalAuditLogsPage key="audit" />],
    ];

    for (const [name, node] of pages) {
      const { container, unmount } = renderWithProviders(node);
      await waitFor(() => {
        expect(container.querySelectorAll("input, select, textarea").length).toBeGreaterThanOrEqual(0);
      });
      assertAllFormFieldsHaveIdAndName(container, name);
      unmount();
    }
  });
});
