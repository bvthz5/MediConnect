import { Link } from "react-router-dom";

export interface BrandMarkProps {
  to?: string;
  subtitle?: string;
  inverted?: boolean;
  compact?: boolean;
}

export function BrandMark({
  to = "/",
  subtitle = "Patient Portal",
  inverted = false,
  compact = false,
}: BrandMarkProps) {
  const content = (
    <span className="inline-flex items-center gap-2.5">
      <span
        aria-hidden="true"
        className={`flex shrink-0 items-center justify-center rounded-xl transition-colors ${
          compact ? "h-9 w-9" : "h-10 w-10"
        } ${
          inverted
            ? "bg-white/15 text-white ring-1 ring-white/25"
            : "bg-[#087F75] text-white shadow-xs"
        }`}
      >
        <svg
          className={compact ? "h-5 w-5" : "h-5 w-5"}
          viewBox="0 0 24 24"
          fill="none"
          stroke="currentColor"
          strokeWidth="2.2"
          strokeLinecap="round"
          strokeLinejoin="round"
        >
          <path d="M12 6v12M6 12h12" />
        </svg>
      </span>
      <span className="flex flex-col leading-tight">
        <span
          className={`font-bold tracking-tight ${compact ? "text-[15px]" : "text-base"} ${
            inverted ? "text-white" : "text-[#12304A]"
          }`}
        >
          MediConnect
        </span>
        {subtitle && (
          <span
            className={`text-[11px] font-medium ${
              inverted ? "text-teal-100/90" : "text-[#5F7180]"
            }`}
          >
            {subtitle}
          </span>
        )}
      </span>
    </span>
  );

  return (
    <Link
      to={to}
      className="inline-flex items-center rounded-lg focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#087F75]"
    >
      {content}
    </Link>
  );
}
