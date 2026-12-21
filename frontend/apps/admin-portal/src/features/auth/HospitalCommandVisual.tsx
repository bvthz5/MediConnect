import {
  useCallback,
  useEffect,
  useRef,
  type CSSProperties,
  type PointerEvent,
  type ReactNode,
} from "react";

interface IsoPrismProps {
  /** Ground footprint X origin inside the 240×240 isometric deck. */
  x: number;
  /** Ground footprint Y origin inside the 240×240 isometric deck. */
  y: number;
  /** Width along the +X axis (upper-right). */
  w: number;
  /** Depth along the +Y axis (lower-right). */
  d: number;
  /** Extruded vertical height along +Z. */
  h: number;
  /** Optional Z base elevation (default 0). */
  zBase?: number;
  /** Toggle visible faces to prevent coplanar z-fighting against adjacent structures. */
  showTop?: boolean;
  showLeft?: boolean;
  showRight?: boolean;
  topClassName?: string;
  leftClassName?: string;
  rightClassName?: string;
  topStyle?: CSSProperties;
  leftStyle?: CSSProperties;
  rightStyle?: CSSProperties;
  topContent?: ReactNode;
  leftContent?: ReactNode;
  rightContent?: ReactNode;
}

/**
 * Pure GPU-composited 3D isometric architectural prism primitive.
 * Renders only camera-facing faces inside a unified CSS preserve-3d depth buffer.
 */
function IsoPrism({
  x,
  y,
  w,
  d,
  h,
  zBase = 0,
  showTop = true,
  showLeft = true,
  showRight = true,
  topClassName = "",
  leftClassName = "",
  rightClassName = "",
  topStyle,
  leftStyle,
  rightStyle,
  topContent,
  leftContent,
  rightContent,
}: IsoPrismProps) {
  return (
    <div
      style={{
        position: "absolute",
        inset: 0,
        transformStyle: "preserve-3d",
        transform: zBase === 0 ? undefined : `translate3d(0, 0, ${zBase}px)`,
        pointerEvents: "none",
      }}
    >
      {/* Front-Left Face (normal -X, faces down-left toward camera) */}
      {showLeft ? (
        <div
          className={leftClassName}
          style={{
            position: "absolute",
            left: x,
            top: y - h,
            width: d,
            height: h,
            transformOrigin: "0% 100%",
            transform: "rotateZ(90deg) rotateX(-90deg)",
            backfaceVisibility: "hidden",
            ...leftStyle,
          }}
        >
          {leftContent}
        </div>
      ) : null}

      {/* Front-Right Face (normal +Y, faces down-right toward camera) */}
      {showRight ? (
        <div
          className={rightClassName}
          style={{
            position: "absolute",
            left: x,
            top: y + d - h,
            width: w,
            height: h,
            transformOrigin: "0% 100%",
            transform: "rotateX(-90deg)",
            backfaceVisibility: "hidden",
            ...rightStyle,
          }}
        >
          {rightContent}
        </div>
      ) : null}

      {/* Roof / Top Face (normal +Z, faces upward toward camera) */}
      {showTop ? (
        <div
          className={topClassName}
          style={{
            position: "absolute",
            left: x,
            top: y,
            width: w,
            height: d,
            transform: `translate3d(0, 0, ${h}px)`,
            backfaceVisibility: "hidden",
            ...topStyle,
          }}
        >
          {topContent}
        </div>
      ) : null}
    </div>
  );
}

/** Architectural horizontal window strips rendered crisp on 3D facade faces. */
function FacadeWindows({
  rows,
  accent = "sky",
  compact = false,
}: {
  rows: number;
  accent?: "sky" | "teal" | "mixed";
  compact?: boolean;
}) {
  return (
    <div
      className={`flex h-full w-full flex-col justify-between ${
        compact ? "px-1.5 py-2" : "px-2 py-2.5"
      }`}
    >
      {Array.from({ length: rows }).map((_, rowIdx) => {
        const isTeal =
          accent === "teal" || (accent === "mixed" && rowIdx % 2 === 1);
        return (
          <div
            key={rowIdx}
            className={`flex items-center gap-1 rounded-[1.5px] border border-sky-300/15 bg-[#081329]/80 px-1 ${
              compact ? "h-[6px]" : "h-[7px]"
            }`}
          >
            <span
              className={`h-[3px] flex-1 rounded-[1px] ${
                isTeal ? "bg-teal-400/45" : "bg-sky-400/40"
              }`}
            />
            <span
              className={`h-[3px] w-1/3 rounded-[1px] ${
                rowIdx === 0 ? "bg-teal-300/65" : "bg-sky-300/25"
              }`}
            />
          </div>
        );
      })}
    </div>
  );
}

/**
 * Lightweight, pure GPU-composited Mini 3D Isometric Hospital Command Center.
 *
 * Uses zero WebGL/canvas shaders or heavy third-party 3D libraries so first paint
 * is instantaneous, landing animation is 60fps smooth, and interactive pointer tilt
 * runs on the compositor thread with zero React re-renders.
 *
 * Strictly decorative architectural imagery — displays zero fabricated
 * real-time operational figures or simulated hospital telemetry.
 */
export function HospitalCommandVisual() {
  const stageRef = useRef<HTMLDivElement | null>(null);
  const rafRef = useRef<number | null>(null);
  const reducedMotionRef = useRef(false);

  useEffect(() => {
    if (typeof window === "undefined" || typeof window.matchMedia !== "function") {
      return;
    }
    const mq = window.matchMedia("(prefers-reduced-motion: reduce)");
    reducedMotionRef.current = mq.matches;
    const handleChange = (event: MediaQueryListEvent) => {
      reducedMotionRef.current = event.matches;
    };
    mq.addEventListener?.("change", handleChange);
    return () => {
      mq.removeEventListener?.("change", handleChange);
      if (rafRef.current !== null) {
        window.cancelAnimationFrame(rafRef.current);
      }
    };
  }, []);

  const handlePointerMove = useCallback((event: PointerEvent<HTMLDivElement>) => {
    if (event.pointerType === "touch" || reducedMotionRef.current) {
      return;
    }
    const el = stageRef.current;
    if (!el) {
      return;
    }
    const rect = el.getBoundingClientRect();
    if (rect.width <= 0 || rect.height <= 0) {
      return;
    }
    const nx = Math.max(-1, Math.min(1, ((event.clientX - rect.left) / rect.width) * 2 - 1));
    const ny = Math.max(-1, Math.min(1, ((event.clientY - rect.top) / rect.height) * 2 - 1));

    if (rafRef.current !== null) {
      window.cancelAnimationFrame(rafRef.current);
    }
    rafRef.current = window.requestAnimationFrame(() => {
      el.style.setProperty("--mc-tilt-x", `${(-ny * 5.2).toFixed(2)}deg`);
      el.style.setProperty("--mc-tilt-y", `${(nx * 7.2).toFixed(2)}deg`);
      el.style.setProperty("--mc-px", nx.toFixed(3));
      el.style.setProperty("--mc-py", ny.toFixed(3));
      rafRef.current = null;
    });
  }, []);

  const handlePointerLeave = useCallback(() => {
    const el = stageRef.current;
    if (!el) {
      return;
    }
    if (rafRef.current !== null) {
      window.cancelAnimationFrame(rafRef.current);
      rafRef.current = null;
    }
    el.style.setProperty("--mc-tilt-x", "0deg");
    el.style.setProperty("--mc-tilt-y", "0deg");
    el.style.setProperty("--mc-px", "0");
    el.style.setProperty("--mc-py", "0");
  }, []);

  return (
    <div
      ref={stageRef}
      onPointerMove={handlePointerMove}
      onPointerLeave={handlePointerLeave}
      className="relative mx-auto w-full max-w-[540px] select-none"
    >
      {/* Subtle architectural focal back-illumination */}
      <div
        aria-hidden="true"
        className="pointer-events-none absolute inset-x-10 top-1/2 h-60 -translate-y-1/2 rounded-full bg-[radial-gradient(ellipse_at_center,rgba(45,212,191,0.16)_0%,rgba(56,189,248,0.10)_42%,transparent_72%)] blur-2xl"
      />

      {/* Interactive Mini 3D Isometric Architectural Stage */}
      <div
        role="img"
        aria-label="MediConnect modern hospital facility connected to department operations and governance nodes"
        className="mc-iso-stage relative z-10 flex h-[320px] w-full items-center justify-center sm:h-[340px] lg:h-[368px]"
      >
        {/* Vertically balanced scale wrapper ensures crisp fit across tablet and desktop viewports */}
        <div className="translate-y-4 scale-[0.82] md:scale-[0.86] lg:scale-[0.95] xl:scale-100">
          <div className="mc-iso-float-wrap">
            {/* 240×240 Isometric Campus World */}
            <div className="mc-iso-world relative h-[240px] w-[240px]">
              {/* Volumetric Floating Shadow & Underglow beneath plinth */}
              <div
                aria-hidden="true"
                className="mc-iso-shadow pointer-events-none absolute left-1/2 top-1/2 h-[248px] w-[248px] rounded-[28px] bg-[radial-gradient(circle_at_center,rgba(2,6,23,0.92)_0%,rgba(14,165,233,0.14)_56%,transparent_78%)]"
              />

              {/* Outer Dashed Governance Orbit Ring */}
              <div
                aria-hidden="true"
                className="mc-iso-orbit-outer pointer-events-none absolute left-1/2 top-1/2 h-[324px] w-[324px] rounded-full border border-dashed border-slate-500/30"
              />

              {/* Inner Luminous Orbital Telemetry Ring with Orbiting Nodes */}
              <div
                aria-hidden="true"
                className="mc-iso-orbit-inner pointer-events-none absolute left-1/2 top-1/2 h-[282px] w-[282px] rounded-full border border-teal-400/20"
              >
                <span className="absolute -top-[3px] left-1/2 h-[6px] w-[6px] -translate-x-1/2 rounded-full bg-teal-300 shadow-[0_0_10px_rgba(45,212,191,0.95)]" />
                <span className="absolute -bottom-[3px] left-1/2 h-[5px] w-[5px] -translate-x-1/2 rounded-full bg-sky-300 shadow-[0_0_8px_rgba(56,189,248,0.9)]" />
              </div>

              {/* 1. Floating 3D Architectural Campus Plinth (top sits cleanly at Z = 0) */}
              <IsoPrism
                x={0}
                y={0}
                w={240}
                d={240}
                h={12}
                zBase={-12}
                topClassName="mc-iso-plinth-grid rounded-[2px] border border-sky-400/28 bg-[linear-gradient(135deg,#0d1b38_0%,#081226_100%)] shadow-[inset_0_1px_0_rgba(148,163,184,0.18)]"
                leftClassName="border-t border-sky-400/40 bg-[linear-gradient(180deg,#112448_0%,#071024_100%)]"
                rightClassName="border-t border-teal-400/45 bg-[linear-gradient(180deg,#0c1c39_0%,#050b19_100%)]"
                leftContent={
                  <div className="h-[2px] w-full bg-gradient-to-r from-transparent via-sky-400/60 to-teal-300/80" />
                }
                rightContent={
                  <div className="h-[2px] w-full bg-gradient-to-r from-teal-300/80 via-sky-400/50 to-transparent" />
                }
                topContent={
                  /* Inlaid Campus Conduit Circuitry, Contact Shadows & 4 Unoccluded Corner Beacons */
                  <svg
                    viewBox="0 0 240 240"
                    className="h-full w-full overflow-visible"
                    aria-hidden="true"
                  >
                    <defs>
                      <linearGradient id="mc-iso-conduit" x1="0%" y1="0%" x2="100%" y2="100%">
                        <stop offset="0%" stopColor="#2DD4BF" />
                        <stop offset="100%" stopColor="#38BDF8" />
                      </linearGradient>
                    </defs>

                    {/* Architectural Perimeter Trim */}
                    <rect
                      x="8"
                      y="8"
                      width="224"
                      height="224"
                      rx="3"
                      fill="none"
                      stroke="rgba(56,189,248,0.15)"
                      strokeWidth="1"
                    />

                    {/* Subtle Ground Contact Shadows anchoring towers to the deck */}
                    <rect x="74" y="68" width="90" height="86" rx="4" fill="rgba(2,6,23,0.48)" />
                    <rect x="20" y="84" width="62" height="66" rx="4" fill="rgba(2,6,23,0.42)" />
                    <rect x="156" y="76" width="58" height="64" rx="4" fill="rgba(2,6,23,0.42)" />
                    <rect x="86" y="146" width="68" height="50" rx="4" fill="rgba(2,6,23,0.38)" />

                    {/* Inlaid Glowing Conduit Tracks from Campus to 4 Unoccluded Terminal Pads */}
                    <g fill="none" strokeLinecap="round" strokeLinejoin="round">
                      {/* Upper-Left Terminal (34, 24) */}
                      <path d="M 34 24 L 62 24 L 94 56" stroke="#1E3A5F" strokeWidth="1.5" />
                      <path
                        d="M 34 24 L 62 24 L 94 56"
                        stroke="url(#mc-iso-conduit)"
                        strokeWidth="1.75"
                        className="mc-conduit-trail"
                      />

                      {/* Upper-Right Terminal (218, 140) */}
                      <path d="M 218 140 L 218 110 L 208 110" stroke="#1E3A5F" strokeWidth="1.5" />
                      <path
                        d="M 218 140 L 218 110 L 208 110"
                        stroke="url(#mc-iso-conduit)"
                        strokeWidth="1.75"
                        className="mc-conduit-trail-delayed"
                      />

                      {/* Lower-Left Terminal (24, 186) */}
                      <path d="M 24 186 L 52 186 L 88 158" stroke="#1E3A5F" strokeWidth="1.5" />
                      <path
                        d="M 24 186 L 52 186 L 88 158"
                        stroke="url(#mc-iso-conduit)"
                        strokeWidth="1.75"
                        className="mc-conduit-trail-delayed"
                      />

                      {/* Lower-Right Terminal (190, 216) */}
                      <path d="M 190 216 L 166 216 L 146 190" stroke="#1E3A5F" strokeWidth="1.5" />
                      <path
                        d="M 190 216 L 166 216 L 146 190"
                        stroke="url(#mc-iso-conduit)"
                        strokeWidth="1.75"
                        className="mc-conduit-trail"
                      />
                    </g>

                    {/* Illuminated Entry Plaza Approach Path */}
                    <rect
                      x="111"
                      y="190"
                      width="18"
                      height="38"
                      rx="2"
                      fill="rgba(45,212,191,0.14)"
                      stroke="rgba(45,212,191,0.34)"
                      strokeWidth="0.85"
                    />

                    {/* 4 Unoccluded Network Node Pads */}
                    {[
                      { cx: 34, cy: 24, color: "#2DD4BF", delayed: false },
                      { cx: 218, cy: 140, color: "#38BDF8", delayed: true },
                      { cx: 24, cy: 186, color: "#38BDF8", delayed: true },
                      { cx: 190, cy: 216, color: "#2DD4BF", delayed: false },
                    ].map((pad, idx) => (
                      <g key={idx}>
                        <circle
                          cx={pad.cx}
                          cy={pad.cy}
                          r="9"
                          fill={pad.color}
                          className={pad.delayed ? "mc-node-halo-delayed" : "mc-node-halo"}
                        />
                        <circle
                          cx={pad.cx}
                          cy={pad.cy}
                          r="5"
                          fill="#081226"
                          stroke={pad.color}
                          strokeWidth="1.6"
                        />
                        <circle cx={pad.cx} cy={pad.cy} r="2" fill="#F0FDFA" />
                      </g>
                    ))}
                  </svg>
                }
              />

              {/* 2. Back Data & Security Core Annex (-Y behind central tower) */}
              <IsoPrism
                x={94}
                y={34}
                w={50}
                d={38}
                h={48}
                showRight={false}
                topClassName="border border-sky-400/25 bg-[linear-gradient(135deg,#1b335c_0%,#112244_100%)]"
                leftClassName="border border-sky-400/20 bg-[linear-gradient(180deg,#14284d_0%,#0a152e_100%)]"
                leftContent={<FacadeWindows rows={3} accent="sky" compact />}
                topContent={
                  <div className="flex h-full w-full items-center justify-center p-2">
                    <div className="h-full w-full rounded-[2px] border border-sky-400/20 bg-[#0b1834]/80" />
                  </div>
                }
              />

              {/* 3. East Operations Wing (+X upper-right wing) */}
              <IsoPrism
                x={158}
                y={80}
                w={52}
                d={56}
                h={64}
                showLeft={false}
                topClassName="border border-sky-400/30 bg-[linear-gradient(135deg,#213d6e_0%,#14284e_100%)]"
                rightClassName="border border-sky-400/25 bg-[linear-gradient(180deg,#102242_0%,#081228_100%)]"
                rightContent={<FacadeWindows rows={4} accent="teal" compact />}
                topContent={
                  <div className="flex h-full w-full flex-col justify-between p-2">
                    <div className="h-2.5 w-full rounded-[2px] border border-teal-400/25 bg-[#0a1733]/85" />
                    <div className="h-2.5 w-3/4 rounded-[2px] border border-sky-400/25 bg-[#0a1733]/85" />
                  </div>
                }
              />

              {/* 4. Central 3D Hospital Command Tower */}
              <IsoPrism
                x={80}
                y={72}
                w={78}
                d={76}
                h={98}
                topClassName="border border-sky-300/35 bg-[linear-gradient(135deg,#254378_0%,#162b54_100%)] shadow-[inset_0_1px_0_rgba(255,255,255,0.14)]"
                leftClassName="border border-sky-400/30 bg-[linear-gradient(180deg,#1c3562_0%,#0c1936_100%)]"
                rightClassName="border border-sky-400/25 bg-[linear-gradient(180deg,#122447_0%,#081126_100%)]"
                leftContent={
                  <div className="relative h-full w-full">
                    <FacadeWindows rows={6} accent="mixed" />
                    {/* Subtle crisp corner rim catch-light */}
                    <div className="pointer-events-none absolute inset-y-0 right-0 w-[1.5px] bg-gradient-to-b from-teal-300/65 via-sky-300/30 to-transparent" />
                  </div>
                }
                rightContent={
                  <div className="relative h-full w-full">
                    <FacadeWindows rows={6} accent="teal" />
                    <div className="pointer-events-none absolute inset-y-0 left-0 w-[1.5px] bg-gradient-to-b from-teal-300/60 via-sky-400/20 to-transparent" />
                  </div>
                }
                topContent={
                  <div className="flex h-full w-full items-center justify-center p-2">
                    <div className="h-full w-full rounded-[4px] border border-teal-400/30 bg-[#0d1c3c]/75" />
                  </div>
                }
              />

              {/* 4b. Stepped Architectural Penthouse Crown (Z = 98 → 108) */}
              <IsoPrism
                x={95}
                y={87}
                w={48}
                d={46}
                h={10}
                zBase={98}
                topClassName="border border-teal-300/45 bg-[linear-gradient(135deg,#1d3866_0%,#0f2042_100%)]"
                leftClassName="border border-teal-400/35 bg-[linear-gradient(180deg,#18305b_0%,#0d1b38_100%)]"
                rightClassName="border border-sky-400/30 bg-[linear-gradient(180deg,#112346_0%,#09142c_100%)]"
                topContent={
                  <div className="flex h-full w-full items-center justify-center">
                    <div className="h-5 w-5 rounded-full border border-teal-300/55 bg-teal-400/20 shadow-[0_0_12px_rgba(45,212,191,0.5)]" />
                  </div>
                }
              />

              {/* 4c. Floating Camera-Facing Glowing Medical Cross Beacon hovering cleanly above crown */}
              <div
                aria-hidden="true"
                className="mc-iso-beacon pointer-events-none absolute left-[119px] top-[110px]"
              >
                <div className="relative flex h-9 w-9 items-center justify-center rounded-[10px] border border-teal-300/75 bg-[#0a1834]/95 shadow-[0_0_24px_rgba(45,212,191,0.5),inset_0_1px_0_rgba(255,255,255,0.22)]">
                  <svg className="h-5 w-5" viewBox="0 0 24 24" fill="none">
                    <rect x="9.5" y="4.5" width="5" height="15" rx="1.4" fill="#2DD4BF" />
                    <rect x="4.5" y="9.5" width="15" height="5" rx="1.4" fill="#2DD4BF" />
                    <rect x="10.8" y="6.5" width="2.4" height="11" rx="0.8" fill="#CCFBF1" opacity="0.65" />
                    <rect x="6.5" y="10.8" width="11" height="2.4" rx="0.8" fill="#CCFBF1" opacity="0.65" />
                  </svg>
                </div>
                {/* Delicate anchor light beam down into rooftop pedestal */}
                <div className="mx-auto mt-0.5 h-3 w-[2px] rounded-full bg-gradient-to-b from-teal-300/85 to-transparent" />
              </div>

              {/* 5. West Clinical Wing (-X lower-left wing) */}
              <IsoPrism
                x={26}
                y={88}
                w={54}
                d={58}
                h={58}
                topClassName="border border-sky-400/30 bg-[linear-gradient(135deg,#1e3968_0%,#122549_100%)]"
                leftClassName="border border-sky-400/28 bg-[linear-gradient(180deg,#19315c_0%,#0b1732_100%)]"
                rightClassName="border border-sky-400/22 bg-[linear-gradient(180deg,#112346_0%,#081228_100%)]"
                leftContent={<FacadeWindows rows={3} accent="sky" compact />}
                rightContent={<FacadeWindows rows={3} accent="mixed" compact />}
                topContent={
                  <div className="flex h-full w-full items-center justify-center gap-1.5 p-2">
                    <div className="h-full flex-1 rounded-[2px] border border-sky-400/20 bg-[#0b1835]/80" />
                    <div className="h-full flex-1 rounded-[2px] border border-teal-400/20 bg-[#0b1835]/80" />
                  </div>
                }
              />

              {/* 6. Translucent Glass Reception Atrium Pavilion (+Y closest to viewer) */}
              <IsoPrism
                x={90}
                y={148}
                w={60}
                d={42}
                h={32}
                topClassName="border border-teal-300/50 bg-[linear-gradient(135deg,rgba(56,189,248,0.28)_0%,rgba(20,184,166,0.24)_100%)] shadow-[inset_0_1px_0_rgba(255,255,255,0.25)]"
                leftClassName="border border-sky-300/45 bg-[linear-gradient(180deg,rgba(56,189,248,0.24)_0%,rgba(20,184,166,0.16)_100%)]"
                rightClassName="border border-teal-300/45 bg-[linear-gradient(180deg,rgba(14,165,233,0.20)_0%,rgba(15,118,110,0.28)_100%)]"
                leftContent={
                  <div className="grid h-full w-full grid-cols-3 divide-x divide-sky-300/25">
                    <div />
                    <div />
                    <div />
                  </div>
                }
                rightContent={
                  <div className="relative flex h-full w-full items-end justify-center pb-1">
                    <div className="grid h-full w-full grid-cols-4 divide-x divide-teal-300/25">
                      <div />
                      <div />
                      <div />
                      <div />
                    </div>
                    {/* Illuminated Reception Entryway Arch */}
                    <div className="absolute bottom-0 h-4 w-7 rounded-t-[2px] border-x border-t border-teal-300/75 bg-[#07152e]/85">
                      <div className="mx-auto mt-1 h-[2px] w-4 rounded-full bg-teal-300/90" />
                    </div>
                  </div>
                }
                topContent={
                  <div className="flex h-full w-full items-center justify-center p-1.5">
                    <div className="h-full w-full rounded-[2px] border border-sky-200/25 bg-sky-300/10" />
                  </div>
                }
              />

              {/* 6b. Cantilevered 3D Entrance Canopy Overhang */}
              <IsoPrism
                x={98}
                y={190}
                w={44}
                d={8}
                h={3}
                zBase={17}
                topClassName="border border-teal-300/55 bg-[linear-gradient(135deg,#1d3d6e_0%,#11274a_100%)]"
                leftClassName="border border-sky-300/40 bg-[#142c54]"
                rightClassName="border border-teal-300/60 bg-[linear-gradient(90deg,#14b8a6_0%,#38bdf8_100%)]"
              />
            </div>
          </div>
        </div>
      </div>

      {/* Depth-Layered Floating Governance Labels (Non-metric architectural indicators) */}
      <div aria-hidden="true" className="pointer-events-none hidden xl:block">
        <div className="mc-iso-pill-parallax absolute -left-2 top-3">
          <div className="mc-float-slow flex items-center gap-2 rounded-lg border border-slate-700/70 bg-[#0D1833]/90 px-3 py-1.5 text-[11px] font-medium tracking-wide text-slate-200 shadow-lg backdrop-blur-xs">
            <span className="h-1.5 w-1.5 rounded-full bg-teal-400" />
            Hospital Operations
          </div>
        </div>

        <div className="mc-iso-pill-parallax-alt absolute -right-2 top-3">
          <div className="mc-float-slow-alt flex items-center gap-2 rounded-lg border border-slate-700/70 bg-[#0D1833]/90 px-3 py-1.5 text-[11px] font-medium tracking-wide text-slate-200 shadow-lg backdrop-blur-xs">
            <span className="h-1.5 w-1.5 rounded-full bg-sky-400" />
            Department Network
          </div>
        </div>

        <div className="mc-iso-pill-parallax-alt absolute bottom-2 left-0">
          <div className="mc-float-slow-alt flex items-center gap-2 rounded-lg border border-slate-700/70 bg-[#0D1833]/90 px-3 py-1.5 text-[11px] font-medium tracking-wide text-slate-200 shadow-lg backdrop-blur-xs">
            <span className="h-1.5 w-1.5 rounded-full bg-sky-400" />
            Clinical Administration
          </div>
        </div>

        <div className="mc-iso-pill-parallax absolute bottom-2 right-0">
          <div className="mc-float-slow flex items-center gap-2 rounded-lg border border-slate-700/70 bg-[#0D1833]/90 px-3 py-1.5 text-[11px] font-medium tracking-wide text-slate-200 shadow-lg backdrop-blur-xs">
            <span className="h-1.5 w-1.5 rounded-full bg-teal-400" />
            Secure Workforce Access
          </div>
        </div>
      </div>

      {/* Compact contextual legend on medium/large screens below xl */}
      <div
        aria-hidden="true"
        className="mt-3 flex flex-wrap items-center justify-center gap-2 xl:hidden"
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
