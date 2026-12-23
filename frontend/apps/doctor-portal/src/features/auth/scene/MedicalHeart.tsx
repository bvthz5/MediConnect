/** Volumetric 2.5D Medical Heart emblem with teal-to-cyan gradients and cardiac pulse. */
export function MedicalHeart() {
  return (
    <g aria-hidden="true">
      {/* Soft radial glow behind heart */}
      <circle
        cx="440"
        cy="184"
        r="112"
        fill="url(#mc-scene-heart-aura)"
        className="mc-heart-glow"
      />

      {/* Concentric diagnostic orbit rings */}
      <ellipse
        cx="440"
        cy="184"
        rx="116"
        ry="42"
        fill="none"
        stroke="#2DD4BF"
        strokeOpacity="0.16"
        strokeWidth="1.2"
        strokeDasharray="6 6"
      />

      {/* Heart body with synchronized pulse */}
      <g className="mc-heart-pulse">
        {/* Back depth extrusion layer */}
        <path
          d="M440 258 C440 258 362 208 362 156 C362 128 384 108 410 108 C425 108 435 116 440 126 C445 116 455 108 470 108 C496 108 518 128 518 156 C518 208 440 258 440 258 Z"
          transform="translate(4 6)"
          fill="#071220"
          opacity="0.55"
        />

        {/* Main volumetric heart */}
        <path
          d="M440 258 C440 258 362 208 362 156 C362 128 384 108 410 108 C425 108 435 116 440 126 C445 116 455 108 470 108 C496 108 518 128 518 156 C518 208 440 258 440 258 Z"
          fill="url(#mc-scene-heart-grad)"
          stroke="#5EEAD4"
          strokeOpacity="0.55"
          strokeWidth="1.5"
        />

        {/* Subtle specular highlight on upper-left lobe */}
        <path
          d="M382 146 C382 130 394 120 408 120 C414 120 420 122 424 126"
          fill="none"
          stroke="#FFFFFF"
          strokeOpacity="0.45"
          strokeWidth="3"
          strokeLinecap="round"
        />
      </g>
    </g>
  );
}
