import type { OperationalOverview } from "@mediconnect/shared-types";
import { StatePanel } from "@mediconnect/ui";
import { DashboardCard } from "./DashboardCard";

export interface SlotUtilizationProps {
  overview: OperationalOverview;
  className?: string;
  delayMs?: number;
}

function percentOf(part: number, total: number): number {
  return total > 0 ? Math.round((part / total) * 100) : 0;
}

export function SlotUtilization({ overview, className, delayMs }: SlotUtilizationProps) {
  const total = overview.total_slots;
  const segments = [
    { key: "available", label: "Available Slots", count: overview.available_slots, bar: "bg-teal-500", dot: "bg-teal-500" },
    { key: "reserved", label: "Reserved Slots", count: overview.reserved_slots, bar: "bg-[#14233D]", dot: "bg-[#14233D]" },
    { key: "blocked", label: "Blocked Slots", count: overview.blocked_slots, bar: "bg-slate-300", dot: "bg-slate-300" },
  ] as const;

  return (
    <DashboardCard
      title="Operational Overview"
      description="Slot capacity from today onward (UTC)."
      className={className}
      delayMs={delayMs}
    >
      {total === 0 ? (
        <StatePanel
          variant="empty"
          title="No Upcoming Slots"
          description="No appointment slots are scheduled from today onward."
        />
      ) : (
        <div className="space-y-5">
          <div>
            <p className="text-[28px] font-semibold leading-none tracking-tight tabular-nums text-[#14213D]">
              {total.toLocaleString()}
            </p>
            <p className="mt-1.5 text-xs text-[#64748B]">Total slots scheduled</p>
          </div>

          <div
            role="img"
            aria-label={`Slot utilization: ${segments
              .map((s) => `${s.label.toLowerCase()} ${s.count.toLocaleString()} (${percentOf(s.count, total)}%)`)
              .join(", ")}`}
            className="mc-bar-grow-x flex h-3 w-full overflow-hidden rounded-full bg-slate-100"
          >
            {segments.map((segment) => (
              <div
                key={segment.key}
                style={{ width: `${(segment.count / total) * 100}%` }}
                className={segment.bar}
              />
            ))}
          </div>

          <ul className="space-y-3">
            {segments.map((segment) => (
              <li key={segment.key} className="flex items-center justify-between gap-3 text-[13px]">
                <span className="flex items-center gap-2.5 font-medium text-[#14213D]">
                  <span aria-hidden="true" className={`h-2.5 w-2.5 rounded-full ${segment.dot}`} />
                  {segment.label}
                </span>
                <span className="font-semibold tabular-nums text-[#14213D]">
                  {segment.count.toLocaleString()} ({percentOf(segment.count, total)}%)
                </span>
              </li>
            ))}
          </ul>
        </div>
      )}
    </DashboardCard>
  );
}
