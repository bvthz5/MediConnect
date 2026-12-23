/** Animated luminous ECG heartbeat waveform synchronized with the central 3D MedicalHeart pulse. */
export function ECGAnimation() {
  const ecgPath =
    "M276 186 L356 186 L372 186 L383 166 L396 208 L410 142 L424 216 L436 174 L447 186 L524 186 L604 186";

  return (
    <g aria-hidden="true">
      {/* Soft baseline trace */}
      <path
        d={ecgPath}
        fill="none"
        stroke="#2DD4BF"
        strokeOpacity="0.24"
        strokeWidth="2.2"
        strokeLinecap="round"
        strokeLinejoin="round"
      />

      {/* Animated luminous ECG progression with soft glow */}
      <path
        d={ecgPath}
        fill="none"
        stroke="url(#mc-scene-ecg-grad)"
        strokeWidth="3.4"
        strokeLinecap="round"
        strokeLinejoin="round"
        filter="url(#mc-scene-soft-glow)"
        className="mc-ecg-flow"
      />
    </g>
  );
}
