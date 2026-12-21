import { BrandMark } from "../../components/BrandMark";

const FEATURE_HIGHLIGHTS = [
  {
    title: "Intelligent Patient Management",
    description: "Structured longitudinal records, clinical notes, and entitled care history.",
    icon: (
      <path d="M16 21v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2M9 11a4 4 0 1 0 0-8 4 4 0 0 0 0 8ZM22 21v-2a4 4 0 0 0-3-3.87M16 3.13a4 4 0 0 1 0 7.75" />
    ),
  },
  {
    title: "Seamless Appointment Coordination",
    description: "Real-time outpatient schedules, slot availability, and telehealth readiness.",
    icon: (
      <>
        <rect x="3" y="4" width="18" height="18" rx="2" />
        <path d="M16 2v4M8 2v4M3 10h18M9 16l2 2 4-4" />
      </>
    ),
  },
  {
    title: "Secure Healthcare Collaboration",
    description: "MFA-enforced clinical access with audited, hospital-scoped boundaries.",
    icon: (
      <>
        <path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z" />
        <path d="m9 12 2 2 4-4" />
      </>
    ),
  },
] as const;

function ClinicalCareVisual() {
  return (
    <div
      aria-hidden="true"
      className="mc-illustration-enter relative w-full max-w-[460px] rounded-2xl border border-white/10 bg-white/[0.04] p-5 backdrop-blur-md shadow-[0_24px_60px_-24px_rgba(0,0,0,0.65)]"
    >
      {/* Top status bar */}
      <div className="flex items-center justify-between border-b border-white/10 pb-3">
        <div className="flex items-center gap-2">
          <span className="h-2 w-2 rounded-full bg-[#0D9488]" />
          <span className="text-[11px] font-medium tracking-wide text-slate-300">
            CLINICAL CARE NETWORK
          </span>
        </div>
        <span className="rounded-full border border-teal-400/25 bg-teal-400/10 px-2.5 py-0.5 text-[10px] font-semibold uppercase tracking-wider text-teal-300">
          Entra MFA Protected
        </span>
      </div>

      {/* Architectural telemetry & care-node SVG */}
      <div className="mt-4 flex items-center gap-4">
        <svg className="h-28 w-44 shrink-0" viewBox="0 0 180 112" fill="none">
          <defs>
            <linearGradient id="mc-doc-line" x1="0" y1="0" x2="180" y2="112" gradientUnits="userSpaceOnUse">
              <stop offset="0%" stopColor="#2563EB" stopOpacity="0.85" />
              <stop offset="100%" stopColor="#0D9488" stopOpacity="0.9" />
            </linearGradient>
          </defs>

          {/* Subtle grid backdrop */}
          <rect x="4" y="6" width="172" height="100" rx="12" fill="#0B192B" stroke="rgba(148,163,184,0.16)" />

          {/* Connecting care conduits */}
          <path
            d="M34 78 C64 78, 66 34, 92 34 C118 34, 120 56, 146 56"
            stroke="rgba(148,163,184,0.22)"
            strokeWidth="1.5"
          />
          <path
            d="M34 78 C64 78, 66 34, 92 34 C118 34, 120 56, 146 56"
            stroke="url(#mc-doc-line)"
            strokeWidth="2"
            strokeLinecap="round"
            className="mc-conduit-trail"
          />

          {/* ECG / clinical pulse line */}
          <path
            d="M18 78 H42 L50 64 L58 88 L66 50 L74 78 H162"
            stroke="#2DD4BF"
            strokeWidth="1.75"
            strokeLinecap="round"
            strokeLinejoin="round"
            opacity="0.85"
          />

          {/* Active nodes */}
          <circle cx="92" cy="34" r="10" fill="rgba(37,99,235,0.22)" className="mc-node-halo" />
          <circle cx="92" cy="34" r="4.5" fill="#2563EB" stroke="#E2E8F0" strokeWidth="1.5" />
          <circle cx="146" cy="56" r="4.5" fill="#0D9488" stroke="#E2E8F0" strokeWidth="1.5" />
          <circle cx="34" cy="78" r="4" fill="#38BDF8" stroke="#E2E8F0" strokeWidth="1.2" />
        </svg>

        <div className="min-w-0 flex-1 space-y-2.5">
          <div className="rounded-xl border border-white/10 bg-[#0B192B]/80 px-3.5 py-2.5">
            <p className="text-[11px] font-medium text-slate-400">Care Continuity</p>
            <p className="mt-0.5 text-sm font-semibold text-white">In-Person &amp; Telehealth</p>
          </div>
          <div className="rounded-xl border border-white/10 bg-[#0B192B]/80 px-3.5 py-2.5">
            <p className="text-[11px] font-medium text-slate-400">Access Boundary</p>
            <p className="mt-0.5 text-sm font-semibold text-teal-300">Hospital-Scoped RBAC</p>
          </div>
        </div>
      </div>
    </div>
  );
}

/** Left split-screen brand and clinical storytelling panel. */
export function DoctorBrandPanel() {
  return (
    <aside
      aria-label="MediConnect Doctor Portal overview"
      className="relative flex w-full min-w-0 flex-col justify-between overflow-hidden bg-[#10243A] px-5 py-4 text-white sm:px-7 sm:py-5 md:w-[46%] md:px-8 md:py-8 lg:w-[56%] lg:px-14 lg:py-10"
    >
      {/* Subtle architectural grid & restrained medical-blue / teal ambient illumination */}
      <div aria-hidden="true" className="mc-clinical-grid pointer-events-none absolute inset-0 opacity-90" />
      <div
        aria-hidden="true"
        className="mc-ambient-orb-primary pointer-events-none absolute -left-24 -top-24 h-[420px] w-[420px] rounded-full bg-[radial-gradient(circle,rgba(37,99,235,0.24)_0%,rgba(14,165,233,0.06)_48%,transparent_72%)]"
      />
      <div
        aria-hidden="true"
        className="mc-ambient-orb-secondary pointer-events-none absolute -bottom-28 -right-20 h-[380px] w-[380px] rounded-full bg-[radial-gradient(circle,rgba(13,148,136,0.20)_0%,rgba(16,36,58,0.06)_52%,transparent_75%)]"
      />
      <div
        aria-hidden="true"
        className="pointer-events-none absolute inset-y-0 right-0 hidden w-px bg-gradient-to-b from-transparent via-slate-700/60 to-transparent md:block"
      />

      {/* Top Brand Header */}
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

        <span className="inline-flex shrink-0 items-center gap-1.5 rounded-full border border-teal-400/25 bg-slate-900/60 px-2.5 py-1 text-[11px] font-medium text-teal-200 md:hidden">
          <span className="h-1.5 w-1.5 rounded-full bg-[#0D9488]" aria-hidden="true" />
          Doctor Portal
        </span>
      </div>

      {/* Main Storytelling Content (visible tablet & desktop) */}
      <div className="relative z-10 my-auto hidden py-6 md:flex md:flex-col md:items-start md:justify-center">
        <div className="mc-reveal-up mc-reveal-delay-1 max-w-xl">
          <span className="inline-flex items-center gap-2 rounded-full border border-blue-400/25 bg-blue-500/10 px-3 py-1 text-[11px] font-semibold uppercase tracking-[0.12em] text-blue-200">
            <span className="h-1.5 w-1.5 rounded-full bg-[#2563EB]" aria-hidden="true" />
            Clinician Workspace
          </span>

          <h2 className="mt-4 text-balance text-3xl font-semibold leading-[1.15] tracking-tight text-white lg:text-[38px]">
            Care Beyond Boundaries.
          </h2>
          <p className="mt-3 max-w-lg text-pretty text-sm leading-relaxed text-slate-300 lg:text-[15px]">
            Your dedicated workspace for delivering exceptional patient care, managing
            appointments, and connecting with your healthcare community.
          </p>
        </div>

        {/* Visual Card (desktop & spacious tablet) */}
        <div className="mt-6 hidden w-full lg:block">
          <ClinicalCareVisual />
        </div>

        {/* Three Feature Highlights */}
        <ul className="mc-reveal-up mc-reveal-delay-2 mt-6 grid w-full max-w-xl gap-3">
          {FEATURE_HIGHLIGHTS.map((item) => (
            <li
              key={item.title}
              className="flex items-start gap-3.5 rounded-xl border border-white/10 bg-white/[0.03] px-4 py-3 transition-colors duration-200 hover:border-teal-400/30 hover:bg-white/[0.05]"
            >
              <span
                aria-hidden="true"
                className="mt-0.5 flex h-8 w-8 shrink-0 items-center justify-center rounded-lg border border-teal-400/25 bg-teal-500/10 text-teal-300"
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
                <p className="text-[13px] font-semibold text-white">{item.title}</p>
                <p className="mt-0.5 text-xs leading-relaxed text-slate-300/80">
                  {item.description}
                </p>
              </div>
            </li>
          ))}
        </ul>
      </div>

      {/* Bottom Storytelling Footer (tablet & desktop) */}
      <footer className="mc-reveal-up mc-reveal-delay-3 relative z-10 hidden items-center justify-between gap-4 border-t border-slate-800/90 pt-4 text-xs text-slate-300/80 md:flex">
        <span>Empowering healthcare professionals through connected care.</span>
        <span className="shrink-0 text-slate-400">© 2026 MediConnect</span>
      </footer>
    </aside>
  );
}
