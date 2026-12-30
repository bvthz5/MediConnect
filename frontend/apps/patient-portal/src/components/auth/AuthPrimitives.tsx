import { useState, type InputHTMLAttributes, type ReactNode } from "react";
import { Link } from "react-router-dom";
import { evaluatePasswordPolicy } from "../../features/auth/passwordPolicy";
import { FadeUp, SuccessCheck } from "../Motion";
import { BrandMark } from "../ui/BrandMark";
import { AlertCircleIcon, EyeIcon, EyeOffIcon, MailIcon } from "../ui/Icons";
import { Button } from "../ui/Primitives";

export function AuthLayout({
  panelTitle,
  panelSubtitle,
  children,
}: {
  panelTitle: string;
  panelSubtitle: string;
  children: ReactNode;
}) {
  return (
    <div className="flex min-h-screen bg-[#F5F8FA]">
      <aside className="relative hidden w-[45%] flex-col justify-between overflow-hidden bg-[#12304A] p-10 text-white lg:flex xl:p-12">
        <img
          src="/images/auth-care.jpg"
          alt=""
          aria-hidden="true"
          className="absolute inset-0 h-full w-full object-cover object-center opacity-45"
        />
        <div
          aria-hidden="true"
          className="absolute inset-0 bg-gradient-to-b from-[#12304A]/85 via-[#12304A]/65 to-[#085A53]/92"
        />

        <div className="relative z-10">
          <BrandMark to="/" subtitle="Patient Portal" inverted />
        </div>

        <div className="relative z-10 max-w-md space-y-4">
          <p className="inline-flex rounded-full bg-white/15 px-3.5 py-1 text-xs font-medium text-teal-50 ring-1 ring-white/20 backdrop-blur-xs">
            MediConnect Patient Portal
          </p>
          <h1 className="text-3xl font-bold leading-snug tracking-tight text-white">
            {panelTitle}
          </h1>
          <p className="text-sm leading-relaxed text-teal-50/90">{panelSubtitle}</p>
        </div>

        <p className="relative z-10 text-xs leading-relaxed text-teal-100/85">
          For medical emergencies, please contact your local emergency services immediately.
        </p>
      </aside>

      <main className="flex flex-1 flex-col justify-center px-4 py-8 sm:px-8 lg:px-14">
        <div className="mx-auto w-full max-w-md">
          <div className="mb-6 flex items-center justify-between lg:hidden">
            <BrandMark to="/" subtitle="Patient Portal" compact />
            <Link
              to="/"
              className="rounded-lg px-2.5 py-1.5 text-xs font-medium text-[#526575] hover:bg-white hover:text-[#12304A]"
            >
              Back to home
            </Link>
          </div>
          <FadeUp>{children}</FadeUp>
        </div>
      </main>
    </div>
  );
}

export function AuthCard({
  eyebrow,
  title,
  subtitle,
  children,
}: {
  eyebrow?: string;
  title: string;
  subtitle?: string;
  children: ReactNode;
}) {
  return (
    <div className="rounded-2xl border border-[#E2E8EB] bg-white p-6 shadow-xs sm:p-8">
      <div className="mb-6">
        {eyebrow && (
          <p className="mb-1.5 text-xs font-semibold uppercase tracking-wider text-[#087F75]">
            {eyebrow}
          </p>
        )}
        <h2 className="text-2xl font-bold tracking-tight text-[#12304A]">{title}</h2>
        {subtitle && <p className="mt-1.5 text-sm leading-relaxed text-[#526575]">{subtitle}</p>}
      </div>
      <div className="space-y-4">{children}</div>
    </div>
  );
}

export function FormField({
  id,
  label,
  error,
  hint,
  children,
}: {
  id: string;
  label: string;
  error?: string | null;
  hint?: string;
  children: ReactNode;
}) {
  return (
    <div>
      <label htmlFor={id} className="block text-sm font-medium text-[#12304A]">
        {label}
      </label>
      <div className="mt-1.5">{children}</div>
      {hint && !error && <p className="mt-1 text-xs text-[#5F7180]">{hint}</p>}
      {error && (
        <p id={`${id}-error`} role="alert" className="mt-1 text-xs font-medium text-[#C43C45]">
          {error}
        </p>
      )}
    </div>
  );
}

export function PasswordField({
  id,
  label,
  error,
  rightSlot,
  ...inputProps
}: InputHTMLAttributes<HTMLInputElement> & {
  id: string;
  label: string;
  error?: string | null;
  rightSlot?: ReactNode;
}) {
  const [visible, setVisible] = useState(false);

  return (
    <div>
      <div className="flex items-center justify-between gap-2">
        <label htmlFor={id} className="block text-sm font-medium text-[#12304A]">
          {label}
        </label>
        {rightSlot}
      </div>
      <div className="relative mt-1.5">
        <input
          id={id}
          type={visible ? "text" : "password"}
          aria-invalid={Boolean(error)}
          aria-describedby={error ? `${id}-error` : undefined}
          className="block min-h-[44px] w-full rounded-xl border border-[#D4DFE5] bg-white px-3.5 py-2.5 pr-20 text-sm text-[#12304A] shadow-2xs transition focus:border-[#087F75] focus:outline-none focus:ring-2 focus:ring-[#087F75]/20"
          {...inputProps}
        />
        <button
          type="button"
          onClick={() => setVisible((prev) => !prev)}
          aria-label={visible ? `Hide ${label.toLowerCase()}` : `Show ${label.toLowerCase()}`}
          className="absolute inset-y-0 right-2.5 inline-flex items-center gap-1 rounded-lg px-2 text-xs font-medium text-[#526575] hover:text-[#12304A] focus-visible:outline-2 focus-visible:outline-[#087F75]"
        >
          {visible ? <EyeOffIcon className="h-4 w-4" /> : <EyeIcon className="h-4 w-4" />}
          <span>{visible ? "Hide" : "Show"}</span>
        </button>
      </div>
      {error && (
        <p id={`${id}-error`} role="alert" className="mt-1 text-xs font-medium text-[#C43C45]">
          {error}
        </p>
      )}
    </div>
  );
}

export function PasswordStrengthIndicator({ password }: { password: string }) {
  const rules = evaluatePasswordPolicy(password);
  const metCount = rules.filter((r) => r.met).length;

  return (
    <div className="space-y-2 rounded-xl border border-[#E2E8EB] bg-[#F5F8FA] p-3.5">
      <div className="flex gap-1.5" aria-hidden="true">
        {rules.map((rule, idx) => (
          <span
            key={rule.id}
            className={`h-1.5 flex-1 rounded-full transition-colors ${
              idx < metCount ? "bg-[#087F75]" : "bg-[#D4DFE5]"
            }`}
          />
        ))}
      </div>
      <ul className="grid grid-cols-1 gap-1 text-xs sm:grid-cols-2">
        {rules.map((rule) => (
          <li
            key={rule.id}
            className={rule.met ? "font-medium text-[#087F5B]" : "text-[#526575]"}
          >
            {rule.met ? "✓" : "•"} {rule.label}
          </li>
        ))}
      </ul>
    </div>
  );
}

export function AuthDivider({ label = "or" }: { label?: string }) {
  return (
    <div className="relative flex items-center py-1">
      <div className="flex-grow border-t border-[#E2E8EB]" />
      <span className="mx-3 shrink text-xs font-medium text-[#5F7180]">{label}</span>
      <div className="flex-grow border-t border-[#E2E8EB]" />
    </div>
  );
}

export function SocialLoginButton({
  loading,
  onClick,
  label = "Continue with Google",
}: {
  loading?: boolean;
  onClick: () => void;
  label?: string;
}) {
  return (
    <Button variant="secondary" loading={loading} onClick={onClick} className="w-full">
      <svg className="h-4 w-4" viewBox="0 0 24 24" aria-hidden="true">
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
      {label}
    </Button>
  );
}

export function AuthStatusScreen({
  title,
  message,
  tone = "success",
  actions,
}: {
  title: string;
  message: string;
  tone?: "success" | "info" | "error";
  actions: ReactNode;
}) {
  return (
    <div className="flex min-h-screen flex-col items-center justify-center bg-[#F5F8FA] px-4 py-12">
      <div className="mb-6">
        <BrandMark to="/" subtitle="Patient Portal" compact />
      </div>
      <FadeUp className="w-full max-w-md rounded-2xl border border-[#E2E8EB] bg-white p-8 text-center shadow-xs">
        {tone === "success" ? (
          <SuccessCheck label={title} />
        ) : (
          <div
            className={`mx-auto flex h-14 w-14 items-center justify-center rounded-full ${
              tone === "error"
                ? "bg-rose-50 text-[#C43C45]"
                : "bg-[#EAF7F5] text-[#087F75]"
            }`}
          >
            {tone === "error" ? (
              <AlertCircleIcon className="h-7 w-7" />
            ) : (
              <MailIcon className="h-7 w-7" />
            )}
          </div>
        )}
        <h1 className="mt-5 text-2xl font-bold tracking-tight text-[#12304A]">{title}</h1>
        <p className="mt-2.5 text-sm leading-relaxed text-[#526575]">{message}</p>
        {actions && <div className="mt-6 flex flex-col gap-2.5">{actions}</div>}
      </FadeUp>
    </div>
  );
}
