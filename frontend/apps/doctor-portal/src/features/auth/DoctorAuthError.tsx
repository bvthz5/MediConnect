export interface DoctorAuthErrorProps {
  title?: string;
  message: string;
  onDismiss?: () => void;
}

/** Accessible inline alert for Doctor authentication and authorization failures. */
export function DoctorAuthError({ title, message, onDismiss }: DoctorAuthErrorProps) {
  return (
    <div
      role="alert"
      aria-live="assertive"
      className="mc-error-enter mt-5 flex items-start gap-3 rounded-xl border border-rose-200/90 bg-rose-50/90 px-4 py-3 text-[13px] leading-snug text-rose-900"
    >
      <svg
        className="mt-0.5 h-4 w-4 shrink-0 text-rose-600"
        viewBox="0 0 24 24"
        fill="none"
        stroke="currentColor"
        strokeWidth="2"
        aria-hidden="true"
      >
        <circle cx="12" cy="12" r="10" />
        <path strokeLinecap="round" d="M12 8v4m0 4h.01" />
      </svg>
      <div className="min-w-0 flex-1">
        {title && <p className="font-semibold text-rose-950">{title}</p>}
        <p className={title ? "mt-0.5 text-rose-800" : "text-rose-800"}>{message}</p>
      </div>
      {onDismiss && (
        <button
          type="button"
          onClick={onDismiss}
          aria-label="Dismiss authentication error"
          className="shrink-0 rounded-md p-1 text-rose-500 transition hover:bg-rose-100 hover:text-rose-800 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-rose-500"
        >
          <svg className="h-3.5 w-3.5" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
            <path strokeLinecap="round" d="M18 6 6 18M6 6l12 12" />
          </svg>
        </button>
      )}
    </div>
  );
}
