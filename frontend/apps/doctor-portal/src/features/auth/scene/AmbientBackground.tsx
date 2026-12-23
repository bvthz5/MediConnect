/** 3D perspective clinical stage plinth, holographic telemetry screens, light beam, and particles. */
export function AmbientBackground() {
  return (
    <g aria-hidden="true">
      {/* Central volumetric ambient aura */}
      <ellipse
        cx="440"
        cy="230"
        rx="280"
        ry="175"
        fill="url(#mc-scene-ambient-aura)"
        className="mc-ambient-orb-primary"
      />

      {/* 3D Perspective Telemetry Panels (angled inward toward the stage) */}
      <g opacity="0.72">
        {/* Left 3D telemetry panel with side bevel */}
        <path
          d="M52 108 L62 105 L62 328 L52 326 Z"
          fill="#0F2744"
          opacity="0.7"
        />
        <path
          d="M62 105 L238 82 L238 308 L62 328 Z"
          fill="url(#mc-scene-panel-grad)"
          stroke="#2DD4BF"
          strokeOpacity="0.28"
          strokeWidth="1.2"
        />
        <line x1="82" y1="134" x2="214" y2="116" stroke="#38BDF8" strokeOpacity="0.28" strokeWidth="2" />
        <rect x="82" y="152" width="54" height="8" rx="4" fill="#2DD4BF" fillOpacity="0.38" />
        <rect x="82" y="170" width="112" height="6" rx="3" fill="#94A3B8" fillOpacity="0.24" />
        <rect x="82" y="184" width="90" height="6" rx="3" fill="#94A3B8" fillOpacity="0.18" />
        <rect x="82" y="210" width="128" height="44" rx="8" fill="#071322" fillOpacity="0.6" stroke="#2DD4BF" strokeOpacity="0.2" />
        <circle cx="102" cy="232" r="8" fill="#2DD4BF" fillOpacity="0.28" stroke="#5EEAD4" strokeOpacity="0.5" strokeWidth="1" />
        <rect x="118" y="224" width="68" height="6" rx="3" fill="#E2E8F0" fillOpacity="0.35" />
        <rect x="118" y="236" width="46" height="5" rx="2.5" fill="#2DD4BF" fillOpacity="0.4" />

        {/* Right 3D telemetry panel with side bevel */}
        <path
          d="M818 105 L828 108 L828 326 L818 328 Z"
          fill="#0F2744"
          opacity="0.7"
        />
        <path
          d="M642 82 L818 105 L818 328 L642 308 Z"
          fill="url(#mc-scene-panel-grad)"
          stroke="#38BDF8"
          strokeOpacity="0.28"
          strokeWidth="1.2"
        />
        <rect x="668" y="128" width="96" height="8" rx="4" fill="#38BDF8" fillOpacity="0.32" />
        <rect x="668" y="148" width="126" height="54" rx="8" fill="#071322" fillOpacity="0.62" stroke="#2DD4BF" strokeOpacity="0.25" />
        <path
          d="M680 178 L698 178 L705 164 L714 190 L722 158 L729 178 L780 178"
          fill="none"
          stroke="#2DD4BF"
          strokeOpacity="0.7"
          strokeWidth="2"
          strokeLinecap="round"
          strokeLinejoin="round"
        />
        <rect x="668" y="216" width="58" height="24" rx="6" fill="#0D9488" fillOpacity="0.2" stroke="#2DD4BF" strokeOpacity="0.35" />
        <rect x="736" y="216" width="58" height="24" rx="6" fill="#0284C7" fillOpacity="0.18" stroke="#38BDF8" strokeOpacity="0.3" />
      </g>

      {/* 3D Extruded Clinical Stage / Plinth */}
      <g>
        {/* Soft ambient shadow under the 3D plinth */}
        <ellipse cx="440" cy="468" rx="345" ry="44" fill="#020812" opacity="0.75" />

        {/* Extruded 3D plinth front bevel wall */}
        <path
          d="M110 434 A330 58 0 0 0 770 434 L770 452 A330 58 0 0 1 110 452 Z"
          fill="url(#mc-scene-stage-rim)"
          opacity="0.9"
        />

        {/* Top 3D stage surface */}
        <ellipse
          cx="440"
          cy="434"
          rx="330"
          ry="58"
          fill="url(#mc-scene-stage-top)"
          stroke="#2DD4BF"
          strokeOpacity="0.35"
          strokeWidth="1.4"
        />

        {/* Subtle concentric perspective stage rings */}
        <ellipse
          cx="440"
          cy="434"
          rx="252"
          ry="42"
          fill="none"
          stroke="#38BDF8"
          strokeOpacity="0.14"
          strokeWidth="1"
        />
        <ellipse
          cx="440"
          cy="434"
          rx="145"
          ry="24"
          fill="#0D9488"
          fillOpacity="0.12"
          stroke="#2DD4BF"
          strokeOpacity="0.4"
          strokeWidth="1.2"
        />
        {/* Central holographic emitter core */}
        <ellipse cx="440" cy="434" rx="68" ry="11" fill="#2DD4BF" fillOpacity="0.28" />
        <ellipse cx="440" cy="434" rx="32" ry="5" fill="#CCFBF1" fillOpacity="0.45" />
      </g>

      {/* Upward volumetric hologram light cone */}
      <path
        d="M372 434 L318 140 L562 140 L508 434 Z"
        fill="url(#mc-scene-beam-grad)"
        opacity="0.72"
      />

      {/* Subtle floating medical cross & light particles */}
      <g className="hidden sm:inline">
        <g className="mc-particle-drift" opacity="0.52">
          <rect x="148" y="64" width="14" height="4" rx="2" fill="#2DD4BF" />
          <rect x="153" y="59" width="4" height="14" rx="2" fill="#2DD4BF" />
        </g>
        <g className="mc-particle-drift-delayed" opacity="0.44">
          <rect x="728" y="60" width="12" height="3.5" rx="1.75" fill="#38BDF8" />
          <rect x="732.25" y="55.75" width="3.5" height="12" rx="1.75" fill="#38BDF8" />
        </g>
        <circle cx="304" cy="78" r="3" fill="#5EEAD4" className="mc-particle-drift" />
        <circle cx="584" cy="72" r="2.6" fill="#38BDF8" className="mc-particle-drift-delayed" />
        <circle cx="206" cy="340" r="2.4" fill="#2DD4BF" className="mc-particle-drift-delayed" />
        <circle cx="674" cy="332" r="2.5" fill="#38BDF8" className="mc-particle-drift" />
      </g>
    </g>
  );
}
