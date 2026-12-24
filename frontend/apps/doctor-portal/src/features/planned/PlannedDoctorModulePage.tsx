export interface PlannedDoctorModuleProps {
  title: string;
  phase: string;
  summary: string;
}

export function PlannedDoctorModulePage({ title, phase, summary }: PlannedDoctorModuleProps) {
  return (
    <section className="rounded-2xl border border-[#E5EAF0] bg-white p-6 shadow-[0_1px_3px_rgba(15,23,42,0.04)] sm:p-8">
      <div className="flex flex-wrap items-center gap-2.5">
        <span className="inline-flex items-center rounded-full bg-[#EAF7F5] px-2.5 py-1 text-[11px] font-semibold text-[#0B6F70]">
          Scheduled for {phase}
        </span>
      </div>
      <h2 className="mt-3 text-xl font-semibold tracking-tight text-[#14243A]">{title}</h2>
      <p className="mt-1.5 max-w-2xl text-sm leading-relaxed text-[#66758A]">{summary}</p>

      <div className="mt-6 rounded-xl border border-[#E5EAF0] bg-[#F5F7F9] p-5">
        <p className="text-sm font-semibold text-[#172338]">Module Boundary Active</p>
        <p className="mt-1 max-w-2xl text-xs leading-relaxed text-[#66758A]">
          This Doctor Portal route preserves hospital-scoped authorization and navigation boundaries
          without displaying fabricated patient or clinical data.
        </p>
      </div>
    </section>
  );
}
