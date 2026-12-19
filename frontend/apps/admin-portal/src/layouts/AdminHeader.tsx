import { HospitalSelector } from "@mediconnect/ui";
import { useEffect, useRef, useState } from "react";
import { AdminIcon } from "../components/AdminIcon";
import { getInitials } from "../lib/initials";

export interface AdminHeaderProps {
  pageTitle: string;
  pageDescription?: string;
  workspaceLabel?: string;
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
    <header className="sticky top-0 z-30 border-b border-[#E5EAF1] bg-white/90 backdrop-blur-sm">
      <div className="flex h-16 items-center justify-between gap-4 px-4 sm:px-6 lg:px-8">
        <div className="flex min-w-0 items-center gap-3">
          <button
            type="button"
            onClick={onOpenMobileMenu}
            aria-label="Open navigation menu"
            className="inline-flex shrink-0 rounded-lg border border-[#E5EAF1] p-2 text-slate-600 transition-colors hover:bg-slate-50 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-teal-500 lg:hidden"
          >
            <AdminIcon name="menu" className="h-5 w-5" />
          </button>

          <div className="min-w-0">
            <nav aria-label="Breadcrumb" className="text-xs text-[#64748B]">
              <span>{workspaceLabel}</span>
              <span className="mx-1.5" aria-hidden="true">
                /
              </span>
              <span className="font-medium text-teal-700">{pageTitle}</span>
            </nav>
            <h1 className="truncate text-base font-semibold tracking-tight text-[#14213D] sm:text-lg">
              {pageTitle}
            </h1>
            {pageDescription && (
              <p className="hidden truncate text-xs text-[#64748B] md:block">{pageDescription}</p>
            )}
          </div>
        </div>

        <div
          ref={menuContainerRef}
          className="relative flex shrink-0 items-center gap-3"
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
              className="hidden rounded-lg border border-slate-200 bg-slate-50 px-2.5 py-1 text-xs font-medium text-slate-700 transition-colors hover:bg-slate-100 sm:inline-flex"
            >
              Switch Workspace
            </button>
          )}
          {mfaVerified && (
            <span className="hidden items-center gap-1.5 rounded-full border border-emerald-200 bg-emerald-50 px-2.5 py-1 text-xs font-medium text-emerald-800 sm:inline-flex">
              <AdminIcon name="shieldCheck" className="h-3.5 w-3.5" />
              MFA Verified
            </span>
          )}

          <button
            type="button"
            aria-expanded={menuOpen}
            aria-haspopup="menu"
            aria-label={`Admin menu: ${name}`}
            onClick={() => setMenuOpen((prev) => !prev)}
            className="flex items-center gap-2 rounded-xl border border-[#E5EAF1] bg-white py-1.5 pl-1.5 pr-2.5 text-xs font-medium text-[#14213D] transition-colors hover:bg-slate-50 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-teal-500"
          >
            <span
              aria-hidden="true"
              className="flex h-7 w-7 items-center justify-center rounded-full bg-[#0B1428] text-[10px] font-semibold text-white"
            >
              {getInitials(displayName)}
            </span>
            <span className="hidden max-w-[140px] truncate sm:inline">{name}</span>
            <AdminIcon
              name="chevronDown"
              className={`h-3.5 w-3.5 text-slate-500 transition-transform duration-200 motion-reduce:transition-none ${
                menuOpen ? "rotate-180" : ""
              }`}
            />
          </button>

          {menuOpen && (
            <div
              role="menu"
              aria-label="Admin user menu"
              className="mc-menu-in absolute right-0 top-12 w-64 rounded-xl border border-[#E5EAF1] bg-white p-2 shadow-[0_18px_40px_-16px_rgba(20,33,61,0.28)]"
            >
              <div className="border-b border-[#EEF2F7] px-3 pb-3 pt-2">
                <p className="truncate text-xs font-semibold text-[#14213D]">{name}</p>
                <p className="mt-0.5 text-[11px] text-[#64748B]">
                  Role: {roleLabel} · Workforce Entra ID
                </p>
                {mfaVerified && (
                  <p className="mt-1.5 inline-flex items-center gap-1 text-[11px] font-medium text-emerald-700">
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
                  className="mt-1 flex w-full items-center gap-2 rounded-lg px-3 py-2 text-left text-xs font-medium text-slate-700 transition-colors hover:bg-slate-50 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-teal-500"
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
