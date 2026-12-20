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
  PageHeader,
  SemanticBadge,
  TableSkeleton,
} from "./components/PlatformPrimitives";
import { useToast } from "./components/ToastProvider";
import { extractPlatformError, fetchPlatformReports, platformKeys } from "./platformApi";

export function PlatformReportsPage() {
  const { pushToast } = useToast();
  const [days, setDays] = useState("30");

  const query = useQuery({
    queryKey: platformKeys.reports({ days }),
    queryFn: () => fetchPlatformReports({ days }),
  });

  if (query.isLoading) {
    return (
      <div className="space-y-6">
        <PageHeader
          eyebrow="Platform Intelligence"
          title="Reports & Analytics"
          description="Cross-tenant hospital adoption, RBAC distribution, and onboarding funnel analytics (zero patient PHI)."
        />
        <CardGridSkeleton count={3} />
        <TableSkeleton rows={5} cols={4} />
      </div>
    );
  }

  if (query.isError) {
    return (
      <div className="space-y-6">
        <PageHeader
          eyebrow="Platform Intelligence"
          title="Reports & Analytics"
          description="Cross-tenant hospital adoption, RBAC distribution, and onboarding funnel analytics (zero patient PHI)."
        />
        <ErrorState
          title="Unable to load platform reports"
          description={extractPlatformError(query.error, "Failed to aggregate platform analytics.")}
          onRetry={() => void query.refetch()}
        />
      </div>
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
    pushToast({
      tone: "success",
      title: "Report exported",
      description: `Downloaded CSV summary for the last ${days} days.`,
    });
  };

  return (
    <div className="space-y-6">
      <PageHeader
        eyebrow="Platform Intelligence"
        title="Reports & Analytics"
        description="Aggregate cross-tenant hospital adoption, role distribution, and administrator onboarding performance. Strictly zero clinical PHI."
        actions={
          <>
            <div className="flex items-center gap-1.5 rounded-md border border-slate-200 bg-white px-2.5 py-1.5 text-xs">
              <AdminIcon name="calendar" className="h-3.5 w-3.5 text-slate-400" />
              <select
                aria-label="Report window"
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
              onClick={exportCsv}
              className="inline-flex items-center gap-1.5 rounded-md bg-indigo-700 px-3.5 py-1.5 text-xs font-semibold text-white shadow-xs hover:bg-indigo-800"
            >
              <AdminIcon name="download" className="h-3.5 w-3.5" />
              Export CSV
            </button>
          </>
        }
      />

      <p className="text-xs text-slate-500">
        Snapshot generated: <span className="tabular-nums font-medium text-slate-700">{formatDateTime(r.generated_at_utc)}</span>
      </p>

      <div className="grid grid-cols-1 gap-4 lg:grid-cols-3">
        <StatusDistributionBar
          title="Hospital Status Breakdown"
          items={r.hospital_status_breakdown}
          emptyLabel="No hospitals registered yet."
        />
        <StatusDistributionBar
          title="Active Role Distribution"
          items={r.role_distribution}
          emptyLabel="No active role assignments."
        />
        <StatusDistributionBar
          title="HospitalAdmin Onboarding Funnel"
          items={r.onboarding_funnel}
          emptyLabel="No HospitalAdmin memberships recorded."
        />
      </div>

      <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
        <TrendBarChart
          title="Hospital Registration Trend"
          subtitle={`Daily hospital onboardings (${days}d)`}
          points={r.hospital_registrations}
          accentClass="bg-indigo-600"
          emptyLabel={`No hospitals registered in the last ${days} days.`}
        />
        <TrendBarChart
          title="User Provisioning Trend"
          subtitle={`Daily new user accounts (${days}d)`}
          points={r.user_registrations}
          accentClass="bg-teal-600"
          emptyLabel={`No new accounts provisioned in the last ${days} days.`}
        />
      </div>

      {/* Recent Onboarding Tables */}
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        <section className="overflow-hidden rounded-lg border border-slate-200/90 bg-white shadow-[0_1px_2px_rgba(15,23,42,0.04)]">
          <div className="flex items-center justify-between border-b border-slate-200 px-4 py-3">
            <h3 className="text-sm font-semibold text-slate-900">Recently Onboarded Hospitals</h3>
            <Link to="/platform/hospitals" className="text-xs font-semibold text-indigo-700">
              Directory →
            </Link>
          </div>
          {r.recent_hospitals.length === 0 ? (
            <div className="p-5">
              <EmptyState
                icon="building"
                title="No hospitals recorded"
                description="Registered hospitals will appear here."
              />
            </div>
          ) : (
            <div className="divide-y divide-slate-100">
              {r.recent_hospitals.map((h) => (
                <Link
                  key={h.hospital_id}
                  to={`/platform/hospitals/${h.hospital_id}`}
                  className="flex items-center justify-between px-4 py-3 text-xs hover:bg-slate-50"
                >
                  <div>
                    <p className="font-semibold text-slate-900">{h.hospital_name}</p>
                    <p className="font-mono text-[11px] text-slate-500">{h.hospital_code}</p>
                  </div>
                  <SemanticBadge>{h.hospital_status}</SemanticBadge>
                </Link>
              ))}
            </div>
          )}
        </section>

        <section className="overflow-hidden rounded-lg border border-slate-200/90 bg-white shadow-[0_1px_2px_rgba(15,23,42,0.04)]">
          <div className="flex items-center justify-between border-b border-slate-200 px-4 py-3">
            <h3 className="text-sm font-semibold text-slate-900">Recent Admin Memberships</h3>
            <Link
              to="/platform/people?tab=admins"
              className="text-xs font-semibold text-indigo-700"
            >
              People &amp; Access →
            </Link>
          </div>
          {r.recent_memberships.length === 0 ? (
            <div className="p-5">
              <EmptyState
                icon="userCheck"
                title="No HospitalAdmin memberships"
                description="Invited and active hospital administrators appear here."
              />
            </div>
          ) : (
            <div className="divide-y divide-slate-100">
              {r.recent_memberships.map((m) => (
                <div
                  key={m.membership_id}
                  className="flex items-center justify-between px-4 py-3 text-xs"
                >
                  <div>
                    <p className="font-semibold text-slate-900">{m.display_name}</p>
                    <p className="text-[11px] text-slate-500">
                      {m.hospital_name} · {m.email}
                    </p>
                  </div>
                  <SemanticBadge>{m.invitation_status}</SemanticBadge>
                </div>
              ))}
            </div>
          )}
        </section>
      </div>
    </div>
  );
}
