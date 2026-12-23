/** Animated ECG heartbeat waveform synchronized with the central MedicalHeart pulse. */
export function ECGAnimation() {
  const ecgPath =
    "M280 184 L358 184 L374 184 L384 166 L396 206 L410 144 L424 214 L436 174 L446 184 L522 184 L600 184";

  return (
    <g aria-hidden="true">
      {/* Subtle static baseline trace */}
      <path
        d={ecgPath}
        fill="none"
        stroke="#2DD4BF"
        strokeOpacity="0.22"
        strokeWidth="2.2"
        strokeLinecap="round"
        strokeLinejoin="round"
      />

      {/* Animated luminous ECG progression */}
      <path
        d={ecgPath}
        fill="none"
        stroke="url(#mc-scene-ecg-grad)"
        strokeWidth="3.2"
        strokeLinecap="round"
        strokeLinejoin="round"
        className="mc-ecg-flow"
      />
    </g>
  );
}
