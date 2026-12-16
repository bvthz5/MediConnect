import type { AppointmentTrendPoint } from "@mediconnect/shared-types";
import { StatePanel } from "@mediconnect/ui";
import { DashboardCard } from "./DashboardCard";

export interface AppointmentTrendsChartProps {
  trends: readonly AppointmentTrendPoint[];
  className?: string;
  delayMs?: number;
}

function formatTrendDate(trendDate: string, fallback: string): string {
  const date = new Date(`${trendDate}T00:00:00Z`);
  if (Number.isNaN(date.getTime())) {
    return fallback;
  }
  return date.toLocaleDateString(undefined, {
    weekday: "short",
    day: "numeric",
    month: "short",
    timeZone: "UTC",
  });
}

function pluralizeAppointments(count: number): string {
  return `${count.toLocaleString()} ${count === 1 ? "appointment" : "appointments"}`;
}

export function AppointmentTrendsChart({ trends, className, delayMs }: AppointmentTrendsChartProps) {
  const total = trends.reduce((sum, point) => sum + point.total_appointments, 0);
  const hasData = trends.some((point) => point.total_appointments > 0);
  const max = Math.max(1, ...trends.map((point) => point.total_appointments));
  const peak = trends.reduce<AppointmentTrendPoint | null>(
    (best, point) => (best === null || point.total_appointments > best.total_appointments ? point : best),
    null,
  );
  const lastIndex = trends.length - 1;

  return (
    <DashboardCard
      title="Appointment Trends"
      description="Daily booked and completed appointments for the last 7 days (UTC)."
      className={className}
      delayMs={delayMs}
    >
      {!hasData ? (
        <StatePanel
          variant="empty"
          title="No Recent Appointments"
          description="No booked or completed appointments were recorded in the past 7 UTC days."
        />
      ) : (
        <div>
          <p className="sr-only">
            {`Seven-day total of ${total.toLocaleString()} appointments.${
              peak ? ` Busiest day: ${formatTrendDate(peak.trend_date, peak.label)} with ${pluralizeAppointments(peak.total_appointments)}.` : ""
            }`}
          </p>

          <div className="relative h-60" data-testid="appointment-trends-plot">
            {/* Y-axis labels */}
            <span className="absolute left-0 top-6 -translate-y-1/2 text-[11px] tabular-nums text-[#64748B]">
              {max.toLocaleString()}
            </span>
            <span className="absolute bottom-7 left-0 translate-y-1/2 text-[11px] tabular-nums text-[#64748B]">
              0
            </span>

            {/* Plot area */}
            <div className="absolute bottom-7 left-9 right-0 top-6">
              <div aria-hidden="true" className="absolute inset-x-0 top-0 border-t border-dashed border-slate-200" />
              <div aria-hidden="true" className="absolute inset-x-0 top-1/2 border-t border-dashed border-slate-200" />
              <div aria-hidden="true" className="absolute inset-x-0 bottom-0 border-t border-slate-300" />

              <div className="absolute inset-0 flex items-end gap-2 sm:gap-3">
                {trends.map((point, index) => {
                  const count = point.total_appointments;
                  const heightPct = count > 0 ? Math.max((count / max) * 100, 3) : 0;
                  const isLatest = index === lastIndex;
                  const dateLabel = formatTrendDate(point.trend_date, point.label);

                  return (
                    <div
                      key={point.trend_date}
                      role="img"
                      tabIndex={0}
                      aria-label={`${dateLabel}: ${pluralizeAppointments(count)}`}
                      className="group relative flex h-full min-w-0 flex-1 items-end justify-center rounded-md outline-none focus-visible:ring-2 focus-visible:ring-teal-500/70"
                    >
                      <div
                        style={{ height: `${heightPct}%` }}
                        className="relative w-full max-w-[44px]"
                      >
                        {count > 0 && (
                          <div
                            aria-hidden="true"
                            style={{ animationDelay: `${index * 70}ms` }}
                            className={`mc-bar-grow-y absolute inset-0 rounded-t-md transition-opacity duration-200 group-hover:opacity-90 ${
                              isLatest
                                ? "bg-gradient-to-t from-teal-600 to-teal-400"
                                : "bg-[#14233D]"
                            }`}
                          />
                        )}
                        <span
                          aria-hidden="true"
                          className={`absolute -top-5 left-1/2 -translate-x-1/2 text-[11px] font-semibold tabular-nums ${
                            isLatest ? "text-teal-700" : "text-[#14213D]"
                          }`}
                        >
                          {count.toLocaleString()}
                        </span>
                        <div
                          aria-hidden="true"
                          className="pointer-events-none absolute -top-[68px] left-1/2 z-20 -translate-x-1/2 whitespace-nowrap rounded-lg bg-[#0B1428] px-2.5 py-1.5 text-center text-[11px] leading-tight text-white opacity-0 shadow-lg transition-opacity duration-150 group-hover:opacity-100 group-focus-visible:opacity-100"
                        >
                          <span className="block font-semibold">{dateLabel}</span>
                          <span className="block text-slate-300">{pluralizeAppointments(count)}</span>
                        </div>
                      </div>
                    </div>
                  );
                })}
              </div>
            </div>

            {/* X-axis weekday labels */}
            <div aria-hidden="true" className="absolute bottom-0 left-9 right-0 flex gap-2 sm:gap-3">
              {trends.map((point, index) => (
                <span
                  key={point.trend_date}
                  className={`min-w-0 flex-1 truncate text-center text-[11px] ${
                    index === lastIndex ? "font-semibold text-teal-700" : "text-[#64748B]"
                  }`}
                >
                  {point.label}
                </span>
              ))}
            </div>
          </div>

          <p className="mt-3 text-xs text-[#64748B]">
            Last 7 days: {total.toLocaleString()} total
            {peak ? ` · Busiest: ${peak.label} (${peak.total_appointments.toLocaleString()})` : ""} · Latest day highlighted
          </p>
        </div>
      )}
    </DashboardCard>
  );
}
