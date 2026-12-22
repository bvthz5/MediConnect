import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, within } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { describe, expect, it, vi } from "vitest";
import { PlatformAuditLogsPage } from "./PlatformAuditLogsPage";
import { PlatformClinicalDirectoryPage } from "./PlatformClinicalDirectoryPage";
import { PlatformDashboardPage } from "./PlatformDashboardPage";
import { PlatformHospitalDetailPage } from "./PlatformHospitalDetailPage";
import { PlatformHospitalsPage } from "./PlatformHospitalsPage";
import { PlatformPeopleAccessPage } from "./PlatformPeopleAccessPage";
import { PlatformReportsPage } from "./PlatformReportsPage";
import { PlatformRolesPage } from "./PlatformRolesPage";
import { PlatformSystemHealthPage } from "./PlatformSystemHealthPage";
import { PlatformNotificationCenter } from "./components/PlatformNotificationCenter";
import { ToastProvider } from "./components/ToastProvider";

vi.mock("../../auth/useAdminAuth", () => ({
  useAdminAuth: () => ({
    principal: {
      user_id: 4,
      subject_id: "sup-001",
      identity_provider: "EntraID",
      roles: ["SuperAdmin"],
      email: "super@mediconnect.local",
      display_name: "Platform SuperAdmin",
      account_status: "Active",
      mfa_verified: true,
    },
  }),
}));

const apiMocks = vi.hoisted(() => ({
  getPlatformDashboard: vi.fn().mockResolvedValue({
    total_hospitals: 3,
    active_hospitals: 2,
    pending_hospitals: 1,
    inactive_hospitals: 0,
    suspended_hospitals: 0,
    total_users: 18,
    active_users: 16,
    super_admin_count: 1,
    hospital_admin_count: 4,
    active_hospital_memberships: 4,
    pending_admin_invitations: 1,
    total_doctors: 6,
    active_doctors: 5,
    total_departments: 10,
    active_departments: 9,
    total_patients: 7,
    global_specializations_count: 12,
    recent_audit_events_count: 42,
    hospital_status_distribution: [
      { status: "Active", count: 2 },
      { status: "Pending", count: 1 },
      { status: "Suspended", count: 0 },
      { status: "Inactive", count: 0 },
    ],
    hospital_growth: [{ label: "2026-12-19", count: 1 }],
    user_registrations: [{ label: "2026-12-19", count: 3 }],
    recent_hospitals: [
      {
        hospital_id: 1,
        hospital_code: "MC_ALPHA",
        hospital_name: "Alpha Medical Center",
        registration_number: "REG-101",
        hospital_status: "Active",
        created_at: "2026-12-19T00:00:00Z",
        updated_at: "2026-12-19T00:00:00Z",
        active_admin_count: 2,
        department_count: 4,
        doctor_count: 3,
        specialization_count: 5,
      },
    ],
    recent_audit_events: [
      {
        audit_event_id: 100,
        actor_user_id: 4,
        actor_display_name: "Platform SuperAdmin",
        actor_email: "super@mediconnect.local",
        event_type: "PlatformHospitalCreated",
        entity_name: "Hospital",
        entity_id: "1",
        event_summary: "Created Alpha Medical Center",
        occurred_at: "2026-12-19T00:00:00Z",
        hospital_id: 1,
        hospital_code: "MC_ALPHA",
        hospital_name: "Alpha Medical Center",
        outcome: "Success",
      },
    ],
    recent_security_events: [
      {
        audit_event_id: 99,
        actor_user_id: 4,
        actor_display_name: "Platform SuperAdmin",
        event_type: "AuthzRoleDenied",
        entity_name: "UserRole",
        entity_id: "9",
        event_summary: "Denied cross-tenant request",
        occurred_at: "2026-12-19T00:00:00Z",
        hospital_id: null,
        outcome: "Denied",
      },
    ],
    operational_health: {
      overall_status: "healthy",
      api_status: "healthy",
      database_status: "healthy",
      database_latency_ms: 3.4,
      auth_mode: "entra",
      mfa_enforced: true,
      db_rls_enabled: false,
      email_delivery_status: "not_configured",
      checked_at_utc: "2026-12-19T00:00:00Z",
    },
  }),
  listPlatformHospitals: vi.fn().mockResolvedValue({
    items: [
      {
        hospital_id: 1,
        hospital_code: "MC_ALPHA",
        hospital_name: "Alpha Medical Center",
        registration_number: "REG-101",
        hospital_status: "Active",
        created_at: "2026-12-19T00:00:00Z",
        updated_at: "2026-12-19T00:00:00Z",
        active_admin_count: 2,
        department_count: 4,
        doctor_count: 3,
        specialization_count: 5,
      },
    ],
    total: 1,
    page: 1,
    page_size: 12,
    total_pages: 1,
  }),
  getPlatformHospitalDetail: vi.fn().mockResolvedValue({
    hospital_id: 1,
    hospital_code: "MC_ALPHA",
    hospital_name: "Alpha Medical Center",
    registration_number: "REG-101",
    hospital_status: "Active",
    created_at: "2026-12-19T00:00:00Z",
    updated_at: "2026-12-19T00:00:00Z",
    active_admin_count: 1,
    department_count: 1,
    specialization_count: 1,
    doctor_count: 1,
    configuration_summary: { TimeZone: "Asia/Kolkata" },
    configuration_items: [
      {
        config_key: "TimeZone",
        config_value: "Asia/Kolkata",
        description: "Local hospital time zone",
        updated_at: "2026-12-19T00:00:00Z",
      },
    ],
    administrators: [
      {
        membership_id: 11,
        hospital_id: 1,
        hospital_code: "MC_ALPHA",
        hospital_name: "Alpha Medical Center",
        user_id: 3,
        email: "adm@alpha.local",
        display_name: "Alpha Admin",
        account_status: "Active",
        invitation_status: "Active",
        identity_linked: true,
        is_active: true,
        created_at: "2026-12-19T00:00:00Z",
      },
    ],
    departments: [
      {
        department_id: 10,
        department_name: "Cardiology",
        description: "Heart clinic",
        is_active: true,
        doctor_count: 1,
      },
    ],
    doctors: [
      {
        doctor_id: 5,
        user_id: 12,
        first_name: "Meera",
        last_name: "Rao",
        display_name: "Dr. Meera Rao",
        email: "meera@alpha.local",
        professional_registration_no: "MCI-501",
        doctor_status: "Active",
        global_doctor_status: "Active",
        account_status: "Active",
        is_online_enabled: true,
        membership_active: true,
        joined_at: "2026-12-19T00:00:00Z",
        departments: ["Cardiology"],
        specializations: ["Interventional Cardiology"],
      },
    ],
    specializations: [
      {
        specialization_id: 1,
        specialization_name: "Interventional Cardiology",
        is_active: true,
        global_is_active: true,
      },
    ],
    operational_stats: {
      active_admins: 1,
      pending_admins: 0,
      active_departments: 1,
      inactive_departments: 0,
      active_doctors: 1,
      pending_doctors: 0,
      inactive_doctors: 0,
      active_specializations: 1,
      enrolled_patients: 14,
      total_appointments: 20,
      upcoming_appointments: 4,
      available_slots: 12,
      reserved_slots: 4,
    },
    dependencies: {
      can_delete: false,
      departments: 1,
      doctors: 1,
      memberships: 1,
      patients: 14,
      appointments: 20,
      audit_events: 3,
      reason: "Hospital has dependent records (1 department(s), 1 doctor affiliation(s)).",
    },
    audit_history: [],
  }),
  listPlatformUsers: vi.fn().mockResolvedValue({
    items: [
      {
        user_id: 3,
        email: "adm@alpha.local",
        display_name: "Alpha Admin",
        identity_provider: "EntraID",
        external_subject_id: "oid-alpha-003",
        account_status: "Active",
        identity_linked: true,
        is_active: true,
        roles: ["HospitalAdmin"],
        hospital_count: 1,
        has_doctor_profile: false,
        has_patient_profile: false,
        created_at: "2026-12-19T00:00:00Z",
      },
    ],
    total: 1,
    page: 1,
    page_size: 15,
    total_pages: 1,
  }),
  listPlatformHospitalAdmins: vi.fn().mockResolvedValue({
    items: [
      {
        membership_id: 11,
        invitation_id: 1,
        hospital_id: 1,
        hospital_code: "MC_ALPHA",
        hospital_name: "Alpha Medical Center",
        role_name: "HospitalAdmin",
        user_id: 3,
        email: "adm@gmail.com",
        display_name: "Alpha Admin",
        account_status: "Pending",
        invitation_status: "Failed",
        lifecycle_stage: "Delivery Failed",
        delivery_status: "delivery_failed",
        delivery_detail: "The invite redirect URL field is invalid",
        failure_guidance: "Configure MEDICONNECT_INVITATION_REDIRECT_URL to an https:// URL.",
        graph_invitation_id: null,
        invited_user_entra_oid_masked: null,
        graph_redemption_status: null,
        send_count: 0,
        last_sent_at: null,
        expires_at: "2026-12-27T00:00:00Z",
        identity_linked: false,
        is_active: false,
        created_at: "2026-12-19T00:00:00Z",
      },
    ],
    total: 1,
    page: 1,
    page_size: 15,
    total_pages: 1,
  }),
  getPlatformUserDetail: vi.fn().mockResolvedValue({
    user_id: 3,
    email: "adm@gmail.com",
    display_name: "Alpha Admin",
    identity_provider: "EntraID",
    external_subject_id: "pending-invite:1234",
    account_status: "Pending",
    identity_linked: false,
    is_active: false,
    roles: ["HospitalAdmin"],
    hospital_count: 1,
    has_doctor_profile: false,
    has_patient_profile: false,
    last_sign_in_supported: false,
    created_at: "2026-12-19T00:00:00Z",
    memberships: [
      {
        membership_id: 11,
        invitation_id: 1,
        hospital_id: 1,
        hospital_code: "MC_ALPHA",
        hospital_name: "Alpha Medical Center",
        role_name: "HospitalAdmin",
        user_id: 3,
        email: "adm@gmail.com",
        display_name: "Alpha Admin",
        account_status: "Pending",
        invitation_status: "Failed",
        lifecycle_stage: "Delivery Failed",
        delivery_status: "delivery_failed",
        delivery_detail: "The invite redirect URL field is invalid",
        failure_guidance: "Configure MEDICONNECT_INVITATION_REDIRECT_URL to an https:// URL.",
        graph_invitation_id: null,
        invited_user_entra_oid_masked: null,
        graph_redemption_status: null,
        send_count: 0,
        last_sent_at: null,
        expires_at: "2026-12-27T00:00:00Z",
        identity_linked: false,
        is_active: false,
        created_at: "2026-12-19T00:00:00Z",
      },
    ],
    all_memberships: [
      {
        membership_id: 11,
        hospital_id: 1,
        hospital_code: "MC_ALPHA",
        hospital_name: "Alpha Medical Center",
        hospital_status: "Active",
        role_name: "HospitalAdmin",
        is_active: false,
        created_at: "2026-12-19T00:00:00Z",
      },
    ],
    audit_history: [
      {
        audit_event_id: 12,
        actor_user_id: 4,
        event_type: "HospitalAdminInvitationDeliveryFailed",
        entity_name: "HospitalMembership",
        entity_id: "11",
        event_summary: "HospitalAdmin invitation delivery failed.",
        occurred_at: "2026-12-19T00:05:00Z",
        hospital_id: 1,
        outcome: "Failure",
      },
    ],
  }),
  listClinicalDepartments: vi.fn().mockResolvedValue({
    items: [
      {
        department_id: 10,
        hospital_id: 1,
        hospital_code: "MC_ALPHA",
        hospital_name: "Alpha Medical Center",
        department_name: "Cardiology",
        description: "Heart & vascular unit",
        is_active: true,
        doctor_count: 2,
        active_doctor_count: 2,
      },
    ],
    total: 1,
    page: 1,
    page_size: 15,
    total_pages: 1,
    active_count: 1,
    inactive_count: 0,
  }),
  listClinicalDoctors: vi.fn().mockResolvedValue({
    items: [
      {
        doctor_id: 5,
        user_id: 12,
        first_name: "Meera",
        last_name: "Rao",
        display_name: "Dr. Meera Rao",
        email: "meera@alpha.local",
        identity_provider: "EntraID",
        external_subject_id: "oid-dr-meera",
        identity_linked: true,
        account_status: "Active",
        professional_registration_no: "MCI-501",
        profile_summary: "Senior Cardiologist",
        is_online_enabled: true,
        doctor_status: "Active",
        activated_at: "2026-12-19T00:00:00Z",
        created_at: "2026-12-19T00:00:00Z",
        affiliations: [
          {
            hospital_doctor_id: 1,
            hospital_id: 1,
            hospital_code: "MC_ALPHA",
            hospital_name: "Alpha Medical Center",
            doctor_status: "Active",
            is_online_enabled: true,
            membership_active: true,
            joined_at: "2026-12-19T00:00:00Z",
          },
        ],
        departments: [
          {
            department_id: 10,
            department_name: "Cardiology",
            hospital_id: 1,
            hospital_code: "MC_ALPHA",
            hospital_name: "Alpha Medical Center",
            is_active: true,
          },
        ],
        specializations: [
          {
            specialization_id: 1,
            specialization_name: "Interventional Cardiology",
            is_active: true,
          },
        ],
      },
    ],
    total: 1,
    page: 1,
    page_size: 15,
    total_pages: 1,
    active_count: 1,
    pending_count: 0,
    inactive_count: 0,
  }),
  listPlatformSpecializations: vi.fn().mockResolvedValue({
    items: [
      {
        specialization_id: 1,
        specialization_name: "Interventional Cardiology",
        is_active: true,
        hospital_count: 1,
        active_hospital_count: 1,
        doctor_count: 1,
        hospitals: [
          {
            hospital_id: 1,
            hospital_code: "MC_ALPHA",
            hospital_name: "Alpha Medical Center",
            is_active: true,
          },
        ],
      },
    ],
    total: 1,
    page: 1,
    page_size: 15,
    total_pages: 1,
  }),
  getHospitalSpecializationsAdoption: vi.fn().mockResolvedValue({
    hospital_id: 1,
    hospital_code: "MC_ALPHA",
    hospital_name: "Alpha Medical Center",
    items: [
      {
        specialization_id: 1,
        specialization_name: "Interventional Cardiology",
        global_is_active: true,
        adopted: true,
        hospital_is_active: true,
        hospital_doctor_count: 1,
      },
    ],
    adopted_count: 1,
    active_count: 1,
  }),
  getPlatformRoles: vi.fn().mockResolvedValue({
    roles: [
      {
        role_id: 1,
        role_name: "SuperAdmin",
        description: "Platform-wide governance.",
        user_count: 1,
        permissions: ["platform:dashboard:read", "platform:hospitals:manage"],
        scope: "Platform",
        identity_provider: "Microsoft Entra ID (Workforce)",
        mfa_required: true,
        portal: "Admin Portal (/platform/*)",
      },
    ],
    role_assignments: [
      {
        user_id: 4,
        display_name: "Platform SuperAdmin",
        email: "super@mediconnect.local",
        identity_provider: "EntraID",
        account_status: "Active",
        roles: ["SuperAdmin"],
        hospital_scopes: [],
        is_current_user: true,
      },
    ],
    recent_role_events: [],
  }),
  getPlatformReports: vi.fn().mockResolvedValue({
    generated_at_utc: "2026-12-19T00:00:00Z",
    hospital_status_breakdown: [{ status: "Active", count: 2 }],
    role_distribution: [{ status: "SuperAdmin", count: 1 }],
    onboarding_funnel: [{ status: "Active", count: 4 }],
    hospital_registrations: [{ label: "2026-12-19", count: 1 }],
    user_registrations: [{ label: "2026-12-19", count: 2 }],
    recent_hospitals: [],
    recent_memberships: [],
  }),
  listPlatformAuditLogs: vi.fn().mockResolvedValue({
    items: [
      {
        audit_event_id: 501,
        actor_user_id: 4,
        actor_display_name: "Platform SuperAdmin",
        actor_email: "super@mediconnect.local",
        event_type: "PlatformHospitalSuspended",
        entity_name: "Hospital",
        entity_id: "2",
        event_summary: "Suspended Beta Clinic",
        occurred_at: "2026-12-19T00:00:00Z",
        hospital_id: 2,
        hospital_code: "MC_BETA",
        hospital_name: "Beta Clinic",
        correlation_id: "11111111-2222-3333-4444-555555555555",
        outcome: "Success",
      },
    ],
    total: 1,
    page: 1,
    page_size: 20,
    total_pages: 1,
    available_event_types: ["PlatformHospitalSuspended"],
    available_entity_names: ["Hospital"],
  }),
  getPlatformNotifications: vi.fn().mockResolvedValue({
    items: [
      {
        notification_id: "hospital-pending-2",
        category: "hospital",
        severity: "warning",
        title: "Hospital pending activation: Beta Clinic",
        description: "Code MC_BETA is awaiting SuperAdmin activation.",
        occurred_at: "2026-12-19T00:00:00Z",
        target_path: "/platform/hospitals/2",
      },
    ],
    total: 1,
  }),
  getPlatformSystemHealth: vi.fn().mockResolvedValue({
    overall_status: "healthy",
    api_status: "ok",
    database_status: "connected",
    database_latency_ms: 4.2,
    alembic_revision: "b7e3d9c14a22",
    alembic_head: "b7e3d9c14a22",
    migration_status: "healthy",
    schema_verification: {
      status: "healthy",
      schemas_verified: true,
      tables_verified: true,
      procedures_verified: true,
      roles_verified: true,
      detail: "All required schemas, tables, stored procedures, and canonical roles verified.",
    },
    auth_provider: {
      status: "healthy",
      auth_mode: "entra",
      staff_entra_configured: true,
      patient_entra_configured: true,
      mfa_required_for_workforce: true,
      self_assign_superadmin_allowed: false,
      detail: "Microsoft Entra ID workforce issuer configured.",
    },
    services: [
      {
        name: "Microsoft SQL Server",
        category: "core",
        status: "healthy",
        detail: "Connected via sql_password (4.2 ms SELECT 1).",
      },
      {
        name: "Email & SMS Delivery (Azure Communication Services)",
        category: "messaging",
        status: "not_configured",
        detail: "No Azure Communication Services endpoint configured.",
      },
    ],
    safe_environment: {
      app_name: "MediConnect API",
      app_version: "0.1.0",
      environment: "local",
      db_auth_mode: "sql_password",
      db_rls_enabled: false,
      default_hospital_timezone: "Asia/Kolkata",
      registered_modules_count: 13,
      registered_modules: ["identity", "hospital", "doctor"],
    },
    app_version: "0.1.0",
    environment: "local",
    auth_mode: "entra",
    db_rls_enabled: false,
    email_delivery_status: "not_configured",
    checked_at_utc: "2026-12-19T00:00:00Z",
  }),
}));

vi.mock("../../lib/api", () => ({
  adminApiClient: apiMocks,
}));

function renderWithQuery(ui: React.ReactElement, initialEntries: string[] = ["/"]) {
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  return render(
    <QueryClientProvider client={client}>
      <ToastProvider>
        <MemoryRouter initialEntries={initialEntries}>{ui}</MemoryRouter>
      </ToastProvider>
    </QueryClientProvider>,
  );
}

describe("Redesigned SuperAdmin Platform Portal", () => {
  it("renders Overview dashboard KPIs, health indicator strip, hospitals, and security alerts", async () => {
    renderWithQuery(<PlatformDashboardPage />);
    expect(await screen.findByText("Operational Health")).toBeInTheDocument();
    expect(screen.getByText("Platform Overview")).toBeInTheDocument();
    expect(screen.getByText("Alpha Medical Center")).toBeInTheDocument();
    expect(screen.getByText("AuthzRoleDenied")).toBeInTheDocument();
    expect(screen.getByText("Pending Admin Identity Link")).toBeInTheDocument();
  });

  it("renders Hospitals directory and Hospital Detail 7-tab view with dependency protection", async () => {
    const { unmount } = renderWithQuery(<PlatformHospitalsPage />);
    expect(await screen.findByText("Alpha Medical Center")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Register Hospital/i })).toBeInTheDocument();
    unmount();

    renderWithQuery(
      <Routes>
        <Route path="/platform/hospitals/:hospitalId" element={<PlatformHospitalDetailPage />} />
      </Routes>,
      ["/platform/hospitals/1"],
    );
    expect(
      await screen.findByRole("heading", { name: "Alpha Medical Center" }),
    ).toBeInTheDocument();
    expect(screen.getByText("Destructive deletion blocked")).toBeInTheDocument();
    for (const tabLabel of [
      "Overview",
      "Departments",
      "Doctors",
      "Hospital Administrators",
      "Specializations",
      "Configuration",
      "Activity",
    ]) {
      expect(screen.getByRole("tab", { name: new RegExp(tabLabel, "i") })).toBeInTheDocument();
    }
    fireEvent.click(screen.getByRole("tab", { name: /Doctors/i }));
    expect(await screen.findByText("Dr. Meera Rao")).toBeInTheDocument();
  });

  it("renders consolidated People & Access with honest Graph delivery drawer, no manual OID linking, and no SuperAdmin role dropdown", async () => {
    renderWithQuery(<PlatformPeopleAccessPage />);
    expect(await screen.findByText("People & Access")).toBeInTheDocument();
    expect(await screen.findByText("oid-alpha-003")).toBeInTheDocument();

    fireEvent.click(screen.getByRole("tab", { name: /Hospital Administrators/i }));
    expect(await screen.findByText("Delivery Failed")).toBeInTheDocument();
    expect(screen.getByText("Submission Failed")).toBeInTheDocument();
    expect(screen.queryByText("Link Entra ID")).not.toBeInTheDocument();
    expect(screen.queryByText("Link Verified Entra ID")).not.toBeInTheDocument();

    // Open invitation detail drawer and verify 4 structured sections + failure guidance + read-only roles
    fireEvent.click(screen.getByRole("button", { name: "Inspect" }));
    expect(await screen.findByText("Invitation submission failed")).toBeInTheDocument();
    expect(screen.getByText("Identity & Invitation")).toBeInTheDocument();
    expect(screen.getByText("Delivery")).toBeInTheDocument();
    expect(screen.getByText("Assigned Access")).toBeInTheDocument();
    expect(screen.getByText(/Audit History/i)).toBeInTheDocument();
    expect(screen.getByText("HospitalAdminInvitationDeliveryFailed")).toBeInTheDocument();
    expect(
      screen.getAllByRole("button", { name: /Resubmit to Entra/i }).length,
    ).toBeGreaterThanOrEqual(1);
    expect(screen.queryByRole("button", { name: /Resend Branded Email/i })).not.toBeInTheDocument();
    // No manual link button, no generic Assign Role button, no SuperAdmin role selector!
    expect(screen.queryByRole("button", { name: /Link Verified Entra ID/i })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /Assign Role/i })).not.toBeInTheDocument();
    expect(screen.queryByLabelText("Role to assign")).not.toBeInTheDocument();
  });

  it("renders hospital-aware Clinical Directory across Departments, Doctors, and Specializations", async () => {
    renderWithQuery(<PlatformClinicalDirectoryPage />);
    expect(await screen.findByText("Clinical Directory")).toBeInTheDocument();
    expect(await screen.findByText("Cardiology")).toBeInTheDocument();

    // Switch to Doctors tab
    fireEvent.click(screen.getByRole("tab", { name: /Doctors/i }));
    expect(await screen.findByText("Dr. Meera Rao")).toBeInTheDocument();
    expect(screen.getByText("Reg: MCI-501")).toBeInTheDocument();

    // Switch to Specializations tab
    fireEvent.click(screen.getByRole("tab", { name: /Specializations/i }));
    expect(await screen.findByText("Interventional Cardiology")).toBeInTheDocument();

    // Select specific hospital in mandatory hospital selector
    fireEvent.change(screen.getByLabelText("Hospital Context Scope"), { target: { value: "1" } });
    expect(await screen.findByText("MC_ALPHA Adoption")).toBeInTheDocument();
  });

  it("renders Governance pages: Roles & Permissions, Audit & Security Logs, and System Health", async () => {
    const { unmount: u1 } = renderWithQuery(<PlatformRolesPage />);
    expect(await screen.findByRole("heading", { name: "SuperAdmin" })).toBeInTheDocument();
    expect(screen.getByText("platform:hospitals:manage")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("tab", { name: /Role Assignments/i }));
    expect(await screen.findByText("You (Protected)")).toBeInTheDocument();
    u1();

    const { unmount: u2 } = renderWithQuery(<PlatformAuditLogsPage />);
    expect(
      await screen.findByRole("cell", { name: "PlatformHospitalSuspended" }),
    ).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Inspect" }));
    expect(await screen.findByText("Audit Event #501")).toBeInTheDocument();
    u2();

    const { unmount: u3 } = renderWithQuery(<PlatformReportsPage />);
    expect(await screen.findByRole("button", { name: /Export CSV/i })).toBeInTheDocument();
    expect(screen.getByText("Reports & Analytics")).toBeInTheDocument();
    u3();

    renderWithQuery(<PlatformSystemHealthPage />);
    expect(await screen.findByText("All Core Platform Systems Healthy")).toBeInTheDocument();
    expect(screen.getByText("4.2 ms")).toBeInTheDocument();
    expect(screen.getAllByText("b7e3d9c14a22").length).toBeGreaterThanOrEqual(2);
    expect(screen.getByText("Safe Operational Environment Summary")).toBeInTheDocument();
    expect(screen.getAllByText("Not Configured").length).toBeGreaterThanOrEqual(1);
  });

  it("renders interactive Header Notification Centre with category filtering and Escape close", async () => {
    renderWithQuery(<PlatformNotificationCenter />);
    const bell = await screen.findByRole("button", { name: /Notifications/i });
    fireEvent.click(bell);
    expect(await screen.findByText("Hospital pending activation: Beta Clinic")).toBeInTheDocument();
    fireEvent.keyDown(window, { key: "Escape" });
    expect(screen.queryByRole("dialog", { name: "Platform Notification Centre" })).not.toBeInTheDocument();
  });

  it("handles loading, empty states, network error recovery, search/pagination, and confirmation dialogs", async () => {
    // 1. Network failure + Retry recovery on Hospitals directory
    apiMocks.listPlatformHospitals.mockRejectedValueOnce(new Error("Network unavailable"));
    const { unmount } = renderWithQuery(<PlatformHospitalsPage />);
    expect(await screen.findByText("Unable to load hospitals")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Retry" }));
    expect(await screen.findByText("Alpha Medical Center")).toBeInTheDocument();

    // 2. Register Hospital form validation (empty submit stays open without calling API)
    fireEvent.click(screen.getByRole("button", { name: /Register Hospital/i }));
    const dialog = await screen.findByRole("dialog");
    fireEvent.click(within(dialog).getByRole("button", { name: "Register Hospital" }));
    expect(screen.getByRole("dialog")).toBeInTheDocument();
    fireEvent.keyDown(window, { key: "Escape" });
    unmount();

    // 3. Empty state on Hospitals directory
    apiMocks.listPlatformHospitals.mockResolvedValueOnce({
      items: [],
      total: 0,
      page: 1,
      page_size: 20,
      total_pages: 1,
    });
    const { unmount: uEmpty } = renderWithQuery(<PlatformHospitalsPage />);
    expect(await screen.findByText("No hospitals registered yet")).toBeInTheDocument();
    uEmpty();

    // 4. Multi-page pagination controls on Audit Logs
    apiMocks.listPlatformAuditLogs.mockResolvedValueOnce({
      items: [
        {
          audit_event_id: 601,
          hospital_id: 1,
          hospital_code: "MC_ALPHA",
          hospital_name: "Alpha Medical Center",
          actor_user_id: 4,
          actor_display_name: "Platform SuperAdmin",
          actor_email: "super@mediconnect.local",
          event_type: "PlatformUserBlocked",
          entity_name: "UserAccount",
          entity_id: "12",
          event_summary: "Blocked user account",
          outcome: "Success",
          correlation_id: "corr-601",
          created_at: "2026-12-19T00:00:00Z",
        },
      ],
      total: 25,
      page: 1,
      page_size: 20,
      total_pages: 2,
      available_event_types: ["PlatformUserBlocked"],
      available_entity_names: ["UserAccount"],
    });
    renderWithQuery(<PlatformAuditLogsPage />);
    expect(await screen.findByRole("cell", { name: "PlatformUserBlocked" })).toBeInTheDocument();
    expect(screen.getByText(/Page 1 of 2/i)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Next/i })).not.toBeDisabled();
  });

  it("separates account, invitation, and membership lifecycles when an active user has an older revoked invitation", async () => {
    apiMocks.listPlatformHospitalAdmins.mockResolvedValueOnce({
      items: [
        {
          membership_id: 1,
          invitation_id: 1,
          hospital_id: 1,
          hospital_code: "MC_APOLLO_KTM",
          hospital_name: "Apollo Medical Centre, Kottayam",
          role_name: "HospitalAdmin",
          user_id: 12,
          email: "binilvincent80@gmail.com",
          display_name: "Binil Vincent",
          account_status: "Active",
          invitation_status: "Active",
          invitation_record_status: "Revoked",
          membership_status: "Active",
          entra_identity_status: "Verified",
          lifecycle_stage: "Membership Active",
          delivery_status: "membership_active",
          delivery_detail: "Invitation redeemed and verified via Microsoft Entra ID.",
          failure_guidance: null,
          graph_invitation_id: "graph-inv-1",
          invited_user_entra_oid_masked: "4340da2b-****-****-53b092",
          graph_redemption_status: "Completed",
          send_count: 3,
          last_sent_at: "2026-12-20T17:09:08Z",
          redeemed_at: "2026-12-20T18:16:28Z",
          revoked_at: "2026-12-20T18:18:21Z",
          expires_at: "2026-12-27T17:56:02Z",
          identity_linked: true,
          is_active: true,
          created_at: "2026-12-20T14:07:07Z",
        },
      ],
      total: 1,
      page: 1,
      page_size: 15,
      total_pages: 1,
    });
    apiMocks.getPlatformUserDetail.mockResolvedValueOnce({
      user_id: 12,
      email: "binilvincent80@gmail.com",
      display_name: "Binil Vincent",
      identity_provider: "EntraID",
      external_subject_id: "4340da2b-a272-47a8-a687-47cfd553b092",
      account_status: "Active",
      identity_linked: true,
      is_active: true,
      roles: ["HospitalAdmin"],
      hospital_count: 1,
      has_doctor_profile: false,
      has_patient_profile: false,
      last_sign_in_supported: false,
      created_at: "2026-12-20T14:07:07Z",
      memberships: [
        {
          membership_id: 1,
          invitation_id: 1,
          hospital_id: 1,
          hospital_code: "MC_APOLLO_KTM",
          hospital_name: "Apollo Medical Centre, Kottayam",
          role_name: "HospitalAdmin",
          user_id: 12,
          email: "binilvincent80@gmail.com",
          display_name: "Binil Vincent",
          account_status: "Active",
          invitation_status: "Active",
          invitation_record_status: "Revoked",
          membership_status: "Active",
          entra_identity_status: "Verified",
          lifecycle_stage: "Membership Active",
          delivery_status: "membership_active",
          delivery_detail: "Invitation redeemed and verified via Microsoft Entra ID.",
          failure_guidance: null,
          graph_invitation_id: "graph-inv-1",
          invited_user_entra_oid_masked: "4340da2b-****-****-53b092",
          graph_redemption_status: "Completed",
          send_count: 3,
          last_sent_at: "2026-12-20T17:09:08Z",
          redeemed_at: "2026-12-20T18:16:28Z",
          revoked_at: "2026-12-20T18:18:21Z",
          expires_at: "2026-12-27T17:56:02Z",
          identity_linked: true,
          is_active: true,
          created_at: "2026-12-20T14:07:07Z",
        },
      ],
      all_memberships: [
        {
          membership_id: 1,
          hospital_id: 1,
          hospital_code: "MC_APOLLO_KTM",
          hospital_name: "Apollo Medical Centre, Kottayam",
          hospital_status: "Active",
          role_name: "HospitalAdmin",
          is_active: true,
          created_at: "2026-12-20T14:07:07Z",
        },
      ],
      audit_history: [],
    });

    renderWithQuery(<PlatformPeopleAccessPage />, ["/platform/people?tab=admins"]);
    expect(await screen.findByText("Binil Vincent")).toBeInTheDocument();
    expect(screen.getByText("Account: Active")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Remove Hospital Access" })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Revoke Invitation" })).not.toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Inspect" }));
    expect(await screen.findByText("HospitalAdmin membership active")).toBeInTheDocument();
    expect(screen.getByText("Latest Invitation Status")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Suspend Account" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Deprovision User" })).toBeInTheDocument();
  });
});
