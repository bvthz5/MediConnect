import { useId, type ReactNode } from "react";

export interface DashboardCardProps {
  title: string;
  description?: string;
  action?: ReactNode;
  children: ReactNode;
  className?: string;
  /** Entrance stagger in ms. */
  delayMs?: number;
}

export function DashboardCard({
  title,
  description,
  action,
  children,
  className = "",
  delayMs = 0,
}: DashboardCardProps) {
  const headingId = useId();

  return (
    <section
      aria-labelledby={headingId}
      style={{ animationDelay: `${delayMs}ms` }}
      className={`mc-enter-up rounded-2xl border border-[#E5EAF1] bg-white p-5 shadow-[0_1px_2px_rgba(20,33,61,0.04)] sm:p-6 ${className}`}
    >
      <header className="flex items-start justify-between gap-3">
        <div className="min-w-0">
          <h3 id={headingId} className="text-[15px] font-semibold tracking-tight text-[#14213D]">
            {title}
          </h3>
          {description && <p className="mt-0.5 text-xs text-[#64748B]">{description}</p>}
        </div>
        {action && <div className="shrink-0">{action}</div>}
      </header>
      <div className="mt-5">{children}</div>
    </section>
  );
}
