import { StatePanel } from "@mediconnect/ui";
import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { Link } from "react-router-dom";
import { StatusDistributionBar, TrendBarChart } from "./PlatformChartPrimitives";
import { extractPlatformError, fetchPlatformDashboard, platformKeys } from "./platformApi";

export function PlatformDashboardPage() {
  const [days, setDays] = useState("30");
  const query = useQuery({
    queryKey: platformKeys.dashboard({ days }),
    queryFn: () => fetchPlatformDashboard({ days }),
  });

  if (query.isLoading) {
    return (
      <StatePanel
        variant="loading"
        title="Loading Platform Dashboard"
        description="Fetching multi-hospital platform metrics..."
      />
    );
  }

  if (query.isError) {
    return (
      <StatePanel
        variant="error"
        title="Unable to load platform dashboard"
        description={extractPlatformError(query.error, "Failed to load platform metrics.")}
        action={
          <button
            type="button"
            onClick={() => void query.refetch()}
            className="rounded-lg bg-slate-900 px-3 py-1.5 text-xs font-medium text-white hover:bg-slate-800"
          >
            Retry
          </button>
        }
      />
    );
  }

  const d = query.data;
  if (!d) return null;

  const statusDistribution = d.hospital_status_distribution ?? [];
  const hospitalGrowth = d.hospital_growth ?? [];
  const userRegistrations = d.user_registrations ?? [];
  const recentHospitals = d.recent_hospitals ?? [];
  const recentSecurityEvents = d.recent_security_events ?? [];
  const recentAuditEvents = d.recent_audit_events ?? [];
  const feedEvents = recentSecurityEvents.length > 0 ? recentSecurityEvents : recentAuditEvents;

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4 rounded-2xl border border-indigo-200 bg-gradient-to-r from-[#0B1428] to-[#1E293B] p-6 text-white shadow-sm">
        <div>
          <p className="text-xs font-semibold uppercase tracking-wider text-indigo-300">
            Platform Administration
          </p>
          <h2 className="mt-1 text-2xl font-semibold">MediConnect Multi-Tenant Control Plane</h2>
          <p className="mt-1 text-sm text-slate-300">
            Manage registered hospitals, administrator memberships, global specialization catalogs,
            and platform audit trails without accessing hospital clinical PHI.
          </p>
        </div>
        <div className="flex items-center gap-2">
          <label htmlFor="dashboard-days" className="text-xs text-slate-300">
            Window
          </label>
          <select
            id="dashboard-days"
            value={days}
            onChange={(e) => setDays(e.target.value)}
            className="rounded-lg border border-slate-600 bg-slate-900/80 px-3 py-1.5 text-xs font-medium text-white"
          >
            <option value="7">Last 7 days</option>
            <option value="14">Last 14 days</option>
            <option value="30">Last 30 days</option>
            <option value="90">Last 90 days</option>
          </select>
        </div>
      </div>

      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <Link
          to="/platform/hospitals"
          className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm transition hover:border-indigo-300"
        >
          <p className="text-xs font-medium uppercase text-slate-500">Total Hospitals</p>
          <p className="mt-1 text-2xl font-semibold text-slate-900">{d.total_hospitals}</p>
          <p className="mt-1 text-xs text-emerald-700">
            {d.active_hospitals} active · {d.pending_hospitals} pending · {d.suspended_hospitals}{" "}
            suspended
          </p>
        </Link>
        <Link
          to="/platform/hospital-admins"
          className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm transition hover:border-indigo-300"
        >
          <p className="text-xs font-medium uppercase text-slate-500">Hospital Admins</p>
          <p className="mt-1 text-2xl font-semibold text-indigo-700">{d.hospital_admin_count}</p>
          <p className="mt-1 text-xs text-slate-600">
            {d.active_hospital_memberships} active memberships · {d.super_admin_count} SuperAdmins
          </p>
        </Link>
        <Link
          to="/platform/users"
          className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm transition hover:border-indigo-300"
        >
          <p className="text-xs font-medium uppercase text-slate-500">Platform Users</p>
          <p className="mt-1 text-2xl font-semibold text-slate-900">{d.total_users}</p>
          <p className="mt-1 text-xs text-slate-600">
            {d.active_users} active · {d.total_doctors} doctors · {d.total_patients} patients
          </p>
        </Link>
        <Link
          to="/platform/audit-logs"
          className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm transition hover:border-indigo-300"
        >
          <p className="text-xs font-medium uppercase text-slate-500">Governance & Catalog</p>
          <p className="mt-1 text-2xl font-semibold text-slate-900">
            {d.recent_audit_events_count}
          </p>
          <p className="mt-1 text-xs text-slate-600">
            audit events · {d.global_specializations_count} global specializations
          </p>
        </Link>
      </div>

      <div className="grid grid-cols-1 gap-4 lg:grid-cols-3">
        <StatusDistributionBar
          title="Hospital Status Distribution"
          items={statusDistribution}
        />
        <TrendBarChart
          title="Hospital Onboarding Growth"
          subtitle={`New hospitals (${days}d)`}
          points={hospitalGrowth}
          accentClass="bg-indigo-600"
        />
        <TrendBarChart
          title="User Registrations"
          subtitle={`New accounts (${days}d)`}
          points={userRegistrations}
          accentClass="bg-emerald-600"
        />
      </div>

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        <div className="rounded-xl border border-slate-200 bg-white shadow-sm">
          <div className="flex items-center justify-between border-b border-slate-200 px-5 py-3">
            <h3 className="text-sm font-semibold text-slate-900">Recent Hospitals</h3>
            <Link to="/platform/hospitals" className="text-xs font-medium text-indigo-700">
              View all
            </Link>
          </div>
          {recentHospitals.length === 0 ? (
            <p className="p-5 text-xs text-slate-500">No hospitals registered yet.</p>
          ) : (
            <div className="divide-y divide-slate-100">
              {recentHospitals.map((h) => (
                <Link
                  key={h.hospital_id}
                  to={`/platform/hospitals/${h.hospital_id}`}
                  className="flex items-center justify-between px-5 py-3 text-sm hover:bg-slate-50"
                >
                  <div>
                    <p className="font-medium text-slate-900">{h.hospital_name}</p>
                    <p className="text-xs text-slate-500">{h.hospital_code}</p>
                  </div>
                  <span className="rounded-full bg-slate-100 px-2.5 py-0.5 text-xs font-medium text-slate-700">
                    {h.hospital_status}
                  </span>
                </Link>
              ))}
            </div>
          )}
        </div>

        <div className="rounded-xl border border-slate-200 bg-white shadow-sm">
          <div className="flex items-center justify-between border-b border-slate-200 px-5 py-3">
            <h3 className="text-sm font-semibold text-slate-900">Recent Security & Audit Events</h3>
            <Link to="/platform/audit-logs" className="text-xs font-medium text-indigo-700">
              Audit trail
            </Link>
          </div>
          {feedEvents.length === 0 ? (
            <p className="p-5 text-xs text-slate-500">No audit events recorded yet.</p>
          ) : (
            <div className="divide-y divide-slate-100">
              {feedEvents.slice(0, 5).map((ev) => (
                  <div key={ev.audit_event_id} className="px-5 py-3 text-sm">
                    <div className="flex items-center justify-between gap-2">
                      <span className="font-medium text-slate-900">{ev.event_type}</span>
                      <span className="text-xs text-slate-400">
                        {new Date(ev.occurred_at).toLocaleString()}
                      </span>
                    </div>
                    <p className="mt-0.5 text-xs text-slate-600">{ev.event_summary}</p>
                  </div>
                ))}
            </div>
          )}
        </div>
      </div>

      <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
        <h3 className="text-sm font-semibold text-slate-900">Quick Governance Actions</h3>
        <div className="mt-3 flex flex-wrap gap-3">
          <Link
            to="/platform/hospitals"
            className="rounded-lg bg-indigo-600 px-3.5 py-2 text-xs font-medium text-white hover:bg-indigo-700"
          >
            Manage Hospitals
          </Link>
          <Link
            to="/platform/hospital-admins"
            className="rounded-lg border border-slate-200 px-3.5 py-2 text-xs font-medium text-slate-700 hover:bg-slate-50"
          >
            Assign Hospital Admins
          </Link>
          <Link
            to="/platform/roles"
            className="rounded-lg border border-slate-200 px-3.5 py-2 text-xs font-medium text-slate-700 hover:bg-slate-50"
          >
            Roles & Permissions
          </Link>
          <Link
            to="/platform/system-health"
            className="rounded-lg border border-slate-200 px-3.5 py-2 text-xs font-medium text-slate-700 hover:bg-slate-50"
          >
            System Health
          </Link>
        </div>
      </div>
    </div>
  );
}
