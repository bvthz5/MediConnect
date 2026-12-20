import type { StatusBreakdownItem, TimeSeriesPoint } from "@mediconnect/shared-types";
import { formatNumber } from "./components/PlatformPrimitives";

const STATUS_BAR_COLORS: Record<string, string> = {
  Active: "bg-emerald-600",
  Pending: "bg-amber-500",
  PendingInvitation: "bg-amber-500",
  Suspended: "bg-rose-600",
  Inactive: "bg-slate-400",
  SuperAdmin: "bg-indigo-600",
  HospitalAdmin: "bg-teal-600",
  Doctor: "bg-sky-600",
  Patient: "bg-slate-500",
};

const STATUS_LABELS: Record<string, string> = {
  PendingInvitation: "Pending Invite",
  HospitalAdmin: "Hospital Admin",
  SuperAdmin: "Super Admin",
};

export function StatusDistributionBar({
  items,
  title,
  emptyLabel = "No records available yet.",
}: {
  items: StatusBreakdownItem[];
  title: string;
  emptyLabel?: string;
}) {
  const total = items.reduce((acc, item) => acc + item.count, 0);

  return (
    <section className="flex flex-col justify-between rounded-lg border border-slate-200/90 bg-white p-5 shadow-[0_1px_2px_rgba(15,23,42,0.04)]">
      <div>
        <div className="flex items-center justify-between gap-2">
          <h3 className="text-sm font-semibold text-slate-900">{title}</h3>
          <span className="rounded-md bg-slate-100 px-2 py-0.5 text-[11px] font-semibold tabular-nums text-slate-700">
            Total {formatNumber(total)}
          </span>
        </div>

        <div className="mt-4 flex h-2.5 w-full overflow-hidden rounded-full bg-slate-100">
          {total === 0 ? (
            <div className="h-full w-full bg-slate-200/80" />
          ) : (
            items.map((item) => {
              const pct = (item.count / total) * 100;
              if (pct <= 0) return null;
              return (
                <div
                  key={item.status}
                  className={`${STATUS_BAR_COLORS[item.status] ?? "bg-indigo-600"} mc-bar-grow-x`}
                  style={{ width: `${pct}%` }}
                  title={`${STATUS_LABELS[item.status] ?? item.status}: ${item.count} (${Math.round(pct)}%)`}
                />
              );
            })
          )}
        </div>
      </div>

      {total === 0 ? (
        <p className="mt-4 text-xs text-slate-500">{emptyLabel}</p>
      ) : (
        <div className="mt-4 grid grid-cols-2 gap-2 text-xs">
          {items.map((item) => {
            const pct = total > 0 ? Math.round((item.count / total) * 100) : 0;
            return (
              <div
                key={item.status}
                className="flex items-center justify-between rounded-md border border-slate-100 bg-slate-50/70 px-2.5 py-1.5"
              >
                <span className="flex min-w-0 items-center gap-2 text-slate-700">
                  <span
                    className={`h-2 w-2 shrink-0 rounded-full ${STATUS_BAR_COLORS[item.status] ?? "bg-indigo-600"}`}
                  />
                  <span className="truncate">{STATUS_LABELS[item.status] ?? item.status}</span>
                </span>
                <span className="ml-2 shrink-0 font-semibold tabular-nums text-slate-900">
                  {formatNumber(item.count)}{" "}
                  <span className="font-normal text-slate-400">({pct}%)</span>
                </span>
              </div>
            );
          })}
        </div>
      )}
    </section>
  );
}

export function TrendBarChart({
  title,
  subtitle,
  points,
  accentClass = "bg-teal-600",
  emptyLabel = "No activity recorded during this period.",
}: {
  title: string;
  subtitle?: string;
  points: TimeSeriesPoint[];
  accentClass?: string;
  emptyLabel?: string;
}) {
  const max = Math.max(1, ...points.map((p) => p.count));
  const total = points.reduce((acc, p) => acc + p.count, 0);

  return (
    <section className="flex flex-col justify-between rounded-lg border border-slate-200/90 bg-white p-5 shadow-[0_1px_2px_rgba(15,23,42,0.04)]">
      <div className="flex items-start justify-between gap-3">
        <div>
          <h3 className="text-sm font-semibold text-slate-900">{title}</h3>
          {subtitle && <p className="mt-0.5 text-xs text-slate-500">{subtitle}</p>}
        </div>
        <span className="rounded-md bg-slate-100 px-2 py-0.5 text-[11px] font-semibold tabular-nums text-slate-700">
          {formatNumber(total)} in period
        </span>
      </div>

      {total === 0 ? (
        <div className="mt-5 flex h-24 items-center justify-center rounded-md border border-dashed border-slate-200 bg-slate-50/50 px-4 text-center text-xs text-slate-500">
          {emptyLabel}
        </div>
      ) : (
        <div className="mt-4 flex h-24 items-end gap-[3px]">
          {points.map((point) => {
            const heightPct =
              point.count > 0 ? Math.max(14, Math.round((point.count / max) * 100)) : 4;
            return (
              <div
                key={point.label}
                className="group relative flex h-full flex-1 items-end"
                title={`${point.label}: ${point.count}`}
              >
                <div
                  className={`mc-bar-grow-y w-full rounded-t-[2px] transition-opacity group-hover:opacity-80 ${
                    point.count > 0 ? accentClass : "bg-slate-200/80"
                  }`}
                  style={{ height: `${heightPct}%` }}
                />
              </div>
            );
          })}
        </div>
      )}

      {points.length > 0 && (
        <div className="mt-2.5 flex items-center justify-between text-[11px] tabular-nums text-slate-400">
          <span>{points[0]?.label}</span>
          <span>{points[points.length - 1]?.label}</span>
        </div>
      )}
    </section>
  );
}
