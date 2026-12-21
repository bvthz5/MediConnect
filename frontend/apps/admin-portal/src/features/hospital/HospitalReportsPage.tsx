import { ApiRequestError } from "@mediconnect/api-client";
import { useTenantContext } from "@mediconnect/ui";
import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { AdminIcon } from "../../components/AdminIcon";
import {
  CardGridSkeleton,
  EmptyState,
  ErrorState,
  formatDateTime,
  KpiCard,
  PageHeader,
  SemanticBadge,
  TableSkeleton,
} from "../platform/components/PlatformPrimitives";
import { useToast } from "../platform/components/ToastProvider";
import { fetchHospitalReports, hospitalKeys } from "./hospitalApi";

function errMsg(err: unknown, fallback: string): string {
  if (err instanceof ApiRequestError) return err.message;
  if (err instanceof Error && err.message) return err.message;
  return fallback;
}

function csvCell(value: string | number | boolean): string {
  const str = String(value);
  return /[",\n]/.test(str) ? `"${str.replace(/"/g, '""')}"` : str;
}

export function HospitalReportsPage() {
  const { selectedHospitalId, selectedHospital } = useTenantContext();
  const { pushToast } = useToast();
  const [days, setDays] = useState(30);

  const query = useQuery({
    queryKey: hospitalKeys.reports(selectedHospitalId, days),
    queryFn: () => fetchHospitalReports(days),
    enabled: selectedHospitalId !== null,
  });

  const data = query.data;

  const handleExportCsv = () => {
    if (!data) return;
    const lines: string[] = [
      `Hospital Operational Report,${csvCell(data.hospital_name)},${csvCell(data.hospital_code)},Window: Last ${data.days} Days`,
      "",
      "Section,Name,Metric1,Metric2,Metric3,Metric4",
      ...data.department_performance.map((d) =>
        [
          "Department",
          d.department_name,
          `Doctors:${d.doctor_count}`,
          `Booked:${d.booked_appointments}`,
          `Completed:${d.completed_appointments}`,
          `Cancelled:${d.cancelled_appointments}`,
        ]
          .map(csvCell)
          .join(","),
      ),
      ...data.doctor_utilization.map((u) =>
        [
          "Doctor",
          u.doctor_name,
          `Slots:${u.total_slots}`,
          `Reserved:${u.reserved_slots}`,
          `Utilization:${u.utilization_pct}%`,
          `Completed:${u.completed_appointments}`,
        ]
          .map(csvCell)
          .join(","),
      ),
    ];
    const blob = new Blob([lines.join("\n")], { type: "text/csv;charset=utf-8;" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `${data.hospital_code.toLowerCase()}-operational-report-${data.days}d.csv`;
    a.click();
    URL.revokeObjectURL(url);
    pushToast({
      tone: "success",
      title: "Aggregate report exported",
      description: "Downloaded hospital-scoped operational CSV (no patient PHI included).",
    });
  };

  const maxDailyTotal = Math.max(
    1,
    ...(data?.daily_volume ?? []).map((p) => p.booked + p.completed + p.cancelled + p.no_show),
  );
  const totalStatus = Math.max(
    1,
    ...(data?.status_distribution ?? []).reduce((acc, s) => [acc[0]! + s.count], [0]),
  );

  return (
    <div className="space-y-6">
      <PageHeader
        eyebrow="Operational Intelligence"
        title="Reports & Analytics"
        description={`Hospital-scoped appointment analytics, department performance, and clinician utilization for ${selectedHospital?.hospital_name ?? "this hospital"}.`}
        actions={
          <div className="flex flex-wrap items-center gap-2">
            <select
              id="hospital-reports-window"
              name="report_window_days"
              aria-label="Report window"
              value={days}
              onChange={(e) => setDays(Number(e.target.value))}
              className="rounded-lg border border-slate-200 bg-white px-3 py-2 text-xs font-medium text-slate-700 focus:border-teal-600 focus:outline-none"
            >
              <option value={7}>Last 7 Days</option>
              <option value={30}>Last 30 Days</option>
              <option value={90}>Last 90 Days</option>
              <option value={180}>Last 180 Days</option>
            </select>
            <button
              type="button"
              disabled={!data}
              onClick={handleExportCsv}
              className="inline-flex items-center gap-1.5 rounded-lg bg-[#0D7377] px-3.5 py-2 text-xs font-semibold text-white shadow-sm hover:bg-[#0A5C60] disabled:opacity-45"
            >
              <AdminIcon name="download" className="h-3.5 w-3.5" />
              Export Aggregate CSV
            </button>
          </div>
        }
      />

      {query.isLoading ? (
        <>
          <CardGridSkeleton count={4} />
          <TableSkeleton rows={5} cols={5} />
        </>
      ) : query.isError ? (
        <ErrorState
          title="Unable to Load Operational Reports"
          description={errMsg(query.error, "Failed to aggregate hospital analytics.")}
          onRetry={() => void query.refetch()}
        />
      ) : data ? (
        <>
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-5">
            <KpiCard
              label="Total Appointments"
              value={data.total_appointments}
              subtext={`Window: ${data.days}d + upcoming`}
              icon="calendarCheck"
              tone="teal"
            />
            <KpiCard
              label="Completion Rate"
              value={`${data.completion_rate_pct}%`}
              subtext={`${data.completed_appointments} completed`}
              icon="checkCircle"
              tone="success"
            />
            <KpiCard
              label="No-Show Rate"
              value={`${data.no_show_rate_pct}%`}
              subtext={`${data.no_show_appointments} missed visits`}
              icon="alertTriangle"
              tone={data.no_show_rate_pct > 15 ? "warning" : "neutral"}
            />
            <KpiCard
              label="Slot Utilization"
              value={`${data.slot_utilization_pct}%`}
              subtext="Reserved vs total slots"
              icon="clock"
              tone="teal"
            />
            <KpiCard
              label="Enrolled Patients"
              value={data.registered_patients}
              subtext={`${data.active_doctors} active doctors`}
              icon="users"
              tone="neutral"
            />
          </div>

          {/* Trend & Breakdown Row */}
          <div className="grid grid-cols-1 gap-6 xl:grid-cols-3">
            <div className="rounded-lg border border-slate-200/90 bg-white p-5 shadow-[0_1px_2px_rgba(15,23,42,0.04)] xl:col-span-2">
              <div className="flex items-center justify-between">
                <div>
                  <h3 className="text-sm font-semibold text-slate-900">
                    Appointment Volume Trend
                  </h3>
                  <p className="text-xs text-slate-500">
                    Daily activity across the last {data.days} days
                  </p>
                </div>
                <span className="text-[11px] text-slate-400">
                  Generated {formatDateTime(data.generated_at_utc)}
                </span>
              </div>
              {data.daily_volume.every(
                (p) => p.booked + p.completed + p.cancelled + p.no_show === 0,
              ) ? (
                <div className="mt-4">
                  <EmptyState
                    icon="chart"
                    title="No appointment activity in selected window"
                    description="Volume bars populate automatically as hospital slots are booked and completed."
                  />
                </div>
              ) : (
                <div className="mt-5 flex h-44 items-end gap-1 overflow-x-auto pb-2">
                  {data.daily_volume.slice(-21).map((pt) => {
                    const tot = pt.booked + pt.completed + pt.cancelled + pt.no_show;
                    const hPct = Math.max(4, Math.round((tot / maxDailyTotal) * 100));
                    return (
                      <div
                        key={pt.date_label}
                        className="flex min-w-[24px] flex-1 flex-col items-center gap-1"
                        title={`${pt.date_label}: ${tot} total (${pt.completed} completed, ${pt.booked} booked, ${pt.cancelled} cancelled, ${pt.no_show} no-show)`}
                      >
                        <span className="text-[10px] tabular-nums text-slate-500">
                          {tot > 0 ? tot : ""}
                        </span>
                        <div className="flex h-32 w-full items-end justify-center">
                          <div
                            className="w-full max-w-[22px] rounded-t bg-[#0D9488] transition-all"
                            style={{ height: `${tot === 0 ? 3 : hPct}%`, opacity: tot === 0 ? 0.2 : 1 }}
                          />
                        </div>
                        <span className="truncate text-[9px] text-slate-500">{pt.date_label}</span>
                      </div>
                    );
                  })}
                </div>
              )}
            </div>

            <div className="rounded-lg border border-slate-200/90 bg-white p-5 shadow-[0_1px_2px_rgba(15,23,42,0.04)]">
              <h3 className="text-sm font-semibold text-slate-900">Status &amp; Mode Mix</h3>
              <p className="text-xs text-slate-500">Distribution within report period</p>
              <div className="mt-4 space-y-3">
                {data.status_distribution.map((bucket) => {
                  const pct = Math.round((bucket.count / totalStatus) * 100);
                  return (
                    <div key={bucket.label}>
                      <div className="flex justify-between text-xs">
                        <span className="font-medium text-slate-700">{bucket.label}</span>
                        <span className="tabular-nums text-slate-600">
                          {bucket.count} ({data.total_appointments ? pct : 0}%)
                        </span>
                      </div>
                      <div className="mt-1 h-2 w-full overflow-hidden rounded-full bg-slate-100">
                        <div
                          className="h-full rounded-full bg-[#0D9488]"
                          style={{ width: `${data.total_appointments ? pct : 0}%` }}
                        />
                      </div>
                    </div>
                  );
                })}
              </div>
              <div className="mt-5 border-t border-slate-100 pt-4">
                <p className="text-[11px] font-semibold uppercase tracking-wider text-slate-500">
                  Consultation Mode
                </p>
                <div className="mt-2 grid grid-cols-2 gap-2">
                  {data.mode_distribution.map((m) => (
                    <div
                      key={m.label}
                      className="rounded-md border border-slate-200 bg-slate-50/70 p-2.5 text-center"
                    >
                      <p className="text-[11px] font-medium text-slate-500">{m.label}</p>
                      <p className="mt-0.5 text-lg font-semibold tabular-nums text-slate-900">
                        {m.count}
                      </p>
                    </div>
                  ))}
                </div>
              </div>
            </div>
          </div>

          {/* Department Performance & Doctor Utilization */}
          <div className="grid grid-cols-1 gap-6 xl:grid-cols-2">
            <div className="overflow-hidden rounded-lg border border-slate-200/90 bg-white shadow-[0_1px_2px_rgba(15,23,42,0.04)]">
              <div className="border-b border-slate-200 bg-slate-50/70 px-4 py-3">
                <h3 className="text-sm font-semibold text-slate-900">Department Performance</h3>
              </div>
              {data.department_performance.length === 0 ? (
                <div className="p-4">
                  <EmptyState
                    icon="building"
                    title="No departments configured"
                    description="Create hospital departments to track department-level workload."
                  />
                </div>
              ) : (
                <div className="overflow-x-auto">
                  <table className="min-w-full divide-y divide-slate-200 text-left text-xs">
                    <thead className="bg-slate-50 text-[11px] font-semibold uppercase text-slate-500">
                      <tr>
                        <th className="px-4 py-2.5">Department</th>
                        <th className="px-4 py-2.5 text-right">Doctors</th>
                        <th className="px-4 py-2.5 text-right">Booked</th>
                        <th className="px-4 py-2.5 text-right">Completed</th>
                        <th className="px-4 py-2.5 text-right">Cancelled</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-100">
                      {data.department_performance.map((row) => (
                        <tr key={row.department_id}>
                          <td className="px-4 py-2.5 font-semibold text-slate-900">
                            {row.department_name}
                          </td>
                          <td className="px-4 py-2.5 text-right tabular-nums text-slate-700">
                            {row.doctor_count}
                          </td>
                          <td className="px-4 py-2.5 text-right tabular-nums text-teal-800">
                            {row.booked_appointments}
                          </td>
                          <td className="px-4 py-2.5 text-right tabular-nums text-emerald-700">
                            {row.completed_appointments}
                          </td>
                          <td className="px-4 py-2.5 text-right tabular-nums text-rose-700">
                            {row.cancelled_appointments}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </div>

            <div className="overflow-hidden rounded-lg border border-slate-200/90 bg-white shadow-[0_1px_2px_rgba(15,23,42,0.04)]">
              <div className="border-b border-slate-200 bg-slate-50/70 px-4 py-3">
                <h3 className="text-sm font-semibold text-slate-900">Doctor Utilization</h3>
              </div>
              {data.doctor_utilization.length === 0 ? (
                <div className="p-4">
                  <EmptyState
                    icon="stethoscope"
                    title="No hospital doctors found"
                    description="Onboard physicians and generate schedule slots to measure clinician utilization."
                  />
                </div>
              ) : (
                <div className="overflow-x-auto">
                  <table className="min-w-full divide-y divide-slate-200 text-left text-xs">
                    <thead className="bg-slate-50 text-[11px] font-semibold uppercase text-slate-500">
                      <tr>
                        <th className="px-4 py-2.5">Doctor</th>
                        <th className="px-4 py-2.5">Status</th>
                        <th className="px-4 py-2.5 text-right">Reserved / Total</th>
                        <th className="px-4 py-2.5 text-right">Utilization</th>
                        <th className="px-4 py-2.5 text-right">Completed</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-100">
                      {data.doctor_utilization.map((row) => (
                        <tr key={row.doctor_id}>
                          <td className="px-4 py-2.5 font-semibold text-slate-900">
                            {row.doctor_name}
                          </td>
                          <td className="px-4 py-2.5">
                            <SemanticBadge>{row.doctor_status}</SemanticBadge>
                          </td>
                          <td className="px-4 py-2.5 text-right tabular-nums text-slate-700">
                            {row.reserved_slots} / {row.total_slots}
                          </td>
                          <td className="px-4 py-2.5 text-right font-semibold tabular-nums text-teal-800">
                            {row.utilization_pct}%
                          </td>
                          <td className="px-4 py-2.5 text-right tabular-nums text-emerald-700">
                            {row.completed_appointments}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </div>
          </div>
        </>
      ) : null}
    </div>
  );
}
