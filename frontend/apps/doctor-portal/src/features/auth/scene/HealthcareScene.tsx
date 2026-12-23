import { AmbientBackground } from "./AmbientBackground";
import { DoctorCharacter } from "./DoctorCharacter";
import { ECGAnimation } from "./ECGAnimation";
import { HealthcareProfessional } from "./HealthcareProfessional";
import { MedicalHeart } from "./MedicalHeart";

/**
 * 3D-shaded layered SVG healthcare scene for the Doctor Portal left panel.
 * Uses unique `mc-scene-*` SVG IDs, responsive viewBox scaling, and GPU-composited CSS motion.
 */
export function HealthcareScene({ className = "h-72 w-full" }: { className?: string }) {
  return (
    <div className="mc-illustration-enter relative w-full">
      <svg
        xmlns="http://www.w3.org/2000/svg"
        viewBox="0 0 880 520"
        role="img"
        aria-labelledby="mc-scene-title mc-scene-desc"
        className={`block ${className}`}
      >
        <title id="mc-scene-title">MediConnect Clinical Care Environment</title>
        <desc id="mc-scene-desc">
          3D-shaded clinical illustration showing two healthcare professionals on an illuminated
          medical stage with a volumetric glowing teal heart and flowing ECG heartbeat line.
        </desc>

        <defs>
          {/* Stage & lighting gradients */}
          <radialGradient id="mc-scene-stage-top" cx="50%" cy="42%" r="54%">
            <stop offset="0%" stopColor="#16395E" />
            <stop offset="55%" stopColor="#0D223A" />
            <stop offset="100%" stopColor="#071322" />
          </radialGradient>
          <linearGradient id="mc-scene-stage-rim" x1="110" y1="440" x2="770" y2="440" gradientUnits="userSpaceOnUse">
            <stop offset="0%" stopColor="#0B192C" />
            <stop offset="25%" stopColor="#1E4976" />
            <stop offset="50%" stopColor="#2DD4BF" stopOpacity="0.65" />
            <stop offset="75%" stopColor="#1E4976" />
            <stop offset="100%" stopColor="#0B192C" />
          </linearGradient>
          <linearGradient id="mc-scene-beam-grad" x1="440" y1="435" x2="440" y2="120" gradientUnits="userSpaceOnUse">
            <stop offset="0%" stopColor="#2DD4BF" stopOpacity="0.28" />
            <stop offset="55%" stopColor="#38BDF8" stopOpacity="0.08" />
            <stop offset="100%" stopColor="#0B192C" stopOpacity="0" />
          </linearGradient>
          <linearGradient id="mc-scene-panel-grad" x1="0" y1="70" x2="0" y2="330" gradientUnits="userSpaceOnUse">
            <stop offset="0%" stopColor="#163659" stopOpacity="0.82" />
            <stop offset="100%" stopColor="#091A2E" stopOpacity="0.52" />
          </linearGradient>
          <radialGradient id="mc-scene-ambient-aura" cx="50%" cy="46%" r="50%">
            <stop offset="0%" stopColor="#2DD4BF" stopOpacity="0.26" />
            <stop offset="55%" stopColor="#2563EB" stopOpacity="0.10" />
            <stop offset="100%" stopColor="#0B192C" stopOpacity="0" />
          </radialGradient>

          {/* 3D Crystalline Heart gradients */}
          <radialGradient id="mc-scene-heart-aura" cx="50%" cy="50%" r="50%">
            <stop offset="0%" stopColor="#2DD4BF" stopOpacity="0.6" />
            <stop offset="55%" stopColor="#0D9488" stopOpacity="0.2" />
            <stop offset="100%" stopColor="#0D9488" stopOpacity="0" />
          </radialGradient>
          <radialGradient id="mc-scene-heart-3d" cx="34%" cy="30%" r="72%">
            <stop offset="0%" stopColor="#CCFBF1" />
            <stop offset="22%" stopColor="#5EEAD4" />
            <stop offset="55%" stopColor="#0D9488" />
            <stop offset="85%" stopColor="#0369A1" />
            <stop offset="100%" stopColor="#082F49" />
          </radialGradient>
          <linearGradient id="mc-scene-ecg-grad" x1="276" y1="186" x2="604" y2="186" gradientUnits="userSpaceOnUse">
            <stop offset="0%" stopColor="#38BDF8" stopOpacity="0.15" />
            <stop offset="50%" stopColor="#CCFBF1" stopOpacity="1" />
            <stop offset="100%" stopColor="#2DD4BF" stopOpacity="0.15" />
          </linearGradient>

          {/* 3D Character Skin, Hair & Fabric Shading */}
          <radialGradient id="mc-scene-skin-warm" cx="36%" cy="32%" r="68%">
            <stop offset="0%" stopColor="#F5C4B6" />
            <stop offset="55%" stopColor="#E19F8E" />
            <stop offset="100%" stopColor="#B87364" />
          </radialGradient>
          <radialGradient id="mc-scene-skin-light" cx="36%" cy="32%" r="68%">
            <stop offset="0%" stopColor="#FAD2C6" />
            <stop offset="55%" stopColor="#E8AA9B" />
            <stop offset="100%" stopColor="#C17C6E" />
          </radialGradient>
          <linearGradient id="mc-scene-hair-3d" x1="0" y1="0" x2="1" y2="1">
            <stop offset="0%" stopColor="#334155" />
            <stop offset="50%" stopColor="#1E293B" />
            <stop offset="100%" stopColor="#0F172A" />
          </linearGradient>
          <linearGradient id="mc-scene-coat-left-3d" x1="0" y1="0" x2="1" y2="0.4">
            <stop offset="0%" stopColor="#FFFFFF" />
            <stop offset="65%" stopColor="#E2E8F0" />
            <stop offset="100%" stopColor="#94A3B8" />
          </linearGradient>
          <linearGradient id="mc-scene-coat-right-3d" x1="0" y1="0" x2="1" y2="0.4">
            <stop offset="0%" stopColor="#CBD5E1" />
            <stop offset="35%" stopColor="#F1F5F9" />
            <stop offset="100%" stopColor="#FFFFFF" />
          </linearGradient>
          <linearGradient id="mc-scene-scrub-3d" x1="0" y1="0" x2="1" y2="1">
            <stop offset="0%" stopColor="#2DD4BF" />
            <stop offset="50%" stopColor="#0D9488" />
            <stop offset="100%" stopColor="#115E59" />
          </linearGradient>
          <linearGradient id="mc-scene-trouser-3d" x1="0" y1="0" x2="1" y2="0">
            <stop offset="0%" stopColor="#1E3A5F" />
            <stop offset="55%" stopColor="#132945" />
            <stop offset="100%" stopColor="#091526" />
          </linearGradient>
          <linearGradient id="mc-scene-hijab-3d" x1="0" y1="0" x2="1" y2="1">
            <stop offset="0%" stopColor="#475569" />
            <stop offset="55%" stopColor="#1E293B" />
            <stop offset="100%" stopColor="#0F172A" />
          </linearGradient>

          {/* Soft 3D drop shadow filter */}
          <filter id="mc-scene-soft-glow" x="-25%" y="-25%" width="150%" height="150%">
            <feGaussianBlur stdDeviation="6" result="blur" />
            <feMerge>
              <feMergeNode in="blur" />
              <feMergeNode in="SourceGraphic" />
            </feMerge>
          </filter>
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
