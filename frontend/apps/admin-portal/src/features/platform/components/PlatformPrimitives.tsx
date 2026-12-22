import { useEffect, useId, useRef, useState, type KeyboardEvent, type ReactNode } from "react";
import { Link } from "react-router-dom";
import { AdminIcon, type AdminIconName } from "../../../components/AdminIcon";

// ---------------------------------------------------------------------------
// Formatting utilities
// ---------------------------------------------------------------------------

export function formatNumber(value: number | null | undefined): string {
  if (value === null || value === undefined || Number.isNaN(value)) {
    return "0";
  }
  return new Intl.NumberFormat().format(value);
}

export function formatDateTime(value: string | null | undefined): string {
  if (!value) return "—";
  const d = new Date(value);
  if (Number.isNaN(d.getTime())) return value;
  return d.toLocaleString(undefined, {
    year: "numeric",
    month: "short",
    day: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  });
}

export function formatShortDate(value: string | null | undefined): string {
  if (!value) return "—";
  const d = new Date(value);
  if (Number.isNaN(d.getTime())) return value;
  return d.toLocaleDateString(undefined, {
    year: "numeric",
    month: "short",
    day: "numeric",
  });
}

// ---------------------------------------------------------------------------
// Semantic Status Badge
// ---------------------------------------------------------------------------

export type SemanticTone = "success" | "warning" | "danger" | "info" | "indigo" | "neutral";

const BADGE_CLASSES: Record<SemanticTone, { pill: string; dot: string }> = {
  success: {
    pill: "border-emerald-200/90 bg-emerald-50 text-emerald-800",
    dot: "bg-emerald-600",
  },
  warning: {
    pill: "border-amber-200/90 bg-amber-50 text-amber-800",
    dot: "bg-amber-500",
  },
  danger: {
    pill: "border-rose-200/90 bg-rose-50 text-rose-800",
    dot: "bg-rose-600",
  },
  info: {
    pill: "border-teal-200/90 bg-teal-50 text-teal-800",
    dot: "bg-teal-600",
  },
  indigo: {
    pill: "border-indigo-200/90 bg-indigo-50 text-indigo-800",
    dot: "bg-indigo-600",
  },
  neutral: {
    pill: "border-slate-200 bg-slate-100 text-slate-700",
    dot: "bg-slate-400",
  },
};

export function toneForStatus(status: string): SemanticTone {
  const normalized = status.toLowerCase();
  if (
    normalized === "active" ||
    normalized === "healthy" ||
    normalized === "connected" ||
    normalized === "configured" ||
    normalized === "ok" ||
    normalized === "success" ||
    normalized === "linked"
  ) {
    return "success";
  }
  if (
    normalized === "pending" ||
    normalized === "pendinginvitation" ||
    normalized === "pending invitation" ||
    normalized === "degraded" ||
    normalized === "warning"
  ) {
    return "warning";
  }
  if (
    normalized === "suspended" ||
    normalized === "disabled" ||
    normalized === "unavailable" ||
    normalized === "denied" ||
    normalized === "failure" ||
    normalized === "critical" ||
    normalized === "blocked"
  ) {
    return "danger";
  }
  if (normalized === "superadmin") return "indigo";
  if (normalized === "hospitaladmin" || normalized === "doctor") return "info";
  return "neutral";
}

export function SemanticBadge({
  children,
  tone,
  showDot = true,
  className = "",
}: {
  children: ReactNode;
  tone?: SemanticTone;
  showDot?: boolean;
  className?: string;
}) {
  const resolvedTone =
    tone ?? (typeof children === "string" ? toneForStatus(children) : "neutral");
  const styles = BADGE_CLASSES[resolvedTone];
  return (
    <span
      className={`inline-flex items-center gap-1.5 rounded-md border px-2 py-0.5 text-[11px] font-medium leading-4 ${styles.pill} ${className}`}
    >
      {showDot && <span className={`h-1.5 w-1.5 shrink-0 rounded-full ${styles.dot}`} aria-hidden="true" />}
      {children}
    </span>
  );
}

// ---------------------------------------------------------------------------
// Page Header
// ---------------------------------------------------------------------------

export function PageHeader({
  title,
  description,
  eyebrow,
  meta,
  actions,
}: {
  title: string;
  description?: string;
  eyebrow?: string;
  meta?: ReactNode;
  actions?: ReactNode;
}) {
  return (
    <div className="flex flex-col gap-4 border-b border-slate-200/80 pb-5 sm:flex-row sm:items-end sm:justify-between">
      <div className="min-w-0">
        {eyebrow && (
          <p className="text-[11px] font-semibold uppercase tracking-[0.12em] text-teal-700">
            {eyebrow}
          </p>
        )}
        <div className="mt-0.5 flex flex-wrap items-center gap-2.5">
          <h2 className="text-xl font-semibold tracking-tight text-slate-900 sm:text-[22px]">
            {title}
          </h2>
          {meta}
        </div>
        {description && (
          <p className="mt-1 max-w-3xl text-sm text-slate-600">{description}</p>
        )}
      </div>
      {actions && <div className="flex shrink-0 flex-wrap items-center gap-2">{actions}</div>}
    </div>
  );
}

// ---------------------------------------------------------------------------
// KPI Card
// ---------------------------------------------------------------------------

export function KpiCard({
  label,
  value,
  subtext,
  icon,
  tone = "neutral",
  to,
}: {
  label: string;
  value: number | string;
  subtext?: string;
  icon?: AdminIconName;
  tone?: "neutral" | "teal" | "indigo" | "warning" | "danger" | "success";
  to?: string;
}) {
  const iconToneMap = {
    neutral: "bg-slate-100 text-slate-600",
    teal: "bg-teal-50 text-teal-700",
    indigo: "bg-indigo-50 text-indigo-700",
    warning: "bg-amber-50 text-amber-700",
    danger: "bg-rose-50 text-rose-700",
    success: "bg-emerald-50 text-emerald-700",
  } as const;

  const valueToneMap = {
    neutral: "text-slate-900",
    teal: "text-teal-800",
    indigo: "text-indigo-800",
    warning: "text-amber-800",
    danger: "text-rose-700",
    success: "text-emerald-800",
  } as const;

  const content = (
    <div className="flex items-start justify-between gap-3">
      <div className="min-w-0">
        <p className="text-[11px] font-semibold uppercase tracking-wider text-slate-500">
          {label}
        </p>
        <p className={`mt-1.5 text-2xl font-semibold tabular-nums tracking-tight ${valueToneMap[tone]}`}>
          {typeof value === "number" ? formatNumber(value) : value}
        </p>
        {subtext && <p className="mt-1 truncate text-xs text-slate-500">{subtext}</p>}
      </div>
      {icon && (
        <span
          className={`inline-flex h-9 w-9 shrink-0 items-center justify-center rounded-lg ${iconToneMap[tone]}`}
        >
          <AdminIcon name={icon} className="h-[18px] w-[18px]" />
        </span>
      )}
    </div>
  );

  const baseClass =
    "block rounded-lg border border-slate-200/90 bg-white p-4 shadow-[0_1px_2px_rgba(15,23,42,0.04)] transition-colors duration-150";

  if (to) {
    return (
      <Link
        to={to}
        className={`${baseClass} hover:border-slate-300 hover:bg-slate-50/40 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-indigo-500`}
      >
        {content}
      </Link>
    );
  }
  return <div className={baseClass}>{content}</div>;
}

// ---------------------------------------------------------------------------
// Filter Bar
// ---------------------------------------------------------------------------

export function FilterBar({
  searchValue,
  onSearchChange,
  searchPlaceholder = "Search...",
  searchLabel = "Search",
  children,
  hasActiveFilters = false,
  onReset,
}: {
  searchValue?: string;
  onSearchChange?: (val: string) => void;
  searchPlaceholder?: string;
  searchLabel?: string;
  children?: ReactNode;
  hasActiveFilters?: boolean;
  onReset?: () => void;
}) {
  const searchInputId = useId();
  return (
    <div className="flex flex-wrap items-center gap-2.5 rounded-lg border border-slate-200/90 bg-white p-3 shadow-[0_1px_2px_rgba(15,23,42,0.03)]">
      {onSearchChange !== undefined && (
        <div className="relative min-w-[220px] flex-1">
          <AdminIcon
            name="search"
            className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400"
          />
          <input
            id={searchInputId}
            name="search"
            type="search"
            aria-label={searchLabel}
            value={searchValue ?? ""}
            onChange={(e) => onSearchChange(e.target.value)}
            placeholder={searchPlaceholder}
            className="w-full rounded-md border border-slate-200 bg-slate-50/60 py-1.5 pl-9 pr-3 text-sm text-slate-900 placeholder:text-slate-400 transition-colors focus:border-indigo-500 focus:bg-white focus:outline-none focus:ring-2 focus:ring-indigo-500/20"
          />
        </div>
      )}
      {children}
      {hasActiveFilters && onReset && (
        <button
          type="button"
          onClick={onReset}
          className="rounded-md border border-slate-200 bg-white px-2.5 py-1.5 text-xs font-medium text-slate-600 transition-colors hover:bg-slate-50 hover:text-slate-900 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-indigo-500"
        >
          Reset filters
        </button>
      )}
    </div>
  );
}

// ---------------------------------------------------------------------------
// Sortable Header & Pagination Bar
// ---------------------------------------------------------------------------

export function SortableHeader({
  label,
  active,
  direction,
  onClick,
  align = "left",
}: {
  label: string;
  active: boolean;
  direction: "asc" | "desc";
  onClick: () => void;
  align?: "left" | "right";
}) {
  return (
    <button
      type="button"
      onClick={onClick}
      className={`inline-flex items-center gap-1 text-[11px] font-semibold uppercase tracking-wider transition-colors hover:text-slate-900 focus-visible:outline-none focus-visible:underline ${
        active ? "text-slate-900" : "text-slate-500"
      } ${align === "right" ? "ml-auto" : ""}`}
    >
      <span>{label}</span>
      <span className="text-[10px]" aria-hidden="true">
        {active ? (direction === "asc" ? "↑" : "↓") : "↕"}
      </span>
    </button>
  );
}

export function PaginationBar({
  page,
  totalPages,
  total,
  pageSize,
  onPageChange,
}: {
  page: number;
  totalPages: number;
  total: number;
  pageSize?: number;
  onPageChange: (nextPage: number) => void;
}) {
  const start = total === 0 ? 0 : (page - 1) * (pageSize ?? 20) + 1;
  const end = pageSize ? Math.min(total, page * pageSize) : total;

  return (
    <div className="flex flex-wrap items-center justify-between gap-3 border-t border-slate-200/80 bg-slate-50/70 px-4 py-2.5 text-xs text-slate-600">
      <span className="tabular-nums">
        {total === 0
          ? "0 results"
          : pageSize
            ? `Showing ${formatNumber(start)}–${formatNumber(end)} of ${formatNumber(total)}`
            : `Page ${page} of ${totalPages} (${formatNumber(total)} total)`}
      </span>
      <div className="flex items-center gap-1.5">
        <span className="mr-2 tabular-nums text-slate-500">
          Page {page} of {Math.max(1, totalPages)}
        </span>
        <button
          type="button"
          disabled={page <= 1}
          onClick={() => onPageChange(Math.max(1, page - 1))}
          className="inline-flex items-center gap-1 rounded-md border border-slate-200 bg-white px-2.5 py-1 text-xs font-medium text-slate-700 transition-colors hover:bg-slate-50 disabled:cursor-not-allowed disabled:opacity-45"
        >
          <AdminIcon name="chevronLeft" className="h-3.5 w-3.5" />
          Previous
        </button>
        <button
          type="button"
          disabled={page >= totalPages}
          onClick={() => onPageChange(page + 1)}
          className="inline-flex items-center gap-1 rounded-md border border-slate-200 bg-white px-2.5 py-1 text-xs font-medium text-slate-700 transition-colors hover:bg-slate-50 disabled:cursor-not-allowed disabled:opacity-45"
        >
          Next
          <AdminIcon name="chevronRight" className="h-3.5 w-3.5" />
        </button>
      </div>
    </div>
  );
}

// ---------------------------------------------------------------------------
// Accessible Segmented Tabs
// ---------------------------------------------------------------------------

export interface TabOption<T extends string> {
  id: T;
  label: string;
  count?: number;
  icon?: AdminIconName;
}

export function SegmentedTabs<T extends string>({
  tabs,
  activeTab,
  onChange,
  ariaLabel = "Section tabs",
  accent = "indigo",
}: {
  tabs: readonly TabOption<T>[];
  activeTab: T;
  onChange: (next: T) => void;
  ariaLabel?: string;
  accent?: "indigo" | "teal";
}) {
  const handleKeyDown = (event: KeyboardEvent<HTMLDivElement>) => {
    const idx = tabs.findIndex((t) => t.id === activeTab);
    if (idx < 0) return;
    if (event.key === "ArrowRight") {
      event.preventDefault();
      const next = tabs[(idx + 1) % tabs.length];
      if (next) onChange(next.id);
    } else if (event.key === "ArrowLeft") {
      event.preventDefault();
      const prev = tabs[(idx - 1 + tabs.length) % tabs.length];
      if (prev) onChange(prev.id);
    }
  };

  const activeText = accent === "teal" ? "text-teal-800" : "text-indigo-700";
  const activeRing = accent === "teal" ? "focus-visible:ring-teal-500" : "focus-visible:ring-indigo-500";
  const activeCount = accent === "teal" ? "bg-teal-100 text-teal-900" : "bg-indigo-100 text-indigo-800";
  const activeBar = accent === "teal" ? "bg-teal-700" : "bg-indigo-700";

  return (
    <div
      role="tablist"
      aria-label={ariaLabel}
      onKeyDown={handleKeyDown}
      className="flex flex-wrap gap-1 border-b border-slate-200"
    >
      {tabs.map((tab) => {
        const selected = tab.id === activeTab;
        return (
          <button
            key={tab.id}
            type="button"
            role="tab"
            aria-selected={selected}
            onClick={() => onChange(tab.id)}
            className={`relative inline-flex items-center gap-2 px-3.5 py-2.5 text-xs font-semibold transition-colors focus-visible:outline-none focus-visible:ring-2 ${activeRing} ${
              selected
                ? activeText
                : "text-slate-600 hover:bg-slate-100/70 hover:text-slate-900"
            }`}
          >
            {tab.icon && <AdminIcon name={tab.icon} className="h-3.5 w-3.5" />}
            <span>{tab.label}</span>
            {tab.count !== undefined && (
              <span
                className={`rounded-full px-1.5 py-px text-[10px] tabular-nums ${
                  selected ? activeCount : "bg-slate-100 text-slate-600"
                }`}
              >
                {formatNumber(tab.count)}
              </span>
            )}
            {selected && (
              <span
                aria-hidden="true"
                className={`absolute bottom-0 left-0 right-0 h-0.5 ${activeBar}`}
              />
            )}
          </button>
        );
      })}
    </div>
  );
}

// ---------------------------------------------------------------------------
// Skeletons, Empty & Error States
// ---------------------------------------------------------------------------

export function CardGridSkeleton({ count = 4 }: { count?: number }) {
  return (
    <div
      aria-label="Loading summary metrics"
      className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4"
    >
      {Array.from({ length: count }).map((_, idx) => (
        <div
          key={idx}
          className="rounded-lg border border-slate-200/80 bg-white p-4 shadow-[0_1px_2px_rgba(15,23,42,0.03)]"
        >
          <div className="h-3 w-24 animate-pulse rounded bg-slate-200" />
          <div className="mt-3 h-7 w-16 animate-pulse rounded bg-slate-200" />
          <div className="mt-2 h-3 w-36 animate-pulse rounded bg-slate-100" />
        </div>
      ))}
    </div>
  );
}

export function TableSkeleton({ rows = 6, cols = 5 }: { rows?: number; cols?: number }) {
  return (
    <div
      aria-label="Loading table data"
      className="overflow-hidden rounded-lg border border-slate-200/90 bg-white"
    >
      <div className="border-b border-slate-200 bg-slate-50 px-4 py-3">
        <div className="h-3 w-48 animate-pulse rounded bg-slate-200" />
      </div>
      <div className="divide-y divide-slate-100">
        {Array.from({ length: rows }).map((_, rowIdx) => (
          <div key={rowIdx} className="grid gap-4 px-4 py-3.5" style={{ gridTemplateColumns: `repeat(${cols}, minmax(0, 1fr))` }}>
            {Array.from({ length: cols }).map((__, colIdx) => (
              <div
                key={colIdx}
                className={`h-3.5 animate-pulse rounded ${
                  colIdx === 0 ? "w-3/4 bg-slate-200" : "w-1/2 bg-slate-100"
                }`}
              />
            ))}
          </div>
        ))}
      </div>
    </div>
  );
}

export function EmptyState({
  icon = "layers",
  title,
  description,
  action,
}: {
  icon?: AdminIconName;
  title: string;
  description: string;
  action?: ReactNode;
}) {
  return (
    <div
      role="status"
      className="flex flex-col items-center justify-center rounded-lg border border-dashed border-slate-300 bg-white px-6 py-12 text-center"
    >
      <span className="inline-flex h-11 w-11 items-center justify-center rounded-full bg-slate-100 text-slate-500">
        <AdminIcon name={icon} className="h-5 w-5" />
      </span>
      <h3 className="mt-3 text-sm font-semibold text-slate-900">{title}</h3>
      <p className="mt-1 max-w-md text-xs leading-relaxed text-slate-500">{description}</p>
      {action && <div className="mt-4">{action}</div>}
    </div>
  );
}

export function ErrorState({
  title,
  description,
  onRetry,
}: {
  title: string;
  description: string;
  onRetry?: () => void;
}) {
  return (
    <div
      role="alert"
      className="flex flex-col items-start justify-between gap-4 rounded-lg border border-rose-200 bg-rose-50/70 p-4 sm:flex-row sm:items-center"
    >
      <div className="flex items-start gap-3">
        <AdminIcon name="alertTriangle" className="mt-0.5 h-5 w-5 shrink-0 text-rose-600" />
        <div>
          <h3 className="text-sm font-semibold text-rose-900">{title}</h3>
          <p className="mt-0.5 text-xs text-rose-800/90">{description}</p>
        </div>
      </div>
      {onRetry && (
        <button
          type="button"
          onClick={onRetry}
          className="inline-flex shrink-0 items-center gap-1.5 rounded-md border border-rose-300 bg-white px-3 py-1.5 text-xs font-medium text-rose-800 transition-colors hover:bg-rose-50"
        >
          <AdminIcon name="refresh" className="h-3.5 w-3.5" />
          Retry
        </button>
      )}
    </div>
  );
}

// ---------------------------------------------------------------------------
// Confirm Dialog
// ---------------------------------------------------------------------------

export function ConfirmDialog({
  open,
  title,
  description,
  consequence,
  confirmLabel = "Confirm",
  cancelLabel = "Cancel",
  tone = "primary",
  pending = false,
  errorMessage,
  reasonLabel,
  reasonPlaceholder,
  requireReason = false,
  children,
  onConfirm,
  onCancel,
}: {
  open: boolean;
  title: string;
  description: string;
  consequence?: string;
  confirmLabel?: string;
  cancelLabel?: string;
  tone?: "primary" | "warning" | "danger";
  pending?: boolean;
  errorMessage?: string | null;
  reasonLabel?: string;
  reasonPlaceholder?: string;
  requireReason?: boolean;
  children?: ReactNode;
  onConfirm: (reason?: string) => void;
  onCancel: () => void;
}) {
  const [reason, setReason] = useState("");
  const titleId = useId();
  const reasonId = useId();

  useEffect(() => {
    if (!open) {
      setReason("");
      return;
    }
    const handleKey = (e: globalThis.KeyboardEvent) => {
      if (e.key === "Escape" && !pending) onCancel();
    };
    window.addEventListener("keydown", handleKey);
    return () => window.removeEventListener("keydown", handleKey);
  }, [open, pending, onCancel]);

  if (!open) return null;

  const confirmBtnClass =
    tone === "danger"
      ? "bg-rose-700 text-white hover:bg-rose-800 focus-visible:ring-rose-500"
      : tone === "warning"
        ? "bg-amber-700 text-white hover:bg-amber-800 focus-visible:ring-amber-500"
        : "bg-indigo-700 text-white hover:bg-indigo-800 focus-visible:ring-indigo-500";

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-labelledby={titleId}
      className="fixed inset-0 z-50 flex items-center justify-center p-4"
    >
      <div
        className="mc-overlay-in fixed inset-0 bg-[#0B1528]/55"
        onClick={() => !pending && onCancel()}
        aria-hidden="true"
      />
      <div className="mc-modal-in relative z-10 w-full max-w-md rounded-xl border border-slate-200 bg-white p-6 shadow-2xl">
        <div className="flex items-start gap-3">
          <span
            className={`inline-flex h-9 w-9 shrink-0 items-center justify-center rounded-lg ${
              tone === "danger"
                ? "bg-rose-50 text-rose-700"
                : tone === "warning"
                  ? "bg-amber-50 text-amber-700"
                  : "bg-indigo-50 text-indigo-700"
            }`}
          >
            <AdminIcon
              name={tone === "danger" ? "alertTriangle" : tone === "warning" ? "alertTriangle" : "shieldCheck"}
              className="h-5 w-5"
            />
          </span>
          <div className="min-w-0 flex-1">
            <h3 id={titleId} className="text-base font-semibold text-slate-900">
              {title}
            </h3>
            <p className="mt-1.5 text-sm leading-relaxed text-slate-600">{description}</p>
          </div>
        </div>

        {consequence && (
          <div className="mt-4 rounded-lg border border-slate-200 bg-slate-50 px-3.5 py-2.5 text-xs leading-relaxed text-slate-700">
            <span className="font-semibold text-slate-900">Operational impact: </span>
            {consequence}
          </div>
        )}

        {reasonLabel && (
          <div className="mt-4">
            <label htmlFor={reasonId} className="block text-xs font-medium text-slate-700">
              {reasonLabel}
            </label>
            <input
              id={reasonId}
              name="confirmation_reason"
              type="text"
              value={reason}
              onChange={(e) => setReason(e.target.value)}
              placeholder={reasonPlaceholder ?? "Optional audit note..."}
              maxLength={240}
              className="mt-1 w-full rounded-md border border-slate-300 px-3 py-2 text-sm text-slate-900 focus:border-indigo-500 focus:outline-none focus:ring-2 focus:ring-indigo-500/20"
            />
          </div>
        )}

        {children && <div className="mt-3">{children}</div>}

        {errorMessage && (
          <div
            role="alert"
            className="mt-3 rounded-md border border-rose-200 bg-rose-50 px-3 py-2 text-xs text-rose-800"
          >
            {errorMessage}
          </div>
        )}

        <div className="mt-5 flex justify-end gap-2">
          <button
            type="button"
            disabled={pending}
            onClick={onCancel}
            className="rounded-md border border-slate-300 bg-white px-3.5 py-2 text-xs font-semibold text-slate-700 transition-colors hover:bg-slate-50 disabled:opacity-50"
          >
            {cancelLabel}
          </button>
          <button
            type="button"
            disabled={pending || (requireReason && reason.trim().length < 3)}
            onClick={() => onConfirm(reason.trim() || undefined)}
            className={`rounded-md px-3.5 py-2 text-xs font-semibold transition-colors focus-visible:outline-none focus-visible:ring-2 disabled:opacity-50 ${confirmBtnClass}`}
          >
            {pending ? "Processing..." : confirmLabel}
          </button>
        </div>
      </div>
    </div>
  );
}

// ---------------------------------------------------------------------------
// Form Modal
// ---------------------------------------------------------------------------

export function FormModal({
  open,
  title,
  description,
  errorMessage,
  onClose,
  size = "md",
  children,
}: {
  open: boolean;
  title: string;
  description?: string;
  errorMessage?: string | null;
  onClose: () => void;
  size?: "sm" | "md" | "lg";
  children: ReactNode;
}) {
  const titleId = useId();

  useEffect(() => {
    if (!open) return;
    const handleKey = (e: globalThis.KeyboardEvent) => {
      if (e.key === "Escape") onClose();
    };
    window.addEventListener("keydown", handleKey);
    return () => window.removeEventListener("keydown", handleKey);
  }, [open, onClose]);

  if (!open) return null;

  const widthClass = size === "lg" ? "max-w-2xl" : size === "sm" ? "max-w-sm" : "max-w-lg";

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-labelledby={titleId}
      className="fixed inset-0 z-50 flex items-center justify-center p-4"
    >
      <div
        className="mc-overlay-in fixed inset-0 bg-[#0B1528]/55"
        onClick={onClose}
        aria-hidden="true"
      />
      <div
        className={`mc-modal-in relative z-10 flex max-h-[90vh] w-full flex-col overflow-hidden rounded-xl border border-slate-200 bg-white shadow-2xl ${widthClass}`}
      >
        <div className="flex items-start justify-between gap-4 border-b border-slate-200 px-6 py-4">
          <div>
            <h3 id={titleId} className="text-base font-semibold text-slate-900">
              {title}
            </h3>
            {description && <p className="mt-0.5 text-xs text-slate-500">{description}</p>}
          </div>
          <button
            type="button"
            aria-label="Close dialog"
            onClick={onClose}
            className="rounded-md p-1 text-slate-400 transition-colors hover:bg-slate-100 hover:text-slate-700 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-indigo-500"
          >
            <AdminIcon name="close" className="h-4 w-4" />
          </button>
        </div>

        <div className="overflow-y-auto px-6 py-5">
        {errorMessage && (
            <div
              role="alert"
              className="mb-4 rounded-md border border-rose-200 bg-rose-50 px-3 py-2 text-xs text-rose-800"
            >
              {errorMessage}
            </div>
          )}
          {children}
        </div>
      </div>
    </div>
  );
}

// ---------------------------------------------------------------------------
// Slide-Over Detail Drawer
// ---------------------------------------------------------------------------

export function DetailDrawer({
  open,
  title,
  subtitle,
  badge,
  onClose,
  footer,
  width = "lg",
  children,
}: {
  open: boolean;
  title: string;
  subtitle?: string;
  badge?: ReactNode;
  onClose: () => void;
  footer?: ReactNode;
  width?: "md" | "lg" | "xl";
  children: ReactNode;
}) {
  const titleId = useId();
  const closeRef = useRef<HTMLButtonElement | null>(null);

  useEffect(() => {
    if (!open) return;
    closeRef.current?.focus();
    const handleKey = (e: globalThis.KeyboardEvent) => {
      if (e.key === "Escape") onClose();
    };
    window.addEventListener("keydown", handleKey);
    return () => window.removeEventListener("keydown", handleKey);
  }, [open, onClose]);

  if (!open) return null;

  const widthClass =
    width === "xl" ? "max-w-2xl" : width === "md" ? "max-w-md" : "max-w-xl";

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-labelledby={titleId}
      className="fixed inset-0 z-50 flex justify-end"
    >
      <div
        className="mc-overlay-in fixed inset-0 bg-[#0B1528]/45"
        onClick={onClose}
        aria-hidden="true"
      />
      <div
        className={`mc-drawer-right-in relative z-10 flex h-full w-full flex-col border-l border-slate-200 bg-white shadow-2xl ${widthClass}`}
      >
        <div className="flex items-start justify-between gap-4 border-b border-slate-200 bg-slate-50/70 px-6 py-4">
          <div className="min-w-0">
            <div className="flex flex-wrap items-center gap-2">
              <h3 id={titleId} className="truncate text-base font-semibold text-slate-900">
                {title}
              </h3>
              {badge}
            </div>
            {subtitle && <p className="mt-0.5 truncate text-xs text-slate-500">{subtitle}</p>}
          </div>
          <button
            ref={closeRef}
            type="button"
            aria-label="Close detail panel"
            onClick={onClose}
            className="rounded-md p-1.5 text-slate-400 transition-colors hover:bg-slate-200/60 hover:text-slate-700 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-indigo-500"
          >
            <AdminIcon name="close" className="h-4 w-4" />
          </button>
        </div>

        <div className="flex-1 overflow-y-auto px-6 py-5">{children}</div>

        {footer && (
          <div className="flex flex-wrap items-center justify-end gap-2 border-t border-slate-200 bg-slate-50/70 px-6 py-3.5">
            {footer}
          </div>
        )}
      </div>
    </div>
  );
}

// ---------------------------------------------------------------------------
// Expandable Section
// ---------------------------------------------------------------------------

export function ExpandableSection({
  title,
  badge,
  defaultOpen = false,
  children,
}: {
  title: string;
  badge?: ReactNode;
  defaultOpen?: boolean;
  children: ReactNode;
}) {
  const [open, setOpen] = useState(defaultOpen);
  return (
    <div className="rounded-lg border border-slate-200/90 bg-white">
      <button
        type="button"
        aria-expanded={open}
        onClick={() => setOpen((prev) => !prev)}
        className="flex w-full items-center justify-between gap-3 px-4 py-3 text-left text-xs font-semibold text-slate-800 transition-colors hover:bg-slate-50/70 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-indigo-500"
      >
        <div className="flex items-center gap-2">
          <span>{title}</span>
          {badge}
        </div>
        <AdminIcon
          name="chevronDown"
          className={`h-4 w-4 text-slate-400 transition-transform duration-150 motion-reduce:transition-none ${
            open ? "rotate-180" : ""
          }`}
        />
      </button>
      {open && <div className="mc-tab-enter border-t border-slate-100 px-4 py-3">{children}</div>}
    </div>
  );
}
