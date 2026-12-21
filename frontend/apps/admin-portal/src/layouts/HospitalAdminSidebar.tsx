import { useEffect, useRef, type Ref } from "react";
import { NavLink } from "react-router-dom";
import { AdminIcon } from "../components/AdminIcon";
import { getInitials } from "../lib/initials";
import { HOSPITAL_NAV_GROUPS } from "./hospitalNavigation";

export interface HospitalAdminSidebarProps {
  collapsed: boolean;
  onToggleCollapse: () => void;
  mobileOpen: boolean;
  onCloseMobile: () => void;
  hospitalName: string | null;
  hospitalCode: string | null;
  displayName: string | null;
  roles: readonly string[];
  mfaVerified: boolean;
  onSignOut: () => void;
}

function getHospitalMonogram(name: string | null, code: string | null): string {
  if (name && name.trim().length > 0) {
    const words = name.trim().split(/\s+/).filter(Boolean);
    if (words.length >= 2) {
      return `${words[0]?.[0] ?? ""}${words[1]?.[0] ?? ""}`.toUpperCase();
    }
    return name.trim().slice(0, 2).toUpperCase();
  }
  if (code && code.trim().length > 0) {
    return code.trim().slice(0, 2).toUpperCase();
  }
  return "MC";
}

interface SidebarInnerProps {
  collapsed: boolean;
  isMobile: boolean;
  onCloseMobile: () => void;
  hospitalName: string | null;
  hospitalCode: string | null;
  displayName: string | null;
  mfaVerified: boolean;
  onSignOut: () => void;
  closeButtonRef?: Ref<HTMLButtonElement>;
}

function HospitalSidebarInner({
  collapsed,
  isMobile,
  onCloseMobile,
  hospitalName,
  hospitalCode,
  displayName,
  mfaVerified,
  onSignOut,
  closeButtonRef,
}: SidebarInnerProps) {
  const isCollapsed = collapsed && !isMobile;
  const adminName = displayName ?? "Hospital Administrator";
  const monogram = getHospitalMonogram(hospitalName, hospitalCode);
  const titleText = hospitalName ?? "Hospital Workspace";

  return (
    <div className="flex h-full flex-col bg-[#06272E] text-teal-50/90">
      {/* Hospital Identity Header */}
      <div
        className={`flex shrink-0 items-center border-b border-teal-400/15 px-3.5 py-3.5 ${
          isCollapsed ? "justify-center" : "gap-3"
        }`}
      >
        <div
          aria-hidden="true"
          className="flex h-10 w-10 shrink-0 items-center justify-center rounded-lg border border-teal-300/30 bg-[#0C4450] text-xs font-bold tracking-wider text-[#5EEAD4] shadow-sm"
        >
          {monogram}
        </div>
        {!isCollapsed && (
          <div className="min-w-0 flex-1">
            <div className="flex items-center gap-1.5">
              <span className="inline-block h-1.5 w-1.5 shrink-0 rounded-full bg-[#2DD4BF]" />
              <p className="truncate text-[10px] font-semibold uppercase tracking-[0.14em] text-[#5EEAD4]">
                HospitalAdmin Workspace
              </p>
            </div>
            <p
              title={titleText}
              className="mt-0.5 truncate text-[14px] font-semibold leading-tight tracking-tight text-white"
            >
              {titleText}
            </p>
            {hospitalCode && (
              <p className="truncate font-mono text-[10px] text-teal-200/70">
                {hospitalCode} · MediConnect
              </p>
            )}
          </div>
        )}
        {isMobile && (
          <button
            ref={closeButtonRef}
            type="button"
            onClick={onCloseMobile}
            aria-label="Close navigation menu"
            className="rounded-lg p-1.5 text-teal-200/70 transition-colors hover:bg-white/[0.08] hover:text-white focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#2DD4BF]"
          >
            <AdminIcon name="close" className="h-5 w-5" />
          </button>
        )}
      </div>

      {/* 11-Section Hospital Operations Navigation */}
      <nav
        aria-label={isMobile ? "Mobile admin navigation" : "Admin sidebar navigation"}
        className="flex-1 overflow-y-auto overflow-x-hidden px-3 py-4"
      >
        {HOSPITAL_NAV_GROUPS.map((group, groupIndex) => (
          <div key={group.label} className={groupIndex > 0 ? "mt-5" : undefined}>
            {isCollapsed ? (
              groupIndex > 0 && (
                <div aria-hidden="true" className="mx-2 mb-3 h-px bg-teal-400/15" />
              )
            ) : (
              <p className="px-3 pb-1.5 text-[10px] font-semibold uppercase tracking-[0.14em] text-teal-200/50">
                {group.label}
              </p>
            )}
            <div className="space-y-0.5">
              {group.items.map((item) => (
                <NavLink
                  key={item.to}
                  to={item.to}
                  end={item.to === "/hospital/dashboard"}
                  onClick={onCloseMobile}
                  title={isCollapsed ? item.label : undefined}
                  className={({ isActive }) =>
                    [
                      "group relative flex items-center rounded-lg py-2 text-[13px] font-medium transition-colors duration-150 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#2DD4BF]",
                      isCollapsed ? "justify-center px-0" : "gap-3 px-3",
                      isActive
                        ? "bg-[#0E434F] text-white shadow-[inset_0_0_0_1px_rgba(45,212,191,0.22)]"
                        : "text-teal-100/75 hover:bg-white/[0.06] hover:text-white",
                    ].join(" ")
                  }
                >
                  {({ isActive }) => (
                    <>
                      <span
                        aria-hidden="true"
                        className={`absolute left-0 top-1/2 h-5 w-[3px] -translate-y-1/2 rounded-r-full bg-[#2DD4BF] transition-opacity duration-150 ${
                          isActive ? "opacity-100" : "opacity-0"
                        }`}
                      />
                      <AdminIcon
                        name={item.icon}
                        className={`h-[17px] w-[17px] shrink-0 transition-colors ${
                          isActive
                            ? "text-[#2DD4BF]"
                            : "text-teal-200/60 group-hover:text-teal-100"
                        }`}
                      />
                      <span className={isCollapsed ? "sr-only" : "min-w-0 flex-1 truncate"}>
                        {item.label}
                      </span>
                    </>
                  )}
                </NavLink>
              ))}
            </div>
          </div>
        ))}
      </nav>

      {/* Signed-in Operator & Sign Out */}
      <div className="shrink-0 border-t border-teal-400/15 bg-[#052026] p-3">
        <div
          className={`flex items-center rounded-lg border border-teal-400/15 bg-[#09323B] p-2.5 ${
            isCollapsed ? "justify-center" : "gap-2.5"
          }`}
          title={isCollapsed ? adminName : undefined}
        >
          <div
            aria-hidden="true"
            className="flex h-8 w-8 shrink-0 items-center justify-center rounded-md bg-[#0F766E] text-[11px] font-semibold text-white"
          >
            {getInitials(displayName)}
          </div>
          {!isCollapsed && (
            <div className="min-w-0 flex-1">
              <p className="truncate text-xs font-semibold text-white">{adminName}</p>
              <p className="truncate text-[10px] text-teal-200/70">Hospital Operations Admin</p>
              {mfaVerified && (
                <p className="mt-0.5 inline-flex items-center gap-1 text-[10px] font-medium text-[#5EEAD4]">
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
          className="mt-2 flex w-full items-center justify-center gap-2 rounded-lg border border-teal-400/15 px-3 py-1.5 text-xs font-medium text-teal-100/80 transition-colors hover:bg-white/[0.08] hover:text-white focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#2DD4BF]"
        >
          <AdminIcon name="logout" className="h-3.5 w-3.5" />
          <span className={isCollapsed ? "sr-only" : undefined}>Sign Out</span>
        </button>
      </div>
    </div>
  );
}

export function HospitalAdminSidebar({
  collapsed,
  onToggleCollapse,
  mobileOpen,
  onCloseMobile,
  hospitalName,
  hospitalCode,
  displayName,
  mfaVerified,
  onSignOut,
}: HospitalAdminSidebarProps) {
  const closeButtonRef = useRef<HTMLButtonElement | null>(null);

  useEffect(() => {
    if (mobileOpen) {
      closeButtonRef.current?.focus();
    }
  }, [mobileOpen]);

  return (
    <>
      {/* Desktop rail */}
      <aside
        className={`relative z-40 hidden shrink-0 transition-[width] duration-200 ease-[cubic-bezier(0.16,1,0.3,1)] motion-reduce:transition-none lg:block ${
          collapsed ? "w-[72px]" : "w-[264px]"
        }`}
      >
        <div className="sticky top-0 h-screen">
          <HospitalSidebarInner
            collapsed={collapsed}
            isMobile={false}
            onCloseMobile={onCloseMobile}
            hospitalName={hospitalName}
            hospitalCode={hospitalCode}
            displayName={displayName}
            mfaVerified={mfaVerified}
            onSignOut={onSignOut}
          />
          <button
            type="button"
            onClick={onToggleCollapse}
            aria-label={collapsed ? "Expand sidebar" : "Collapse sidebar"}
            aria-expanded={!collapsed}
            className="absolute -right-3.5 top-[22px] z-40 flex h-7 w-7 cursor-pointer items-center justify-center rounded-full border border-teal-200 bg-white text-teal-800 shadow-sm transition-colors hover:border-teal-400 hover:bg-teal-50 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-teal-500"
          >
            <AdminIcon name={collapsed ? "chevronRight" : "chevronLeft"} className="h-3.5 w-3.5" />
          </button>
        </div>
      </aside>

      {/* Mobile slide-over drawer */}
      {mobileOpen && (
        <div
          className="fixed inset-0 z-50 flex lg:hidden"
          role="dialog"
          aria-modal="true"
          aria-label="Hospital navigation"
          onKeyDown={(event) => {
            if (event.key === "Escape") {
              onCloseMobile();
            }
          }}
        >
          <div
            className="mc-overlay-in fixed inset-0 bg-[#041A20]/60"
            onClick={onCloseMobile}
            aria-hidden="true"
          />
          <div className="mc-drawer-in relative z-10 flex h-full w-[280px] max-w-[85vw] flex-col shadow-2xl">
            <HospitalSidebarInner
              collapsed={false}
              isMobile
              onCloseMobile={onCloseMobile}
              hospitalName={hospitalName}
              hospitalCode={hospitalCode}
              displayName={displayName}
              mfaVerified={mfaVerified}
              onSignOut={onSignOut}
              closeButtonRef={closeButtonRef}
            />
          </div>
        </div>
      )}
    </>
  );
}
