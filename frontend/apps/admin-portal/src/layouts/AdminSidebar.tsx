import { useEffect, useRef, type Ref } from "react";
import { NavLink } from "react-router-dom";
import { AdminIcon } from "../components/AdminIcon";
import { BrandMark } from "../components/BrandMark";
import { getInitials } from "../lib/initials";
import { HOSPITAL_NAV_GROUPS } from "./hospitalNavigation";
import type { AdminNavGroup } from "./platformNavigation";

export interface AdminSidebarProps {
  collapsed: boolean;
  onToggleCollapse: () => void;
  mobileOpen: boolean;
  onCloseMobile: () => void;
  displayName: string | null;
  roles: readonly string[];
  mfaVerified: boolean;
  onSignOut: () => void;
  navGroups?: readonly AdminNavGroup[];
  workspaceSubtitle?: string;
  accentTone?: "teal" | "indigo";
}

interface SidebarContentProps {
  collapsed: boolean;
  isMobile: boolean;
  onCloseMobile: () => void;
  displayName: string | null;
  roles: readonly string[];
  mfaVerified: boolean;
  onSignOut: () => void;
  navGroups: readonly AdminNavGroup[];
  workspaceSubtitle?: string;
  accentTone: "teal" | "indigo";
  closeButtonRef?: Ref<HTMLButtonElement>;
}

function SidebarContent({
  collapsed,
  isMobile,
  onCloseMobile,
  displayName,
  roles,
  mfaVerified,
  onSignOut,
  navGroups,
  workspaceSubtitle,
  accentTone,
  closeButtonRef,
}: SidebarContentProps) {
  const isCollapsed = collapsed && !isMobile;
  const name = displayName ?? "Administrator";
  const roleBadge = workspaceSubtitle ?? (roles.length > 0 ? roles.join(", ") : "Administrator");
  const barColor = accentTone === "indigo" ? "bg-indigo-400" : "bg-teal-400";
  const iconColor = accentTone === "indigo" ? "text-indigo-300" : "text-teal-300";

  return (
    <div className="flex h-full flex-col bg-[#0B1528] text-slate-200">
      {/* Brand */}
      <div
        className={`flex h-16 shrink-0 items-center border-b border-white/10 px-4 ${
          isCollapsed ? "justify-center" : "gap-3"
        }`}
      >
        <BrandMark />
        {!isCollapsed && (
          <div className="min-w-0 flex-1">
            <p className="truncate text-[15px] font-semibold leading-tight tracking-tight text-white">
              MediConnect
            </p>
            <p className="truncate text-[11px] text-slate-400">{roleBadge}</p>
          </div>
        )}
        {isMobile && (
          <button
            ref={closeButtonRef}
            type="button"
            onClick={onCloseMobile}
            aria-label="Close navigation menu"
            className="rounded-lg p-1.5 text-slate-400 transition-colors hover:bg-white/[0.06] hover:text-white focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-teal-400/70"
          >
            <AdminIcon name="close" className="h-5 w-5" />
          </button>
        )}
      </div>

      {/* Navigation */}
      <nav
        aria-label={isMobile ? "Mobile admin navigation" : "Admin sidebar navigation"}
        className="flex-1 overflow-y-auto overflow-x-hidden px-3 py-4"
      >
        {navGroups.map((group, groupIndex) => (
          <div key={group.label} className={groupIndex > 0 ? "mt-5" : undefined}>
            {isCollapsed ? (
              groupIndex > 0 && <div aria-hidden="true" className="mx-2 mb-3 h-px bg-white/10" />
            ) : (
              <p className="px-3 pb-2 text-[10px] font-semibold uppercase tracking-[0.14em] text-slate-500">
                {group.label}
              </p>
            )}
            <div className="space-y-0.5">
              {group.items.map((item) => (
                <NavLink
                  key={item.to}
                  to={item.to}
                  end={item.to === "/"}
                  onClick={onCloseMobile}
                  title={isCollapsed ? item.label : undefined}
                  className={({ isActive }) =>
                    [
                      "group relative flex items-center rounded-lg py-2.5 text-[13px] font-medium transition-colors duration-200 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-teal-400/70",
                      isCollapsed ? "justify-center px-0" : "gap-3 px-3",
                      isActive
                        ? "bg-white/[0.08] text-white"
                        : "text-slate-400 hover:bg-white/[0.04] hover:text-slate-100",
                    ].join(" ")
                  }
                >
                  {({ isActive }) => (
                    <>
                      <span
                        aria-hidden="true"
                        className={`absolute left-0 top-1/2 h-5 w-[3px] -translate-y-1/2 rounded-r-full ${barColor} transition-opacity duration-200 ${
                          isActive ? "opacity-100" : "opacity-0"
                        }`}
                      />
                      <AdminIcon
                        name={item.icon}
                        className={`h-[18px] w-[18px] shrink-0 transition-colors ${
                          isActive ? iconColor : "text-slate-500 group-hover:text-slate-300"
                        }`}
                      />
                      <span className={isCollapsed ? "sr-only" : "min-w-0 flex-1 truncate"}>
                        {item.label}
                      </span>
                      {!isCollapsed && item.badge && (
                        <span className="rounded border border-white/10 px-1.5 py-px text-[10px] font-medium text-slate-500">
                          {item.badge}
                        </span>
                      )}
                    </>
                  )}
                </NavLink>
              ))}
            </div>
          </div>
        ))}
      </nav>

      {/* Admin identity & Sign Out */}
      <div className="shrink-0 border-t border-white/10 p-3">
        <div
          className={`flex items-center rounded-xl bg-white/[0.04] p-2.5 ${
            isCollapsed ? "justify-center" : "gap-3"
          }`}
          title={isCollapsed ? name : undefined}
        >
          <div
            aria-hidden="true"
            className="flex h-9 w-9 shrink-0 items-center justify-center rounded-full bg-gradient-to-br from-teal-500 to-teal-700 text-xs font-semibold text-white"
          >
            {getInitials(displayName)}
          </div>
          {!isCollapsed && (
            <div className="min-w-0">
              <p className="truncate text-xs font-semibold text-white">{name}</p>
              <p className="text-[11px] text-slate-400">Workforce Entra ID</p>
              {mfaVerified && (
                <p className="mt-0.5 inline-flex items-center gap-1 text-[11px] font-medium text-teal-300">
                  <AdminIcon name="shieldCheck" className="h-3 w-3" />
                  MFA Verified
                </p>
              )}
            </div>
          )}
        </div>
        <button
          type="button"
          onClick={onSignOut}
          className="mt-2 flex w-full items-center justify-center gap-2 rounded-lg border border-white/10 px-3 py-2 text-xs font-medium text-slate-300 transition-colors hover:bg-white/[0.06] hover:text-white focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-teal-400/70"
        >
          <AdminIcon name="logout" className="h-4 w-4" />
          <span className={isCollapsed ? "sr-only" : undefined}>Sign Out</span>
        </button>
      </div>
    </div>
  );
}

export function AdminSidebar({
  collapsed,
  onToggleCollapse,
  mobileOpen,
  onCloseMobile,
  displayName,
  roles,
  mfaVerified,
  onSignOut,
  navGroups = HOSPITAL_NAV_GROUPS,
  workspaceSubtitle,
  accentTone = "teal",
}: AdminSidebarProps) {
  const closeButtonRef = useRef<HTMLButtonElement | null>(null);

  useEffect(() => {
    if (mobileOpen) {
      closeButtonRef.current?.focus();
    }
  }, [mobileOpen]);

  return (
    <>
      {/* Desktop sidebar */}
      <aside
        className={`relative z-40 hidden shrink-0 transition-[width] duration-200 ease-[cubic-bezier(0.16,1,0.3,1)] motion-reduce:transition-none lg:block ${
          collapsed ? "w-[72px]" : "w-[256px]"
        }`}
      >
        <div className="sticky top-0 h-screen">
          <SidebarContent
            collapsed={collapsed}
            isMobile={false}
            onCloseMobile={onCloseMobile}
            displayName={displayName}
            roles={roles}
            mfaVerified={mfaVerified}
            onSignOut={onSignOut}
            navGroups={navGroups}
            workspaceSubtitle={workspaceSubtitle}
            accentTone={accentTone}
          />
          <button
            type="button"
            onClick={onToggleCollapse}
            aria-label={collapsed ? "Expand sidebar" : "Collapse sidebar"}
            aria-expanded={!collapsed}
            className="absolute -right-3.5 top-[18px] z-40 flex h-7 w-7 cursor-pointer items-center justify-center rounded-full border border-[#E5EAF1] bg-white text-slate-600 shadow-md transition-colors hover:border-teal-300 hover:text-teal-700 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-teal-500"
          >
            <AdminIcon name={collapsed ? "chevronRight" : "chevronLeft"} className="h-3.5 w-3.5" />
          </button>
        </div>
      </aside>

      {/* Mobile drawer */}
      {mobileOpen && (
        <div
          className="fixed inset-0 z-50 flex lg:hidden"
          role="dialog"
          aria-modal="true"
          aria-label="Admin navigation"
          onKeyDown={(event) => {
            if (event.key === "Escape") {
              onCloseMobile();
            }
          }}
        >
          <div
            className="mc-overlay-in fixed inset-0 bg-[#0B1428]/60"
            onClick={onCloseMobile}
            aria-hidden="true"
          />
          <div className="mc-drawer-in relative z-10 h-full w-[272px] max-w-[85vw] shadow-2xl">
            <SidebarContent
              collapsed={false}
              isMobile
              onCloseMobile={onCloseMobile}
              displayName={displayName}
              roles={roles}
              mfaVerified={mfaVerified}
              onSignOut={onSignOut}
              navGroups={navGroups}
              workspaceSubtitle={workspaceSubtitle}
              accentTone={accentTone}
              closeButtonRef={closeButtonRef}
            />
          </div>
        </div>
      )}
    </>
  );
}
