import type { ButtonHTMLAttributes, ReactNode } from "react";

export type ButtonVariant = "primary" | "secondary" | "ghost" | "danger";

export interface ButtonProps extends ButtonHTMLAttributes<HTMLButtonElement> {
  variant?: ButtonVariant;
  loading?: boolean;
  children: ReactNode;
}

const VARIANT_CLASSES: Record<ButtonVariant, string> = {
  primary:
    "bg-[#087F75] text-white shadow-xs hover:bg-[#066B63] focus-visible:outline-[#087F75]",
  secondary:
    "border border-[#E2E8EB] bg-white text-[#12304A] shadow-2xs hover:bg-[#F5F8FA] hover:border-[#CFD9DF] focus-visible:outline-[#087F75]",
  ghost:
    "bg-transparent text-[#526575] hover:bg-[#EAF7F5]/60 hover:text-[#12304A] focus-visible:outline-[#087F75]",
  danger:
    "border border-[#C43C45]/35 bg-white text-[#C43C45] hover:bg-rose-50 focus-visible:outline-[#C43C45]",
};

export function Button({
  variant = "primary",
  loading = false,
  disabled,
  className = "",
  children,
  type = "button",
  ...rest
}: ButtonProps) {
  return (
    <button
      type={type}
      disabled={disabled || loading}
      className={`inline-flex min-h-[44px] items-center justify-center gap-2 rounded-xl px-4 py-2.5 text-sm font-semibold transition-colors duration-150 focus-visible:outline-2 focus-visible:outline-offset-2 disabled:cursor-not-allowed disabled:opacity-60 ${VARIANT_CLASSES[variant]} ${className}`}
      {...rest}
    >
      {loading && (
        <span
          aria-hidden="true"
          className="h-4 w-4 animate-spin rounded-full border-2 border-current border-t-transparent motion-reduce:animate-none"
        />
      )}
      {children}
    </button>
  );
}

export function Avatar({
  name,
  size = "md",
}: {
  name: string;
  size?: "sm" | "md" | "lg";
}) {
  const initials =
    name
      .trim()
      .split(/\s+/)
      .filter(Boolean)
      .slice(0, 2)
      .map((p) => p[0]?.toUpperCase() ?? "")
      .join("") || "PT";

  const sizeClasses =
    size === "lg"
      ? "h-14 w-14 text-lg"
      : size === "sm"
        ? "h-8 w-8 text-xs"
        : "h-10 w-10 text-sm";

  return (
    <span
      aria-label={name}
      className={`inline-flex shrink-0 items-center justify-center rounded-full bg-[#EAF7F5] font-bold text-[#087F75] ring-1 ring-[#087F75]/20 ${sizeClasses}`}
    >
      {initials}
    </span>
  );
}

export function Alert({
  tone = "info",
  title,
  children,
  className = "",
}: {
  tone?: "info" | "success" | "warning" | "error";
  title?: string;
  children: ReactNode;
  className?: string;
}) {
  const styles = {
    info: "border-[#087F75]/25 bg-[#EAF7F5] text-[#12304A]",
    success: "border-[#087F5B]/25 bg-emerald-50 text-emerald-950",
    warning: "border-[#A86413]/30 bg-amber-50 text-amber-950",
    error: "border-[#C43C45]/30 bg-rose-50 text-rose-950",
  }[tone];

  return (
    <div
      role={tone === "error" ? "alert" : "status"}
      className={`rounded-xl border px-4 py-3 text-sm leading-relaxed ${styles} ${className}`}
    >
      {title && <p className="font-semibold">{title}</p>}
      <div className={title ? "mt-1" : undefined}>{children}</div>
    </div>
  );
}

export function EmptyState({
  title,
  description,
  action,
}: {
  title: string;
  description: string;
  action?: ReactNode;
}) {
  return (
    <div className="rounded-2xl border border-dashed border-[#D3DCE2] bg-[#F5F8FA] p-8 text-center">
      <p className="text-base font-semibold text-[#12304A]">{title}</p>
      <p className="mx-auto mt-1.5 max-w-md text-sm leading-relaxed text-[#526575]">
        {description}
      </p>
      {action && <div className="mt-5 flex flex-wrap justify-center gap-2.5">{action}</div>}
    </div>
  );
}

export function ErrorState({
  title = "Something went wrong",
  description,
  onRetry,
}: {
  title?: string;
  description: string;
  onRetry?: () => void;
}) {
  return (
    <div
      role="alert"
      className="rounded-2xl border border-[#C43C45]/25 bg-rose-50 p-6 text-sm text-rose-950"
    >
      <p className="font-semibold">{title}</p>
      <p className="mt-1 text-rose-900">{description}</p>
      {onRetry && (
        <Button variant="danger" onClick={onRetry} className="mt-4">
          Try again
        </Button>
      )}
    </div>
  );
}

export function PageHeader({
  eyebrow,
  title,
  description,
  action,
}: {
  eyebrow?: string;
  title: string;
  description?: string;
  action?: ReactNode;
}) {
  return (
    <div className="flex flex-col justify-between gap-4 rounded-2xl border border-[#E2E8EB] bg-white p-6 shadow-2xs sm:flex-row sm:items-center">
      <div>
        {eyebrow && (
          <p className="text-xs font-semibold uppercase tracking-wider text-[#087F75]">
            {eyebrow}
          </p>
        )}
        <h1 className="mt-0.5 text-xl font-bold tracking-tight text-[#12304A] sm:text-2xl">
          {title}
        </h1>
        {description && <p className="mt-1 text-sm text-[#526575]">{description}</p>}
      </div>
      {action && <div className="shrink-0">{action}</div>}
    </div>
  );
}

export function ProgressIndicator({
  value,
  label = "Progress",
}: {
  value: number;
  label?: string;
}) {
  const clamped = Math.min(100, Math.max(0, Math.round(value)));
  return (
    <div>
      <div className="flex items-center justify-between text-xs font-medium">
        <span className="text-[#526575]">{label}</span>
        <span className="font-semibold text-[#12304A]">{clamped}%</span>
      </div>
      <div
        role="progressbar"
        aria-valuenow={clamped}
        aria-valuemin={0}
        aria-valuemax={100}
        aria-label={label}
        className="mt-2 h-2 w-full overflow-hidden rounded-full bg-[#E2E8EB]"
      >
        <div
          className="h-full rounded-full bg-[#087F75] transition-all duration-300 motion-reduce:transition-none"
          style={{ width: `${clamped}%` }}
        />
      </div>
    </div>
  );
}
