import { useEffect, useId, useState, type FormEvent } from "react";
import { Link } from "react-router-dom";
import type { DoctorAuthStatus } from "../../auth/useDoctorAuth";
import { DoctorAuthError } from "./DoctorAuthError";

const REMEMBERED_EMAIL_KEY = "mediconnect.doctor.login_hint";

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

function GoogleLogo() {
  return (
    <svg className="h-[18px] w-[18px] shrink-0" viewBox="0 0 24 24" aria-hidden="true">
      <path
        fill="#4285F4"
        d="M23.745 12.27c0-.7-.06-1.4-.19-2.07H12v4.51h6.6c-.29 1.52-1.14 2.82-2.4 3.68v3.05h3.88c2.27-2.09 3.665-5.17 3.665-9.17Z"
      />
      <path
        fill="#34A853"
        d="M12 24c3.24 0 5.95-1.08 7.93-2.91l-3.88-3.05c-1.08.72-2.45 1.16-4.05 1.16-3.12 0-5.77-2.11-6.72-4.96H1.29v3.14C3.26 21.3 7.31 24 12 24Z"
      />
      <path
        fill="#FBBC05"
        d="M5.28 14.24c-.24-.72-.38-1.49-.38-2.24s.14-1.52.38-2.24V6.62H1.29C.47 8.24 0 10.06 0 12s.47 3.76 1.29 5.38l3.99-3.14Z"
      />
      <path
        fill="#EA4335"
        d="M12 4.75c1.77 0 3.35.61 4.6 1.8l3.42-3.42C17.95 1.19 15.24 0 12 0 7.31 0 3.26 2.7 1.29 6.62l3.99 3.14c.95-2.85 3.6-4.96 6.72-4.96Z"
      />
    </svg>
  );
}

function EyeIcon({ visible }: { visible: boolean }) {
  if (visible) {
    return (
      <svg
        className="h-4 w-4"
        viewBox="0 0 24 24"
        fill="none"
        stroke="currentColor"
        strokeWidth="2"
        aria-hidden="true"
      >
        <path d="M17.94 17.94A10.07 10.07 0 0 1 12 20c-7 0-11-8-11-8a18.45 18.45 0 0 1 5.06-5.94M9.9 4.24A9.12 9.12 0 0 1 12 4c7 0 11 8 11 8a18.5 18.5 0 0 1-2.16 3.19m-6.72-1.07a3 3 0 1 1-4.24-4.24" />
        <line x1="1" y1="1" x2="23" y2="23" />
      </svg>
    );
  }
  return (
    <svg
      className="h-4 w-4"
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="2"
      aria-hidden="true"
    >
      <path d="M1 12s4-8 11-8 11 8 11 8-4 8-11 8-11-8-11-8z" />
      <circle cx="12" cy="12" r="3" />
    </svg>
  );
}

function SpinnerIcon() {
  return (
    <svg
      className="h-4 w-4 shrink-0 animate-spin text-teal-200"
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
    case "suspended_account":
      return "Doctor Account Suspended";
    case "inactive_account":
      return "Doctor Account Deactivated or Inactive";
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
  infoBanner?: string | null;
  googleEnabled?: boolean;
  onSignInWithPassword: (email: string, password: string) => Promise<void>;
  onSignInWithGoogle?: () => Promise<void>;
  onSignInWithEntra: (loginHint?: string) => Promise<void>;
  onSignOut: () => Promise<void>;
  onRetryVerification?: () => void;
}

/** Premium clinical authentication card supporting MediConnect Email/Password + Google + Entra ID. */
export function DoctorLoginForm({
  status,
  errorMessage,
  isSigningIn,
  infoBanner,
  googleEnabled = false,
  onSignInWithPassword,
  onSignInWithGoogle,
  onSignInWithEntra,
  onSignOut,
  onRetryVerification,
}: DoctorLoginFormProps) {
  const emailInputId = useId();
  const passwordInputId = useId();
  const [email, setEmail] = useState<string>(() => {
    try {
      return window.localStorage.getItem(REMEMBERED_EMAIL_KEY) ?? "";
    } catch {
      return "";
    }
  });
  const [password, setPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [rememberEmail, setRememberEmail] = useState<boolean>(() => {
    try {
      return Boolean(window.localStorage.getItem(REMEMBERED_EMAIL_KEY));
    } catch {
      return false;
    }
  });
  const [validationError, setValidationError] = useState<string | null>(null);
  const [dismissedError, setDismissedError] = useState<string | null>(null);

  const isBusy = status === "loading" || isSigningIn;

  useEffect(() => {
    if (!errorMessage) {
      setDismissedError(null);
    }
  }, [errorMessage]);

  const activeError =
    validationError ??
    (errorMessage && errorMessage !== dismissedError ? errorMessage : null);

  const persistRememberedEmail = (trimmedEmail: string) => {
    try {
      if (rememberEmail && trimmedEmail) {
        window.localStorage.setItem(REMEMBERED_EMAIL_KEY, trimmedEmail);
      } else {
        window.localStorage.removeItem(REMEMBERED_EMAIL_KEY);
      }
    } catch {
      // Ignore storage failures
    }
  };

  const handlePasswordSubmit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (isBusy) return;

    const trimmedEmail = email.trim().toLowerCase();
    if (!trimmedEmail || !trimmedEmail.includes("@")) {
      setValidationError("Enter a valid clinical email address.");
      return;
    }
    if (!password) {
      setValidationError("Enter your MediConnect password.");
      return;
    }

    setValidationError(null);
    setDismissedError(null);
    persistRememberedEmail(trimmedEmail);
    await onSignInWithPassword(trimmedEmail, password);
  };

  const handleEntraSignIn = async () => {
    if (isBusy) return;
    const trimmedEmail = email.trim();
    if (trimmedEmail && !trimmedEmail.includes("@")) {
      setValidationError("Enter a valid work email address or leave blank to choose in Entra.");
      return;
    }
    setValidationError(null);
    setDismissedError(null);
    persistRememberedEmail(trimmedEmail);
    await onSignInWithEntra(trimmedEmail || undefined);
  };

  return (
    <section
      aria-labelledby="doctor-login-heading"
      className="mc-card-enter w-full max-w-[430px] rounded-2xl border border-slate-200/90 bg-white p-6 shadow-[0_20px_50px_-24px_rgba(11,29,51,0.18)] sm:p-8"
    >
      <h1
        id="doctor-login-heading"
        className="text-2xl font-bold tracking-tight text-[#0B1D33]"
      >
        Welcome Back, Doctor
      </h1>
      <p className="mt-1.5 text-sm leading-relaxed text-slate-600">
        Sign in to access your clinical workspace.
      </p>

      {infoBanner ? (
        <div
          role="status"
          className="mt-4 rounded-xl border border-teal-200 bg-teal-50/90 px-3.5 py-2.5 text-xs font-medium text-teal-900"
        >
          {infoBanner}
        </div>
      ) : null}

      {activeError ? (
        <div className="mt-4">
          <DoctorAuthError
            status={validationError ? "error" : status}
            title={validationError ? "Invalid Input" : getErrorTitle(status)}
            message={activeError}
            onRetry={
              !validationError && status === "service_unavailable"
                ? onRetryVerification
                : undefined
            }
            onSignOut={
              !validationError &&
              (status === "mfa_required" ||
                status === "forbidden_role" ||
                status === "inactive_account" ||
                status === "suspended_account" ||
                status === "not_provisioned")
                ? () => void onSignOut()
                : undefined
            }
            onDismiss={() => {
              setValidationError(null);
              if (errorMessage) {
                setDismissedError(errorMessage);
              }
            }}
          />
        </div>
      ) : null}

      <form onSubmit={(e) => void handlePasswordSubmit(e)} noValidate className="mt-6 space-y-4">
        <div>
          <label
            htmlFor={emailInputId}
            className="block text-xs font-semibold uppercase tracking-wider text-slate-700"
          >
            Clinical Email
          </label>
          <input
            id={emailInputId}
            name="email"
            type="email"
            autoComplete="email"
            placeholder="doctor@hospital.org"
            value={email}
            onChange={(e) => {
              setEmail(e.target.value);
              if (validationError) setValidationError(null);
            }}
            disabled={isBusy}
            className="mt-1.5 block h-11 w-full rounded-xl border border-slate-300 bg-white px-3.5 text-sm text-slate-900 placeholder:text-slate-400 transition-all duration-200 focus:border-teal-600 focus:outline-none focus:ring-2 focus:ring-teal-500/25 disabled:bg-slate-50 disabled:text-slate-500"
          />
        </div>

        <div>
          <div className="flex items-center justify-between">
            <label
              htmlFor={passwordInputId}
              className="block text-xs font-semibold uppercase tracking-wider text-slate-700"
            >
              Password
            </label>
            <Link
              to="/auth/forgot-password"
              className="text-xs font-medium text-teal-700 transition hover:text-teal-800 hover:underline focus:outline-none focus:ring-2 focus:ring-teal-500 rounded"
            >
              Forgot password?
            </Link>
          </div>
          <div className="relative mt-1.5">
            <input
              id={passwordInputId}
              name="password"
              type={showPassword ? "text" : "password"}
              autoComplete="current-password"
              placeholder="Enter your MediConnect password"
              value={password}
              onChange={(e) => {
                setPassword(e.target.value);
                if (validationError) setValidationError(null);
              }}
              disabled={isBusy}
              className="block h-11 w-full rounded-xl border border-slate-300 bg-white pl-3.5 pr-10 text-sm text-slate-900 placeholder:text-slate-400 transition-all duration-200 focus:border-teal-600 focus:outline-none focus:ring-2 focus:ring-teal-500/25 disabled:bg-slate-50 disabled:text-slate-500"
            />
            <button
              type="button"
              onClick={() => setShowPassword((prev) => !prev)}
              aria-label={showPassword ? "Hide password" : "Show password"}
              aria-pressed={showPassword}
              className="absolute inset-y-0 right-0 flex items-center rounded-r-xl px-3 text-slate-500 transition-all duration-150 hover:text-slate-800 active:scale-90 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-teal-500"
            >
              <EyeIcon visible={showPassword} />
            </button>
          </div>
        </div>

        <div className="flex items-center justify-between">
          <label className="inline-flex cursor-pointer items-center gap-2 text-xs text-slate-600">
            <input
              type="checkbox"
              checked={rememberEmail}
              onChange={(e) => setRememberEmail(e.target.checked)}
              disabled={isBusy}
              className="h-4 w-4 rounded border-slate-300 text-teal-600 focus:ring-teal-500"
            />
            <span>Remember email</span>
          </label>
        </div>

        <button
          type="submit"
          disabled={isBusy}
          className="flex h-11 w-full items-center justify-center gap-2 rounded-xl bg-[#0B1D33] px-4 text-sm font-semibold text-white shadow-sm transition-all duration-200 hover:-translate-y-0.5 hover:bg-[#122B4A] hover:shadow-md active:translate-y-0 active:scale-[0.99] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-teal-500 focus-visible:ring-offset-2 disabled:cursor-not-allowed disabled:opacity-60 disabled:hover:translate-y-0"
        >
          {isBusy ? <SpinnerIcon /> : null}
          <span>{isBusy ? "Signing in..." : "Sign In to Your Workspace"}</span>
        </button>
      </form>

      <div className="my-5 flex items-center gap-3" role="separator" aria-label="OR">
        <div className="h-px flex-1 bg-slate-200" />
        <span className="text-[11px] font-semibold uppercase tracking-wider text-slate-400">
          OR
        </span>
        <div className="h-px flex-1 bg-slate-200" />
      </div>

      {googleEnabled && onSignInWithGoogle && (
        <button
          type="button"
          onClick={() => void onSignInWithGoogle()}
          disabled={isBusy}
          className="mb-2.5 flex h-11 w-full items-center justify-center gap-2.5 rounded-xl border border-slate-300 bg-white px-4 text-sm font-semibold text-slate-800 shadow-2xs transition-all duration-200 hover:-translate-y-0.5 hover:border-teal-600/50 hover:bg-slate-50 hover:shadow-sm active:translate-y-0 active:scale-[0.99] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-teal-500 focus-visible:ring-offset-2 disabled:cursor-not-allowed disabled:opacity-60 disabled:hover:translate-y-0"
        >
          <GoogleLogo />
          <span>Continue with Google</span>
        </button>
      )}

      <button
        type="button"
        onClick={() => void handleEntraSignIn()}
        disabled={isBusy}
        className="flex h-11 w-full items-center justify-center gap-2.5 rounded-xl border border-slate-300 bg-white px-4 text-sm font-semibold text-slate-800 shadow-2xs transition-all duration-200 hover:-translate-y-0.5 hover:border-teal-600/50 hover:bg-slate-50 hover:shadow-sm active:translate-y-0 active:scale-[0.99] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-teal-500 focus-visible:ring-offset-2 disabled:cursor-not-allowed disabled:opacity-60 disabled:hover:translate-y-0"
      >
        <MicrosoftLogo />
        <span>Sign in with Microsoft Entra ID</span>
      </button>

      <div className="mt-5 rounded-xl border border-slate-200/80 bg-slate-50/90 px-3.5 py-2.5 text-[11px] leading-relaxed text-slate-600">
        <span className="font-semibold text-slate-700">Security &amp; MFA Notice:</span>{" "}
        Microsoft Entra ID sign-ins require verified Multi-Factor Authentication (MFA). All
        clinical sessions are hospital-scoped and audited.
      </div>
    </section>
  );
}
