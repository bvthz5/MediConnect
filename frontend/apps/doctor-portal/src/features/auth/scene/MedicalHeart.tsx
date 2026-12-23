/** 3D-shaded volumetric Medical Heart hologram with Fresnel rim, specular highlight, and orbital ring. */
export function MedicalHeart() {
  return (
    <g aria-hidden="true">
      {/* Soft radial glow behind heart */}
      <circle
        cx="440"
        cy="186"
        r="122"
        fill="url(#mc-scene-heart-aura)"
        className="mc-heart-glow"
      />

      {/* Back half of 3D tilted diagnostic orbit ring */}
      <path
        d="M312 186 A128 38 0 0 1 568 186"
        fill="none"
        stroke="#2DD4BF"
        strokeOpacity="0.22"
        strokeWidth="1.4"
        strokeDasharray="6 6"
      />

      {/* 3D Sculpted Heart with synchronized pulse */}
      <g className="mc-heart-pulse">
        {/* Deep 3D back bevel / extrusion */}
        <path
          d="M440 264 C440 264 358 212 358 156 C358 126 382 104 410 104 C425 104 435 113 440 124 C445 113 455 104 470 104 C498 104 522 126 522 156 C522 212 440 264 440 264 Z"
          transform="translate(5 7)"
          fill="#051324"
          opacity="0.65"
        />

        {/* Main 3D shaded crystalline heart */}
        <path
          d="M440 264 C440 264 358 212 358 156 C358 126 382 104 410 104 C425 104 435 113 440 124 C445 113 455 104 470 104 C498 104 522 126 522 156 C522 212 440 264 440 264 Z"
          fill="url(#mc-scene-heart-3d)"
          stroke="#99F6E4"
          strokeOpacity="0.65"
          strokeWidth="1.6"
        />

        {/* Glossy 3D specular highlight on upper-left lobe */}
        <path
          d="M376 146 C376 126 391 114 408 114 C416 114 422 117 426 122"
          fill="none"
          stroke="#FFFFFF"
          strokeOpacity="0.65"
          strokeWidth="4.2"
          strokeLinecap="round"
        />
        <ellipse
          cx="392"
          cy="132"
          rx="10"
          ry="5.5"
          transform="rotate(-30 392 132)"
          fill="#FFFFFF"
          fillOpacity="0.32"
        />

        {/* Secondary rim highlight on lower-right curve */}
        <path
          d="M506 164 C504 188 476 220 450 244"
          fill="none"
          stroke="#5EEAD4"
          strokeOpacity="0.4"
          strokeWidth="2.2"
          strokeLinecap="round"
        />
      </g>

      {/* Front half of 3D tilted diagnostic orbit ring */}
      <path
        d="M312 186 A128 38 0 0 0 568 186"
        fill="none"
        stroke="#5EEAD4"
        strokeOpacity="0.42"
        strokeWidth="1.6"
      />
      <circle cx="568" cy="186" r="3.5" fill="#CCFBF1" />
      <circle cx="312" cy="186" r="3" fill="#2DD4BF" />
    </g>
  );
}
