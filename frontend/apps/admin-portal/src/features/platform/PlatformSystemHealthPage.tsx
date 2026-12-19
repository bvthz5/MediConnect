import { StatePanel } from "@mediconnect/ui";
import { useQuery } from "@tanstack/react-query";
import { extractPlatformError, fetchPlatformSystemHealth, platformKeys } from "./platformApi";

export function PlatformSystemHealthPage() {
  const query = useQuery({
    queryKey: platformKeys.systemHealth,
    queryFn: fetchPlatformSystemHealth,
  });

  if (query.isLoading) {
    return (
      <StatePanel
        variant="loading"
        title="Checking System Health"
        description="Running live API and database connectivity probes..."
      />
    );
  }

  if (query.isError) {
    return (
      <StatePanel
        variant="error"
        title="Unable to check system health"
        description={extractPlatformError(query.error, "Failed to retrieve health diagnostics.")}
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

  const h = query.data;
  if (!h) return null;

  const healthy = h.api_status === "ok" && h.database_status === "connected";

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4 rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
        <div>
          <span
            className={`inline-flex items-center gap-2 rounded-full px-3 py-1 text-xs font-semibold ${
              healthy ? "bg-emerald-50 text-emerald-700" : "bg-rose-50 text-rose-700"
            }`}
          >
            <span
              className={`h-2 w-2 rounded-full ${healthy ? "bg-emerald-500" : "bg-rose-500"}`}
            />
            {healthy ? "All Core Services Operational" : "Degraded Service Status"}
          </span>
          <p className="mt-2 text-xs text-slate-500">
            Last verified: {new Date(h.checked_at_utc).toLocaleString()}
          </p>
        </div>
        <button
          type="button"
          onClick={() => void query.refetch()}
          className="rounded-lg bg-slate-900 px-3.5 py-2 text-xs font-medium text-white hover:bg-slate-800"
        >
          Run Health Check
        </button>
      </div>

      <div className="grid grid-cols-1 gap-4 md:grid-cols-2 lg:grid-cols-3">
        <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
          <p className="text-xs font-medium uppercase text-slate-500">API Runtime</p>
          <p className="mt-1 text-lg font-semibold text-slate-900">
            {h.api_status.toUpperCase()} ({h.app_version})
          </p>
          <p className="mt-1 text-xs text-slate-500">Environment: {h.environment}</p>
        </div>
        <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
          <p className="text-xs font-medium uppercase text-slate-500">Database Connectivity</p>
          <p className="mt-1 text-lg font-semibold text-slate-900">
            {h.database_status === "connected" ? "Connected" : "Unavailable"}
          </p>
          <p className="mt-1 text-xs text-slate-500">
            SELECT 1 Latency:{" "}
            {h.database_latency_ms !== null ? `${h.database_latency_ms} ms` : "N/A"}
          </p>
        </div>
        <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
          <p className="text-xs font-medium uppercase text-slate-500">Security Posture</p>
          <p className="mt-1 text-lg font-semibold text-slate-900">Auth: {h.auth_mode}</p>
          <p className="mt-1 text-xs text-slate-500">
            SQL RLS: {h.db_rls_enabled ? "Enabled" : "Disabled"} | Email:{" "}
            {h.email_delivery_status}
          </p>
        </div>
      </div>
    </div>
  );
}
