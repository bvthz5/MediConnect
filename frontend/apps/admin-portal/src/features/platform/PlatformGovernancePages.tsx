import { StatePanel, StatusBadge } from "@mediconnect/ui";
import { useQuery } from "@tanstack/react-query";
import { extractPlatformError, fetchPlatformDashboard, platformKeys } from "./platformApi";

export function PlatformReportsPage() {
  const query = useQuery({
    queryKey: platformKeys.dashboard,
    queryFn: fetchPlatformDashboard,
  });

  if (query.isLoading) {
    return <StatePanel variant="loading" title="Loading Platform Reports" description="Aggregating counts..." />;
  }
  if (query.isError || !query.data) {
    return (
      <StatePanel
        variant="error"
        title="Unable to load platform reports"
        description={extractPlatformError(query.error, "Failed to load platform summary.")}
      />
    );
  }

  const d = query.data;

  return (
    <div className="space-y-6">
      <div>
        <h2 className="text-xl font-semibold text-slate-900">Platform Governance Reports</h2>
        <p className="mt-1 text-sm text-slate-600">
          Cross-tenant operational metrics strictly excluding patient clinical PHI.
        </p>
      </div>
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3">
        <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
          <p className="text-xs font-medium uppercase text-slate-500">Hospital Tenant Ratio</p>
          <p className="mt-2 text-xl font-semibold text-slate-900">
            {d.active_hospitals} Active / {d.inactive_hospitals} Non-Active
          </p>
        </div>
        <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
          <p className="text-xs font-medium uppercase text-slate-500">Identity Coverage</p>
          <p className="mt-2 text-xl font-semibold text-slate-900">
            {d.active_users} / {d.total_users} Active Users
          </p>
        </div>
        <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
          <p className="text-xs font-medium uppercase text-slate-500">Audit Event Volume</p>
          <p className="mt-2 text-xl font-semibold text-slate-900">
            {d.recent_audit_events_count} Events Recorded
          </p>
        </div>
      </div>
    </div>
  );
}

export function PlatformSettingsPage() {
  return (
    <div className="space-y-6">
      <div>
        <h2 className="text-xl font-semibold text-slate-900">Platform Security &amp; Governance</h2>
        <p className="mt-1 text-sm text-slate-600">
          Authoritative platform security posture enforced by FastAPI and SQL Server.
        </p>
      </div>
      <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
        <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
          <div className="flex items-center justify-between">
            <h3 className="font-semibold text-slate-900">Workforce MFA Enforcement</h3>
            <StatusBadge tone="success">Enforced</StatusBadge>
          </div>
          <p className="mt-2 text-sm text-slate-600">
            SuperAdmin, HospitalAdmin, and Doctor endpoints require verified Entra ID MFA (`amr=mfa`).
          </p>
        </div>
        <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
          <div className="flex items-center justify-between">
            <h3 className="font-semibold text-slate-900">Workspace Role Separation</h3>
            <StatusBadge tone="info">4 Canonical Roles</StatusBadge>
          </div>
          <p className="mt-2 text-sm text-slate-600">
            SuperAdmin platform governance is isolated from HospitalAdmin clinical and master-data
            APIs; `X-Hospital-ID` membership is verified server-side.
          </p>
        </div>
      </div>
    </div>
  );
}
