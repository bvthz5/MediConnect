import type { DoctorAuthStatus } from "../../auth/useDoctorAuth";

export interface DoctorAuthErrorProps {
  status?: DoctorAuthStatus;
  title?: string;
  message: string;
  onRetry?: () => void;
  onSignOut?: () => void;
  onDismiss?: () => void;
}

function getStatusBadge(status?: DoctorAuthStatus): string {
  switch (status) {
    case "not_provisioned":
      return "Pending Activation";
    case "suspended_account":
      return "Account Suspended";
    case "inactive_account":
      return "Account Inactive";
    case "mfa_required":
      return "MFA Required";
    case "forbidden_role":
      return "Access Restricted";
    case "service_unavailable":
      return "Service Unavailable";
    default:
      return "Authentication Error";
  }
}

/** Accessible inline status/error banner for Doctor Portal authentication & lifecycle states. */
export function DoctorAuthError({
  status,
  title,
  message,
  onRetry,
  onSignOut,
  onDismiss,
}: DoctorAuthErrorProps) {
  const isWarning = status === "not_provisioned" || status === "mfa_required";

  return (
    <div
      role="alert"
      aria-live="assertive"
      className={`rounded-xl border p-3.5 text-left shadow-xs ${
        isWarning
          ? "border-amber-200 bg-amber-50/90 text-amber-950"
          : "border-rose-200 bg-rose-50/90 text-rose-950"
      }`}
    >
      <div className="flex items-start justify-between gap-2">
        <div className="min-w-0">
          <span
            className={`inline-block rounded-full px-2 py-0.5 text-[10px] font-semibold uppercase tracking-wider ${
              isWarning ? "bg-amber-200/70 text-amber-900" : "bg-rose-200/70 text-rose-900"
            }`}
          >
            {getStatusBadge(status)}
          </span>
          {title ? <p className="mt-1.5 text-xs font-semibold">{title}</p> : null}
          <p className="mt-1 text-xs leading-relaxed opacity-90">{message}</p>
        </div>
        {onDismiss ? (
          <button
            type="button"
            onClick={onDismiss}
            aria-label="Dismiss error message"
            className="shrink-0 rounded-md p-1 text-xs opacity-60 transition hover:bg-black/5 hover:opacity-100 focus:outline-none focus:ring-2 focus:ring-teal-500"
          >
            ✕
          </button>
        ) : null}
      </div>

      {(onRetry || onSignOut) && (
        <div className="mt-3 flex flex-wrap gap-2">
          {onRetry ? (
            <button
              type="button"
              onClick={onRetry}
              className="rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-xs font-medium text-slate-700 transition hover:bg-slate-50 focus:outline-none focus:ring-2 focus:ring-teal-500"
            >
              Retry Verification
            </button>
          ) : null}
          {onSignOut ? (
            <button
              type="button"
              onClick={onSignOut}
              className="rounded-lg border border-rose-300 bg-white px-2.5 py-1.5 text-xs font-medium text-rose-800 transition hover:bg-rose-50 focus:outline-none focus:ring-2 focus:ring-rose-500"
            >
              Sign Out &amp; Switch Account
            </button>
          ) : null}
        </div>
      )}
    </div>
  );
}
