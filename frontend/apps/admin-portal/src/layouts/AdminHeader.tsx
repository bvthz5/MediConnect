import { HospitalSelector } from "@mediconnect/ui";
import { Fragment, useEffect, useRef, useState, type ReactNode } from "react";
import { Link } from "react-router-dom";
import { AdminIcon } from "../components/AdminIcon";
import { getInitials } from "../lib/initials";
import type { PlatformBreadcrumbSegment } from "./platformNavigation";

export interface AdminHeaderProps {
  pageTitle: string;
  pageDescription?: string;
  workspaceLabel?: string;
  breadcrumbs?: readonly PlatformBreadcrumbSegment[];
  headerActions?: ReactNode;
  showHospitalSelector?: boolean;
  canSwitchWorkspace?: boolean;
  onSwitchWorkspace?: () => void;
  displayName: string | null;
  roles: readonly string[];
  mfaVerified: boolean;
  onOpenMobileMenu: () => void;
  onSignOut: () => void;
}

export function AdminHeader({
  pageTitle,
  pageDescription,
  workspaceLabel = "MediConnect Admin",
  breadcrumbs,
  headerActions,
  showHospitalSelector = true,
  canSwitchWorkspace = false,
  onSwitchWorkspace,
  displayName,
  roles,
  mfaVerified,
  onOpenMobileMenu,
  onSignOut,
}: AdminHeaderProps) {
  const [menuOpen, setMenuOpen] = useState(false);
  const menuContainerRef = useRef<HTMLDivElement | null>(null);
  const name = displayName ?? "Administrator";
  const roleLabel = roles.length > 0 ? roles.join(", ") : "Unassigned";

  useEffect(() => {
    if (!menuOpen) {
      return;
    }
    const handlePointerDown = (event: PointerEvent) => {
      if (menuContainerRef.current && !menuContainerRef.current.contains(event.target as Node)) {
        setMenuOpen(false);
      }
    };
    document.addEventListener("pointerdown", handlePointerDown);
    return () => document.removeEventListener("pointerdown", handlePointerDown);
  }, [menuOpen]);

  return (
    <header className="sticky top-0 z-30 border-b border-slate-200/90 bg-white">
      <div className="flex h-16 items-center justify-between gap-4 px-4 sm:px-6 lg:px-8">
        <div className="flex min-w-0 items-center gap-3">
          <button
            type="button"
            onClick={onOpenMobileMenu}
            aria-label="Open navigation menu"
            className="inline-flex shrink-0 rounded-lg border border-slate-200 p-2 text-slate-600 transition-colors hover:bg-slate-50 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-teal-500 lg:hidden"
          >
            <AdminIcon name="menu" className="h-5 w-5" />
          </button>

          <div className="min-w-0">
            <nav
              aria-label="Breadcrumb"
              className="flex min-w-0 items-center overflow-hidden whitespace-nowrap text-xs text-slate-500"
            >
              {breadcrumbs && breadcrumbs.length > 0 ? (
                breadcrumbs.map((seg, idx) => {
                  const isLast = idx === breadcrumbs.length - 1;
                  return (
                    <Fragment key={`${seg.label}-${idx}`}>
                      {idx > 0 && (
                        <span className="mx-1.5 shrink-0 text-slate-300" aria-hidden="true">
                          /
                        </span>
                      )}
                      {seg.to && !isLast ? (
                        <Link
                          to={seg.to}
                          className="truncate transition-colors hover:text-slate-800 hover:underline"
                        >
                          {seg.label}
                        </Link>
                      ) : (
                        <span
                          className={
                            isLast ? "truncate font-medium text-teal-700" : "truncate"
                          }
                        >
                          {seg.label}
                        </span>
                      )}
                    </Fragment>
                  );
                })
              ) : (
                <>
                  <span className="truncate">{workspaceLabel}</span>
                  <span className="mx-1.5 shrink-0" aria-hidden="true">
                    /
                  </span>
                  <span className="truncate font-medium text-teal-700">{pageTitle}</span>
                </>
              )}
            </nav>
            <h1 className="truncate text-base font-semibold tracking-tight text-slate-900 sm:text-[17px]">
              {pageTitle}
            </h1>
            {pageDescription && (
              <p className="hidden truncate text-[11px] text-slate-500 xl:block">
                {pageDescription}
              </p>
            )}
          </div>
        </div>

        <div
          ref={menuContainerRef}
          className="relative flex shrink-0 items-center gap-2.5"
          onKeyDown={(event) => {
            if (event.key === "Escape" && menuOpen) {
              setMenuOpen(false);
            }
          }}
        >
          {showHospitalSelector && <HospitalSelector className="hidden sm:inline-flex" />}
          {canSwitchWorkspace && onSwitchWorkspace && (
            <button
              type="button"
              onClick={onSwitchWorkspace}
              className="hidden rounded-lg border border-slate-200 bg-slate-50 px-2.5 py-1.5 text-xs font-medium text-slate-700 transition-colors hover:bg-slate-100 sm:inline-flex"
            >
              Switch Workspace
            </button>
          )}
          {mfaVerified && (
            <span className="hidden items-center gap-1.5 rounded-md border border-teal-200/80 bg-teal-50/70 px-2.5 py-1 text-[11px] font-semibold text-teal-800 md:inline-flex">
              <AdminIcon name="shieldCheck" className="h-3.5 w-3.5 text-teal-700" />
              MFA Verified
            </span>
          )}
          {headerActions}

          <button
            type="button"
            aria-expanded={menuOpen}
            aria-haspopup="menu"
            aria-label={`Admin menu: ${name}`}
            onClick={() => setMenuOpen((prev) => !prev)}
            className="flex items-center gap-2 rounded-lg border border-slate-200 bg-white py-1 pl-1.5 pr-2.5 text-xs font-medium text-slate-900 transition-colors hover:bg-slate-50 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-indigo-500"
          >
            <span
              aria-hidden="true"
              className="flex h-7 w-7 items-center justify-center rounded-md bg-[#0B1528] text-[10px] font-semibold text-white"
            >
              {getInitials(displayName)}
            </span>
            <span className="hidden max-w-[140px] truncate sm:inline">{name}</span>
            <AdminIcon
              name="chevronDown"
              className={`h-3.5 w-3.5 text-slate-500 transition-transform duration-150 motion-reduce:transition-none ${
                menuOpen ? "rotate-180" : ""
              }`}
            />
          </button>

          {menuOpen && (
            <div
              role="menu"
              aria-label="Admin user menu"
              className="mc-menu-in absolute right-0 top-12 z-50 w-64 rounded-xl border border-slate-200 bg-white p-2 shadow-[0_18px_40px_-16px_rgba(15,23,42,0.28)]"
            >
              <div className="border-b border-slate-100 px-3 pb-3 pt-2">
                <p className="truncate text-xs font-semibold text-slate-900">{name}</p>
                <p className="mt-0.5 text-[11px] text-slate-500">
                  Role: {roleLabel} · Workforce Entra ID
                </p>
                {mfaVerified && (
                  <p className="mt-1.5 inline-flex items-center gap-1 text-[11px] font-medium text-teal-700">
                    <AdminIcon name="shieldCheck" className="h-3 w-3" />
                    MFA verified by server
                  </p>
                )}
              </div>
              {canSwitchWorkspace && onSwitchWorkspace && (
                <button
                  type="button"
                  role="menuitem"
                  onClick={() => {
                    setMenuOpen(false);
                    onSwitchWorkspace();
                  }}
                  className="mt-1 flex w-full items-center gap-2 rounded-lg px-3 py-2 text-left text-xs font-medium text-slate-700 transition-colors hover:bg-slate-50 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-indigo-500"
                >
                  <AdminIcon name="sliders" className="h-4 w-4" />
                  Switch Workspace
                </button>
              )}
              <button
                type="button"
                role="menuitem"
                onClick={() => {
                  setMenuOpen(false);
                  onSignOut();
                }}
                className="mt-1 flex w-full items-center gap-2 rounded-lg px-3 py-2 text-left text-xs font-medium text-rose-700 transition-colors hover:bg-rose-50 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-rose-400"
              >
                <AdminIcon name="logout" className="h-4 w-4" />
                Sign Out
              </button>
            </div>
          )}
        </div>
      </div>
    </header>
  );
}
