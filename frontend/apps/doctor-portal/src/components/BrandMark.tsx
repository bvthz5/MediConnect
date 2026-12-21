export interface BrandMarkProps {
  className?: string;
}

/** MediConnect shield-and-cross mark aligned with the enterprise portal identity. */
export function BrandMark({ className = "h-10 w-10" }: BrandMarkProps) {
  return (
    <div
      aria-hidden="true"
      className={`flex shrink-0 items-center justify-center rounded-xl border border-teal-400/30 bg-[#10243A] shadow-[inset_0_1px_0_rgba(255,255,255,0.12)] ${className}`}
    >
      <svg className="h-[55%] w-[55%]" viewBox="0 0 24 24" fill="none">
        <path
          d="M12 2.5L4.5 5.8V11.4C4.5 16.3 7.7 20.6 12 22C16.3 20.6 19.5 16.3 19.5 11.4V5.8L12 2.5Z"
          stroke="#2DD4BF"
          strokeWidth="1.6"
          strokeLinejoin="round"
        />
        <path d="M12 8V15M8.5 11.5H15.5" stroke="#F8FAFC" strokeWidth="1.9" strokeLinecap="round" />
      </svg>
    </div>
  );
}
