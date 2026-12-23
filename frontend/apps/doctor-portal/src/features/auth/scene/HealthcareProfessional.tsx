/** 3D-shaded second clinical specialist with sculpted features, layered attire, ID badge, and clipboard. */
export function HealthcareProfessional() {
  return (
    <g aria-hidden="true">
      {/* 3D contact shadow & subtle cyan floor reflection */}
      <ellipse cx="614" cy="442" rx="64" ry="11.5" fill="#020812" opacity="0.72" />
      <ellipse cx="614" cy="442" rx="42" ry="6" fill="#38BDF8" opacity="0.16" />

      {/* Lower body: 3D-shaded trousers & rounded clinical shoes */}
      <g>
        <path d="M589 352 L611 352 L607 428 L587 428 Z" fill="url(#mc-scene-trouser-3d)" />
        <path d="M617 352 L639 352 L643 428 L623 428 Z" fill="url(#mc-scene-trouser-3d)" />
        <path
          d="M581 427 C584 422 605 422 608 429 L608 437 C605 440 579 440 577 435 C576 431 578 429 581 427 Z"
          fill="#0F172A"
        />
        <path d="M579 435 L607 435 L607 438 L580 438 Z" fill="#334155" />
        <path
          d="M622 427 C624 422 644 422 649 429 C652 435 650 439 644 440 L622 439 Z"
          fill="#0F172A"
        />
        <path d="M622 436 L648 436 L646 439 L622 439 Z" fill="#334155" />
      </g>

      {/* Torso with gentle delayed 3D breathing */}
      <g className="mc-breathe-delayed">
        {/* Layered 3D clinical coat with teal rim lighting on left edge */}
        <path
          d="M578 240 C566 244 559 258 555 280 L548 368 L676 368 L670 280 C666 258 659 244 646 240 Z"
          fill="url(#mc-scene-coat-left-3d)"
          stroke="#5EEAD4"
          strokeOpacity="0.24"
          strokeWidth="1"
        />
        {/* Teal inner blouse */}
        <path d="M598 240 L614 270 L630 240 Z" fill="url(#mc-scene-scrub-3d)" />
        {/* ID Badge */}
        <rect x="632" y="274" width="17" height="23" rx="3" fill="#071322" stroke="#38BDF8" strokeWidth="1.2" />
        <rect x="636" y="279" width="9" height="4" rx="1.5" fill="#2DD4BF" />
        <rect x="636" y="287" width="9" height="2.5" rx="1" fill="#94A3B8" opacity="0.6" />

        {/* Left arm holding 3D clinical clipboard */}
        <path
          d="M576 250 C560 266 554 296 564 316 L592 312 L592 298 L576 298 L584 264 Z"
          fill="url(#mc-scene-coat-left-3d)"
        />
        <ellipse cx="595" cy="306" rx="8.5" ry="7" fill="url(#mc-scene-skin-light)" />
        {/* Clipboard with 3D thickness */}
        <rect
          x="568"
          y="292"
          width="38"
          height="48"
          rx="4"
          transform="rotate(8 587 316)"
          fill="#0F172A"
          stroke="#64748B"
          strokeWidth="1.2"
        />
        <rect
          x="573"
          y="298"
          width="28"
          height="36"
          rx="2.5"
          transform="rotate(8 587 316)"
          fill="#F8FAFC"
        />
        <line x1="579" y1="308" x2="596" y2="310" stroke="#0D9488" strokeWidth="2" strokeLinecap="round" />
        <line x1="578" y1="316" x2="594" y2="318" stroke="#94A3B8" strokeWidth="1.6" strokeLinecap="round" />
        <line x1="577" y1="324" x2="591" y2="326" stroke="#94A3B8" strokeWidth="1.6" strokeLinecap="round" />

        {/* Right arm */}
        <path
          d="M652 250 C665 270 671 304 667 334 L652 334 C654 306 650 280 642 260 Z"
          fill="url(#mc-scene-coat-right-3d)"
        />
        <ellipse cx="659" cy="340" rx="7.5" ry="8.5" fill="url(#mc-scene-skin-light)" />
      </g>

      {/* 3D Sculpted Head & Draped Hijab / Hair */}
      <g className="mc-head-idle-delayed">
        {/* Neck */}
        <rect x="605" y="218" width="16" height="24" rx="6" fill="url(#mc-scene-skin-light)" />

        {/* Draped 3D hijab / hair silhouette with rim highlight */}
        <path
          d="M585 194 C582 224 593 246 614 246 C635 246 646 224 643 194 C640 168 628 160 614 160 C600 160 588 168 585 194 Z"
          fill="url(#mc-scene-hijab-3d)"
          stroke="#5EEAD4"
          strokeOpacity="0.22"
          strokeWidth="1"
        />
        {/* Sculpted 3D Face */}
        <ellipse cx="613" cy="196" rx="20" ry="24" fill="url(#mc-scene-skin-light)" />
        {/* Hair / hijab front fold */}
        <path
          d="M593 190 C596 172 612 168 628 176 C632 180 634 186 633 192 C626 182 612 178 593 190 Z"
          fill="#0F172A"
        />

        {/* Expressive 3D Eyes with catchlights, brows & nose contour */}
        <path d="M600 190 Q605 187 610 190" fill="none" stroke="#1E293B" strokeWidth="1.5" strokeLinecap="round" />
        <path d="M617 190 Q622 187 627 190" fill="none" stroke="#1E293B" strokeWidth="1.5" strokeLinecap="round" />
        <circle cx="605" cy="196" r="2.4" fill="#0F172A" />
        <circle cx="605.8" cy="195.2" r="0.85" fill="#FFFFFF" />
        <circle cx="621" cy="196" r="2.4" fill="#0F172A" />
        <circle cx="621.8" cy="195.2" r="0.85" fill="#FFFFFF" />
        <path d="M613 196 L614 203 L611 204" fill="none" stroke="#C17C6E" strokeWidth="1.2" strokeLinecap="round" />
        <path d="M608 209 Q613 213 619 209" fill="none" stroke="#8C4B40" strokeWidth="1.8" strokeLinecap="round" />
      </g>
    </g>
  );
}
