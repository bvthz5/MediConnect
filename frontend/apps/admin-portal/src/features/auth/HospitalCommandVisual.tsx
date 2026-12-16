/**
 * Custom architectural SVG + contextual indicator composition representing
 * the MediConnect Hospital Command Center network.
 *
 * Strictly decorative architectural imagery — displays zero fabricated
 * real-time operational figures or simulated hospital telemetry.
 */
export function HospitalCommandVisual() {
  return (
    <div className="relative mx-auto w-full max-w-[540px] select-none mc-illustration-enter">
      {/* Subtle architectural focal back-illumination */}
      <div
        aria-hidden="true"
        className="pointer-events-none absolute inset-x-10 top-1/2 h-56 -translate-y-1/2 rounded-full bg-[radial-gradient(ellipse_at_center,rgba(56,189,248,0.16)_0%,rgba(20,184,166,0.08)_42%,transparent_72%)] blur-2xl"
      />

      {/* Bespoke Architectural Hospital Command Facility Vector */}
      <svg
        viewBox="0 0 640 420"
        role="img"
        aria-label="MediConnect modern hospital facility connected to department operations and governance nodes"
        className="relative z-10 h-auto w-full overflow-visible"
      >
        <defs>
          <linearGradient id="mc-tower-wall" x1="0%" y1="0%" x2="0%" y2="100%">
            <stop offset="0%" stopColor="#1E335C" />
            <stop offset="100%" stopColor="#0D1935" />
          </linearGradient>
          <linearGradient id="mc-wing-wall" x1="0%" y1="0%" x2="100%" y2="100%">
            <stop offset="0%" stopColor="#16284B" />
            <stop offset="100%" stopColor="#0A142C" />
          </linearGradient>
          <linearGradient id="mc-atrium-glass" x1="0%" y1="0%" x2="0%" y2="100%">
            <stop offset="0%" stopColor="#38BDF8" stopOpacity="0.28" />
            <stop offset="55%" stopColor="#0EA5E9" stopOpacity="0.12" />
            <stop offset="100%" stopColor="#14B8A6" stopOpacity="0.22" />
          </linearGradient>
          <linearGradient id="mc-ground-glow" x1="0%" y1="0%" x2="100%" y2="0%">
            <stop offset="0%" stopColor="#14B8A6" stopOpacity="0" />
            <stop offset="50%" stopColor="#38BDF8" stopOpacity="0.48" />
            <stop offset="100%" stopColor="#14B8A6" stopOpacity="0" />
          </linearGradient>
          <linearGradient id="mc-conduit-grad" x1="0%" y1="0%" x2="100%" y2="0%">
            <stop offset="0%" stopColor="#14B8A6" />
            <stop offset="100%" stopColor="#60A5FA" />
          </linearGradient>
        </defs>

        {/* Concentric Architectural Datum Rings */}
        <g opacity="0.35">
          <ellipse
            cx="320"
            cy="242"
            rx="246"
            ry="118"
            fill="none"
            stroke="#334155"
            strokeWidth="1"
            strokeDasharray="3 7"
          />
          <ellipse
            cx="320"
            cy="242"
            rx="178"
            ry="84"
            fill="none"
            stroke="#1E3A5F"
            strokeWidth="1"
          />
        </g>

        {/* Department Network Conduits (Base + Subtle Animated Light Trails) */}
        <g fill="none" strokeLinecap="round" strokeLinejoin="round">
          {/* Top-Left: Hospital Operations */}
          <path
            d="M 102 96 L 178 96 L 236 154"
            stroke="#1E3A5F"
            strokeWidth="1.5"
          />
          <path
            d="M 102 96 L 178 96 L 236 154"
            stroke="url(#mc-conduit-grad)"
            strokeWidth="1.75"
            className="mc-conduit-trail"
          />

          {/* Top-Right: Department Network */}
          <path
            d="M 538 96 L 462 96 L 404 154"
            stroke="#1E3A5F"
            strokeWidth="1.5"
          />
          <path
            d="M 538 96 L 462 96 L 404 154"
            stroke="url(#mc-conduit-grad)"
            strokeWidth="1.75"
            className="mc-conduit-trail-delayed"
          />

          {/* Bottom-Left: Clinical Administration */}
          <path
            d="M 116 336 L 188 336 L 238 286"
            stroke="#1E3A5F"
            strokeWidth="1.5"
          />
          <path
            d="M 116 336 L 188 336 L 238 286"
            stroke="url(#mc-conduit-grad)"
            strokeWidth="1.75"
            className="mc-conduit-trail-delayed"
          />

          {/* Bottom-Right: Secure Workforce Access */}
          <path
            d="M 524 336 L 452 336 L 402 286"
            stroke="#1E3A5F"
            strokeWidth="1.5"
          />
          <path
            d="M 524 336 L 452 336 L 402 286"
            stroke="url(#mc-conduit-grad)"
            strokeWidth="1.75"
            className="mc-conduit-trail"
          />
        </g>

        {/* Architectural Campus Plinth & Ground Illumination */}
        <g>
          <path
            d="M 136 296 L 504 296 L 528 310 L 112 310 Z"
            fill="#0A142B"
            stroke="#1E3A5F"
            strokeWidth="1"
          />
          <rect x="148" y="295" width="344" height="2" fill="url(#mc-ground-glow)" />
        </g>

        {/* Left Clinical Wing */}
        <g>
          <rect
            x="162"
            y="188"
            width="92"
            height="108"
            rx="4"
            fill="url(#mc-wing-wall)"
            stroke="#27406B"
            strokeWidth="1.2"
          />
          {/* Horizontal Architectural Louvers / Floor Bands */}
          {[206, 224, 242, 260, 278].map((y) => (
            <g key={`left-floor-${y}`}>
              <rect
                x="174"
                y={y}
                width="68"
                height="8"
                rx="1.5"
                fill="#0F2243"
                stroke="#29487A"
                strokeWidth="0.75"
              />
              <rect
                x="176"
                y={y + 2}
                width="26"
                height="4"
                rx="1"
                fill="#38BDF8"
                opacity="0.24"
              />
            </g>
          ))}
        </g>

        {/* Right Operations Wing */}
        <g>
          <rect
            x="386"
            y="188"
            width="92"
            height="108"
            rx="4"
            fill="url(#mc-wing-wall)"
            stroke="#27406B"
            strokeWidth="1.2"
          />
          {[206, 224, 242, 260, 278].map((y) => (
            <g key={`right-floor-${y}`}>
              <rect
                x="398"
                y={y}
                width="68"
                height="8"
                rx="1.5"
                fill="#0F2243"
                stroke="#29487A"
                strokeWidth="0.75"
              />
              <rect
                x="436"
                y={y + 2}
                width="28"
                height="4"
                rx="1"
                fill="#14B8A6"
                opacity="0.26"
              />
            </g>
          ))}
        </g>

        {/* Central Hospital Command Tower */}
        <g>
          {/* Upper Mechanical Crown */}
          <rect
            x="266"
            y="102"
            width="108"
            height="18"
            rx="3"
            fill="#132447"
            stroke="#2B4878"
            strokeWidth="1"
          />
          {/* Primary Tower Body */}
          <rect
            x="244"
            y="118"
            width="152"
            height="178"
            rx="6"
            fill="url(#mc-tower-wall)"
            stroke="#365991"
            strokeWidth="1.35"
          />

          {/* Illuminated Architectural Medical Cross Emblem on Crown Facade */}
          <g transform="translate(306, 132)">
            <rect
              x="0"
              y="0"
              width="28"
              height="28"
              rx="6"
              fill="#0B1630"
              stroke="#2DD4BF"
              strokeOpacity="0.55"
              strokeWidth="1.1"
            />
            <rect x="11.5" y="6" width="5" height="16" rx="1.2" fill="#2DD4BF" />
            <rect x="6" y="11.5" width="16" height="5" rx="1.2" fill="#2DD4BF" />
          </g>

          {/* Upper Glass Curtain Wall Mullions */}
          {[174, 192, 210].map((y) => (
            <g key={`tower-band-${y}`}>
              <rect
                x="260"
                y={y}
                width="120"
                height="10"
                rx="2"
                fill="#0D1C3A"
                stroke="#335488"
                strokeWidth="0.85"
              />
              <rect x="264" y={y + 2.5} width="44" height="5" rx="1" fill="#60A5FA" opacity="0.26" />
              <rect x="314" y={y + 2.5} width="26" height="5" rx="1" fill="#2DD4BF" opacity="0.22" />
              <rect x="346" y={y + 2.5} width="30" height="5" rx="1" fill="#60A5FA" opacity="0.18" />
            </g>
          ))}

          {/* Modern Glass Reception Atrium Pavilion */}
          <rect
            x="258"
            y="232"
            width="124"
            height="64"
            rx="4"
            fill="url(#mc-atrium-glass)"
            stroke="#38BDF8"
            strokeOpacity="0.45"
            strokeWidth="1.15"
          />
          {/* Structural Atrium Mullions */}
          <line x1="290" y1="232" x2="290" y2="296" stroke="#38BDF8" strokeOpacity="0.28" strokeWidth="1" />
          <line x1="320" y1="232" x2="320" y2="296" stroke="#38BDF8" strokeOpacity="0.28" strokeWidth="1" />
          <line x1="350" y1="232" x2="350" y2="296" stroke="#38BDF8" strokeOpacity="0.28" strokeWidth="1" />
          <line x1="258" y1="256" x2="382" y2="256" stroke="#38BDF8" strokeOpacity="0.3" strokeWidth="1" />

          {/* Cantilevered Entrance Canopy & Warm-Cool Reception Desk Silhouette */}
          <rect
            x="248"
            y="252"
            width="144"
            height="5"
            rx="2"
            fill="#1D3663"
            stroke="#60A5FA"
            strokeOpacity="0.45"
            strokeWidth="0.8"
          />
          <rect x="294" y="274" width="52" height="22" rx="2" fill="#0B1836" stroke="#38BDF8" strokeOpacity="0.5" strokeWidth="0.9" />
          <rect x="304" y="280" width="32" height="3" rx="1" fill="#2DD4BF" opacity="0.7" />
        </g>

        {/* Satellite Network Nodes with Restrained Halo Pulse */}
        {[
          { cx: 102, cy: 96, delayed: false },
          { cx: 538, cy: 96, delayed: true },
          { cx: 116, cy: 336, delayed: true },
          { cx: 524, cy: 336, delayed: false },
        ].map((node, index) => (
          <g key={`network-node-${index}`}>
            <circle
              cx={node.cx}
              cy={node.cy}
              r="11"
              fill="#2DD4BF"
              className={node.delayed ? "mc-node-halo-delayed" : "mc-node-halo"}
            />
            <circle
              cx={node.cx}
              cy={node.cy}
              r="5.5"
              fill="#080F23"
              stroke="#2DD4BF"
              strokeWidth="1.8"
            />
            <circle cx={node.cx} cy={node.cy} r="2" fill="#E0F2FE" />
          </g>
        ))}
      </svg>

      {/* Decorative Contextual Indicators (Non-metric architectural labels) */}
      <div
        aria-hidden="true"
        className="pointer-events-none hidden xl:block"
      >
        <div className="mc-float-slow absolute -left-2 top-3 flex items-center gap-2 rounded-lg border border-slate-700/70 bg-[#0D1833]/90 px-3 py-1.5 text-[11px] font-medium tracking-wide text-slate-200 shadow-lg backdrop-blur-xs">
          <span className="h-1.5 w-1.5 rounded-full bg-teal-400" />
          Hospital Operations
        </div>

        <div className="mc-float-slow-alt absolute -right-2 top-3 flex items-center gap-2 rounded-lg border border-slate-700/70 bg-[#0D1833]/90 px-3 py-1.5 text-[11px] font-medium tracking-wide text-slate-200 shadow-lg backdrop-blur-xs">
          <span className="h-1.5 w-1.5 rounded-full bg-sky-400" />
          Department Network
        </div>

        <div className="mc-float-slow-alt absolute left-0 bottom-3 flex items-center gap-2 rounded-lg border border-slate-700/70 bg-[#0D1833]/90 px-3 py-1.5 text-[11px] font-medium tracking-wide text-slate-200 shadow-lg backdrop-blur-xs">
          <span className="h-1.5 w-1.5 rounded-full bg-sky-400" />
          Clinical Administration
        </div>

        <div className="mc-float-slow absolute right-0 bottom-3 flex items-center gap-2 rounded-lg border border-slate-700/70 bg-[#0D1833]/90 px-3 py-1.5 text-[11px] font-medium tracking-wide text-slate-200 shadow-lg backdrop-blur-xs">
          <span className="h-1.5 w-1.5 rounded-full bg-teal-400" />
          Secure Workforce Access
        </div>
      </div>

      {/* Compact contextual legend on medium/large screens below xl */}
      <div
        aria-hidden="true"
        className="mt-4 flex flex-wrap items-center justify-center gap-2 xl:hidden"
      >
        {[
          "Hospital Operations",
          "Department Network",
          "Clinical Administration",
          "Secure Workforce Access",
        ].map((label) => (
          <span
            key={label}
            className="inline-flex items-center gap-1.5 rounded-md border border-slate-800 bg-[#0D1833]/80 px-2.5 py-1 text-[11px] font-medium text-slate-300"
          >
            <span className="h-1.5 w-1.5 rounded-full bg-teal-400/90" />
            {label}
          </span>
        ))}
      </div>
    </div>
  );
}
