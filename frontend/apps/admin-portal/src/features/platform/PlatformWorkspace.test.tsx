import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { describe, expect, it, vi } from "vitest";
import { PlatformDashboardPage } from "./PlatformDashboardPage";
import { PlatformReportsPage, PlatformSettingsPage } from "./PlatformGovernancePages";
import { PlatformNotificationsPage } from "./PlatformNotificationsPage";
import { PlatformRolesPage } from "./PlatformRolesPage";
import { PlatformSystemHealthPage } from "./PlatformSystemHealthPage";

vi.mock("../../lib/api", () => ({
  adminApiClient: {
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
      total_doctors: 6,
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
        },
      ],
      recent_audit_events: [],
      recent_security_events: [
        {
          audit_event_id: 99,
          actor_user_id: 1,
          event_type: "PlatformHospitalCreated",
          entity_name: "Hospital",
          entity_id: "1",
          event_summary: "Created Alpha Medical Center",
          occurred_at: "2026-12-19T00:00:00Z",
          hospital_id: 1,
        },
      ],
    }),
    getPlatformRoles: vi.fn().mockResolvedValue({
      roles: [
        {
          role_id: 1,
          role_name: "SuperAdmin",
          description: "Platform-wide governance.",
          user_count: 1,
          permissions: ["platform:dashboard:read", "platform:hospitals:manage"],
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
    getPlatformSettings: vi.fn().mockResolvedValue({
      app_name: "MediConnect",
      app_version: "0.1.0",
      environment: "local",
      auth_mode: "entra",
      db_auth_mode: "sql",
      db_rls_enabled: false,
      mfa_required_for_admin_and_doctor: true,
      email_delivery_configured: false,
      self_assign_superadmin_allowed: false,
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
      api_status: "ok",
      database_status: "connected",
      database_latency_ms: 4.2,
      app_version: "0.1.0",
      environment: "local",
      auth_mode: "entra",
      db_rls_enabled: false,
      email_delivery_status: "not_configured",
      checked_at_utc: "2026-12-19T00:00:00Z",
    }),
  },
}));

function renderWithQuery(ui: React.ReactElement) {
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  return render(
    <QueryClientProvider client={client}>
      <MemoryRouter>{ui}</MemoryRouter>
    </QueryClientProvider>,
  );
}

describe("SuperAdmin Platform Workspace Pages", () => {
  it("renders expanded dashboard KPIs, charts, and recent activity", async () => {
    renderWithQuery(<PlatformDashboardPage />);
    expect(await screen.findByText("MediConnect Multi-Tenant Control Plane")).toBeInTheDocument();
    expect(screen.getByText("Alpha Medical Center")).toBeInTheDocument();
    expect(screen.getByText("PlatformHospitalCreated")).toBeInTheDocument();
  });

  it("renders canonical roles and permissions catalog", async () => {
    renderWithQuery(<PlatformRolesPage />);
    expect(await screen.findByRole("heading", { name: "SuperAdmin" })).toBeInTheDocument();
    expect(screen.getByText("platform:hospitals:manage")).toBeInTheDocument();
  });

  it("renders cross-tenant reports and settings", async () => {
    renderWithQuery(<PlatformReportsPage />);
    expect(
      await screen.findByText("Cross-Tenant Governance Analytics (Zero Clinical PHI)"),
    ).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Export CSV" })).toBeInTheDocument();

    renderWithQuery(<PlatformSettingsPage />);
    expect(await screen.findByText("Blocked by policy", { exact: false })).toBeInTheDocument();
  });

  it("renders notifications and live system health diagnostics", async () => {
    renderWithQuery(<PlatformNotificationsPage />);
    expect(
      await screen.findByText("Hospital pending activation: Beta Clinic"),
    ).toBeInTheDocument();

    renderWithQuery(<PlatformSystemHealthPage />);
    expect(await screen.findByText("All Core Services Operational")).toBeInTheDocument();
    expect(screen.getByText("SELECT 1 Latency: 4.2 ms")).toBeInTheDocument();
  });
});
