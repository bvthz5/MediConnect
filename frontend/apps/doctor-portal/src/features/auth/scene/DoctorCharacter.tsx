/** 3D-shaded lead physician with sculpted facial features, layered coat, stethoscope, and holographic tablet. */
export function DoctorCharacter() {
  return (
    <g aria-hidden="true">
      {/* 3D contact shadow & subtle teal floor reflection */}
      <ellipse cx="268" cy="442" rx="68" ry="12" fill="#020812" opacity="0.72" />
      <ellipse cx="268" cy="442" rx="44" ry="6.5" fill="#2DD4BF" opacity="0.18" />

      {/* Lower body: 3D-shaded trousers & rounded clinical shoes */}
      <g>
        {/* Left leg */}
        <path
          d="M241 344 L265 344 L261 428 L239 428 Z"
          fill="url(#mc-scene-trouser-3d)"
        />
        {/* Right leg */}
        <path
          d="M271 344 L295 344 L299 428 L277 428 Z"
          fill="url(#mc-scene-trouser-3d)"
        />
        {/* Shoe soles & sculpted upper */}
        <path
          d="M235 426 C238 421 259 421 262 428 L263 436 C262 440 230 441 228 436 C227 431 231 428 235 426 Z"
          fill="#0F172A"
        />
        <path
          d="M230 436 L262 436 L262 439 C252 441 234 441 229 438 Z"
          fill="#334155"
        />
        <path
          d="M276 426 C278 421 299 421 304 428 C309 434 307 439 301 440 L276 439 Z"
          fill="#0F172A"
        />
        <path
          d="M276 436 L305 436 L303 439 L276 439 Z"
          fill="#334155"
        />
      </g>

      {/* Torso with subtle 3D breathing */}
      <g className="mc-breathe">
        {/* Teal clinical scrub top */}
        <path
          d="M232 230 L304 230 L310 346 L226 346 Z"
          fill="url(#mc-scene-scrub-3d)"
        />
        {/* Scrub V-neck & inner shadow */}
        <path d="M254 230 L268 254 L282 230 Z" fill="#0B192C" />

        {/* Layered 3D white lab coat (left & right panels with teal rim light on inner edge) */}
        <path
          d="M225 230 C212 232 203 245 198 268 L188 378 L244 382 L254 230 Z"
          fill="url(#mc-scene-coat-left-3d)"
        />
        <path
          d="M282 230 L292 382 L344 378 L334 268 C329 245 320 232 307 230 Z"
          fill="url(#mc-scene-coat-right-3d)"
          stroke="#5EEAD4"
          strokeOpacity="0.28"
          strokeWidth="1"
        />
        {/* Coat collar & folded lapels with ambient occlusion */}
        <path d="M240 230 L256 282 L233 272 Z" fill="#CBD5E1" />
        <path d="M296 230 L280 282 L303 272 Z" fill="#E2E8F0" />
        {/* Chest pocket & clinical pen */}
        <rect x="220" y="294" width="22" height="24" rx="3" fill="#E2E8F0" stroke="#CBD5E1" strokeWidth="1" />
        <line x1="226" y1="286" x2="226" y2="296" stroke="#0D9488" strokeWidth="2.5" strokeLinecap="round" />

        {/* 3D Stethoscope with metallic sheen */}
        <path
          d="M244 230 C240 258 245 282 268 288 C291 282 296 258 292 230"
          fill="none"
          stroke="#0F172A"
          strokeWidth="5"
          strokeLinecap="round"
        />
        <path
          d="M245 232 C242 256 246 278 268 285"
          fill="none"
          stroke="#475569"
          strokeWidth="1.4"
          strokeLinecap="round"
        />
        <circle cx="290" cy="292" r="7.5" fill="#94A3B8" stroke="#0F172A" strokeWidth="1.5" />
        <circle cx="290" cy="292" r="3.5" fill="#2DD4BF" />

        {/* Left arm holding angled 3D holographic tablet */}
        <g className="mc-arm-idle">
          <path
            d="M312 242 C328 256 338 286 330 308 L302 312 L298 294 L314 290 L306 258 Z"
            fill="url(#mc-scene-coat-right-3d)"
          />
          <ellipse cx="298" cy="306" rx="9" ry="7" fill="url(#mc-scene-skin-warm)" />
          {/* Angled 3D tablet */}
          <rect
            x="278"
            y="286"
            width="48"
            height="32"
            rx="5"
            transform="rotate(-12 302 302)"
            fill="#071322"
            stroke="#2DD4BF"
            strokeWidth="1.6"
          />
          <line x1="286" y1="298" x2="314" y2="293" stroke="#5EEAD4" strokeWidth="2.2" strokeLinecap="round" />
          <line x1="288" y1="306" x2="308" y2="303" stroke="#38BDF8" strokeWidth="2" strokeLinecap="round" />
        </g>

        {/* Right arm resting naturally with cuff & sculpted hand */}
        <path
          d="M218 242 C202 264 196 300 201 330 L216 330 C213 302 218 274 228 254 Z"
          fill="url(#mc-scene-coat-left-3d)"
        />
        <ellipse cx="209" cy="336" rx="7.5" ry="8.5" fill="url(#mc-scene-skin-warm)" />
      </g>

      {/* 3D Sculpted Head & Neck */}
      <g className="mc-head-idle">
        {/* Neck with chin shadow */}
        <rect x="258" y="210" width="20" height="24" rx="7" fill="url(#mc-scene-skin-warm)" />
        <path d="M258 214 Q268 222 278 214 L278 220 Q268 226 258 220 Z" fill="#9A5B50" opacity="0.35" />

        {/* Ears */}
        <ellipse cx="245" cy="192" rx="4.5" ry="6.5" fill="#D99888" />
        <ellipse cx="291" cy="192" rx="4.5" ry="6.5" fill="#C78273" />

        {/* Volumetric 3D Head */}
        <ellipse cx="268" cy="188" rx="23" ry="27" fill="url(#mc-scene-skin-warm)" />

        {/* Sculpted 3D Hair with volume & sheen */}
        <path
          d="M244 186 C242 158 258 148 275 151 C293 154 295 170 291 186 C287 170 274 166 259 168 C251 169 247 176 244 186 Z"
          fill="url(#mc-scene-hair-3d)"
        />
        <path
          d="M254 159 C264 154 276 155 283 160"
          fill="none"
          stroke="#64748B"
          strokeOpacity="0.45"
          strokeWidth="2.2"
          strokeLinecap="round"
        />

        {/* Expressive 3D Eyes with catchlights, brows & nose contour */}
        <path d="M254 181 Q259 178 264 181" fill="none" stroke="#1E293B" strokeWidth="1.6" strokeLinecap="round" />
        <path d="M273 181 Q278 178 283 181" fill="none" stroke="#1E293B" strokeWidth="1.6" strokeLinecap="round" />
        <circle cx="259" cy="187" r="2.6" fill="#0F172A" />
        <circle cx="259.8" cy="186.1" r="0.9" fill="#FFFFFF" />
        <circle cx="277" cy="187" r="2.6" fill="#0F172A" />
        <circle cx="277.8" cy="186.1" r="0.9" fill="#FFFFFF" />
        {/* Nose & warm smile */}
        <path d="M268 187 L269 195 L266 196" fill="none" stroke="#B87364" strokeWidth="1.3" strokeLinecap="round" />
        <path d="M262 202 Q268 207 275 202" fill="none" stroke="#8C4B40" strokeWidth="1.9" strokeLinecap="round" />
      </g>
    </g>
  );
}
