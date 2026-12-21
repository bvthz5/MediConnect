import { BrandMark } from "../../components/BrandMark";

export interface DoctorLoginLoadingProps {
  title?: string;
  description?: string;
}

/** Refined full-viewport verification screen while MSAL & FastAPI validate the Doctor session. */
export function DoctorLoginLoading({
  title = "Verifying Clinical Session",
  description = "Validating Microsoft Entra ID credentials, MFA assurance, and active hospital affiliation.",
}: DoctorLoginLoadingProps) {
  return (
    <div
      role="status"
      aria-live="polite"
      className="flex min-h-screen w-full items-center justify-center bg-[#F5F8FC] px-4 py-10"
    >
      <div className="mc-reveal-up w-full max-w-[420px] rounded-[20px] border border-slate-200/90 bg-white p-8 text-center shadow-[0_22px_50px_-18px_rgba(16,36,58,0.12)]">
        <div className="mx-auto flex w-fit items-center justify-center">
          <BrandMark className="h-12 w-12" />
        </div>

        <div className="mt-6 flex items-center justify-center gap-2.5">
          <svg
            className="h-5 w-5 animate-spin text-[#2563EB]"
            viewBox="0 0 24 24"
            fill="none"
            aria-hidden="true"
          >
            <circle
              className="opacity-20"
              cx="12"
              cy="12"
              r="10"
              stroke="currentColor"
              strokeWidth="3"
            />
            <path
              className="opacity-90"
              fill="currentColor"
              d="M4 12a8 8 0 0 1 8-8V1a11 11 0 0 0-11 11h3z"
            />
          </svg>
          <h1 className="text-lg font-semibold tracking-tight text-[#172B4D]">{title}</h1>
        </div>

        <p className="mt-2.5 text-sm leading-relaxed text-[#64748B]">{description}</p>

        <div className="mt-6 flex items-center justify-center gap-2 text-xs font-medium text-[#0D9488]">
          <span className="h-2 w-2 animate-pulse rounded-full bg-[#0D9488]" aria-hidden="true" />
          <span>Encrypted Entra ID &amp; MFA Verification</span>
        </div>
      </div>
    </div>
  );
}
