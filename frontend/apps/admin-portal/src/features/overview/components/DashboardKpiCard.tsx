import { AdminIcon, type AdminIconName } from "../../../components/AdminIcon";

export type KpiTone = "navy" | "teal" | "sky";

const TONE_CLASSES: Record<KpiTone, string> = {
  navy: "bg-[#14233D]/[0.07] text-[#14233D]",
  teal: "bg-teal-50 text-teal-700",
  sky: "bg-sky-50 text-sky-700",
};

export interface DashboardKpiCardProps {
  label: string;
  value: number;
  description: string;
  icon: AdminIconName;
  tone: KpiTone;
  /** Position in the grid, used only for the entrance stagger. */
  index: number;
}

/** A single KPI. Shows only the real API count — no invented deltas or trend arrows. */
export function DashboardKpiCard({
  label,
  value,
  description,
  icon,
  tone,
  index,
}: DashboardKpiCardProps) {
  return (
    <article
      style={{ animationDelay: `${index * 55}ms` }}
      className="mc-enter-up rounded-2xl border border-[#E5EAF1] bg-white p-4 shadow-[0_1px_2px_rgba(20,33,61,0.04)] transition-[transform,box-shadow,border-color] duration-200 hover:-translate-y-0.5 hover:border-teal-300/70 hover:shadow-[0_12px_26px_-14px_rgba(20,33,61,0.22)] motion-reduce:transition-none motion-reduce:hover:translate-y-0"
    >
      <div className="flex items-center gap-3">
        <span
          aria-hidden="true"
          className={`flex h-10 w-10 shrink-0 items-center justify-center rounded-xl ${TONE_CLASSES[tone]}`}
        >
          <AdminIcon name={icon} className="h-5 w-5" />
        </span>
        <p className="text-[13px] font-medium leading-tight text-[#64748B]">{label}</p>
      </div>
      <p className="mt-4 text-[28px] font-semibold leading-none tracking-tight tabular-nums text-[#14213D]">
        {value.toLocaleString()}
      </p>
      <p className="mt-2 text-xs text-[#64748B]">{description}</p>
    </article>
  );
}
