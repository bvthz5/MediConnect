import { StatePanel } from "@mediconnect/ui";
import { useQuery } from "@tanstack/react-query";
import { Link } from "react-router-dom";
import { extractPlatformError, fetchPlatformDashboard, platformKeys } from "./platformApi";

export function PlatformDashboardPage() {
  const query = useQuery({
    queryKey: platformKeys.dashboard,
    queryFn: fetchPlatformDashboard,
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

  return (
    <div className="space-y-6">
      <div className="rounded-2xl border border-indigo-200 bg-gradient-to-r from-[#0B1428] to-[#1E293B] p-6 text-white shadow-sm">
        <p className="text-xs font-semibold uppercase tracking-wider text-indigo-300">
          Platform Administration
        </p>
        <h2 className="mt-1 text-2xl font-semibold">MediConnect Multi-Tenant Control Plane</h2>
        <p className="mt-1 text-sm text-slate-300">
          Manage registered hospitals, administrator memberships, global specialization catalogs, and
          platform audit trails without accessing hospital clinical PHI.
        </p>
      </div>

      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3">
        <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
          <p className="text-xs font-medium uppercase text-slate-500">Total Hospitals</p>
          <p className="mt-1 text-2xl font-semibold text-slate-900">{d.total_hospitals}</p>
          <p className="mt-1 text-xs text-emerald-700">{d.active_hospitals} active</p>
        </div>
        <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
          <p className="text-xs font-medium uppercase text-slate-500">Pending Onboarding</p>
          <p className="mt-1 text-2xl font-semibold text-amber-700">{d.pending_hospitals}</p>
          <p className="mt-1 text-xs text-slate-600">{d.inactive_hospitals} non-active total</p>
        </div>
        <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
          <p className="text-xs font-medium uppercase text-slate-500">Total Administrators</p>
          <p className="mt-1 text-2xl font-semibold text-indigo-700">{d.hospital_admin_count}</p>
          <p className="mt-1 text-xs text-slate-600">
            {d.active_hospital_memberships} active hospital memberships
          </p>
        </div>
        <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
          <p className="text-xs font-medium uppercase text-slate-500">Platform Users</p>
          <p className="mt-1 text-2xl font-semibold text-slate-900">{d.total_users}</p>
          <p className="mt-1 text-xs text-slate-600">{d.active_users} active accounts</p>
        </div>
        <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
          <p className="text-xs font-medium uppercase text-slate-500">Global Specializations</p>
          <p className="mt-1 text-2xl font-semibold text-slate-900">
            {d.global_specializations_count}
          </p>
          <p className="mt-1 text-xs text-slate-600">Shared clinical catalog</p>
        </div>
        <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
          <p className="text-xs font-medium uppercase text-slate-500">Recent Audit Activity</p>
          <p className="mt-1 text-2xl font-semibold text-slate-900">
            {d.recent_audit_events_count}
          </p>
          <p className="mt-1 text-xs text-slate-600">Platform &amp; hospital audit events</p>
        </div>
      </div>

      <div className="grid grid-cols-1 gap-4 md:grid-cols-3">
        <Link
          to="/platform/hospitals"
          className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm transition hover:border-indigo-300"
        >
          <h3 className="font-semibold text-slate-900">Manage Hospitals</h3>
          <p className="mt-1 text-sm text-slate-600">
            Onboard new hospitals, update registration metadata, and toggle tenant status.
          </p>
        </Link>
        <Link
          to="/platform/hospital-admins"
          className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm transition hover:border-indigo-300"
        >
          <h3 className="font-semibold text-slate-900">Hospital Admin Memberships</h3>
          <p className="mt-1 text-sm text-slate-600">
            Assign Entra workforce administrators to hospitals and manage membership status.
          </p>
        </Link>
        <Link
          to="/platform/audit-logs"
          className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm transition hover:border-indigo-300"
        >
          <h3 className="font-semibold text-slate-900">Platform Audit Trail</h3>
          <p className="mt-1 text-sm text-slate-600">
            Inspect immutable platform and tenant-level administrative security events.
          </p>
        </Link>
      </div>
    </div>
  );
}
