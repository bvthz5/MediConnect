import { StatePanel } from "@mediconnect/ui";
import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { StatusDistributionBar, TrendBarChart } from "./PlatformChartPrimitives";
import {
  extractPlatformError,
  fetchPlatformReports,
  fetchPlatformSettings,
  platformKeys,
} from "./platformApi";

export function PlatformReportsPage() {
  const [days, setDays] = useState("30");
  const query = useQuery({
    queryKey: platformKeys.reports({ days }),
    queryFn: () => fetchPlatformReports({ days }),
  });

  if (query.isLoading) {
    return (
      <StatePanel
        variant="loading"
        title="Loading Platform Reports"
        description="Aggregating cross-tenant operational summaries..."
      />
    );
  }

  if (query.isError) {
    return (
      <StatePanel
        variant="error"
        title="Unable to load reports"
        description={extractPlatformError(query.error, "Failed to load platform analytics.")}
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

  const r = query.data;
  if (!r) return null;

  const exportCsv = () => {
    const lines = [
      "Category,Label,Count",
      ...r.hospital_status_breakdown.map((b) => `HospitalStatus,${b.status},${b.count}`),
      ...r.role_distribution.map((b) => `Role,${b.status},${b.count}`),
      ...r.onboarding_funnel.map((b) => `OnboardingFunnel,${b.status},${b.count}`),
      ...r.hospital_registrations.map((p) => `HospitalGrowth,${p.label},${p.count}`),
      ...r.user_registrations.map((p) => `UserRegistrations,${p.label},${p.count}`),
    ];
    const blob = new Blob([lines.join("\n")], { type: "text/csv;charset=utf-8;" });
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.download = `mediconnect-platform-report-${days}d.csv`;
    link.click();
    URL.revokeObjectURL(url);
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
        <div>
          <h3 className="text-sm font-semibold text-slate-900">
            Cross-Tenant Governance Analytics (Zero Clinical PHI)
          </h3>
          <p className="text-xs text-slate-500">
            Generated {new Date(r.generated_at_utc).toLocaleString()}
          </p>
        </div>
        <div className="flex items-center gap-2">
          <select
            aria-label="Report window"
            value={days}
            onChange={(e) => setDays(e.target.value)}
            className="rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-xs font-medium text-slate-700"
          >
            <option value="7">Last 7 days</option>
            <option value="30">Last 30 days</option>
            <option value="90">Last 90 days</option>
          </select>
          <button
            type="button"
            onClick={exportCsv}
            className="rounded-lg bg-slate-900 px-3 py-1.5 text-xs font-medium text-white hover:bg-slate-800"
          >
            Export CSV
          </button>
        </div>
      </div>

      <div className="grid grid-cols-1 gap-4 lg:grid-cols-3">
        <StatusDistributionBar
          title="Hospital Status Breakdown"
          items={r.hospital_status_breakdown}
        />
        <StatusDistributionBar title="Role Distribution" items={r.role_distribution} />
        <StatusDistributionBar title="Admin Onboarding Funnel" items={r.onboarding_funnel} />
      </div>

      <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
        <TrendBarChart
          title="Hospital Onboarding Trend"
          subtitle={`Daily registrations (${days}d)`}
          points={r.hospital_registrations}
          accentClass="bg-indigo-600"
        />
        <TrendBarChart
          title="User Registration Trend"
          subtitle={`Daily accounts (${days}d)`}
          points={r.user_registrations}
          accentClass="bg-emerald-600"
        />
      </div>
    </div>
  );
}

export function PlatformSettingsPage() {
  const query = useQuery({
    queryKey: platformKeys.settings,
    queryFn: fetchPlatformSettings,
  });

  if (query.isLoading) {
    return (
      <StatePanel
        variant="loading"
        title="Loading Platform Settings"
        description="Reading verified runtime security & onboarding policy..."
      />
    );
  }

  if (query.isError) {
    return (
      <StatePanel
        variant="error"
        title="Unable to load platform settings"
        description={extractPlatformError(query.error, "Failed to load runtime policy settings.")}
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

  const s = query.data;
  if (!s) return null;

  return (
    <div className="space-y-4">
      <div className="rounded-xl border border-indigo-200 bg-indigo-50/70 p-4 text-xs text-indigo-950">
        Runtime security settings are read-only from verified backend configuration. No secrets or
        connection strings are exposed.
      </div>
      <div className="grid grid-cols-1 gap-4 md:grid-cols-2 lg:grid-cols-3">
        <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
          <p className="text-xs font-medium uppercase text-slate-500">Application</p>
          <p className="mt-1 text-sm font-semibold text-slate-900">
            {s.app_name} v{s.app_version}
          </p>
          <p className="mt-1 text-xs text-slate-600">Environment: {s.environment}</p>
        </div>
        <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
          <p className="text-xs font-medium uppercase text-slate-500">Identity & Auth Mode</p>
          <p className="mt-1 text-sm font-semibold text-slate-900">{s.auth_mode}</p>
          <p className="mt-1 text-xs text-slate-600">
            MFA for Admin/Doctor: {s.mfa_required_for_admin_and_doctor ? "Required" : "Optional"}
          </p>
        </div>
        <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
          <p className="text-xs font-medium uppercase text-slate-500">Database & Tenant RLS</p>
          <p className="mt-1 text-sm font-semibold text-slate-900">DB Auth: {s.db_auth_mode}</p>
          <p className="mt-1 text-xs text-slate-600">
            SQL Server RLS: {s.db_rls_enabled ? "Enabled" : "Disabled"}
          </p>
        </div>
        <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
          <p className="text-xs font-medium uppercase text-slate-500">Onboarding & Email</p>
          <p className="mt-1 text-sm font-semibold text-slate-900">
            Email Delivery: {s.email_delivery_configured ? "Configured" : "Not configured"}
          </p>
          <p className="mt-1 text-xs text-slate-600">
            Self-assign SuperAdmin:{" "}
            {s.self_assign_superadmin_allowed ? "Allowed" : "Blocked by policy"}
          </p>
        </div>
      </div>
    </div>
  );
}
