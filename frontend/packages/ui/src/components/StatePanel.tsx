import type { ReactNode } from "react";
import { cn } from "../utils/cn";

export type StateVariant = "loading" | "error" | "empty" | "success";

export interface StatePanelProps {
  variant: StateVariant;
  title: string;
  description: string;
  action?: ReactNode;
  className?: string;
}

const VARIANT_CLASSES: Record<StateVariant, string> = {
  loading: "border-slate-200 bg-slate-50 text-slate-700",
  error: "border-rose-200 bg-rose-50 text-rose-900",
  empty: "border-slate-200 bg-white text-slate-700",
  success: "border-emerald-200 bg-emerald-50 text-emerald-900",
};

export function StatePanel({
  variant,
  title,
  description,
  action,
  className,
}: StatePanelProps) {
  const role = variant === "error" ? "alert" : "status";
  return (
    <div
      role={role}
      aria-live={variant === "error" ? "assertive" : "polite"}
      className={cn("rounded-lg border p-4", VARIANT_CLASSES[variant], className)}
    >
      <p className="text-sm font-semibold">{title}</p>
      <p className="mt-1 text-sm opacity-90">{description}</p>
      {action && <div className="mt-3">{action}</div>}
    </div>
  );
}
