import { ApiRequestError } from "@mediconnect/api-client";
import type { AdminDashboardResponse } from "@mediconnect/shared-types";
import { StatePanel, StatusBadge, SurfaceCard } from "@mediconnect/ui";
import { useQuery } from "@tanstack/react-query";
import { useAdminAuth } from "../../auth/AdminAuthContext";
import { adminApiClient } from "../../lib/api";

function KpiSkeletonGrid() {
  return (
    <div
      aria-label="Loading operational KPIs"
      className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-6"
    >
      {Array.from({ length: 6 }).map((_, idx) => (
        <div
          key={idx}
          className="animate-pulse rounded-xl border border-slate-200 bg-white p-4 shadow-xs"
        >
          <div className="h-3 w-24 rounded bg-slate-200" />
          <div className="mt-3 h-7 w-12 rounded bg-slate-200" />
          <div className="mt-2 h-2.5 w-20 rounded bg-slate-100" />
        </div>
      ))}
    </div>
  );
}

function ChartsSkeletonGrid() {
  return (
    <div aria-label="Loading operational charts" className="grid gap-6 lg:grid-cols-3">
      {Array.from({ length: 3 }).map((_, idx) => (
        <div
          key={idx}
          className="animate-pulse rounded-xl border border-slate-200 bg-white p-5 shadow-xs"
        >
          <div className="h-4 w-36 rounded bg-slate-200" />
          <div className="mt-2 h-3 w-48 rounded bg-slate-100" />
          <div className="mt-5 space-y-3">
            <div className="h-3 w-full rounded bg-slate-100" />
            <div className="h-3 w-5/6 rounded bg-slate-100" />
            <div className="h-3 w-2/3 rounded bg-slate-100" />
          </div>
        </div>
      ))}
    </div>
  );
}

function formatSlotPercent(part: number, total: number): number {
  if (total <= 0) {
    return 0;
  }
  return Math.round((part / total) * 100);
}

function buildKpiCards(data: AdminDashboardResponse) {
  return [
    {
      label: "Total Doctors",
      value: data.kpis.total_doctors,
      note: `${data.operational_overview.pending_doctors} pending activation`,
    },
    {
      label: "Active Doctors",
      value: data.kpis.active_doctors,
      note: "Approved for booking",
    },
    {
      label: "Total Departments",
      value: data.kpis.total_departments,
      note: `${data.operational_overview.active_departments} active`,
    },
    {
      label: "Total Specializations",
      value: data.kpis.total_specializations,
      note: `${data.operational_overview.active_specializations} active`,
    },
    {
      label: "Upcoming Appointments",
      value: data.kpis.upcoming_appointments,
      note: "Read-Only · Booked UTC",
    },
    {
      label: "Today's Appointments",
      value: data.kpis.todays_appointments,
      note: "Read-Only · UTC day",
    },
  ];
}

export function AdminOverviewPage() {
  const { principal, displayName } = useAdminAuth();

  const dashboardQuery = useQuery({
    queryKey: ["admin-dashboard"],
    queryFn: () => adminApiClient.getAdminDashboard(),
    retry: false,
  });

  const healthQuery = useQuery({
    queryKey: ["api-health"],
    queryFn: () => adminApiClient.getApiHealth(),
    retry: false,
  });

  const dashboardData = dashboardQuery.data;
  const doctorsByDept = dashboardData?.doctors_by_department ?? [];
  const appointmentTrends = dashboardData?.appointment_trends ?? [];

  const maxDeptDoctors = dashboardData
    ? Math.max(1, ...doctorsByDept.map((d) => d.doctor_count))
    : 1;
  const maxTrendTotal = dashboardData
    ? Math.max(1, ...appointmentTrends.map((t) => t.total_appointments))
    : 1;

  const isForbiddenError =
    dashboardQuery.isError &&
    dashboardQuery.error instanceof ApiRequestError &&
    dashboardQuery.error.statusCode === 403;

  return (
    <div className="space-y-6">
      {/* Live Reporting Header Strip */}
      <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-slate-200 bg-white px-4 py-3 text-sm shadow-xs">
        <div>
          <p className="font-semibold text-slate-900">Hospital Operational Dashboard</p>
          <p className="text-xs text-slate-600">
            Live read-only aggregations from Azure SQL / SQL Server (non-clinical operational
            metrics only).
          </p>
        </div>
        <div className="flex items-center gap-2">
          {dashboardData && (
            <span className="text-xs text-slate-500">
              Updated {new Date(dashboardData.generated_at_utc).toLocaleTimeString()}
            </span>
          )}
          <StatusBadge tone={dashboardQuery.isError ? "danger" : "success"}>
            {dashboardQuery.isPending
              ? "Loading"
              : dashboardQuery.isError
                ? "Error"
                : "Live SQL Data"}
          </StatusBadge>
        </div>
      </div>

      {/* KPI Section */}
      {dashboardQuery.isPending && (
        <>
          <KpiSkeletonGrid />
          <ChartsSkeletonGrid />
        </>
      )}

      {dashboardQuery.isError && (
        <SurfaceCard
          title="Unable to Load Dashboard Metrics"
          description="Operational reporting could not be retrieved from /api/v1/reporting/admin-dashboard."
        >
          <div className="space-y-4">
            <StatePanel
              variant="error"
              title={
                isForbiddenError
                  ? "Administrator Authorization Required"
                  : "Dashboard Metrics Unavailable"
              }
              description={dashboardQuery.error.message}
            />
            <button
              type="button"
              onClick={() => void dashboardQuery.refetch()}
              className="rounded-lg bg-[#0B132B] px-4 py-2 text-xs font-semibold text-white transition hover:bg-slate-800"
            >
              Retry Dashboard Load
            </button>
          </div>
        </SurfaceCard>
      )}

      {dashboardData && (
        <>
          {/* 6 KPI Cards */}
          <section aria-label="Operational KPI summary">
            <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-6">
              {buildKpiCards(dashboardData).map((kpi) => (
                <div
                  key={kpi.label}
                  className="rounded-xl border border-slate-200 bg-white p-4 shadow-xs transition hover:border-teal-300"
                >
                  <p className="text-xs font-medium text-slate-500">{kpi.label}</p>
                  <p className="mt-2 text-2xl font-bold tracking-tight text-slate-900">
                    {kpi.value.toLocaleString()}
                  </p>
                  <p className="mt-1 text-[11px] text-slate-500">{kpi.note}</p>
                </div>
              ))}
            </div>
          </section>

          {/* Charts Grid */}
          <div className="grid gap-6 lg:grid-cols-3">
            {/* Doctors by Department */}
            <SurfaceCard
              title="Doctors by Department"
              description="Active medical staff distribution"
              action={<StatusBadge tone="info">Live</StatusBadge>}
            >
              {doctorsByDept.length === 0 ? (
                <StatePanel
                  variant="empty"
                  title="No Department Data"
                  description="No hospital departments or active doctor assignments have been configured yet."
                />
              ) : (
                <div className="space-y-3">
                  {doctorsByDept.map((item) => {
                    const widthPct = Math.round((item.doctor_count / maxDeptDoctors) * 100);
                    return (
                      <div key={item.department_id} className="space-y-1">
                        <div className="flex justify-between text-xs">
                          <span className="font-medium text-slate-700">{item.department_name}</span>
                          <span className="font-semibold text-slate-900">{item.doctor_count}</span>
                        </div>
                        <div className="h-2 w-full overflow-hidden rounded-full bg-slate-100">
                          <div
                            className="h-full rounded-full bg-teal-600 transition-all"
                            style={{ width: `${widthPct}%` }}
                          />
                        </div>
                      </div>
                    );
                  })}
                </div>
              )}
            </SurfaceCard>

            {/* Appointment Trends */}
            <SurfaceCard
              title="Appointment Trends"
              description="7-day outpatient volume (read-only)"
              action={<StatusBadge tone="info">Live</StatusBadge>}
            >
              {appointmentTrends.every((p) => p.total_appointments === 0) ? (
                <StatePanel
                  variant="empty"
                  title="No Recent Appointments"
                  description="No booked or completed appointments were recorded in the past 7 UTC days."
                />
              ) : (
                <div className="flex h-44 items-end justify-between gap-2 pt-4">
                  {appointmentTrends.map((point) => (
                    <div
                      key={point.trend_date}
                      className="flex flex-1 flex-col items-center gap-1.5"
                    >
                      <span className="text-[11px] font-semibold text-slate-700">
                        {point.total_appointments}
                      </span>
                      <div className="flex h-28 w-full items-end rounded-t-md bg-slate-100 px-1">
                        <div
                          className="w-full rounded-t bg-[#0B132B] transition-all"
                          style={{
                            height: `${Math.round((point.total_appointments / maxTrendTotal) * 100)}%`,
                          }}
                        />
                      </div>
                      <span className="text-[11px] text-slate-500">{point.label}</span>
                    </div>
                  ))}
                </div>
              )}
            </SurfaceCard>

            {/* Operational Overview */}
            <SurfaceCard
              title="Operational Overview"
              description="Slot capacity & utilization summary"
              action={<StatusBadge tone="info">Live</StatusBadge>}
            >
              {dashboardData.operational_overview.total_slots === 0 ? (
                <StatePanel
                  variant="empty"
                  title="No Upcoming Slots"
                  description="No appointment slots are scheduled from today onward. Waiting list entries: 0."
                />
              ) : (
                <div className="space-y-4">
                  <div className="flex h-3 w-full overflow-hidden rounded-full bg-slate-100">
                    <div
                      className="bg-teal-600"
                      style={{
                        width: `${formatSlotPercent(
                          dashboardData.operational_overview.available_slots,
                          dashboardData.operational_overview.total_slots,
                        )}%`,
                      }}
                    />
                    <div
                      className="bg-[#0B132B]"
                      style={{
                        width: `${formatSlotPercent(
                          dashboardData.operational_overview.reserved_slots,
                          dashboardData.operational_overview.total_slots,
                        )}%`,
                      }}
                    />
                    <div
                      className="bg-slate-400"
                      style={{
                        width: `${formatSlotPercent(
                          dashboardData.operational_overview.blocked_slots,
                          dashboardData.operational_overview.total_slots,
                        )}%`,
                      }}
                    />
                  </div>
                  <ul className="space-y-2.5 text-sm">
                    <li className="flex items-center justify-between">
                      <span className="flex items-center gap-2 text-xs font-medium text-slate-700">
                        <span className="h-2.5 w-2.5 rounded-full bg-teal-600" aria-hidden="true" />
                        Available Slots
                      </span>
                      <span className="text-xs font-semibold text-slate-900">
                        {dashboardData.operational_overview.available_slots} (
                        {formatSlotPercent(
                          dashboardData.operational_overview.available_slots,
                          dashboardData.operational_overview.total_slots,
                        )}
                        %)
                      </span>
                    </li>
                    <li className="flex items-center justify-between">
                      <span className="flex items-center gap-2 text-xs font-medium text-slate-700">
                        <span
                          className="h-2.5 w-2.5 rounded-full bg-[#0B132B]"
                          aria-hidden="true"
                        />
                        Reserved Slots
                      </span>
                      <span className="text-xs font-semibold text-slate-900">
                        {dashboardData.operational_overview.reserved_slots} (
                        {formatSlotPercent(
                          dashboardData.operational_overview.reserved_slots,
                          dashboardData.operational_overview.total_slots,
                        )}
                        %)
                      </span>
                    </li>
                    <li className="flex items-center justify-between">
                      <span className="flex items-center gap-2 text-xs font-medium text-slate-700">
                        <span
                          className="h-2.5 w-2.5 rounded-full bg-slate-400"
                          aria-hidden="true"
                        />
                        Blocked Slots
                      </span>
                      <span className="text-xs font-semibold text-slate-900">
                        {dashboardData.operational_overview.blocked_slots} (
                        {formatSlotPercent(
                          dashboardData.operational_overview.blocked_slots,
                          dashboardData.operational_overview.total_slots,
                        )}
                        %)
                      </span>
                    </li>
                  </ul>
                </div>
              )}
            </SurfaceCard>
          </div>
        </>
      )}

      {/* Operational Readiness & Live Backend Status */}
      <div className="grid gap-6 lg:grid-cols-2">
        <SurfaceCard
          title="Operational Readiness & Activity"
          description="Platform governance summary (non-clinical; restricted audit logs excluded)."
        >
          <ul className="divide-y divide-slate-100">
            <li className="flex items-start justify-between gap-3 py-3 first:pt-0 last:pb-0">
              <div>
                <p className="text-sm font-medium text-slate-900">Entra ID Workforce MFA Verified</p>
                <p className="text-xs text-slate-600">
                  Administrator session authenticated with server-side amr=mfa assurance.
                </p>
              </div>
              <StatusBadge tone="success">Active</StatusBadge>
            </li>
            <li className="flex items-start justify-between gap-3 py-3 first:pt-0 last:pb-0">
              <div>
                <p className="text-sm font-medium text-slate-900">SDR-19 Clinical Boundary Enforced</p>
                <p className="text-xs text-slate-600">
                  Clinical notes, prescriptions, and audit logs remain restricted from Admin access.
                </p>
              </div>
              <StatusBadge tone="neutral">Policy</StatusBadge>
            </li>
            <li className="flex items-start justify-between gap-3 py-3 first:pt-0 last:pb-0">
              <div>
                <p className="text-sm font-medium text-slate-900">Waiting List Queue</p>
                <p className="text-xs text-slate-600">
                  {dashboardData
                    ? `${dashboardData.operational_overview.waiting_list_entries} patients currently waiting for open slots.`
                    : "Waiting for live reporting summary."}
                </p>
              </div>
              <StatusBadge tone="info">Read-Only</StatusBadge>
            </li>
          </ul>
        </SurfaceCard>

        <SurfaceCard
          title="Live Session & Backend Connectivity"
          description="Real-time verification against FastAPI /api/v1/identity/me and /api/v1/health."
          action={<StatusBadge tone="success">Live</StatusBadge>}
        >
          <div className="space-y-3">
            <StatePanel
              variant="success"
              title={`Signed in as ${displayName ?? "Hospital Admin"}`}
              description={`Provider: ${principal?.identity_provider ?? "EntraID"} · Roles: ${principal?.roles.join(", ") ?? "Admin"} · MFA Verified`}
            />

            {healthQuery.isPending && (
              <StatePanel
                variant="loading"
                title="Checking MediConnect API..."
                description="Contacting /api/v1/health."
              />
            )}
            {healthQuery.isError && (
              <StatePanel
                variant="error"
                title="API Currently Unreachable"
                description={healthQuery.error.message}
              />
            )}
            {healthQuery.isSuccess && (
              <StatePanel
                variant="success"
                title={`${healthQuery.data.service} v${healthQuery.data.version} Connected`}
                description={`Environment: ${healthQuery.data.environment} · Registered backend modules: ${healthQuery.data.registered_modules.length}`}
              />
            )}
          </div>
        </SurfaceCard>
      </div>
    </div>
  );
}
