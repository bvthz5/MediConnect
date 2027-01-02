import { HospitalSelector, useTenantContext } from "@mediconnect/ui";
import { useQuery } from "@tanstack/react-query";
import { useEffect, useState, type ComponentType } from "react";
import { Link, Outlet, useLocation, useNavigate } from "react-router-dom";
import { usePatientAuth } from "../auth/PatientAuthContext";
import { BrandMark } from "../components/ui/BrandMark";
import {
  BellIcon,
  CalendarIcon,
  FileTextIcon,
  HelpCircleIcon,
  HomeIcon,
  HospitalIcon,
  LogOutIcon,
  MenuIcon,
  PillIcon,
  SettingsIcon,
  SparklesIcon,
  StethoscopeIcon,
  UserIcon,
  VideoIcon,
  XIcon,
  type IconProps,
} from "../components/ui/Icons";
import { Alert, Avatar } from "../components/ui/Primitives";
import { getEffectivePatientAccessToken, patientApiClient } from "../lib/api";

interface NavItem {
  label: string;
  mobileLabel: string;
  href: string;
  icon: ComponentType<IconProps>;
  showBadge?: boolean;
}

const PRIMARY_NAV_ITEMS: NavItem[] = [
  { label: "Overview", mobileLabel: "Home", href: "/dashboard", icon: HomeIcon },
  { label: "Hospitals", mobileLabel: "Hospitals", href: "/hospitals", icon: HospitalIcon },
  { label: "Find Doctors", mobileLabel: "Doctors", href: "/doctors", icon: StethoscopeIcon },
  { label: "Appointments", mobileLabel: "Visits", href: "/appointments", icon: CalendarIcon },
  { label: "Telehealth Video", mobileLabel: "Video", href: "/telehealth", icon: VideoIcon },
  { label: "AI Care Assistant", mobileLabel: "AI Help", href: "/ai-assistant", icon: SparklesIcon },
  { label: "Medical Records", mobileLabel: "Records", href: "/medical-records", icon: FileTextIcon },
  { label: "Prescriptions", mobileLabel: "Rx", href: "/prescriptions", icon: PillIcon },
  {
    label: "Notifications",
    mobileLabel: "Alerts",
    href: "/notifications",
    icon: BellIcon,
    showBadge: true,
  },
  { label: "My Profile", mobileLabel: "Profile", href: "/profile", icon: UserIcon },
  { label: "Privacy & Security", mobileLabel: "Security", href: "/settings", icon: SettingsIcon },
];

export function PatientLayout() {
  const location = useLocation();
  const navigate = useNavigate();
  const { status, isAuthenticated, principal, profile, authError, signOut } = usePatientAuth();
  const { clearTenantContext } = useTenantContext();
  const [drawerOpen, setDrawerOpen] = useState(false);
  const [wsIncomingCall, setWsIncomingCall] = useState<{
    appointment_id: number;
    doctor_name: string;
    hospital_name: string;
  } | null>(null);
  const [dismissedCallApptId, setDismissedCallApptId] = useState<number | null>(null);

  const notificationsQuery = useQuery({
    queryKey: ["patient-notifications", principal?.user_id ?? "none"],
    queryFn: () => patientApiClient.getPatientNotifications(10),
    enabled: status === "authenticated",
    retry: false,
  });

  const telehealthPollQuery = useQuery({
    queryKey: ["patient-telehealth-incoming", principal?.user_id ?? "none"],
    queryFn: () => patientApiClient.listPatientTelehealthSessions(),
    enabled: status === "authenticated",
    refetchInterval: 6000,
    retry: false,
  });

  useEffect(() => {
    if (status !== "authenticated") {
      setWsIncomingCall(null);
      return;
    }
    let closed = false;
    let ws: WebSocket | null = null;
    const connect = async () => {
      const token = await getEffectivePatientAccessToken();
      if (!token || closed) return;
      const apiBase = import.meta.env.VITE_API_BASE_URL || "http://127.0.0.1:8000";
      const wsBase = apiBase.replace(/^http/i, "ws").replace(/\/+$/, "");
      ws = new WebSocket(
        `${wsBase}/api/v1/telehealth/patient/ws/calls?token=${encodeURIComponent(token)}`,
      );
      ws.onmessage = (event) => {
        try {
          const msg = JSON.parse(String(event.data)) as Record<string, unknown>;
          if (msg.type === "incoming-call" && typeof msg.appointment_id === "number") {
            setDismissedCallApptId(null);
            setWsIncomingCall({
              appointment_id: msg.appointment_id,
              doctor_name: String(msg.doctor_name ?? "Your Doctor"),
              hospital_name: String(msg.hospital_name ?? "MediConnect Hospital"),
            });
            void telehealthPollQuery.refetch();
          } else if (msg.type === "call-ended") {
            setWsIncomingCall(null);
            void telehealthPollQuery.refetch();
          }
        } catch {
          // Ignore malformed payloads
        }
      };
    };
    void connect();
    return () => {
      closed = true;
      ws?.close();
    };
  }, [status]);

  useEffect(() => {
    setDrawerOpen(false);
  }, [location.pathname]);

  useEffect(() => {
    if (!drawerOpen) return;
    const handleKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") setDrawerOpen(false);
    };
    window.addEventListener("keydown", handleKeyDown);
    return () => window.removeEventListener("keydown", handleKeyDown);
  }, [drawerOpen]);

  const handleSignOut = async () => {
    clearTenantContext();
    await signOut();
    navigate("/login", { replace: true });
  };

  const unreadCount = notificationsQuery.data?.unread_count ?? 0;
  const displayName = profile
    ? `${profile.first_name} ${profile.last_name}`.trim()
    : (principal?.display_name ?? "Patient");

  const isNavActive = (href: string) =>
    location.pathname === href ||
    (href === "/hospitals" && location.pathname.startsWith("/hospitals/")) ||
    (href === "/doctors" && location.pathname.startsWith("/doctors/")) ||
    (href === "/profile" && location.pathname === "/profile/edit");

  return (
    <div className="min-h-screen bg-[#F5F8FA] text-[#12304A]">
      <a
        href="#main-content"
        className="sr-only focus:not-sr-only focus:fixed focus:left-4 focus:top-4 focus:z-50 focus:rounded-lg focus:bg-[#12304A] focus:px-4 focus:py-2 text-sm font-semibold text-white"
      >
        Skip to main content
      </a>

      <div className="flex min-h-screen">
        {/* Desktop Sidebar */}
        <aside className="hidden w-64 shrink-0 flex-col border-r border-[#E2E8EB] bg-white md:flex">
          <div className="flex h-16 items-center border-b border-[#E2E8EB] px-5">
            <BrandMark to="/dashboard" subtitle="Patient Portal" compact />
          </div>

          <nav aria-label="Patient portal navigation" className="flex-1 space-y-1 p-3.5">
            {PRIMARY_NAV_ITEMS.map((item) => {
              const Icon = item.icon;
              const active = isNavActive(item.href);
              return (
                <Link
                  key={item.href}
                  to={item.href}
                  aria-current={active ? "page" : undefined}
                  className={`flex min-h-[44px] items-center justify-between rounded-xl px-3.5 py-2.5 text-sm font-medium transition-colors ${
                    active
                      ? "bg-[#EAF7F5] font-semibold text-[#087F75]"
                      : "text-[#526575] hover:bg-[#F5F8FA] hover:text-[#12304A]"
                  }`}
                >
                  <span className="flex items-center gap-3">
                    <Icon className="h-5 w-5 shrink-0" />
                    <span>{item.label}</span>
                  </span>
                  {item.showBadge && unreadCount > 0 && (
                    <span className="inline-flex min-w-[20px] items-center justify-center rounded-full bg-[#087F75] px-1.5 py-0.5 text-[11px] font-bold text-white">
                      {unreadCount}
                    </span>
                  )}
                </Link>
              );
            })}

            <div className="my-3 border-t border-[#E2E8EB]" />

            <Link
              to="/help"
              className="flex min-h-[44px] items-center gap-3 rounded-xl px-3.5 py-2.5 text-sm font-medium text-[#526575] transition-colors hover:bg-[#F5F8FA] hover:text-[#12304A]"
            >
              <HelpCircleIcon className="h-5 w-5 shrink-0" />
              <span>Help Centre</span>
            </Link>
          </nav>

          {isAuthenticated && (
            <div className="border-t border-[#E2E8EB] p-3.5">
              <button
                type="button"
                onClick={() => void handleSignOut()}
                className="flex min-h-[44px] w-full items-center gap-3 rounded-xl px-3.5 py-2.5 text-sm font-medium text-[#526575] transition-colors hover:bg-rose-50 hover:text-[#C43C45]"
              >
                <LogOutIcon className="h-5 w-5 shrink-0" />
                <span>Sign out</span>
              </button>
            </div>
          )}
        </aside>

        {/* Main Column */}
        <div className="flex min-w-0 flex-1 flex-col">
          {/* Top Header */}
          <header className="sticky top-0 z-30 flex h-16 items-center justify-between gap-3 border-b border-[#E2E8EB] bg-white/95 px-4 backdrop-blur-xs sm:px-6 lg:px-8">
            <div className="flex items-center gap-3 md:hidden">
              <BrandMark to="/dashboard" subtitle="" compact />
            </div>

            <div className="hidden items-center gap-3 md:flex">
              {isAuthenticated && <HospitalSelector />}
            </div>

            <div className="flex items-center gap-2 sm:gap-3">
              {isAuthenticated && (
                <>
                  <Link
                    to="/notifications"
                    aria-label={`Notifications (${unreadCount} unread)`}
                    className="relative inline-flex h-10 w-10 items-center justify-center rounded-xl border border-[#E2E8EB] bg-white text-[#526575] transition-colors hover:bg-[#F5F8FA] hover:text-[#12304A]"
                  >
                    <BellIcon className="h-5 w-5" />
                    {unreadCount > 0 && (
                      <span className="absolute -right-1 -top-1 inline-flex h-5 min-w-[20px] items-center justify-center rounded-full bg-[#087F75] px-1 text-[10px] font-bold text-white">
                        {unreadCount}
                      </span>
                    )}
                  </Link>

                  <Link
                    to="/profile"
                    className="hidden items-center gap-2.5 rounded-xl px-2 py-1.5 transition-colors hover:bg-[#F5F8FA] sm:inline-flex"
                  >
                    <Avatar name={displayName} size="sm" />
                    <span className="max-w-[160px] truncate text-sm font-semibold text-[#12304A]">
                      {displayName}
                    </span>
                  </Link>
                </>
              )}

              <button
                type="button"
                aria-label={drawerOpen ? "Close menu" : "Open menu"}
                aria-expanded={drawerOpen}
                onClick={() => setDrawerOpen((prev) => !prev)}
                className="inline-flex h-10 w-10 items-center justify-center rounded-xl border border-[#E2E8EB] bg-white text-[#12304A] hover:bg-[#F5F8FA] md:hidden"
              >
                {drawerOpen ? <XIcon className="h-5 w-5" /> : <MenuIcon className="h-5 w-5" />}
              </button>
            </div>
          </header>

          {/* Mobile Menu Drawer */}
          {drawerOpen && (
            <div className="border-b border-[#E2E8EB] bg-white px-4 py-4 shadow-md md:hidden">
              {isAuthenticated && (
                <div className="mb-3 flex items-center gap-3 rounded-xl bg-[#F5F8FA] p-3">
                  <Avatar name={displayName} size="sm" />
                  <div className="min-w-0">
                    <p className="truncate text-sm font-semibold text-[#12304A]">{displayName}</p>
                    {principal?.email && (
                      <p className="truncate text-xs text-[#526575]">{principal.email}</p>
                    )}
                  </div>
                </div>
              )}
              <div className="space-y-1">
                <Link
                  to="/help"
                  className="flex min-h-[44px] items-center gap-3 rounded-xl px-3 py-2 text-sm font-medium text-[#12304A] hover:bg-[#F5F8FA]"
                >
                  <HelpCircleIcon className="h-5 w-5 text-[#526575]" />
                  Help Centre
                </Link>
                {isAuthenticated && (
                  <button
                    type="button"
                    onClick={() => void handleSignOut()}
                    className="flex min-h-[44px] w-full items-center gap-3 rounded-xl px-3 py-2 text-sm font-medium text-[#C43C45] hover:bg-rose-50"
                  >
                    <LogOutIcon className="h-5 w-5" />
                    Sign out
                  </button>
                )}
              </div>
            </div>
          )}

          {/* Main Content */}
          <main
            id="main-content"
            className="mx-auto w-full max-w-5xl flex-1 px-4 py-6 pb-24 sm:px-6 sm:py-8 md:pb-10 lg:px-8"
          >
            {authError && (
              <Alert tone="error" className="mb-6">
                {authError}
              </Alert>
            )}
            {(() => {
              const polled = telehealthPollQuery.data?.active_incoming_call ?? null;
              const incoming = wsIncomingCall ?? (polled ? {
                appointment_id: polled.appointment_id,
                doctor_name: polled.doctor_name,
                hospital_name: polled.hospital_name,
              } : null);
              if (
                !incoming ||
                dismissedCallApptId === incoming.appointment_id ||
                location.pathname === "/telehealth"
              ) {
                return null;
              }
              return (
                <div
                  role="alert"
                  className="mb-6 flex flex-col justify-between gap-3 rounded-2xl border-2 border-[#087F75] bg-[#EAF7F5] p-4 shadow-sm sm:flex-row sm:items-center"
                >
                  <div>
                    <p className="text-xs font-bold uppercase tracking-wider text-[#087F75]">
                      Incoming Video Call
                    </p>
                    <p className="text-sm font-bold text-[#12304A]">
                      {incoming.doctor_name} is calling you ({incoming.hospital_name})
                    </p>
                  </div>
                  <div className="flex flex-wrap gap-2">
                    <button
                      type="button"
                      onClick={() =>
                        navigate(`/telehealth?appointment_id=${incoming.appointment_id}&auto_join=1`)
                      }
                      className="rounded-xl bg-[#087F75] px-4 py-2 text-xs font-semibold text-white hover:bg-[#066B63]"
                    >
                      Answer &amp; Join Call
                    </button>
                    <button
                      type="button"
                      onClick={() => setDismissedCallApptId(incoming.appointment_id)}
                      className="rounded-xl border border-[#D4DFE5] bg-white px-3 py-2 text-xs font-semibold text-[#526575] hover:bg-[#F5F8FA]"
                    >
                      Dismiss
                    </button>
                  </div>
                </div>
              );
            })()}
            <Outlet />
          </main>
        </div>
      </div>

      {/* Mobile Bottom Navigation */}
      {isAuthenticated && (
        <nav
          aria-label="Mobile bottom navigation"
          className="fixed inset-x-0 bottom-0 z-30 border-t border-[#E2E8EB] bg-white/95 backdrop-blur-xs md:hidden"
        >
          <div className="grid grid-cols-5">
            {PRIMARY_NAV_ITEMS.filter((it) =>
              ["/dashboard", "/doctors", "/appointments", "/telehealth", "/ai-assistant"].includes(
                it.href,
              ),
            ).map((item) => {
              const Icon = item.icon;
              const active = isNavActive(item.href);
              return (
                <Link
                  key={item.href}
                  to={item.href}
                  aria-current={active ? "page" : undefined}
                  className={`relative flex min-h-[60px] flex-col items-center justify-center gap-1 px-1 py-2 text-[11px] font-medium transition-colors ${
                    active ? "text-[#087F75]" : "text-[#526575]"
                  }`}
                >
                  <span className="relative">
                    <Icon className="h-5 w-5" />
                    {item.showBadge && unreadCount > 0 && (
                      <span className="absolute -right-2 -top-1 inline-flex h-4 min-w-[16px] items-center justify-center rounded-full bg-[#087F75] px-1 text-[9px] font-bold text-white">
                        {unreadCount}
                      </span>
                    )}
                  </span>
                  <span>{item.mobileLabel}</span>
                </Link>
              );
            })}
          </div>
        </nav>
      )}
    </div>
  );
}
