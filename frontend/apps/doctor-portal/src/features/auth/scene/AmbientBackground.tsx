/** Background 2.5D clinical architecture, perspective floor, ambient glows & floating particles. */
export function AmbientBackground() {
  return (
    <g aria-hidden="true">
      {/* Perspective floor plane */}
      <path
        d="M40 430 L840 430 L880 540 L0 540 Z"
        fill="url(#mc-scene-floor-grad)"
        opacity="0.75"
      />
      <line
        x1="40"
        y1="430"
        x2="840"
        y2="430"
        stroke="#2DD4BF"
        strokeOpacity="0.22"
        strokeWidth="1.2"
      />

      {/* Perspective floor grid lines */}
      <g stroke="#38BDF8" strokeOpacity="0.09" strokeWidth="1">
        <line x1="180" y1="430" x2="90" y2="540" />
        <line x1="310" y1="430" x2="260" y2="540" />
        <line x1="440" y1="430" x2="440" y2="540" />
        <line x1="570" y1="430" x2="620" y2="540" />
        <line x1="700" y1="430" x2="790" y2="540" />
        <line x1="25" y1="468" x2="855" y2="468" />
        <line x1="10" y1="504" x2="870" y2="504" />
      </g>

      {/* Distant frosted clinical monitor / architectural panels (2.5D depth) */}
      <g opacity="0.55">
        {/* Left diagnostic wall panel */}
        <path
          d="M74 118 L244 92 L244 334 L74 348 Z"
          fill="url(#mc-scene-panel-grad)"
          stroke="#2DD4BF"
          strokeOpacity="0.18"
          strokeWidth="1.2"
        />
        <line x1="94" y1="146" x2="222" y2="128" stroke="#38BDF8" strokeOpacity="0.22" strokeWidth="2" />
        <rect x="94" y="164" width="64" height="8" rx="4" fill="#2DD4BF" fillOpacity="0.22" />
        <rect x="94" y="182" width="104" height="6" rx="3" fill="#94A3B8" fillOpacity="0.18" />
        <rect x="94" y="196" width="88" height="6" rx="3" fill="#94A3B8" fillOpacity="0.14" />

        {/* Right telemetry glass panel */}
        <path
          d="M636 92 L806 118 L806 348 L636 334 Z"
          fill="url(#mc-scene-panel-grad)"
          stroke="#38BDF8"
          strokeOpacity="0.18"
          strokeWidth="1.2"
        />
        <rect x="662" y="142" width="90" height="8" rx="4" fill="#38BDF8" fillOpacity="0.22" />
        <rect x="662" y="162" width="112" height="44" rx="8" fill="#0B192C" fillOpacity="0.55" stroke="#2DD4BF" strokeOpacity="0.2" />
        <path
          d="M674 188 L692 188 L698 176 L706 198 L714 172 L720 188 L760 188"
          fill="none"
          stroke="#2DD4BF"
          strokeOpacity="0.55"
          strokeWidth="1.8"
          strokeLinecap="round"
          strokeLinejoin="round"
        />
      </g>

      {/* Central volumetric ambient aura */}
      <ellipse
        cx="440"
        cy="235"
        rx="230"
        ry="155"
        fill="url(#mc-scene-ambient-aura)"
        className="mc-ambient-orb-primary"
      />

      {/* Subtle floating medical cross & light particles (hidden on very small screens) */}
      <g className="hidden sm:inline">
        <g className="mc-particle-drift" opacity="0.45">
          <rect x="134" y="72" width="14" height="4" rx="2" fill="#2DD4BF" />
          <rect x="139" y="67" width="4" height="14" rx="2" fill="#2DD4BF" />
        </g>
        <g className="mc-particle-drift-delayed" opacity="0.38">
          <rect x="740" y="68" width="12" height="3.5" rx="1.75" fill="#38BDF8" />
          <rect x="744.25" y="63.75" width="3.5" height="12" rx="1.75" fill="#38BDF8" />
        </g>
        <circle cx="292" cy="84" r="3" fill="#2DD4BF" className="mc-particle-drift" />
        <circle cx="592" cy="76" r="2.5" fill="#38BDF8" className="mc-particle-drift-delayed" />
        <circle cx="218" cy="296" r="2.2" fill="#2DD4BF" className="mc-particle-drift-delayed" />
        <circle cx="670" cy="288" r="2.4" fill="#38BDF8" className="mc-particle-drift" />
      </g>
    </g>
  );
}
