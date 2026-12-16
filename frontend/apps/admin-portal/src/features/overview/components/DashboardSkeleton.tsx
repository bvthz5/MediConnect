import { KPI_GRID_CLASS } from "./dashboardLayout";

export function KpiSkeletonGrid() {
  return (
    <div aria-label="Loading operational KPIs" className={KPI_GRID_CLASS}>
      {Array.from({ length: 6 }).map((_, index) => (
        <div
          key={index}
          className="animate-pulse rounded-2xl border border-[#E5EAF1] bg-white p-4"
        >
          <div className="flex items-center gap-3">
            <div className="h-10 w-10 rounded-xl bg-slate-100" />
            <div className="h-3 w-20 rounded bg-slate-100" />
          </div>
          <div className="mt-4 h-7 w-16 rounded bg-slate-200" />
          <div className="mt-3 h-2.5 w-28 rounded bg-slate-100" />
        </div>
      ))}
    </div>
  );
}

export function ChartsSkeletonGrid() {
  return (
    <div aria-label="Loading operational charts" className="grid gap-6 xl:grid-cols-3">
      <div className="animate-pulse rounded-2xl border border-[#E5EAF1] bg-white p-6 xl:col-span-2">
        <div className="h-4 w-40 rounded bg-slate-200" />
        <div className="mt-2 h-3 w-64 rounded bg-slate-100" />
        <div className="mt-6 flex h-48 items-end gap-3">
          {[40, 65, 50, 80, 55, 70, 90].map((height, index) => (
            <div
              key={index}
              style={{ height: `${height}%` }}
              className="flex-1 rounded-t-md bg-slate-100"
            />
          ))}
        </div>
      </div>
      <div className="animate-pulse rounded-2xl border border-[#E5EAF1] bg-white p-6">
        <div className="h-4 w-36 rounded bg-slate-200" />
        <div className="mt-2 h-3 w-48 rounded bg-slate-100" />
        <div className="mt-6 h-7 w-16 rounded bg-slate-200" />
        <div className="mt-5 h-3 w-full rounded-full bg-slate-100" />
        <div className="mt-6 space-y-3">
          <div className="h-3 w-full rounded bg-slate-100" />
          <div className="h-3 w-5/6 rounded bg-slate-100" />
          <div className="h-3 w-2/3 rounded bg-slate-100" />
        </div>
      </div>
    </div>
  );
}
