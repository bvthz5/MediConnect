/** Editorial-proportioned lead physician with layered lab coat, stethoscope, tablet, and subtle idle motion. */
export function DoctorCharacter() {
  return (
    <g aria-hidden="true">
      {/* Soft 2.5D ground shadow */}
      <ellipse cx="268" cy="466" rx="72" ry="13" fill="#040B16" opacity="0.6" />
      <ellipse cx="268" cy="466" rx="46" ry="7" fill="#0D9488" opacity="0.16" />

      {/* Lower body & shoes */}
      <g>
        {/* Left leg */}
        <path d="M242 356 L264 356 L260 448 L240 448 Z" fill="#132A46" />
        {/* Right leg */}
        <path d="M270 356 L292 356 L296 448 L276 448 Z" fill="#0F223A" />
        {/* Shoes with subtle highlight */}
        <path
          d="M236 446 C236 442 260 442 262 450 L262 458 C262 461 232 462 230 458 C228 453 232 448 236 446 Z"
          fill="#0B1626"
        />
        <path
          d="M274 446 C276 442 298 442 302 448 C306 454 306 460 300 461 L274 460 Z"
          fill="#0B1626"
        />
      </g>

      {/* Torso with subtle breathing */}
      <g className="mc-breathe">
        {/* Teal clinical scrub top */}
        <path
          d="M232 236 L304 236 L310 358 L226 358 Z"
          fill="url(#mc-scene-scrub-grad)"
        />
        {/* Scrub V-neck */}
        <path d="M254 236 L268 258 L282 236 Z" fill="#0F2942" />

        {/* Layered white lab coat (left & right panels for 2.5D depth) */}
        <path
          d="M226 236 C214 238 206 250 202 272 L192 384 L244 388 L254 236 Z"
          fill="url(#mc-scene-coat-grad)"
        />
        <path
          d="M282 236 L292 388 L342 384 L332 272 C328 250 320 238 308 236 Z"
          fill="url(#mc-scene-coat-shadow-grad)"
        />
        {/* Coat lapels */}
        <path d="M242 236 L256 286 L236 276 Z" fill="#CBD5E1" />
        <path d="M294 236 L280 286 L300 276 Z" fill="#CBD5E1" />

        {/* Stethoscope draped around neck */}
        <path
          d="M246 236 C242 262 246 286 268 292 C290 286 294 262 290 236"
          fill="none"
          stroke="#1E293B"
          strokeWidth="4.5"
          strokeLinecap="round"
        />
        <circle cx="288" cy="296" r="7" fill="#334155" stroke="#2DD4BF" strokeWidth="1.5" />

        {/* Left arm holding clinical tablet (subtle gesture animation) */}
        <g className="mc-arm-idle">
          <path
            d="M312 246 C328 258 338 290 330 312 L302 316 L298 298 L314 294 L306 262 Z"
            fill="#F1F5F9"
          />
          {/* Hand */}
          <ellipse cx="298" cy="310" rx="9" ry="7" fill="#E2A699" />
          {/* Digital clinical tablet */}
          <rect
            x="278"
            y="292"
            width="44"
            height="30"
            rx="4"
            transform="rotate(-10 298 307)"
            fill="#0B192C"
            stroke="#2DD4BF"
            strokeWidth="1.5"
          />
          <line
            x1="286"
            y1="303"
            x2="310"
            y2="299"
            stroke="#38BDF8"
            strokeWidth="2"
            strokeLinecap="round"
          />
          <line
            x1="288"
            y1="311"
            x2="306"
            y2="308"
            stroke="#2DD4BF"
            strokeWidth="2"
            strokeLinecap="round"
          />
        </g>

        {/* Right arm resting naturally */}
        <path
          d="M220 246 C206 266 200 302 204 334 L218 334 C216 306 220 278 230 258 Z"
          fill="#E2E8F0"
        />
        <ellipse cx="211" cy="339" rx="7" ry="8" fill="#E2A699" />
      </g>

      {/* Head & neck with subtle idle motion */}
      <g className="mc-head-idle">
        {/* Neck */}
        <rect x="259" y="216" width="18" height="24" rx="6" fill="#D49487" />
        {/* Head */}
        <ellipse cx="268" cy="194" rx="22" ry="26" fill="#E2A699" />
        {/* Hair */}
        <path
          d="M245 190 C244 166 260 158 276 160 C292 162 294 176 290 190 C286 176 274 172 260 174 C252 175 248 182 245 190 Z"
          fill="#1E293B"
        />
        {/* Subtle facial details */}
        <circle cx="261" cy="194" r="2" fill="#0F172A" />
        <circle cx="277" cy="194" r="2" fill="#0F172A" />
        <path
          d="M264 206 Q269 210 274 206"
          fill="none"
          stroke="#9A5B50"
          strokeWidth="1.8"
          strokeLinecap="round"
        />
      </g>
    </g>
  );
}
