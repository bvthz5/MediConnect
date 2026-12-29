import { useMsal } from "@azure/msal-react";
import { HospitalSelector, StatusBadge } from "@mediconnect/ui";
import { useEffect, useRef, useState } from "react";
import { Outlet, useLocation, useNavigate } from "react-router-dom";
import { useDoctorAuth } from "../auth/useDoctorAuth";
import { BrandMark } from "../components/BrandMark";
import { DoctorNavIcon, type DoctorNavIconName } from "../components/DoctorNavIcons";
import { DoctorNotificationCenter } from "../components/DoctorNotificationCenter";
import { resolveDoctorDisplayName } from "../utils/doctorName";

interface DoctorNavDefinition {
  label: string;
  href: string;
  icon: DoctorNavIconName;
  group: "clinical" | "account";
  plannedPhase?: string;
}

const NAV_ITEMS: DoctorNavDefinition[] = [
  { label: "Overview", href: "/", icon: "overview", group: "clinical" },
  { label: "Daily Schedule", href: "/schedule", icon: "schedule", group: "clinical" },
  { label: "Appointments", href: "/appointments", icon: "appointments", group: "clinical" },
  { label: "Entitled Patients", href: "/patients", icon: "patients", group: "clinical" },
  { label: "Consultations", href: "/consultations", icon: "consultations", group: "clinical" },
  { label: "Prescriptions", href: "/prescriptions", icon: "prescriptions", group: "clinical" },
  { label: "Investigations", href: "/investigations", icon: "investigations", group: "clinical" },
  { label: "Reports & Analytics", href: "/analytics", icon: "analytics", group: "clinical" },
  { label: "Secure Messaging", href: "/messages", icon: "messages", group: "clinical" },
  { label: "Telehealth", href: "/telehealth", icon: "telehealth", group: "clinical", plannedPhase: "Phase 9" },
  { label: "Profile & Leave", href: "/profile", icon: "profile", group: "account" },
  { label: "Settings & Security", href: "/settings", icon: "settings", group: "account" },
];

function getInitials(name: string): string {
  const parts = name.trim().split(/\s+/).filter(Boolean);
  const first = parts[0] ?? "";
  const last = parts[parts.length - 1] ?? "";
  if (!first) return "DR";
  if (parts.length === 1) return first.slice(0, 2).toUpperCase();
  return `${first[0] ?? ""}${last[0] ?? ""}`.toUpperCase();
}

export function DoctorLayout() {
  const location = useLocation();
  const navigate = useNavigate();
  const { instance, accounts } = useMsal();
  const { status, principal, displayName, errorMessage, isSigningIn, signIn, signOut } =
    useDoctorAuth();
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);
  const menuTriggerRef = useRef<HTMLButtonElement | null>(null);
  const drawerCloseRef = useRef<HTMLButtonElement | null>(null);
  const wasMobileMenuOpen = useRef(false);

  const activeAccount = instance.getActiveAccount() ?? accounts[0] ?? null;
  const isAuthorized = status === "authorized";

  useEffect(() => {
    setMobileMenuOpen(false);
  }, [location.pathname]);

  useEffect(() => {
    if (mobileMenuOpen) {
      wasMobileMenuOpen.current = true;
      const prevOverflow = document.body.style.overflow;
      document.body.style.overflow = "hidden";
      drawerCloseRef.current?.focus();
      const onKeyDown = (event: KeyboardEvent) => {
        if (event.key === "Escape") {
          setMobileMenuOpen(false);
        }
      };
      window.addEventListener("keydown", onKeyDown);
      return () => {
        window.removeEventListener("keydown", onKeyDown);
        document.body.style.overflow = prevOverflow;
      };
    }
    if (wasMobileMenuOpen.current) {
      wasMobileMenuOpen.current = false;
      menuTriggerRef.current?.focus();
    }
    return undefined;
  }, [mobileMenuOpen]);

  // Render full-screen login / verification / auth-error pages without the authenticated shell.
  if (!isAuthorized) {
    return <Outlet />;
  }

  const resolvedName = resolveDoctorDisplayName(
    displayName,
    activeAccount?.name,
    activeAccount?.username,
  );
  const sidebarMfaLabel = principal
    ? principal.mfa_verified
      ? "Doctor · MFA Verified"
      : principal.mfa_required
        ? "Doctor · MFA Required"
        : "Doctor · MFA Not Required"
    : "Doctor · Session Active";
  const currentNav = NAV_ITEMS.find((item) => item.href === location.pathname) ?? {
    label: "Overview",
    href: "/",
    icon: "overview" as const,
    group: "clinical" as const,
  };
  const clinicalItems = NAV_ITEMS.filter((item) => item.group === "clinical");
  const accountItems = NAV_ITEMS.filter((item) => item.group === "account");

  const renderNavList = (items: DoctorNavDefinition[], heading: string) => (
    <div className="space-y-1">
      <p className="px-3 pb-1 text-[11px] font-semibold uppercase tracking-[0.08em] text-[#8793A5]">
        {heading}
      </p>
      {items.map((item) => {
        const active = location.pathname === item.href;
        return (
          <button
            key={item.href}
            type="button"
            onClick={() => navigate(item.href)}
            aria-current={active ? "page" : undefined}
            className={`group flex min-h-[44px] w-full items-center justify-between rounded-xl px-3 py-2.5 text-left text-[13.5px] font-medium transition-colors duration-150 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#0B6F70] motion-reduce:transition-none ${active
              ? "bg-[#EAF7F5] text-[#0B6F70]"
              : "text-[#475569] hover:bg-slate-50 hover:text-[#172338]"
              }`}
          >
            <span className="flex min-w-0 items-center gap-2.5">
              <span
                className={`shrink-0 transition-colors duration-150 motion-reduce:transition-none ${active ? "text-[#0B6F70]" : "text-[#8793A5] group-hover:text-[#172338]"
                  }`}
              >
                <DoctorNavIcon name={item.icon} />
              </span>
              <span className="truncate">{item.label}</span>
            </span>
            {item.plannedPhase && (
              <span
                className={`ml-2 shrink-0 rounded-md px-1.5 py-0.5 text-[10px] font-medium ${active
                  ? "bg-white/80 text-[#075557]"
                  : "bg-slate-100 text-[#66758A]"
                  }`}
              >
                {item.plannedPhase}
              </span>
            )}
          </button>
        );
      })}
    </div>
  );

  const sidebarContent = (
    <div className="flex h-full flex-col bg-white">
      <div className="flex items-center gap-3 border-b border-[#E5EAF0] px-5 py-4">
        <BrandMark className="h-9 w-9 rounded-lg" />
        <div className="min-w-0">
          <p className="truncate text-sm font-semibold tracking-tight text-[#14243A]">
            MediConnect
          </p>
          <p className="truncate text-[11px] font-medium text-[#66758A]">
            Doctor Workspace
          </p>
        </div>
      </div>

      <nav
        aria-label="Doctor Portal Navigation"
        className="flex-1 space-y-6 overflow-y-auto px-3 py-5"
      >
        {renderNavList(clinicalItems, "Clinical Workspace")}
        {renderNavList(accountItems, "Account & Availability")}
      </nav>

      <div className="border-t border-[#E5EAF0] p-3">
        <div className="flex items-center justify-between gap-2 rounded-xl bg-[#F5F7F9] px-3 py-2.5">
          <div className="flex min-w-0 items-center gap-2.5">
            <div
              aria-hidden="true"
              className="flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-[#14243A] text-xs font-semibold text-white"
            >
              {getInitials(resolvedName)}
            </div>
            <div className="min-w-0">
              <p className="truncate text-xs font-semibold text-[#172338]">{resolvedName}</p>
              <p className="truncate text-[11px] text-[#66758A]">{sidebarMfaLabel}</p>
            </div>
          </div>
        </div>
      </div>
    </div>
  );

  return (
    <div className="flex min-h-screen bg-[#F5F7F9] text-[#172338]">
      {/* Desktop Sidebar */}
      <aside className="hidden w-64 shrink-0 border-r border-[#E5EAF0] bg-white lg:flex lg:flex-col">
        <div className="sticky top-0 h-screen">{sidebarContent}</div>
      </aside>

      {/* Mobile Navigation Drawer */}
      {mobileMenuOpen && (
        <div
          id="doctor-mobile-drawer"
          className="fixed inset-0 z-50 flex lg:hidden"
          role="dialog"
          aria-modal="true"
          aria-label="Doctor navigation menu"
        >
          <div
            className="fixed inset-0 bg-[#14243A]/40 backdrop-blur-[1px]"
            onClick={() => setMobileMenuOpen(false)}
            aria-hidden="true"
          />
          <aside className="relative z-10 flex w-72 max-w-[85vw] flex-col border-r border-[#E5EAF0] bg-white shadow-xl">
            <div className="flex items-center justify-end border-b border-[#E5EAF0] px-4 py-2">
              <button
                ref={drawerCloseRef}
                type="button"
                onClick={() => setMobileMenuOpen(false)}
                aria-label="Close navigation menu"
                className="inline-flex h-11 w-11 items-center justify-center rounded-lg text-[#66758A] hover:bg-slate-100 hover:text-[#172338] focus-visible:outline-2 focus-visible:outline-[#0B6F70]"
              >
                <svg className="h-5 w-5" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" aria-hidden="true">
                  <path strokeLinecap="round" strokeLinejoin="round" d="M6 18L18 6M6 6l12 12" />
                </svg>
              </button>
            </div>
            <div className="flex-1 overflow-y-auto">{sidebarContent}</div>
          </aside>
        </div>
      )}

      {/* Main Column */}
      <div className="flex min-w-0 flex-1 flex-col">
        <header className="sticky top-0 z-30 border-b border-[#E5EAF0] bg-white/95 backdrop-blur-sm">
          <div className="mx-auto flex max-w-6xl items-center justify-between gap-3 px-4 py-3 sm:px-6 lg:px-8">
            <div className="flex min-w-0 items-center gap-3">
              <button
                ref={menuTriggerRef}
                type="button"
                onClick={() => setMobileMenuOpen(true)}
                aria-label="Open navigation menu"
                aria-expanded={mobileMenuOpen}
                aria-controls="doctor-mobile-drawer"
                className="inline-flex h-11 w-11 items-center justify-center rounded-lg border border-[#E5EAF0] bg-white text-[#172338] hover:bg-slate-50 focus-visible:outline-2 focus-visible:outline-[#0B6F70] lg:hidden"
              >
                <svg className="h-5 w-5" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" aria-hidden="true">
                  <path strokeLinecap="round" strokeLinejoin="round" d="M4 6h16M4 12h16M4 18h16" />
                </svg>
              </button>
              <div className="min-w-0">
                <p className="text-[11px] font-medium text-[#66758A]">Doctor Portal</p>
                <h1 className="truncate text-base font-semibold tracking-tight text-[#14243A]">
                  {currentNav.label}
                </h1>
              </div>
            </div>

            <div className="flex flex-wrap items-center justify-end gap-2.5">
              <HospitalSelector />
              <DoctorNotificationCenter />
              {isSigningIn ? (
                <StatusBadge tone="neutral">Authenticating...</StatusBadge>
              ) : (
                <>
                  <span className="hidden text-xs font-medium text-[#475569] sm:inline">
                    {resolvedName}
                  </span>
                  {isAuthorized ? (
                    <button
                      type="button"
                      onClick={() => void signOut()}
                      className="rounded-lg border border-[#E5EAF0] bg-white px-3 py-1.5 text-xs font-medium text-[#172338] transition-colors duration-150 hover:bg-slate-50 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#0B6F70] motion-reduce:transition-none"
                    >
                      Sign Out
                    </button>
                  ) : (
                    <button
                      type="button"
                      onClick={() => void signIn()}
                      className="rounded-lg bg-[#0B6F70] px-3 py-1.5 text-xs font-medium text-white transition-colors duration-150 hover:bg-[#075557] focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#0B6F70] motion-reduce:transition-none"
                    >
                      Sign In
                    </button>
                  )}
                </>
              )}
            </div>
          </div>
        </header>

        <main className="mx-auto w-full max-w-6xl flex-1 px-4 py-6 sm:px-6 lg:px-8">
          {errorMessage && (
            <div
              role="alert"
              className="mb-5 rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-[#C24C5A]"
            >
              {errorMessage}
            </div>
          )}
          <Outlet />
        </main>
      </div>
    </div>
  );
}
