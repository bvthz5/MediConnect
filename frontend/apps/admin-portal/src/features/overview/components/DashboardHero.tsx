import { AdminIcon } from "../../../components/AdminIcon";

export type LoadState = "loading" | "error" | "ready";

export interface DashboardHeroProps {
  /** State of GET /api/v1/reporting/admin-dashboard. */
  dataState: LoadState;
  /** `generated_at_utc` from the dashboard response (actual retrieval time). */
  generatedAtUtc: string | null;
  /** State of GET /api/v1/health. */
  apiState: LoadState;
}

const DOT_CLASSES: Record<LoadState, string> = {
  ready: "bg-teal-400",
  loading: "bg-slate-400",
  error: "bg-rose-400",
};

function StatusPill({ state, children }: { state: LoadState; children: string }) {
  return (
    <span className="inline-flex items-center gap-2 rounded-full border border-white/10 bg-white/[0.06] px-3 py-1.5 text-xs font-medium text-slate-100">
      <span aria-hidden="true" className={`h-1.5 w-1.5 rounded-full ${DOT_CLASSES[state]}`} />
      {children}
    </span>
  );
}

function formatUpdatedTime(generatedAtUtc: string | null): string | null {
  if (!generatedAtUtc) {
    return null;
  }
  const date = new Date(generatedAtUtc);
  if (Number.isNaN(date.getTime())) {
    return null;
  }
  return date.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit", second: "2-digit" });
}

export function DashboardHero({ dataState, generatedAtUtc, apiState }: DashboardHeroProps) {
  const today = new Date().toLocaleDateString(undefined, {
    weekday: "long",
    year: "numeric",
    month: "long",
    day: "numeric",
  });
  const updatedTime = dataState === "ready" ? formatUpdatedTime(generatedAtUtc) : null;

  const dataLabel =
    dataState === "ready" ? "Live SQL Data" : dataState === "loading" ? "Loading data" : "Data unavailable";
  const apiLabel =
    apiState === "ready" ? "API Connected" : apiState === "loading" ? "Checking API" : "API Unreachable";

  return (
    <section
      aria-labelledby="dashboard-hero-title"
      className="mc-enter-up relative overflow-hidden rounded-2xl bg-[#0B1428] px-6 py-6 text-white sm:px-8 sm:py-7"
    >
      <div aria-hidden="true" className="mc-command-grid pointer-events-none absolute inset-0 opacity-70" />
      <div
        aria-hidden="true"
        className="pointer-events-none absolute -right-24 -top-24 h-72 w-72 rounded-full bg-[radial-gradient(circle,rgba(20,184,166,0.20)_0%,transparent_70%)]"
      />
      <div
        aria-hidden="true"
        className="pointer-events-none absolute -bottom-28 -left-16 h-64 w-64 rounded-full bg-[radial-gradient(circle,rgba(37,99,235,0.18)_0%,transparent_70%)]"
      />

      <div className="relative flex flex-col gap-5 lg:flex-row lg:items-end lg:justify-between">
        <div className="min-w-0">
          <p className="text-[11px] font-semibold uppercase tracking-[0.16em] text-teal-300">
            MediConnect · Command Center
          </p>
          <h2
            id="dashboard-hero-title"
            className="mt-2 text-2xl font-semibold tracking-tight sm:text-[28px]"
          >
            Hospital Overview
          </h2>
          <p className="mt-1.5 max-w-xl text-sm text-slate-300">
            Monitor hospital administration and operational performance.
          </p>
        </div>

        <div className="flex flex-wrap gap-2 lg:max-w-md lg:justify-end">
          <span className="inline-flex items-center gap-2 rounded-full border border-white/10 bg-white/[0.06] px-3 py-1.5 text-xs font-medium text-slate-100">
            <AdminIcon name="calendar" className="h-3.5 w-3.5 text-slate-300" />
            {today}
          </span>
          <StatusPill state={dataState}>{dataLabel}</StatusPill>
          <StatusPill state={apiState}>{apiLabel}</StatusPill>
          {updatedTime && generatedAtUtc && (
            <span className="inline-flex items-center gap-2 rounded-full border border-white/10 bg-white/[0.06] px-3 py-1.5 text-xs font-medium text-slate-100">
              <AdminIcon name="clock" className="h-3.5 w-3.5 text-slate-300" />
              <time dateTime={generatedAtUtc} title={`Retrieved ${generatedAtUtc}`}>
                Updated {updatedTime}
              </time>
            </span>
          )}
        </div>
      </div>
    </section>
  );
}
