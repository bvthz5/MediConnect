import { StatusBadge } from "@mediconnect/ui";
import { useState } from "react";

export interface AdminHeaderProps {
  pageTitle: string;
  displayName: string | null;
  onOpenMobileMenu: () => void;
  onSignOut: () => void;
}

export function AdminHeader({
  pageTitle,
  displayName,
  onOpenMobileMenu,
  onSignOut,
}: AdminHeaderProps) {
  const [menuOpen, setMenuOpen] = useState(false);

  return (
    <header className="sticky top-0 z-30 border-b border-slate-200 bg-white/95 backdrop-blur-xs">
      <div className="flex h-16 items-center justify-between gap-4 px-4 sm:px-6 lg:px-8">
        <div className="flex items-center gap-3">
          <button
            type="button"
            onClick={onOpenMobileMenu}
            aria-label="Open navigation menu"
            className="inline-flex rounded-md border border-slate-200 p-2 text-slate-600 hover:bg-slate-50 lg:hidden"
          >
            <svg className="h-5 w-5" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
              <path d="M4 6h16M4 12h16M4 18h16" />
            </svg>
          </button>

          <div>
            <nav aria-label="Breadcrumb" className="text-xs text-slate-500">
              <span>MediConnect Admin</span>
              <span className="mx-1.5" aria-hidden="true">
                /
              </span>
              <span className="font-medium text-teal-700">{pageTitle}</span>
            </nav>
            <h1 className="text-base font-semibold tracking-tight text-slate-900 sm:text-lg">
              {pageTitle}
            </h1>
          </div>
        </div>

        <div
          className="relative flex items-center gap-3"
          onKeyDown={(event) => {
            if (event.key === "Escape" && menuOpen) {
              setMenuOpen(false);
            }
          }}
        >
          <StatusBadge tone="success">MFA Verified</StatusBadge>

          <button
            type="button"
            aria-expanded={menuOpen}
            aria-haspopup="menu"
            onClick={() => setMenuOpen((prev) => !prev)}
            className="flex items-center gap-2 rounded-lg border border-slate-200 bg-slate-50 px-3 py-1.5 text-xs font-medium text-slate-800 transition hover:bg-slate-100"
          >
            <span className="flex h-6 w-6 items-center justify-center rounded-full bg-[#0B132B] text-[10px] font-bold text-white">
              {(displayName ?? "HA").slice(0, 2).toUpperCase()}
            </span>
            <span className="hidden sm:inline">{displayName ?? "Hospital Admin"}</span>
            <svg className="h-3.5 w-3.5 text-slate-500" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
              <path d="M6 9l6 6 6-6" />
            </svg>
          </button>

          {menuOpen && (
            <div
              role="menu"
              aria-label="Admin user menu"
              className="absolute right-0 top-12 w-56 rounded-xl border border-slate-200 bg-white p-2 shadow-lg"
            >
              <div className="border-b border-slate-100 px-3 py-2">
                <p className="truncate text-xs font-semibold text-slate-900">
                  {displayName ?? "Hospital Admin"}
                </p>
                <p className="text-[11px] text-slate-500">Role: Admin · Entra ID + MFA</p>
              </div>
              <button
                type="button"
                role="menuitem"
                onClick={() => {
                  setMenuOpen(false);
                  onSignOut();
                }}
                className="mt-1 flex w-full items-center rounded-lg px-3 py-2 text-left text-xs font-medium text-rose-700 hover:bg-rose-50"
              >
                Sign Out
              </button>
            </div>
          )}
        </div>
      </div>
    </header>
  );
}
