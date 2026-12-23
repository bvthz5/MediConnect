import { AmbientBackground } from "./AmbientBackground";
import { DoctorCharacter } from "./DoctorCharacter";
import { ECGAnimation } from "./ECGAnimation";
import { HealthcareProfessional } from "./HealthcareProfessional";
import { MedicalHeart } from "./MedicalHeart";

/**
 * 2.5D / 3D-inspired layered SVG healthcare scene for the Doctor Portal left panel.
 * Uses unique `mc-scene-*` SVG IDs, responsive viewBox scaling, and GPU-composited CSS motion.
 */
export function HealthcareScene({ className = "h-64 w-full" }: { className?: string }) {
  return (
    <div className="mc-illustration-enter relative w-full overflow-hidden rounded-2xl border border-white/10 bg-gradient-to-b from-[#0D2137]/80 via-[#081626]/95 to-[#06101D] p-2 shadow-[inset_0_1px_0_rgba(255,255,255,0.08),0_28px_64px_-24px_rgba(13,148,136,0.42)]">
      <svg
        xmlns="http://www.w3.org/2000/svg"
        viewBox="0 0 880 540"
        role="img"
        aria-labelledby="mc-scene-title mc-scene-desc"
        className={`block ${className}`}
      >
        <title id="mc-scene-title">MediConnect Clinical Care Environment</title>
        <desc id="mc-scene-desc">
          Layered clinical illustration showing two healthcare professionals, a glowing teal medical
          heart, and a flowing ECG heartbeat line inside a modern digital care workspace.
        </desc>

        <defs>
          <linearGradient id="mc-scene-floor-grad" x1="0" y1="430" x2="0" y2="540" gradientUnits="userSpaceOnUse">
            <stop offset="0%" stopColor="#0D253F" stopOpacity="0.85" />
            <stop offset="100%" stopColor="#050E1A" stopOpacity="0.95" />
          </linearGradient>
          <linearGradient id="mc-scene-panel-grad" x1="0" y1="90" x2="0" y2="350" gradientUnits="userSpaceOnUse">
            <stop offset="0%" stopColor="#132D4B" stopOpacity="0.72" />
            <stop offset="100%" stopColor="#09192C" stopOpacity="0.45" />
          </linearGradient>
          <radialGradient id="mc-scene-ambient-aura" cx="50%" cy="50%" r="50%">
            <stop offset="0%" stopColor="#2DD4BF" stopOpacity="0.22" />
            <stop offset="55%" stopColor="#2563EB" stopOpacity="0.09" />
            <stop offset="100%" stopColor="#0B192C" stopOpacity="0" />
          </radialGradient>
          <radialGradient id="mc-scene-heart-aura" cx="50%" cy="50%" r="50%">
            <stop offset="0%" stopColor="#2DD4BF" stopOpacity="0.52" />
            <stop offset="60%" stopColor="#0D9488" stopOpacity="0.16" />
            <stop offset="100%" stopColor="#0D9488" stopOpacity="0" />
          </radialGradient>
          <linearGradient id="mc-scene-heart-grad" x1="362" y1="108" x2="518" y2="258" gradientUnits="userSpaceOnUse">
            <stop offset="0%" stopColor="#5EEAD4" />
            <stop offset="48%" stopColor="#0D9488" />
            <stop offset="100%" stopColor="#0284C7" />
          </linearGradient>
          <linearGradient id="mc-scene-ecg-grad" x1="280" y1="184" x2="600" y2="184" gradientUnits="userSpaceOnUse">
            <stop offset="0%" stopColor="#38BDF8" stopOpacity="0.2" />
            <stop offset="50%" stopColor="#5EEAD4" stopOpacity="1" />
            <stop offset="100%" stopColor="#2DD4BF" stopOpacity="0.2" />
          </linearGradient>
          <linearGradient id="mc-scene-coat-grad" x1="0" y1="0" x2="1" y2="1">
            <stop offset="0%" stopColor="#FFFFFF" />
            <stop offset="100%" stopColor="#E2E8F0" />
          </linearGradient>
          <linearGradient id="mc-scene-coat-shadow-grad" x1="0" y1="0" x2="1" y2="1">
            <stop offset="0%" stopColor="#F1F5F9" />
            <stop offset="100%" stopColor="#CBD5E1" />
          </linearGradient>
          <linearGradient id="mc-scene-scrub-grad" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stopColor="#14B8A6" />
            <stop offset="100%" stopColor="#0F766E" />
          </linearGradient>
        </defs>

        <AmbientBackground />
        <MedicalHeart />
        <ECGAnimation />
        <DoctorCharacter />
        <HealthcareProfessional />
      </svg>
    </div>
  );
}
