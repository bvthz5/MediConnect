import { BrandMark } from "../../components/BrandMark";
import { HealthcareScene } from "./scene/HealthcareScene";

const FEATURE_HIGHLIGHTS = [
  {
    title: "Intelligent Patient Management",
    description: "Longitudinal records, clinical notes, and entitled care history.",
    delayClass: "mc-reveal-delay-3",
    icon: (
      <path d="M16 21v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2M9 11a4 4 0 1 0 0-8 4 4 0 0 0 0 8ZM22 21v-2a4 4 0 0 0-3-3.87M16 3.13a4 4 0 0 1 0 7.75" />
    ),
  },
  {
    title: "Seamless Appointment Coordination",
    description: "Real-time outpatient schedules and telehealth readiness.",
    delayClass: "mc-reveal-delay-4",
    icon: (
      <>
        <rect x="3" y="4" width="18" height="18" rx="2" />
        <path d="M16 2v4M8 2v4M3 10h18M9 16l2 2 4-4" />
      </>
    ),
  },
  {
    title: "Secure Healthcare Collaboration",
    description: "MFA-enforced clinical access with hospital-scoped boundaries.",
    delayClass: "mc-reveal-delay-5",
    icon: (
      <>
        <path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z" />
        <path d="m9 12 2 2 4-4" />
      </>
    ),
  },
] as const;

/** Left split-screen brand and clinical storytelling panel. */
export function DoctorBrandPanel() {
  return (
    <aside
      aria-label="MediConnect Doctor Portal overview"
      className="relative flex w-full min-w-0 flex-col justify-between overflow-hidden bg-[#0B192C] px-5 py-4 text-white sm:px-7 sm:py-5 md:w-[46%] md:px-8 md:py-8 lg:w-[56%] lg:px-14 lg:py-10"
    >
      {/* Subtle architectural grid & restrained ambient illumination */}
      <div aria-hidden="true" className="mc-clinical-grid pointer-events-none absolute inset-0 opacity-85" />
      <div
        aria-hidden="true"
        className="mc-ambient-orb-primary pointer-events-none absolute -left-24 -top-24 h-[420px] w-[420px] rounded-full bg-[radial-gradient(circle,rgba(13,148,136,0.22)_0%,rgba(14,165,233,0.06)_48%,transparent_72%)]"
      />
      <div
        aria-hidden="true"
        className="mc-ambient-orb-secondary pointer-events-none absolute -bottom-28 -right-20 h-[380px] w-[380px] rounded-full bg-[radial-gradient(circle,rgba(37,99,235,0.20)_0%,rgba(11,25,44,0.06)_52%,transparent_75%)]"
      />
      <div
        aria-hidden="true"
        className="pointer-events-none absolute inset-y-0 right-0 hidden w-px bg-gradient-to-b from-transparent via-slate-700/60 to-transparent md:block"
      />

      {/* 1. MediConnect Logo & Name */}
      <div className="mc-reveal-up relative z-10 flex min-w-0 items-center justify-between gap-3">
        <div className="flex min-w-0 items-center gap-3.5">
          <BrandMark className="h-10 w-10" />
          <div className="min-w-0">
            <p className="truncate text-[17px] font-semibold leading-tight tracking-tight text-white">
              MediConnect
            </p>
            <p className="truncate text-xs font-normal text-slate-300/80">
              Clinical Care &amp; Telehealth Platform
            </p>
          </div>
        </div>
      </div>

      {/* Main Storytelling Content */}
      <div className="relative z-10 mt-3 flex flex-col items-start justify-center md:my-auto md:py-5">
        {/* 2. Short Headline & 3. Supporting Sentence */}
        <div className="max-w-[580px]">
          <h2 className="mc-reveal-up mc-reveal-delay-1 text-balance text-xl font-semibold leading-[1.15] tracking-tight text-white md:text-3xl md:leading-[1.12] lg:text-[40px]">
            Care Beyond Boundaries.
          </h2>
          <p className="mc-reveal-up mc-reveal-delay-2 mt-1.5 hidden text-pretty text-sm leading-relaxed text-slate-300 md:mt-2.5 md:block lg:text-[15px]">
            Connected healthcare. Smarter workflows. Better patient care.
          </p>
        </div>

        {/* 4. Prominent Central Healthcare Visual */}
        <div className="mt-4 w-full max-w-[600px]">
          <HealthcareScene className="h-44 w-full sm:h-52 md:h-56 lg:h-[268px] xl:h-[300px]" />
        </div>

        {/* 5. Three Compact Feature Highlights */}
        <ul className="mt-5 hidden w-full max-w-[580px] gap-2.5 md:grid">
          {FEATURE_HIGHLIGHTS.map((item) => (
            <li
              key={item.title}
              className={`mc-reveal-up ${item.delayClass} flex items-center gap-3.5 rounded-xl border border-white/10 bg-white/[0.03] px-4 py-2.5 backdrop-blur-xs transition-colors duration-200 hover:border-teal-400/30 hover:bg-white/[0.05]`}
            >
              <span
                aria-hidden="true"
                className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg border border-teal-400/25 bg-teal-500/10 text-teal-300"
              >
                <svg
                  className="h-4 w-4"
                  viewBox="0 0 24 24"
                  fill="none"
                  stroke="currentColor"
                  strokeWidth="1.8"
                  strokeLinecap="round"
                  strokeLinejoin="round"
                >
                  {item.icon}
                </svg>
              </span>
              <div className="min-w-0">
                <p className="truncate text-[13px] font-semibold text-white">{item.title}</p>
                <p className="truncate text-xs text-slate-300/80">{item.description}</p>
              </div>
            </li>
          ))}
        </ul>
      </div>

      {/* 6. Subtle Footer */}
      <footer className="mc-reveal-up mc-reveal-delay-5 relative z-10 hidden items-center justify-between gap-4 border-t border-slate-800/90 pt-4 text-xs text-slate-400 md:flex">
        <span>Empowering healthcare professionals through connected care.</span>
        <span className="shrink-0">© 2026 MediConnect</span>
      </footer>
    </aside>
  );
}
