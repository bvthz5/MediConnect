import { ApiRequestError } from "@mediconnect/api-client";
import { TenantProvider, type TenantPrincipal } from "@mediconnect/ui";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import type { ReactNode } from "react";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { HospitalAuditLogsPage } from "../master-data/HospitalAuditLogsPage";
import { ToastProvider } from "../platform/components/ToastProvider";
import { HospitalAppointmentsPage } from "./HospitalAppointmentsPage";
import { HospitalDoctorsPage } from "./HospitalDoctorsPage";
import { HospitalNotificationCenter } from "./HospitalNotificationCenter";
import { HospitalPatientsPage } from "./HospitalPatientsPage";
import { HospitalReportsPage } from "./HospitalReportsPage";
import { HospitalSchedulesPage } from "./HospitalSchedulesPage";
import { HospitalStaffAccessPage } from "./HospitalStaffAccessPage";

const apiMocks = vi.hoisted(() => ({
  getHospitalNotifications: vi.fn(),
  listHospitalDoctors: vi.fn(),
  getHospitalDoctorDetail: vi.fn(),
  createHospitalDoctor: vi.fn(),
  setHospitalDoctorStatus: vi.fn(),
  listDepartments: vi.fn(),
  listSpecializations: vi.fn(),
  listHospitalStaff: vi.fn(),
  inviteHospitalStaff: vi.fn(),
  getHospitalSchedules: vi.fn(),
  createHospitalWorkingHour: vi.fn(),
  listHospitalAppointments: vi.fn(),
  getHospitalAppointmentDetail: vi.fn(),
  updateHospitalAppointmentStatus: vi.fn(),
  listHospitalPatients: vi.fn(),
  getHospitalPatientDetail: vi.fn(),
  getHospitalReports: vi.fn(),
  listHospitalAuditLogs: vi.fn(),
}));

vi.mock("../../lib/api", () => ({
  adminApiClient: {
    getHospitalNotifications: apiMocks.getHospitalNotifications,
    listHospitalDoctors: apiMocks.listHospitalDoctors,
    getHospitalDoctorDetail: apiMocks.getHospitalDoctorDetail,
    createHospitalDoctor: apiMocks.createHospitalDoctor,
    setHospitalDoctorStatus: apiMocks.setHospitalDoctorStatus,
    listDepartments: apiMocks.listDepartments,
    listSpecializations: apiMocks.listSpecializations,
    listHospitalStaff: apiMocks.listHospitalStaff,
    inviteHospitalStaff: apiMocks.inviteHospitalStaff,
    getHospitalSchedules: apiMocks.getHospitalSchedules,
    createHospitalWorkingHour: apiMocks.createHospitalWorkingHour,
    listHospitalAppointments: apiMocks.listHospitalAppointments,
    getHospitalAppointmentDetail: apiMocks.getHospitalAppointmentDetail,
    updateHospitalAppointmentStatus: apiMocks.updateHospitalAppointmentStatus,
    listHospitalPatients: apiMocks.listHospitalPatients,
    getHospitalPatientDetail: apiMocks.getHospitalPatientDetail,
    getHospitalReports: apiMocks.getHospitalReports,
    listHospitalAuditLogs: apiMocks.listHospitalAuditLogs,
  },
}));

const SINGLE_HOSPITAL_PRINCIPAL: TenantPrincipal = {
  roles: ["HospitalAdmin"],
  hospital_memberships: [
    {
      hospital_id: 1,
      hospital_code: "ST_MARY",
      hospital_name: "St. Mary Medical Center",
      hospital_status: "Active",
      role: "HospitalAdmin",
      is_active: true,
    },
  ],
};

function renderWithProviders(ui: ReactNode) {
  const qc = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  });
  return render(
    <QueryClientProvider client={qc}>
      <TenantProvider principal={SINGLE_HOSPITAL_PRINCIPAL} allowedRoles={["HospitalAdmin"]}>
        <MemoryRouter>
          <ToastProvider>{ui}</ToastProvider>
        </MemoryRouter>
      </TenantProvider>
    </QueryClientProvider>,
  );
}

describe("HospitalAdmin Operations Workspace Pages", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    apiMocks.listDepartments.mockResolvedValue({
      items: [{ department_id: 10, hospital_id: 1, department_name: "Cardiology", description: null, is_active: true }],
      total: 1,
      page: 1,
      page_size: 100,
      total_pages: 1,
      active_count: 1,
      inactive_count: 0,
    });
    apiMocks.listSpecializations.mockResolvedValue({
      items: [{ specialization_id: 100, hospital_id: 1, specialization_name: "Electrophysiology", is_active: true }],
      total: 1,
      page: 1,
      page_size: 100,
      total_pages: 1,
      active_count: 1,
      inactive_count: 0,
    });
  });

  it("renders HospitalNotificationCenter with live pending tasks and tab filtering", async () => {
    apiMocks.getHospitalNotifications.mockResolvedValue({
      total: 2,
      items: [
        {
          notification_id: "task-staff-pending",
          category: "staff",
          severity: "warning",
          title: "Pending Staff Invitations",
          description: "2 invited staff member(s) awaiting Entra ID redemption.",
          occurred_at: "2026-12-20T09:00:00Z",
          target_path: "/hospital/staff",
        },
        {
          notification_id: "audit-12",
          category: "audit",
          severity: "info",
          title: "DepartmentCreated",
          description: "Created department Cardiology.",
          occurred_at: "2026-12-20T08:00:00Z",
          target_path: "/hospital/audit-logs",
        },
      ],
    });

    renderWithProviders(<HospitalNotificationCenter />);
    const btn = await screen.findByRole("button", { name: /Hospital notifications \(1 pending\)/i });
    fireEvent.click(btn);
    expect(await screen.findByText("Pending Staff Invitations")).toBeInTheDocument();
    expect(screen.getByText("DepartmentCreated")).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Pending Tasks" }));
    expect(screen.getByText("Pending Staff Invitations")).toBeInTheDocument();
    expect(screen.queryByText("DepartmentCreated")).not.toBeInTheDocument();
  });

  it("renders HospitalDoctorsPage and opens doctor detail drawer", async () => {
    const sampleDoctor = {
      doctor_id: 101,
      user_id: 1,
      hospital_doctor_id: 50,
      first_name: "Asha",
      last_name: "Menon",
      full_name: "Dr. Asha Menon",
      professional_registration_no: "GMC-44120",
      profile_summary: "Senior interventional cardiologist.",
      email: "asha@stmary.org",
      account_status: "Active",
      identity_linked: true,
      doctor_status: "Active",
      is_online_enabled: true,
      joined_at: "2026-12-01T10:00:00Z",
      departments: [{ department_id: 10, department_name: "Cardiology", is_active: true }],
      specializations: [{ specialization_id: 100, specialization_name: "Electrophysiology", is_active: true }],
      working_hours_count: 3,
      upcoming_appointments_count: 5,
    };
    apiMocks.listHospitalDoctors.mockResolvedValue({
      items: [sampleDoctor],
      total: 1,
      page: 1,
      page_size: 15,
      total_pages: 1,
    });
    apiMocks.getHospitalDoctorDetail.mockResolvedValue({
      ...sampleDoctor,
      working_hours: [],
      leaves: [],
      total_slots: 20,
      available_slots: 12,
      reserved_slots: 8,
      booked_appointments: 5,
      completed_appointments: 14,
    });

    renderWithProviders(<HospitalDoctorsPage />);
    expect(await screen.findByText("Dr. Asha Menon")).toBeInTheDocument();
    expect(screen.getByText("Reg: GMC-44120")).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Inspect" }));
    expect(await screen.findByText("Senior interventional cardiologist.")).toBeInTheDocument();
    expect(screen.getByText("Department Assignments")).toBeInTheDocument();
  });

  it("renders HospitalStaffAccessPage and restricts invitation roles to HospitalAdmin and Doctor only", async () => {
    apiMocks.listHospitalStaff.mockResolvedValue({
      items: [
        {
          membership_id: 9,
          user_id: 22,
          email: "ops.lead@stmary.org",
          display_name: "Priya Nair",
          role_name: "HospitalAdmin",
          account_status: "Pending",
          invitation_status: "PendingInvitation",
          delivery_status: "invitation_created",
          delivery_detail: "Submitted to Microsoft Graph",
          graph_invitation_id: "inv-1",
          expires_at: "2026-12-27T00:00:00Z",
          send_count: 1,
          last_sent_at: "2026-12-20T00:00:00Z",
          identity_linked: false,
          is_active: false,
          created_at: "2026-12-20T00:00:00Z",
        },
      ],
      total: 1,
      page: 1,
      page_size: 15,
      total_pages: 1,
    });

    renderWithProviders(<HospitalStaffAccessPage />);
    expect(await screen.findByText("Priya Nair")).toBeInTheDocument();
    expect(screen.getByText("Graph Invite Sent")).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: /Invite Hospital Staff/i }));
    const roleSelect = await screen.findByLabelText(/^Hospital Role \*/i);
    const options = Array.from((roleSelect as HTMLSelectElement).options).map((o) => o.value);
    expect(options).toEqual(["HospitalAdmin", "Doctor"]);
    expect(options).not.toContain("SuperAdmin");
  });

  it("renders HospitalSchedulesPage with weekly/monthly tabs and displays 409 conflict errors", async () => {
    apiMocks.listHospitalDoctors.mockResolvedValue({
      items: [
        {
          doctor_id: 101,
          user_id: 1,
          hospital_doctor_id: 50,
          first_name: "Asha",
          last_name: "Menon",
          full_name: "Dr. Asha Menon",
          professional_registration_no: "GMC-44120",
          profile_summary: null,
          email: "asha@stmary.org",
          account_status: "Active",
          identity_linked: true,
          doctor_status: "Active",
          is_online_enabled: true,
          joined_at: "2026-12-01T10:00:00Z",
          departments: [],
          specializations: [],
          working_hours_count: 1,
          upcoming_appointments_count: 0,
        },
      ],
      total: 1,
      page: 1,
      page_size: 100,
      total_pages: 1,
    });
    apiMocks.getHospitalSchedules.mockResolvedValue({
      working_hours: [
        {
          working_hour_id: 1,
          doctor_id: 101,
          doctor_name: "Dr. Asha Menon",
          day_of_week: 1,
          start_time: "09:00:00",
          end_time: "12:00:00",
          is_active: true,
        },
      ],
      leaves: [],
      holidays: [],
      slots: [],
    });
    apiMocks.createHospitalWorkingHour.mockRejectedValueOnce(
      new ApiRequestError({
        message: "Schedule conflict: this time window overlaps with an existing working-hour block.",
        statusCode: 409,
        errorCode: "conflict",
        correlationId: "c-409",
      }),
    );

    renderWithProviders(<HospitalSchedulesPage />);
    expect(await screen.findByText("Dr. Asha Menon")).toBeInTheDocument();

    fireEvent.click(screen.getByRole("tab", { name: /Monthly View/i }));
    expect(await screen.findByRole("button", { name: /Next/i })).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: /Add Working Hours/i }));
    fireEvent.click(screen.getByRole("button", { name: "Save Schedule" }));
    expect(await screen.findByText(/Schedule conflict/i)).toBeInTheDocument();
  });

  it("renders HospitalAppointmentsPage, HospitalPatientsPage (PHI-protected), Reports, and Audit Logs", async () => {
    apiMocks.listHospitalDoctors.mockResolvedValue({ items: [], total: 0, page: 1, page_size: 100, total_pages: 1 });
    apiMocks.listHospitalAppointments.mockResolvedValue({
      items: [
        {
          appointment_id: 601,
          slot_id: 501,
          slot_date: "2026-12-21",
          start_time: "10:00:00",
          end_time: "10:30:00",
          doctor_id: 101,
          doctor_name: "Dr. Asha Menon",
          department_name: "Cardiology",
          patient_id: 201,
          patient_name: "Maya Alpha",
          medical_record_number: "MRN-A-100",
          appointment_mode: "Online",
          appointment_status: "Booked",
          created_at: "2026-12-20T08:00:00Z",
        },
      ],
      total: 1,
      page: 1,
      page_size: 15,
      total_pages: 1,
    });

    const { unmount: u1 } = renderWithProviders(<HospitalAppointmentsPage />);
    expect(await screen.findByText("Maya Alpha")).toBeInTheDocument();
    expect(screen.getByText("MRN: MRN-A-100")).toBeInTheDocument();
    u1();

    apiMocks.listHospitalPatients.mockResolvedValue({
      items: [
        {
          patient_id: 201,
          hospital_patient_id: 1,
          medical_record_number: "MRN-A-100",
          first_name: "Maya",
          last_name: "Alpha",
          full_name: "Maya Alpha",
          email: "maya@example.com",
          date_of_birth: "1990-05-10",
          is_active: true,
          enrolled_at: "2026-12-10T00:00:00Z",
          appointment_count: 3,
          upcoming_appointments_count: 1,
        },
      ],
      total: 1,
      page: 1,
      page_size: 15,
      total_pages: 1,
    });
    apiMocks.getHospitalPatientDetail.mockResolvedValue({
      patient_id: 201,
      hospital_patient_id: 1,
      medical_record_number: "MRN-A-100",
      first_name: "Maya",
      last_name: "Alpha",
      full_name: "Maya Alpha",
      email: "maya@example.com",
      date_of_birth: "1990-05-10",
      is_active: true,
      enrolled_at: "2026-12-10T00:00:00Z",
      appointment_count: 3,
      upcoming_appointments_count: 1,
      restricted_clinical_phi_redacted: true,
      consents: [
        {
          consent_type: "PrivacyNotice",
          is_granted: true,
          policy_version: "v1.0",
          updated_at: "2026-12-10T00:00:00Z",
        },
      ],
      recent_appointments: [],
    });

    const { unmount: u2 } = renderWithProviders(<HospitalPatientsPage />);
    expect(await screen.findByText(/Patient Privacy & Least-Privilege Protection/i)).toBeInTheDocument();
    fireEvent.click(await screen.findByRole("button", { name: "Profile" }));
    expect(await screen.findByText("Clinical PHI Protected")).toBeInTheDocument();
    expect(screen.getByText("PrivacyNotice")).toBeInTheDocument();
    u2();

    apiMocks.getHospitalReports.mockResolvedValue({
      hospital_id: 1,
      hospital_code: "ST_MARY",
      hospital_name: "St. Mary Medical Center",
      days: 30,
      total_appointments: 12,
      completed_appointments: 9,
      cancelled_appointments: 2,
      no_show_appointments: 1,
      completion_rate_pct: 75,
      no_show_rate_pct: 8.3,
      slot_utilization_pct: 64.5,
      registered_patients: 40,
      active_doctors: 6,
      status_distribution: [{ label: "Completed", count: 9 }],
      mode_distribution: [{ label: "Online", count: 5 }],
      daily_volume: [{ date_label: "20 Dec", booked: 2, completed: 4, cancelled: 0, no_show: 0 }],
      department_performance: [
        {
          department_id: 10,
          department_name: "Cardiology",
          is_active: true,
          doctor_count: 3,
          booked_appointments: 4,
          completed_appointments: 9,
          cancelled_appointments: 1,
        },
      ],
      doctor_utilization: [],
      generated_at_utc: "2026-12-20T09:00:00Z",
    });

    const { unmount: u3 } = renderWithProviders(<HospitalReportsPage />);
    expect(await screen.findByText("75%")).toBeInTheDocument();
    expect(screen.getByText("Cardiology")).toBeInTheDocument();
    u3();

    apiMocks.listHospitalAuditLogs.mockResolvedValue({
      items: [
        {
          audit_event_id: 88,
          actor_user_id: 3,
          actor_display_name: "Admin Alpha",
          actor_email: "admin@stmary.org",
          event_type: "HospitalDoctorOnboarded",
          entity_name: "Doctor",
          entity_id: "101",
          event_summary: "Onboarded Dr. Asha Menon.",
          occurred_at: "2026-12-20T09:00:00Z",
          hospital_id: 1,
          correlation_id: "corr-88",
          outcome: "Success",
        },
      ],
      total: 1,
      page: 1,
      page_size: 20,
      total_pages: 1,
      available_event_types: ["HospitalDoctorOnboarded"],
      available_entity_names: ["Doctor"],
    });

    renderWithProviders(<HospitalAuditLogsPage />);
    expect(await screen.findByText("Onboarded Dr. Asha Menon.")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Details" }));
    await waitFor(() => expect(screen.getByText("corr-88")).toBeInTheDocument());
  });
});
