import type { StatusBreakdownItem, TimeSeriesPoint } from "@mediconnect/shared-types";

export function StatusDistributionBar({
  items,
  title,
}: {
  items: StatusBreakdownItem[];
  title: string;
}) {
  const total = items.reduce((acc, item) => acc + item.count, 0);
  const colorMap: Record<string, string> = {
    Active: "bg-emerald-500",
    Pending: "bg-amber-500",
    PendingInvitation: "bg-amber-500",
    Suspended: "bg-rose-500",
    Inactive: "bg-slate-400",
    SuperAdmin: "bg-indigo-600",
    HospitalAdmin: "bg-blue-500",
    Doctor: "bg-teal-500",
    Patient: "bg-slate-500",
  };

  return (
    <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
      <div className="flex items-center justify-between">
        <h3 className="text-sm font-semibold text-slate-900">{title}</h3>
        <span className="text-xs font-medium text-slate-500">Total: {total}</span>
      </div>
      <div className="mt-4 flex h-3 w-full overflow-hidden rounded-full bg-slate-100">
        {total === 0 ? (
          <div className="h-full w-full bg-slate-200" />
        ) : (
          items.map((item) => {
            const pct = (item.count / total) * 100;
            if (pct <= 0) return null;
            return (
              <div
                key={item.status}
                className={colorMap[item.status] ?? "bg-indigo-500"}
                style={{ width: `${pct}%` }}
                title={`${item.status}: ${item.count}`}
              />
            );
          })
        )}
      </div>
      <div className="mt-4 grid grid-cols-2 gap-2 text-xs">
        {items.map((item) => (
          <div key={item.status} className="flex items-center justify-between rounded-lg bg-slate-50 px-2.5 py-1.5">
            <span className="flex items-center gap-2 text-slate-700">
              <span
                className={`h-2.5 w-2.5 rounded-full ${colorMap[item.status] ?? "bg-indigo-500"}`}
              />
              {item.status}
            </span>
            <span className="font-semibold text-slate-900">{item.count}</span>
          </div>
        ))}
      </div>
    </div>
  );
}

export function TrendBarChart({
  title,
  subtitle,
  points,
  accentClass = "bg-indigo-600",
}: {
  title: string;
  subtitle?: string;
  points: TimeSeriesPoint[];
  accentClass?: string;
}) {
  const max = Math.max(1, ...points.map((p) => p.count));
  const total = points.reduce((acc, p) => acc + p.count, 0);

  return (
    <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
      <div className="flex items-start justify-between gap-3">
        <div>
          <h3 className="text-sm font-semibold text-slate-900">{title}</h3>
          {subtitle ? <p className="mt-0.5 text-xs text-slate-500">{subtitle}</p> : null}
        </div>
        <span className="rounded-full bg-slate-100 px-2.5 py-0.5 text-xs font-semibold text-slate-700">
          {total} in period
        </span>
      </div>
      <div className="mt-4 flex h-28 items-end gap-1">
        {points.map((point) => {
          const heightPct = Math.max(point.count > 0 ? 12 : 4, Math.round((point.count / max) * 100));
          return (
            <div
              key={point.label}
              className="group relative flex h-full flex-1 items-end"
              title={`${point.label}: ${point.count}`}
            >
              <div
                className={`w-full rounded-t transition-opacity group-hover:opacity-80 ${
                  point.count > 0 ? accentClass : "bg-slate-200"
                }`}
                style={{ height: `${heightPct}%` }}
              />
            </div>
          );
        })}
      </div>
      {points.length > 0 ? (
        <div className="mt-2 flex items-center justify-between text-[11px] text-slate-400">
          <span>{points[0]?.label}</span>
          <span>{points[points.length - 1]?.label}</span>
        </div>
      ) : null}
    </div>
  );
}
