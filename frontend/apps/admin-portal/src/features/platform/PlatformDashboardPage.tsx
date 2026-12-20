import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { Link } from "react-router-dom";
import { AdminIcon } from "../../components/AdminIcon";
import { StatusDistributionBar, TrendBarChart } from "./PlatformChartPrimitives";
import {
  CardGridSkeleton,
  EmptyState,
  ErrorState,
  formatDateTime,
  formatNumber,
  KpiCard,
  PageHeader,
  SemanticBadge,
  TableSkeleton,
} from "./components/PlatformPrimitives";
import { extractPlatformError, fetchPlatformDashboard, platformKeys } from "./platformApi";

export function PlatformDashboardPage() {
  const [days, setDays] = useState("30");

  const query = useQuery({
    queryKey: platformKeys.dashboard({ days }),
    queryFn: () => fetchPlatformDashboard({ days }),
  });

  if (query.isLoading) {
    return (
      <div className="space-y-6">
        <PageHeader
          eyebrow="Platform Control Plane"
          title="Platform Overview"
          description="Live multi-hospital governance metrics, onboarding queues, and operational health."
        />
        <CardGridSkeleton count={8} />
        <TableSkeleton rows={5} cols={4} />
      </div>
    );
  }

  if (query.isError) {
    return (
      <div className="space-y-6">
        <PageHeader
          eyebrow="Platform Control Plane"
          title="Platform Overview"
          description="Live multi-hospital governance metrics, onboarding queues, and operational health."
        />
        <ErrorState
          title="Unable to load platform overview"
          description={extractPlatformError(query.error, "Failed to retrieve live platform metrics.")}
          onRetry={() => void query.refetch()}
        />
      </div>
    );
  }

  const d = query.data;
  if (!d) return null;

  const pendingHospitals = d.pending_hospitals ?? 0;
  const pendingInvites = d.pending_admin_invitations ?? 0;
  const suspendedHospitals = d.suspended_hospitals ?? 0;
  const totalDepartments = d.total_departments ?? 0;
  const activeDepartments = d.active_departments ?? 0;
  const activeDoctors = d.active_doctors ?? d.total_doctors;
  const health = d.operational_health;

  const statusDistribution = d.hospital_status_distribution ?? [];
  const hospitalGrowth = d.hospital_growth ?? [];
  const userRegistrations = d.user_registrations ?? [];
  const recentHospitals = d.recent_hospitals ?? [];
  const recentAuditEvents = d.recent_audit_events ?? [];
  const recentSecurityEvents = d.recent_security_events ?? [];

  return (
    <div className="space-y-6">
      <PageHeader
        eyebrow="Platform Control Plane"
        title="Platform Overview"
        description="Real-time governance across MediConnect hospitals, workforce access, clinical directories, and platform security."
        actions={
          <>
            <div className="flex items-center gap-1.5 rounded-md border border-slate-200 bg-white px-2.5 py-1.5 text-xs">
              <AdminIcon name="calendar" className="h-3.5 w-3.5 text-slate-400" />
              <label htmlFor="overview-days" className="sr-only">
                Date range window
              </label>
              <select
                id="overview-days"
                value={days}
                onChange={(e) => setDays(e.target.value)}
                className="bg-transparent font-medium text-slate-700 focus:outline-none"
              >
                <option value="7">Last 7 days</option>
                <option value="14">Last 14 days</option>
                <option value="30">Last 30 days</option>
                <option value="90">Last 90 days</option>
              </select>
            </div>
            <button
              type="button"
              onClick={() => void query.refetch()}
              className="inline-flex items-center gap-1.5 rounded-md border border-slate-200 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 transition-colors hover:bg-slate-50"
            >
              <AdminIcon name="refresh" className="h-3.5 w-3.5" />
              Refresh
            </button>
            <Link
              to="/platform/hospitals?action=create"
              className="inline-flex items-center gap-1.5 rounded-md bg-indigo-700 px-3.5 py-1.5 text-xs font-semibold text-white shadow-xs transition-colors hover:bg-indigo-800"
            >
              <AdminIcon name="plus" className="h-3.5 w-3.5" />
              Register Hospital
            </Link>
          </>
        }
      />

      {/* Operational Health Indicator Strip */}
      {health && (
        <div className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-slate-200/90 bg-white px-4 py-3 shadow-[0_1px_2px_rgba(15,23,42,0.03)]">
          <div className="flex flex-wrap items-center gap-x-5 gap-y-2 text-xs">
            <div className="flex items-center gap-2">
              <span className="font-semibold text-slate-900">Operational Health</span>
              <SemanticBadge
                tone={
                  health.overall_status === "healthy"
                    ? "success"
                    : health.overall_status === "degraded"
                      ? "warning"
                      : "danger"
                }
              >
                {health.overall_status === "healthy"
                  ? "Healthy"
                  : health.overall_status === "degraded"
                    ? "Degraded"
                    : "Unavailable"}
              </SemanticBadge>
            </div>
            <span className="text-slate-500">
              API:{" "}
              <strong className="font-medium text-slate-800">
                {health.api_status === "healthy" ? "Online" : "Degraded"}
              </strong>
            </span>
            <span className="text-slate-500">
              SQL Server:{" "}
              <strong className="font-medium tabular-nums text-slate-800">
                {health.database_status === "healthy"
                  ? `Connected${health.database_latency_ms !== null ? ` (${health.database_latency_ms} ms)` : ""}`
                  : "Unavailable"}
              </strong>
            </span>
            <span className="text-slate-500">
              Auth:{" "}
              <strong className="font-medium text-slate-800">
                {health.auth_mode} · {health.mfa_enforced ? "MFA Enforced" : "MFA Optional"}
              </strong>
            </span>
            <span className="text-slate-500">
              Email:{" "}
              <strong className="font-medium text-slate-800">
                {health.email_delivery_status === "configured" ? "Configured" : "Not configured"}
              </strong>
            </span>
          </div>
          <Link
            to="/platform/system-health"
            className="text-xs font-semibold text-teal-700 hover:text-teal-900"
          >
            System Health →
          </Link>
        </div>
      )}

      {/* Primary KPI Grid — 8 concise, actionable cards */}
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <KpiCard
          label="Total Hospitals"
          value={d.total_hospitals}
          subtext={`${formatNumber(d.active_hospitals)} active · ${formatNumber(d.inactive_hospitals)} inactive`}
          icon="building"
          tone="teal"
          to="/platform/hospitals"
        />
        <KpiCard
          label="Active & Suspended"
          value={d.active_hospitals}
          subtext={`${formatNumber(suspendedHospitals)} suspended · ${formatNumber(pendingHospitals)} pending`}
          icon="checkCircle"
          tone={suspendedHospitals > 0 ? "danger" : "success"}
          to="/platform/hospitals"
        />
        <KpiCard
          label="Registered Users"
          value={d.total_users}
          subtext={`${formatNumber(d.active_users)} active · ${formatNumber(d.super_admin_count)} SuperAdmins`}
          icon="users"
          tone="indigo"
          to="/platform/people"
        />
        <KpiCard
          label="Active HospitalAdmins"
          value={d.active_hospital_memberships}
          subtext={`${formatNumber(d.hospital_admin_count)} users with HospitalAdmin role`}
          icon="userCheck"
          tone="teal"
          to="/platform/people?tab=admins"
        />
        <KpiCard
          label="Doctors Across Hospitals"
          value={d.total_doctors}
          subtext={`${formatNumber(activeDoctors)} active · ${formatNumber(d.global_specializations_count)} specializations`}
          icon="stethoscope"
          tone="neutral"
          to="/platform/clinical?tab=doctors"
        />
        <KpiCard
          label="Clinical Departments"
          value={totalDepartments}
          subtext={`${formatNumber(activeDepartments)} active across registered hospitals`}
          icon="layers"
          tone="neutral"
          to="/platform/clinical?tab=departments"
        />
        <KpiCard
          label="Pending Hospital Onboarding"
          value={pendingHospitals}
          subtext={
            pendingHospitals > 0
              ? "Awaiting SuperAdmin activation"
              : "No pending hospital activations"
          }
          icon="hourglass"
          tone={pendingHospitals > 0 ? "warning" : "neutral"}
          to="/platform/hospitals?status=Pending"
        />
        <KpiCard
          label="Pending Admin Identity Link"
          value={pendingInvites}
          subtext={
            pendingInvites > 0
              ? "Entra Object ID verification needed"
              : "All invited admins linked"
          }
          icon="link"
          tone={pendingInvites > 0 ? "warning" : "neutral"}
          to="/platform/people?tab=admins&invitation_status=PendingInvitation"
        />
      </div>

      {/* Adoption Trends & Tenant Distribution */}
      <div className="grid grid-cols-1 gap-4 lg:grid-cols-3">
        <StatusDistributionBar
          title="Hospital Lifecycle Status"
          items={statusDistribution}
          emptyLabel="No hospitals registered yet. Register your first hospital to begin onboarding."
        />
        <TrendBarChart
          title="Hospital Adoption Trend"
          subtitle={`New hospitals registered (${days}d)`}
          points={hospitalGrowth}
          accentClass="bg-indigo-600"
          emptyLabel={`No new hospitals registered in the last ${days} days.`}
        />
        <TrendBarChart
          title="User Account Growth"
          subtitle={`New accounts provisioned (${days}d)`}
          points={userRegistrations}
          accentClass="bg-teal-600"
          emptyLabel={`No new user accounts created in the last ${days} days.`}
        />
      </div>

      {/* Operational Feeds: Recent Hospitals, Recent Admin Activity, Security Alerts */}
      <div className="grid grid-cols-1 gap-6 xl:grid-cols-3">
        {/* Recent Hospitals */}
        <section className="flex flex-col overflow-hidden rounded-lg border border-slate-200/90 bg-white shadow-[0_1px_2px_rgba(15,23,42,0.04)]">
          <div className="flex items-center justify-between border-b border-slate-200/80 px-4 py-3">
            <h3 className="text-sm font-semibold text-slate-900">Recent Hospitals</h3>
            <Link
              to="/platform/hospitals"
              className="text-xs font-semibold text-indigo-700 hover:text-indigo-900"
            >
              View directory →
            </Link>
          </div>
          {recentHospitals.length === 0 ? (
            <div className="p-5">
              <EmptyState
                icon="building"
                title="No hospitals registered"
                description="Register a hospital tenant to start managing departments, doctors, and administrators."
              />
            </div>
          ) : (
            <div className="divide-y divide-slate-100">
              {recentHospitals.map((h) => (
                <Link
                  key={h.hospital_id}
                  to={`/platform/hospitals/${h.hospital_id}`}
                  className="flex items-center justify-between gap-3 px-4 py-3 transition-colors hover:bg-slate-50"
                >
                  <div className="min-w-0">
                    <p className="truncate text-sm font-medium text-slate-900">{h.hospital_name}</p>
                    <p className="mt-0.5 text-[11px] text-slate-500">
                      <span className="font-mono">{h.hospital_code}</span> ·{" "}
                      {formatNumber(h.department_count ?? 0)} depts ·{" "}
                      {formatNumber(h.doctor_count ?? 0)} doctors
                    </p>
                  </div>
                  <SemanticBadge>{h.hospital_status}</SemanticBadge>
                </Link>
              ))}
            </div>
          )}
        </section>

        {/* Recent Administrative Activity */}
        <section className="flex flex-col overflow-hidden rounded-lg border border-slate-200/90 bg-white shadow-[0_1px_2px_rgba(15,23,42,0.04)]">
          <div className="flex items-center justify-between border-b border-slate-200/80 px-4 py-3">
            <h3 className="text-sm font-semibold text-slate-900">Recent Administrative Activity</h3>
            <Link
              to="/platform/audit-logs"
              className="text-xs font-semibold text-indigo-700 hover:text-indigo-900"
            >
              Full trail →
            </Link>
          </div>
          {recentAuditEvents.length === 0 ? (
            <div className="p-5">
              <EmptyState
                icon="activity"
                title="No administrative activity"
                description="Administrative actions across hospitals, users, and clinical directories will appear here."
              />
            </div>
          ) : (
            <div className="divide-y divide-slate-100">
              {recentAuditEvents.slice(0, 6).map((ev) => (
                <div key={ev.audit_event_id} className="px-4 py-3">
                  <div className="flex items-center justify-between gap-2">
                    <span className="truncate text-xs font-semibold text-slate-900">
                      {ev.event_type}
                    </span>
                    <span className="shrink-0 text-[11px] tabular-nums text-slate-400">
                      {formatDateTime(ev.occurred_at)}
                    </span>
                  </div>
                  <p className="mt-0.5 line-clamp-2 text-xs text-slate-600">{ev.event_summary}</p>
                  <p className="mt-1 text-[11px] text-slate-400">
                    {ev.actor_display_name ?? (ev.actor_user_id ? `Actor #${ev.actor_user_id}` : "System")}
                    {ev.hospital_name ? ` · ${ev.hospital_name}` : " · Platform"}
                  </p>
                </div>
              ))}
            </div>
          )}
        </section>

        {/* Security Alerts */}
        <section className="flex flex-col overflow-hidden rounded-lg border border-slate-200/90 bg-white shadow-[0_1px_2px_rgba(15,23,42,0.04)]">
          <div className="flex items-center justify-between border-b border-slate-200/80 px-4 py-3">
            <h3 className="text-sm font-semibold text-slate-900">Security &amp; Access Alerts</h3>
            <Link
              to="/platform/audit-logs?outcome=Denied"
              className="text-xs font-semibold text-indigo-700 hover:text-indigo-900"
            >
              Investigate →
            </Link>
          </div>
          {recentSecurityEvents.length === 0 ? (
            <div className="p-5">
              <EmptyState
                icon="shieldCheck"
                title="No security alerts"
                description="Authentication denials, role changes, and lifecycle security events are logged here automatically."
              />
            </div>
          ) : (
            <div className="divide-y divide-slate-100">
              {recentSecurityEvents.slice(0, 6).map((ev) => (
                <div key={ev.audit_event_id} className="px-4 py-3">
                  <div className="flex items-center justify-between gap-2">
                    <SemanticBadge
                      tone={
                        ev.outcome === "Denied" || ev.outcome === "Failure"
                          ? "danger"
                          : ev.event_type.includes("Suspend") || ev.event_type.includes("Revok")
                            ? "warning"
                            : "info"
                      }
                    >
                      {ev.event_type}
                    </SemanticBadge>
                    <span className="shrink-0 text-[11px] tabular-nums text-slate-400">
                      {formatDateTime(ev.occurred_at)}
                    </span>
                  </div>
                  <p className="mt-1 line-clamp-2 text-xs text-slate-600">{ev.event_summary}</p>
                </div>
              ))}
            </div>
          )}
        </section>
      </div>
    </div>
  );
}
