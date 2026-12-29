import type { ConsultationVolumePoint } from "@mediconnect/shared-types";
import { StatePanel, StatusBadge, useTenantContext } from "@mediconnect/ui";
import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { doctorApiClient } from "../../lib/api";

type VolumeGranularity = "daily" | "weekly" | "monthly";

function formatIsoDate(dt: Date): string {
  const y = dt.getFullYear();
  const m = String(dt.getMonth() + 1).padStart(2, "0");
  const d = String(dt.getDate()).padStart(2, "0");
  return `${y}-${m}-${d}`;
}

function getDefaultDateRange(daysBack = 29): { from: string; to: string } {
  const today = new Date();
  const from = new Date(today);
  from.setDate(today.getDate() - daysBack);
  return { from: formatIsoDate(from), to: formatIsoDate(today) };
}

function VolumeBarChart({
  points,
  granularity,
}: {
  points: ConsultationVolumePoint[];
  granularity: VolumeGranularity;
}) {
  if (points.length === 0) {
    return (
      <StatePanel
        variant="empty"
        title={`No ${granularity} consultation activity`}
        description="No consultations were recorded in the selected date range."
      />
    );
  }

  const maxCount = Math.max(...points.map((p) => p.count), 1);

  return (
    <div className="space-y-3">
      <div
        role="img"
        aria-label={`${granularity} consultation volume chart`}
        className="flex h-48 items-end gap-2 overflow-x-auto rounded-xl border border-[#E5EAF0] bg-[#F8FAFC] p-4"
      >
        {points.map((point) => {
          const heightPct = Math.max(8, Math.round((point.count / maxCount) * 100));
          return (
            <div
              key={point.period_label}
              className="flex min-w-[44px] flex-1 flex-col items-center justify-end gap-1.5 h-full"
            >
              <span className="text-[11px] font-bold text-[#14243A]">{point.count}</span>
              <div
                style={{ height: `${heightPct}%` }}
                className="w-full max-w-[36px] rounded-t-md bg-[#0B6F70] transition-all"
                title={`${point.period_label}: ${point.count} consultation(s)`}
              />
              <span className="max-w-full truncate text-[10px] font-medium text-[#66758A]">
                {point.period_label}
              </span>
            </div>
          );
        })}
      </div>
    </div>
  );
}

export function DoctorAnalyticsPage() {
  const { selectedHospitalId } = useTenantContext();
  const initialRange = getDefaultDateRange(29);
  const [dateFrom, setDateFrom] = useState(initialRange.from);
  const [dateTo, setDateTo] = useState(initialRange.to);
  const [granularity, setGranularity] = useState<VolumeGranularity>("daily");

  const isRangeInvalid = Boolean(dateFrom && dateTo && dateFrom > dateTo);

  const analyticsQuery = useQuery({
    queryKey: ["doctor-analytics", selectedHospitalId, dateFrom, dateTo],
    queryFn: () =>
      doctorApiClient.getDoctorAnalytics({
        date_from: dateFrom || undefined,
        date_to: dateTo || undefined,
      }),
    enabled: selectedHospitalId !== null && !isRangeInvalid,
    retry: false,
  });

  if (selectedHospitalId === null) {
    return (
      <StatePanel
        variant="empty"
        title="No Active Hospital Selected"
        description="Select an authorized hospital in the header to view your reports and analytics."
      />
    );
  }

  const applyPreset = (daysBack: number) => {
    const next = getDefaultDateRange(daysBack);
    setDateFrom(next.from);
    setDateTo(next.to);
  };

  const activeVolumePoints =
    granularity === "daily"
      ? (analyticsQuery.data?.daily_volume ?? [])
      : granularity === "weekly"
        ? (analyticsQuery.data?.weekly_volume ?? [])
        : (analyticsQuery.data?.monthly_volume ?? []);

  return (
    <div className="space-y-6">
      <section className="rounded-xl border border-[#E5EAF0] bg-white p-5 shadow-xs">
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div>
            <h1 className="text-lg font-bold text-[#14243A]">
              Doctor Reports &amp; Clinical Analytics
            </h1>
            <p className="mt-0.5 text-xs text-[#66758A]">
              Hospital-scoped consultation volume, follow-up trends, and appointment utilization for
              your practice only.
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <button
              type="button"
              onClick={() => applyPreset(6)}
              className="rounded-lg border border-[#CBD5E1] bg-white px-2.5 py-1.5 text-xs font-semibold text-[#14243A] hover:bg-slate-50"
            >
              Last 7 Days
            </button>
            <button
              type="button"
              onClick={() => applyPreset(29)}
              className="rounded-lg border border-[#CBD5E1] bg-white px-2.5 py-1.5 text-xs font-semibold text-[#14243A] hover:bg-slate-50"
            >
              Last 30 Days
            </button>
            <button
              type="button"
              onClick={() => applyPreset(89)}
              className="rounded-lg border border-[#CBD5E1] bg-white px-2.5 py-1.5 text-xs font-semibold text-[#14243A] hover:bg-slate-50"
            >
              Last 90 Days
            </button>
          </div>
        </div>

        <div className="mt-4 flex flex-wrap items-end gap-3 border-t border-[#E5EAF0] pt-4">
          <div>
            <label htmlFor="analytics-date-from" className="block text-[11px] font-semibold text-[#14243A]">
              From Date
            </label>
            <input
              id="analytics-date-from"
              type="date"
              value={dateFrom}
              onChange={(e) => setDateFrom(e.target.value)}
              className="mt-1 rounded-lg border border-[#CBD5E1] bg-white px-3 py-1.5 text-xs text-[#14243A]"
            />
          </div>
          <div>
            <label htmlFor="analytics-date-to" className="block text-[11px] font-semibold text-[#14243A]">
              To Date
            </label>
            <input
              id="analytics-date-to"
              type="date"
              value={dateTo}
              onChange={(e) => setDateTo(e.target.value)}
              className="mt-1 rounded-lg border border-[#CBD5E1] bg-white px-3 py-1.5 text-xs text-[#14243A]"
            />
          </div>
        </div>

        {isRangeInvalid && (
          <div className="mt-3">
            <StatePanel
              variant="error"
              title="Invalid Date Range"
              description="From Date must be on or before To Date."
            />
          </div>
        )}
      </section>

      {!isRangeInvalid && analyticsQuery.isPending ? (
        <div
          role="status"
          aria-label="Loading analytics"
          className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4 animate-pulse"
        >
          {[1, 2, 3, 4].map((i) => (
            <div key={i} className="h-24 rounded-xl border border-[#E5EAF0] bg-white p-4" />
          ))}
        </div>
      ) : !isRangeInvalid && analyticsQuery.isError ? (
        <StatePanel
          variant="error"
          title="Unable to Load Analytics"
          description={
            analyticsQuery.error instanceof Error
              ? analyticsQuery.error.message
              : "Could not retrieve doctor analytics."
          }
          action={
            <button
              type="button"
              onClick={() => void analyticsQuery.refetch()}
              className="rounded-lg bg-[#14243A] px-3.5 py-1.5 text-xs font-semibold text-white"
            >
              Retry
            </button>
          }
        />
      ) : analyticsQuery.data ? (
        <>
          {/* KPI Summary */}
          <section className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
            <article className="rounded-xl border border-[#E5EAF0] bg-white p-4 shadow-xs">
              <p className="text-xs font-medium text-[#64748B]">Total Consultations</p>
              <p className="mt-1 text-2xl font-bold text-[#14243A]">
                {analyticsQuery.data.total_consultations}
              </p>
              <p className="mt-0.5 text-xs text-[#64748B]">
                {analyticsQuery.data.completed_consultations} completed &middot;{" "}
                {analyticsQuery.data.open_consultations} open
              </p>
            </article>
            <article className="rounded-xl border border-[#E5EAF0] bg-white p-4 shadow-xs">
              <p className="text-xs font-medium text-[#64748B]">Completed Appointments</p>
              <p className="mt-1 text-2xl font-bold text-[#0B6F70]">
                {analyticsQuery.data.utilization.completed_appointments}
              </p>
              <p className="mt-0.5 text-xs text-[#64748B]">
                Out of {analyticsQuery.data.utilization.total_appointments} scheduled
              </p>
            </article>
            <article className="rounded-xl border border-[#E5EAF0] bg-white p-4 shadow-xs">
              <p className="text-xs font-medium text-[#64748B]">Cancelled Appointments</p>
              <p className="mt-1 text-2xl font-bold text-[#C4862D]">
                {analyticsQuery.data.utilization.cancelled_appointments}
              </p>
              <p className="mt-0.5 text-xs text-[#64748B]">Cancelled within selected range</p>
            </article>
            <article className="rounded-xl border border-[#E5EAF0] bg-white p-4 shadow-xs">
              <p className="text-xs font-medium text-[#64748B]">No-Show Appointments</p>
              <p className="mt-1 text-2xl font-bold text-[#C24C5A]">
                {analyticsQuery.data.utilization.no_show_appointments}
              </p>
              <p className="mt-0.5 text-xs text-[#64748B]">Missed scheduled appointments</p>
            </article>
          </section>

          {/* Consultation Volume Chart */}
          <section className="rounded-xl border border-[#E5EAF0] bg-white p-6 shadow-xs space-y-4">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div>
                <h2 className="text-base font-semibold text-[#14243A]">Consultation Volume</h2>
                <p className="text-xs text-[#66758A]">
                  Aggregated from {analyticsQuery.data.date_from} to {analyticsQuery.data.date_to}
                </p>
              </div>
              <div role="tablist" aria-label="Volume granularity" className="flex gap-1 rounded-lg bg-[#F1F5F9] p-1">
                {(["daily", "weekly", "monthly"] as const).map((g) => (
                  <button
                    key={g}
                    type="button"
                    role="tab"
                    aria-selected={granularity === g}
                    onClick={() => setGranularity(g)}
                    className={`rounded-md px-3 py-1 text-xs font-semibold capitalize ${
                      granularity === g
                        ? "bg-[#0B6F70] text-white"
                        : "text-[#475569] hover:text-[#14243A]"
                    }`}
                  >
                    {g}
                  </button>
                ))}
              </div>
            </div>

            <VolumeBarChart points={activeVolumePoints} granularity={granularity} />
          </section>

          {/* Follow-Up Trends & Appointment Utilization */}
          <div className="grid gap-6 lg:grid-cols-2">
            <section className="rounded-xl border border-[#E5EAF0] bg-white p-6 shadow-xs space-y-4">
              <div className="flex items-center justify-between">
                <h2 className="text-base font-semibold text-[#14243A]">Follow-Up Trends</h2>
                <StatusBadge tone="info">
                  {analyticsQuery.data.follow_up_trends.follow_up_rate_percent}% Follow-Up Rate
                </StatusBadge>
              </div>
              <dl className="grid grid-cols-3 gap-3 text-center text-xs">
                <div className="rounded-lg bg-[#F8FAFC] p-3">
                  <dt className="text-[#66758A]">Unique Patients</dt>
                  <dd className="mt-1 text-lg font-bold text-[#14243A]">
                    {analyticsQuery.data.follow_up_trends.total_unique_patients}
                  </dd>
                </div>
                <div className="rounded-lg bg-[#EAF7F5] p-3">
                  <dt className="text-[#0B6F70]">Repeat Visits</dt>
                  <dd className="mt-1 text-lg font-bold text-[#14243A]">
                    {analyticsQuery.data.follow_up_trends.repeat_visit_patients}
                  </dd>
                </div>
                <div className="rounded-lg bg-[#EFF6FF] p-3">
                  <dt className="text-[#1E40AF]">Single Visit</dt>
                  <dd className="mt-1 text-lg font-bold text-[#14243A]">
                    {analyticsQuery.data.follow_up_trends.single_visit_patients}
                  </dd>
                </div>
              </dl>
            </section>

            <section className="rounded-xl border border-[#E5EAF0] bg-white p-6 shadow-xs space-y-4">
              <div className="flex items-center justify-between">
                <h2 className="text-base font-semibold text-[#14243A]">Appointment Utilization</h2>
                <StatusBadge tone="success">
                  {analyticsQuery.data.utilization.utilization_rate_percent}% Utilized
                </StatusBadge>
              </div>
              <div className="h-3 w-full overflow-hidden rounded-full bg-[#E2E8F0]">
                <div
                  style={{
                    width: `${Math.min(100, analyticsQuery.data.utilization.utilization_rate_percent)}%`,
                  }}
                  className="h-full bg-[#0B6F70]"
                />
              </div>
              <dl className="grid grid-cols-3 gap-3 text-center text-xs">
                <div className="rounded-lg bg-[#EFF6FF] p-3">
                  <dt className="text-[#1E40AF]">Booked Slots</dt>
                  <dd className="mt-1 text-lg font-bold text-[#14243A]">
                    {analyticsQuery.data.utilization.booked_slots}
                  </dd>
                </div>
                <div className="rounded-lg bg-[#EAF7F5] p-3">
                  <dt className="text-[#0B6F70]">Available Slots</dt>
                  <dd className="mt-1 text-lg font-bold text-[#14243A]">
                    {analyticsQuery.data.utilization.available_slots}
                  </dd>
                </div>
                <div className="rounded-lg bg-slate-100 p-3">
                  <dt className="text-[#475569]">Blocked Slots</dt>
                  <dd className="mt-1 text-lg font-bold text-[#14243A]">
                    {analyticsQuery.data.utilization.blocked_slots}
                  </dd>
                </div>
              </dl>
            </section>
          </div>
        </>
      ) : null}
    </div>
  );
}
