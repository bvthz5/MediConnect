/** Second clinical specialist with layered medical attire, clipboard, and synchronized idle motion. */
export function HealthcareProfessional() {
  return (
    <g aria-hidden="true">
      {/* Soft 2.5D ground shadow */}
      <ellipse cx="614" cy="466" rx="68" ry="12" fill="#040B16" opacity="0.6" />
      <ellipse cx="614" cy="466" rx="44" ry="6.5" fill="#38BDF8" opacity="0.14" />

      {/* Lower body & shoes */}
      <g>
        <path d="M590 362 L610 362 L606 448 L588 448 Z" fill="#0F223A" />
        <path d="M618 362 L638 362 L642 448 L624 448 Z" fill="#132A46" />
        <path
          d="M582 447 C584 442 606 442 608 450 L608 458 C606 461 580 461 578 456 C577 452 579 449 582 447 Z"
          fill="#0B1626"
        />
        <path
          d="M622 447 C624 442 644 442 648 449 C651 455 650 460 644 461 L622 460 Z"
          fill="#0B1626"
        />
      </g>

      {/* Torso with gentle delayed breathing */}
      <g className="mc-breathe-delayed">
        {/* Clinical tunic / coat */}
        <path
          d="M580 246 C568 250 562 264 558 286 L552 372 L674 372 L668 286 C664 264 658 250 646 246 Z"
          fill="url(#mc-scene-coat-grad)"
        />
        {/* Teal inner blouse */}
        <path d="M600 246 L614 274 L628 246 Z" fill="#0D9488" />
        {/* ID Badge */}
        <rect x="632" y="278" width="16" height="22" rx="3" fill="#0B192C" stroke="#38BDF8" strokeWidth="1" />
        <rect x="636" y="283" width="8" height="4" rx="1.5" fill="#2DD4BF" />

        {/* Left arm holding medical chart */}
        <path
          d="M578 256 C562 272 556 300 566 320 L592 316 L592 302 L578 302 L586 270 Z"
          fill="#E2E8F0"
        />
        <ellipse cx="595" cy="310" rx="8" ry="6.5" fill="#E8B4A8" />
        {/* Clipboard */}
        <rect
          x="568"
          y="296"
          width="36"
          height="46"
          rx="4"
          transform="rotate(8 586 319)"
          fill="#1E293B"
          stroke="#94A3B8"
          strokeWidth="1.2"
        />
        <rect
          x="573"
          y="302"
          width="26"
          height="34"
          rx="2"
          transform="rotate(8 586 319)"
          fill="#F8FAFC"
        />

        {/* Right arm */}
        <path
          d="M652 256 C664 276 670 308 666 338 L652 338 C654 312 650 286 642 266 Z"
          fill="#CBD5E1"
        />
        <ellipse cx="659" cy="343" rx="7" ry="8" fill="#E8B4A8" />
      </g>

      {/* Head & neck with subtle delayed tilt */}
      <g className="mc-head-idle-delayed">
        <rect x="605" y="224" width="16" height="24" rx="6" fill="#D99B8E" />
        {/* Hair back */}
        <path
          d="M588 198 C584 226 594 246 614 246 C634 246 644 226 640 198 C638 176 626 168 614 168 C602 168 590 176 588 198 Z"
          fill="#334155"
        />
        <ellipse cx="613" cy="202" rx="20" ry="24" fill="#E8B4A8" />
        {/* Hair front */}
        <path
          d="M593 196 C596 178 612 174 628 182 C632 186 634 192 633 198 C626 188 612 184 593 196 Z"
          fill="#1E293B"
        />
        {/* Facial features */}
        <circle cx="606" cy="202" r="2" fill="#0F172A" />
        <circle cx="621" cy="202" r="2" fill="#0F172A" />
        <path
          d="M609 213 Q614 217 619 213"
          fill="none"
          stroke="#9A5B50"
          strokeWidth="1.7"
          strokeLinecap="round"
        />
      </g>
    </g>
  );
}
