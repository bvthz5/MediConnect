import type { ReactNode } from "react";
import { cn } from "../utils/cn";

export interface SurfaceCardProps {
  title?: string;
  description?: string;
  action?: ReactNode;
  children: ReactNode;
  className?: string;
}

export function SurfaceCard({
  title,
  description,
  action,
  children,
  className,
}: SurfaceCardProps) {
  return (
    <section
      className={cn(
        "rounded-xl border border-slate-200 bg-white p-6 shadow-xs",
        className,
      )}
    >
      {(title || description || action) && (
        <header className="mb-4 flex flex-wrap items-start justify-between gap-3">
          <div>
            {title && <h2 className="text-base font-semibold text-slate-900">{title}</h2>}
            {description && <p className="mt-1 text-sm text-slate-600">{description}</p>}
          </div>
          {action}
        </header>
      )}
      {children}
    </section>
  );
}
