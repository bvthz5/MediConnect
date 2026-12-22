import { useEffect, useId, useState, type FormEvent } from "react";
import type { DoctorAuthStatus } from "../../auth/useDoctorAuth";
import { DoctorAuthError } from "./DoctorAuthError";

const REMEMBERED_EMAIL_KEY = "mediconnect.doctor.login_hint";
const ENTRA_SSPR_URL = "https://passwordreset.microsoftonline.com/";

function MicrosoftLogo() {
  return (
    <svg className="h-[18px] w-[18px] shrink-0" viewBox="0 0 21 21" aria-hidden="true">
      <rect x="1" y="1" width="9" height="9" fill="#F25022" />
      <rect x="11" y="1" width="9" height="9" fill="#7FBA00" />
      <rect x="1" y="11" width="9" height="9" fill="#00A4EF" />
      <rect x="11" y="11" width="9" height="9" fill="#FFB900" />
    </svg>
  );
}

function SpinnerIcon() {
  return (
    <svg
      className="h-4 w-4 shrink-0 animate-spin text-teal-300"
      viewBox="0 0 24 24"
      fill="none"
      aria-hidden="true"
    >
      <circle className="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="3" />
      <path
        className="opacity-90"
        fill="currentColor"
        d="M4 12a8 8 0 0 1 8-8V1a11 11 0 0 0-11 11h3z"
      />
    </svg>
  );
}

function getErrorTitle(status: DoctorAuthStatus): string | undefined {
  switch (status) {
    case "not_provisioned":
      return "Doctor Account Pending Activation";
    case "inactive_account":
      return "Doctor Account Deactivated or Pending";
    case "mfa_required":
      return "Multi-Factor Authentication (MFA) Required";
    case "forbidden_role":
      return "Doctor Role Required";
    case "service_unavailable":
      return "Authentication Service Unavailable";
    default:
      return undefined;
  }
}

export interface DoctorLoginFormProps {
  status: DoctorAuthStatus;
  errorMessage: string | null;
  isSigningIn: boolean;
  onSignIn: (loginHint?: string) => Promise<void>;
  onSignOut: () => Promise<void>;
  onRetryVerification?: () => void;
}

/** Premium clinical authentication card backed by Microsoft Entra ID + FastAPI RBAC/MFA. */
export function DoctorLoginForm({
  status,
  errorMessage,
  isSigningIn,
  onSignIn,
  onSignOut,
  onRetryVerification,
}: DoctorLoginFormProps) {
  const emailInputId = useId();
  const emailHelpId = useId();
  const [email, setEmail] = useState<string>(() => {
    try {
      return window.localStorage.getItem(REMEMBERED_EMAIL_KEY) ?? "";
    } catch {
      return "";
    }
  });
  const [rememberEmail, setRememberEmail] = useState<boolean>(() => {
    try {
      return Boolean(window.localStorage.getItem(REMEMBERED_EMAIL_KEY));
    } catch {
      return false;
    }
  });
  const [validationError, setValidationError] = useState<string | null>(null);
  const [dismissedError, setDismissedError] = useState<string | null>(null);
  const [showForgotHelp, setShowForgotHelp] = useState(false);

  const isBusy = status === "loading" || isSigningIn;

  useEffect(() => {
    if (!errorMessage) {
      setDismissedError(null);
    }
  }, [errorMessage]);

  const activeError =
    validationError ?? (errorMessage && errorMessage !== dismissedError ? errorMessage : null);

  useEffect(() => {
    if (!activeError) {
      return;
    }
    const handleKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        setValidationError(null);
        if (errorMessage) {
          setDismissedError(errorMessage);
        }
      }
    };
    window.addEventListener("keydown", handleKeyDown);
    return () => window.removeEventListener("keydown", handleKeyDown);
  }, [activeError, errorMessage]);

  const showSwitchAccount =
    status === "not_provisioned" ||
    status === "forbidden_role" ||
    status === "mfa_required" ||
    status === "inactive_account";

  const showRetry = status === "service_unavailable" || status === "error";

  const handleSubmit = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    setValidationError(null);
    setDismissedError(null);

    const trimmed = email.trim();
    if (trimmed && !/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(trimmed)) {
      setValidationError("Enter a valid hospital email address, or leave blank to choose an account.");
      return;
    }

    try {
      if (rememberEmail && trimmed) {
        window.localStorage.setItem(REMEMBERED_EMAIL_KEY, trimmed);
      } else {
        window.localStorage.removeItem(REMEMBERED_EMAIL_KEY);
      }
    } catch {
      // Ignore storage failures in restricted browser contexts.
    }

    void onSignIn(trimmed || undefined);
  };

  return (
    <section
      aria-labelledby="doctor-login-heading"
      className="mc-reveal-up mc-reveal-delay-1 relative z-10 w-full max-w-[440px] rounded-[20px] border border-slate-200/90 bg-white p-6 shadow-[0_22px_50px_-18px_rgba(16,36,58,0.12),0_4px_14px_-2px_rgba(16,36,58,0.05)] sm:p-9"
    >
      {/* Top Eyebrow */}
      <div className="flex items-center justify-center gap-2 text-[11px] font-semibold uppercase tracking-[0.14em] text-[#0D9488]">
        <span className="h-1.5 w-1.5 rounded-full bg-[#0D9488]" aria-hidden="true" />
        <span>MEDICONNECT / DOCTOR PORTAL</span>
      </div>

      {/* Heading & Supporting Copy */}
      <h1
        id="doctor-login-heading"
        className="mt-3 text-balance text-center text-[22px] font-semibold leading-tight tracking-[-0.015em] text-[#172B4D] sm:text-2xl"
      >
        Welcome Back, Doctor
      </h1>
      <p className="mx-auto mt-2 max-w-[320px] text-pretty text-center text-sm leading-relaxed text-[#64748B]">
        Sign in to access your clinical workspace.
      </p>

      <form onSubmit={handleSubmit} noValidate className="mt-6 space-y-4">
        {/* Workforce Email Hint Field */}
        <div>
          <label
            htmlFor={emailInputId}
            className="block text-xs font-semibold uppercase tracking-[0.06em] text-[#172B4D]"
          >
            Workforce Email Address
          </label>
          <div className="relative mt-1.5">
            <span
              aria-hidden="true"
              className="pointer-events-none absolute inset-y-0 left-3.5 flex items-center text-slate-400"
            >
              <svg
                className="h-4 w-4"
                viewBox="0 0 24 24"
                fill="none"
                stroke="currentColor"
                strokeWidth="1.8"
              >
                <rect x="2" y="4" width="20" height="16" rx="2" />
                <path d="m22 7-8.97 5.7a1.94 1.94 0 0 1-2.06 0L2 7" />
              </svg>
            </span>
            <input
              id={emailInputId}
              type="email"
              autoComplete="username"
              inputMode="email"
              disabled={isBusy}
              value={email}
              onChange={(e) => {
                setEmail(e.target.value);
                if (validationError) {
                  setValidationError(null);
                }
              }}
              aria-describedby={emailHelpId}
              placeholder="doctor@hospital.org (optional)"
              className="h-11 w-full rounded-xl border border-slate-200 bg-[#F5F8FC]/60 pl-10 pr-3.5 text-sm text-[#172B4D] placeholder:text-slate-400 transition-all duration-200 focus:border-[#2563EB] focus:bg-white focus:outline-none focus:ring-3 focus:ring-[#2563EB]/15 disabled:cursor-not-allowed disabled:opacity-60"
            />
          </div>
          <p id={emailHelpId} className="mt-1.5 text-[11px] text-[#64748B]">
            Passwords are verified directly by Microsoft Entra ID with mandatory MFA.
          </p>
        </div>

        {/* Remember Email & Forgot Password Row */}
        <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
          <label className="inline-flex cursor-pointer items-center gap-2 text-[#64748B] select-none">
            <input
              type="checkbox"
              checked={rememberEmail}
              disabled={isBusy}
              onChange={(e) => setRememberEmail(e.target.checked)}
              className="h-4 w-4 rounded border-slate-300 text-[#2563EB] focus:ring-2 focus:ring-[#2563EB]/30"
            />
            <span>Remember my email</span>
          </label>

          <button
            type="button"
            onClick={() => setShowForgotHelp((prev) => !prev)}
            aria-expanded={showForgotHelp}
            className="cursor-pointer font-medium text-[#2563EB] transition hover:text-[#1D4ED8] hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#2563EB] focus-visible:ring-offset-2 rounded"
          >
            Forgot password?
          </button>
        </div>

        {showForgotHelp && (
          <div className="mc-error-enter rounded-xl border border-blue-200/80 bg-[#F5F8FC] px-3.5 py-2.5 text-xs leading-relaxed text-[#172B4D]">
            <p>
              MediConnect uses Microsoft Entra ID and stores no local passwords. Reset your
              workforce password via{" "}
              <a
                href={ENTRA_SSPR_URL}
                target="_blank"
                rel="noopener noreferrer"
                className="font-semibold text-[#2563EB] underline hover:text-[#1D4ED8]"
              >
                Microsoft Account Recovery
              </a>{" "}
              or contact your Hospital IT Administrator.
            </p>
          </div>
        )}

        {/* Accessible Error Banner */}
        {activeError && (
          <DoctorAuthError
            title={validationError ? "Invalid Email Address" : getErrorTitle(status)}
            message={activeError}
            onDismiss={() => {
              setValidationError(null);
              if (errorMessage) {
                setDismissedError(errorMessage);
              }
            }}
          />
        )}

        {/* Primary Sign-In Button */}
        <div className="pt-1 space-y-2.5">
          <button
            type="submit"
            disabled={isBusy}
            aria-busy={isBusy}
            className="group flex h-12 w-full cursor-pointer items-center justify-center gap-3 rounded-xl bg-[#10243A] px-5 text-sm font-semibold text-white shadow-[0_8px_20px_-6px_rgba(16,36,58,0.45)] transition-all duration-200 hover:-translate-y-0.5 hover:bg-[#173352] hover:shadow-[0_14px_26px_-8px_rgba(37,99,235,0.35)] active:translate-y-0 active:scale-[0.99] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#2563EB] focus-visible:ring-offset-2 disabled:pointer-events-none disabled:cursor-not-allowed disabled:opacity-65"
          >
            {isBusy ? <SpinnerIcon /> : <MicrosoftLogo />}
            <span>
              {isBusy ? "Connecting to Microsoft Entra ID..." : "Sign In to Your Workspace"}
            </span>
          </button>

          {showRetry && onRetryVerification && (
            <button
              type="button"
              onClick={onRetryVerification}
              className="flex h-10 w-full cursor-pointer items-center justify-center rounded-xl border border-[#2563EB]/30 bg-blue-50/70 px-4 text-xs font-semibold text-[#2563EB] transition hover:bg-blue-50 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#2563EB] focus-visible:ring-offset-2"
            >
              Retry Verification
            </button>
          )}

          {showSwitchAccount && (
            <button
              type="button"
              onClick={() => void onSignOut()}
              className="flex h-10 w-full cursor-pointer items-center justify-center rounded-xl border border-slate-300 bg-white px-4 text-xs font-semibold text-[#172B4D] transition hover:bg-slate-50 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#10243A] focus-visible:ring-offset-2"
            >
              Sign Out &amp; Switch Account
            </button>
          )}
        </div>
      </form>

      {/* Security Summary & Indicator */}
      <div className="mt-6 rounded-xl border border-slate-200/80 bg-[#F5F8FC]/80 px-4 py-3 text-xs text-[#64748B]">
        <div className="flex items-center justify-between gap-2">
          <span className="font-medium text-[#172B4D]">Microsoft Entra ID SSO</span>
          <span className="inline-flex items-center gap-1 font-semibold text-[#0D9488]">
            <svg
              className="h-3.5 w-3.5"
              viewBox="0 0 24 24"
              fill="none"
              stroke="currentColor"
              strokeWidth="2"
              aria-hidden="true"
            >
              <path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z" />
              <path d="m9 12 2 2 4-4" />
            </svg>
            MFA Required
          </span>
        </div>
        <p className="mt-1 text-[11px] leading-relaxed text-[#64748B]">
          Doctor role, active account status, and hospital affiliation are verified server-side.
        </p>
      </div>
    </section>
  );
}
