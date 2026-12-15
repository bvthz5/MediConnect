import type { ReactNode } from "react";
import { StatusBadge } from "./StatusBadge";

export interface PortalNavItem {
  label: string;
  href: string;
  active?: boolean;
  plannedPhase?: string;
}

export interface PortalShellProps {
  portalName: string;
  portalRoleLabel: string;
  identityProviderLabel: string;
  navItems: PortalNavItem[];
  onNavigate?: (href: string) => void;
  headerRight?: ReactNode;
  children: ReactNode;
}

/**
 * Shared accessible application shell used across Patient, Doctor, and Admin portals.
 * Keeps navigation, landmark roles, and responsive layout consistent without duplicating chrome.
 */
export function PortalShell({
  portalName,
  portalRoleLabel,
  identityProviderLabel,
  navItems,
  onNavigate,
  headerRight,
  children,
}: PortalShellProps) {
  return (
    <div className="min-h-screen bg-slate-50 text-slate-900">
      <a
        href="#main-content"
        className="sr-only focus:not-sr-only focus:fixed focus:left-4 focus:top-4 focus:z-50 focus:rounded-md focus:bg-slate-900 focus:px-3 focus:py-2 focus:text-sm focus:text-white"
      >
        Skip to main content
      </a>

      <header className="border-b border-slate-200 bg-white">
        <div className="mx-auto flex max-w-6xl flex-wrap items-center justify-between gap-4 px-4 py-4 sm:px-6">
          <div className="flex items-center gap-3">
            <div
              aria-hidden="true"
              className="flex h-9 w-9 items-center justify-center rounded-lg bg-[#0f4c5c] text-sm font-bold text-white"
            >
              MC
            </div>
            <div>
              <div className="flex items-center gap-2">
                <span className="text-base font-semibold tracking-tight text-slate-900">
                  MediConnect
                </span>
                <span className="text-slate-300" aria-hidden="true">
                  /
                </span>
                <span className="text-sm font-medium text-[#0f4c5c]">{portalName}</span>
              </div>
              <p className="text-xs text-slate-500">
                Role boundary: {portalRoleLabel} · Identity: {identityProviderLabel}
              </p>
            </div>
          </div>

          <div className="flex items-center gap-3">
            <StatusBadge tone="info">Phase 1 Foundation</StatusBadge>
            {headerRight}
          </div>
        </div>

        <nav
          aria-label={`${portalName} navigation`}
          className="mx-auto flex max-w-6xl gap-1 overflow-x-auto border-t border-slate-100 px-4 py-2 sm:px-6"
        >
          {navItems.map((item) => (
            <a
              key={item.href}
              href={item.href}
              aria-current={item.active ? "page" : undefined}
              onClick={(event) => {
                if (onNavigate) {
                  event.preventDefault();
                  onNavigate(item.href);
                }
              }}
              className={
                item.active
                  ? "inline-flex items-center gap-2 rounded-md bg-[#0f4c5c] px-3 py-1.5 text-sm font-medium text-white"
                  : "inline-flex items-center gap-2 rounded-md px-3 py-1.5 text-sm font-medium text-slate-700 hover:bg-slate-100"
              }
            >
              <span>{item.label}</span>
              {item.plannedPhase && (
                <span className="rounded bg-black/10 px-1.5 py-0.5 text-[10px] font-normal">
                  {item.plannedPhase}
                </span>
              )}
            </a>
          ))}
        </nav>
      </header>

      <main id="main-content" className="mx-auto max-w-6xl px-4 py-8 sm:px-6">
        {children}
      </main>
    </div>
  );
}
