import {
  useCallback,
  useEffect,
  useRef,
  useState,
  type FormEvent,
  type PointerEvent,
  type ReactNode,
} from "react";
import { Link, Navigate, useSearchParams } from "react-router-dom";
import {
  getHospitalAdminGoogleAuthorizeUrl,
  getHospitalAdminGoogleConfig,
  getRememberedAdminEmail,
  loginHospitalAdminWithPassword,
  setRememberedAdminEmail,
} from "../../auth/hospitalAdminSession";
import { useAdminAuth } from "../../auth/useAdminAuth";
import { HospitalCommandVisual } from "./HospitalCommandVisual";

type LoginFace = "super" | "hospital";

function MediConnectLogoMark() {
  return (
    <div
      aria-hidden="true"
      className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl border border-teal-400/30 bg-[#0F1D3D] shadow-[inset_0_1px_0_rgba(255,255,255,0.12)]"
    >
      <svg className="h-5 w-5" viewBox="0 0 24 24" fill="none">
        <path
          d="M12 2.5L4.5 5.8V11.4C4.5 16.3 7.7 20.6 12 22C16.3 20.6 19.5 16.3 19.5 11.4V5.8L12 2.5Z"
          stroke="#2DD4BF"
          strokeWidth="1.6"
          strokeLinejoin="round"
        />
        <path
          d="M12 8V15M8.5 11.5H15.5"
          stroke="#F8FAFC"
          strokeWidth="1.9"
          strokeLinecap="round"
        />
      </svg>
    </div>
  );
}

function MicrosoftLogo() {
  return (
    <svg className="h-[18px] w-[18px] shrink-0" viewBox="0 0 21 21" aria-hidden="true">
      <rect x="1" y="1" width="9" height="9" fill="#F25022" />
      <rect x="11" y="1" width="9" height="9" fill="#7FBA00" />
      <rect x="1" y="11" width="9" height="9" fill="#00A4EF" />
      <rect x="11" y="11" width="9" height="9" fill="#FFB900" />
    </svg>
  );
}

function GoogleLogo() {
  return (
    <svg className="h-4 w-4 shrink-0" viewBox="0 0 24 24" aria-hidden="true">
      <path
        fill="#4285F4"
        d="M23.745 12.27c0-.7-.06-1.4-.19-2.07H12v4.51h6.6c-.29 1.52-1.14 2.82-2.4 3.68v3.05h3.88c2.27-2.09 3.665-5.17 3.665-9.17Z"
      />
      <path
        fill="#34A853"
        d="M12 24c3.24 0 5.95-1.08 7.93-2.91l-3.88-3.05c-1.08.72-2.45 1.16-4.05 1.16-3.12 0-5.77-2.11-6.72-4.96H1.29v3.14C3.26 21.3 7.31 24 12 24Z"
      />
      <path
        fill="#FBBC05"
        d="M5.28 14.24c-.24-.72-.38-1.49-.38-2.24s.14-1.52.38-2.24V6.62H1.29C.47 8.24 0 10.06 0 12s.47 3.76 1.29 5.38l3.99-3.14Z"
      />
      <path
        fill="#EA4335"
        d="M12 4.75c1.77 0 3.35.61 4.6 1.8l3.42-3.42C17.95 1.19 15.24 0 12 0 7.31 0 3.26 2.7 1.29 6.62l3.99 3.14c.95-2.85 3.6-4.96 6.72-4.96Z"
      />
    </svg>
  );
}

function SpinnerIcon() {
  return (
    <svg
      className="h-4 w-4 shrink-0 animate-spin text-teal-300"
      viewBox="0 0 24 24"
      fill="none"
      aria-hidden="true"
    >
      <circle
        className="opacity-25"
        cx="12"
        cy="12"
        r="10"
        stroke="currentColor"
        strokeWidth="3"
      />
      <path
        className="opacity-90"
        fill="currentColor"
        d="M4 12a8 8 0 018-8V1a11 11 0 00-11 11h3z"
      />
    </svg>
  );
}

function ArrowRightIcon({ className = "h-3.5 w-3.5" }: { className?: string }) {
  return (
    <svg
      className={className}
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="2.2"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
    >
      <path d="M5 12h14" />
      <path d="m13 6 6 6-6 6" />
    </svg>
  );
}

function ArrowLeftIcon({ className = "h-3.5 w-3.5" }: { className?: string }) {
  return (
    <svg
      className={className}
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="2.2"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
    >
      <path d="M19 12H5" />
      <path d="m11 6-6 6 6 6" />
    </svg>
  );
}

interface SecurityRow {
  label: string;
  value: string;
  icon: ReactNode;
  emphasis?: boolean;
}

const SECURITY_ROWS: readonly SecurityRow[] = [
  {
    label: "Identity Provider",
    value: "Microsoft Entra ID",
    icon: <path d="M3 21h18M5 21V7l7-4 7 4v14M9 21v-4h6v4" />,
  },
  {
    label: "Access Requirement",
    value: "Authorized Admin Account",
    icon: (
      <path d="M16 21v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2M9 11a4 4 0 1 0 0-8 4 4 0 0 0 0 8ZM17 11l2 2 4-4" />
    ),
  },
  {
    label: "Security",
    value: "Multi-Factor Authentication Required",
    emphasis: true,
    icon: (
      <>
        <path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z" />
        <path d="m9 12 2 2 4-4" />
      </>
    ),
  },
];

export function AdminLoginPage() {
  const [searchParams] = useSearchParams();
  const {
    status,
    signedInUsername,
    isSuperAdmin,
    isHospitalAdmin,
    activeWorkspace,
    errorMessage,
    authError,
    hasMultipleCachedAccounts,
    isSigningIn,
    signIn,
    completeLocalAdminLogin,
    switchAccount,
    clearAuthError,
    signOut,
    retryVerification,
  } = useAdminAuth();

  const initialFace: LoginFace = searchParams.get("mode") === "hospital" ? "hospital" : "super";
  const [activeFace, setActiveFace] = useState<LoginFace>(initialFace);
  const isHospitalFace = activeFace === "hospital";

  const [dismissedError, setDismissedError] = useState<string | null>(null);
  const [email, setEmail] = useState(() => getRememberedAdminEmail());
  const [password, setPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [rememberEmail, setRememberEmail] = useState(() => Boolean(getRememberedAdminEmail()));
  const [localError, setLocalError] = useState<string | null>(null);
  const [localSubmitting, setLocalSubmitting] = useState(false);
  const [googleEnabled, setGoogleEnabled] = useState(false);
  const [googleLoading, setGoogleLoading] = useState(false);
  const [passkeyHelpOpen, setPasskeyHelpOpen] = useState(false);

  const authPanelRef = useRef<HTMLElement | null>(null);
  const authCardRef = useRef<HTMLDivElement | null>(null);
  const superFaceRef = useRef<HTMLElement | null>(null);
  const hospitalFaceRef = useRef<HTMLElement | null>(null);
  const superHeadingRef = useRef<HTMLHeadingElement | null>(null);
  const hospitalEmailInputRef = useRef<HTMLInputElement | null>(null);
  const isBusy = status === "loading" || isSigningIn || localSubmitting || googleLoading;

  useEffect(() => {
    if (superFaceRef.current) {
      superFaceRef.current.inert = isHospitalFace;
    }
    if (hospitalFaceRef.current) {
      hospitalFaceRef.current.inert = !isHospitalFace;
    }
  }, [isHospitalFace]);

  const switchFace = (nextFace: LoginFace) => {
    if (nextFace === activeFace) return;
    if (document.activeElement instanceof HTMLElement) {
      document.activeElement.blur();
    }
    setActiveFace(nextFace);
    requestAnimationFrame(() => {
      if (nextFace === "hospital") {
        hospitalEmailInputRef.current?.focus();
      } else {
        superHeadingRef.current?.focus();
      }
    });
  };

  useEffect(() => {
    let cancelled = false;
    getHospitalAdminGoogleConfig()
      .then((res) => {
        if (!cancelled) setGoogleEnabled(Boolean(res.enabled));
      })
      .catch(() => {
        if (!cancelled) setGoogleEnabled(false);
      });
    return () => {
      cancelled = true;
    };
  }, []);

  const handleLocalLogin = async (e: FormEvent) => {
    e.preventDefault();
    setLocalError(null);
    setLocalSubmitting(true);
    try {
      setRememberedAdminEmail(email, rememberEmail);
      const res = await loginHospitalAdminWithPassword(email.trim(), password);
      completeLocalAdminLogin?.(res.access_token);
    } catch (err) {
      setLocalError(err instanceof Error ? err.message : "Invalid email address or password.");
    } finally {
      setLocalSubmitting(false);
    }
  };

  const handleGoogleSignIn = async () => {
    setLocalError(null);
    setGoogleLoading(true);
    try {
      const { authorize_url } = await getHospitalAdminGoogleAuthorizeUrl();
      window.location.assign(authorize_url);
    } catch (err) {
      setLocalError(err instanceof Error ? err.message : "Unable to start Google Sign-In.");
      setGoogleLoading(false);
    }
  };

  const handleAuthPanelPointerMove = useCallback((event: PointerEvent<HTMLElement>) => {
    if (event.pointerType === "touch") {
      return;
    }
    const panel = authPanelRef.current;
    if (!panel) {
      return;
    }
    const rect = panel.getBoundingClientRect();
    panel.style.setProperty("--mc-spot-x", `${event.clientX - rect.left}px`);
    panel.style.setProperty("--mc-spot-y", `${event.clientY - rect.top}px`);

    const isOverCard = Boolean(
      authCardRef.current && authCardRef.current.contains(event.target as Node),
    );
    panel.style.setProperty("--mc-spot-opacity", isOverCard ? "0" : "1");
  }, []);

  const handleAuthPanelPointerLeave = useCallback(() => {
    authPanelRef.current?.style.setProperty("--mc-spot-opacity", "0");
  }, []);

  useEffect(() => {
    if (!errorMessage) {
      setDismissedError(null);
    }
  }, [errorMessage]);

  const visibleError = errorMessage && errorMessage !== dismissedError ? errorMessage : null;

  useEffect(() => {
    if (!visibleError) {
      return;
    }
    const handleKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        setDismissedError(visibleError);
      }
    };
    window.addEventListener("keydown", handleKeyDown);
    return () => window.removeEventListener("keydown", handleKeyDown);
  }, [visibleError]);

  if (status === "authorized") {
    const destination =
      isSuperAdmin && !isHospitalAdmin
        ? "/platform/overview"
        : isHospitalAdmin && !isSuperAdmin
          ? "/hospital/dashboard"
          : activeWorkspace === "platform"
            ? "/platform/overview"
            : activeWorkspace === "hospital"
              ? "/hospital/dashboard"
              : "/";
    return <Navigate to={destination} replace />;
  }

  const showOnboardingAction = status === "invitation_pending" || status === "not_provisioned";
  const showSwitchAccount =
    status === "invitation_pending" ||
    status === "not_provisioned" ||
    status === "forbidden_role" ||
    status === "mfa_required" ||
    status === "inactive_account";

  const errorBanner = visibleError ? (
    <div
      role="alert"
      aria-live="assertive"
      className={`mc-error-enter mt-5 rounded-xl border px-4 py-3.5 text-[13px] leading-snug ${
        status === "invitation_pending"
          ? "border-teal-200/90 bg-teal-50/90 text-teal-950"
          : "border-rose-200/90 bg-rose-50/90 text-rose-900"
      }`}
    >
      <div className="flex items-start gap-2.5">
        <svg
          className={`mt-0.5 h-4 w-4 shrink-0 ${
            status === "invitation_pending" ? "text-teal-700" : "text-rose-600"
          }`}
          viewBox="0 0 24 24"
          fill="none"
          stroke="currentColor"
          strokeWidth="2"
          aria-hidden="true"
        >
          <circle cx="12" cy="12" r="10" />
          <path strokeLinecap="round" d="M12 8v4m0 4h.01" />
        </svg>
        <div className="min-w-0 flex-1 space-y-1">
          <p
            className={`font-semibold ${
              status === "invitation_pending" ? "text-teal-950" : "text-rose-950"
            }`}
          >
            {authError
              ? authError.title
              : status === "invitation_pending"
                ? "Invitation Ready to Activate"
                : status === "not_provisioned"
                  ? "MediConnect Account Not Provisioned"
                  : "Authentication Notice"}
          </p>
          <p
            className={`text-xs leading-relaxed ${
              status === "invitation_pending" ? "text-teal-900" : "text-rose-800"
            }`}
          >
            {visibleError}
          </p>
          {showSwitchAccount && signedInUsername && (
            <p
              className={`text-[11px] leading-relaxed ${
                status === "invitation_pending" ? "text-teal-800" : "text-rose-700"
              }`}
            >
              Signed in as <span className="font-mono font-semibold">{signedInUsername}</span>
            </p>
          )}
          {authError?.suggestedAction && (
            <p className="text-[11px] leading-relaxed text-rose-700">
              <span className="font-semibold">Next step:</span> {authError.suggestedAction}
            </p>
          )}
        </div>
      </div>

      {showOnboardingAction && !authError && (
        <div
          className={`mt-3 flex flex-wrap gap-2 border-t pt-2.5 ${
            status === "invitation_pending" ? "border-teal-200/80" : "border-rose-200/70"
          }`}
        >
          <Link
            to="/onboarding/invitation"
            className="rounded-lg bg-[#0F4C5C] px-3 py-1.5 text-[11px] font-semibold text-white transition hover:bg-teal-900"
          >
            Complete Invitation Onboarding
          </Link>
          <button
            type="button"
            disabled={isBusy}
            onClick={() => {
              setDismissedError(null);
              void switchAccount();
            }}
            className="rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-[11px] font-semibold text-slate-800 transition hover:bg-slate-50 disabled:opacity-50"
          >
            Switch Account
          </button>
        </div>
      )}

      {authError && (
        <div className="mt-3 flex flex-wrap gap-2 border-t border-rose-200/70 pt-2.5">
          {authError.allowRetry && (
            <button
              type="button"
              disabled={isBusy}
              onClick={() => {
                setDismissedError(null);
                if (
                  authError.code === "backend_unavailable" ||
                  authError.code === "service_unavailable"
                ) {
                  retryVerification();
                } else {
                  void signIn();
                }
              }}
              className="rounded-lg bg-rose-700 px-3 py-1.5 text-[11px] font-semibold text-white transition hover:bg-rose-800 disabled:opacity-50"
            >
              {authError.code === "backend_unavailable" ||
              authError.code === "service_unavailable"
                ? "Retry Verification"
                : "Try Again"}
            </button>
          )}
          {authError.allowSwitchAccount && (
            <button
              type="button"
              disabled={isBusy}
              onClick={() => {
                setDismissedError(null);
                void switchAccount();
              }}
              className="rounded-lg border border-rose-300 bg-white px-3 py-1.5 text-[11px] font-semibold text-rose-800 transition hover:bg-rose-100 disabled:opacity-50"
            >
              Switch Account
            </button>
          )}
          <button
            type="button"
            onClick={() => {
              setDismissedError(visibleError);
              clearAuthError();
            }}
            className="rounded-lg px-2.5 py-1.5 text-[11px] font-medium text-rose-700 transition hover:text-rose-950"
          >
            Dismiss
          </button>
        </div>
      )}
    </div>
  ) : null;

  return (
    <div className="flex min-h-screen w-full flex-col overflow-x-hidden bg-[#F8FAFC] md:flex-row lg:h-screen lg:overflow-hidden">
      <a
        href="#main-content"
        className="sr-only focus:not-sr-only focus:fixed focus:left-4 focus:top-4 focus:z-50 focus:rounded-lg focus:bg-[#080F23] focus:px-3.5 py-2 text-xs font-medium text-white shadow-lg"
      >
        Skip to authentication
      </a>

      {/* LEFT PANEL — HOSPITAL COMMAND CENTER */}
      <aside
        aria-label="MediConnect Hospital Command Center overview"
        className="relative flex w-full min-w-0 flex-col justify-between overflow-hidden bg-[#080F23] px-4 py-4 text-white sm:px-6 sm:py-5 md:w-[46%] md:px-8 md:py-9 lg:w-[54%] lg:px-14 lg:py-11"
      >
        <div
          aria-hidden="true"
          className="mc-command-grid pointer-events-none absolute inset-0 opacity-90"
        />
        <div
          aria-hidden="true"
          className="mc-ambient-orb-primary pointer-events-none absolute -left-24 -top-24 h-[420px] w-[420px] rounded-full bg-[radial-gradient(circle,rgba(37,99,235,0.22)_0%,rgba(14,165,233,0.06)_48%,transparent_72%)]"
        />
        <div
          aria-hidden="true"
          className="mc-ambient-orb-secondary pointer-events-none absolute -bottom-28 -right-20 h-[380px] w-[380px] rounded-full bg-[radial-gradient(circle,rgba(20,184,166,0.16)_0%,rgba(15,76,92,0.06)_52%,transparent_75%)]"
        />
        <div
          aria-hidden="true"
          className="pointer-events-none absolute inset-y-0 right-0 hidden w-px bg-gradient-to-b from-transparent via-slate-700/60 to-transparent md:block"
        />

        {/* Top Branding */}
        <div className="mc-reveal-up relative z-10 flex min-w-0 items-center justify-between gap-2 sm:gap-4">
          <div className="flex min-w-0 items-center gap-3 sm:gap-3.5">
            <MediConnectLogoMark />
            <div className="min-w-0">
              <p className="truncate text-[16px] font-semibold leading-tight tracking-tight text-white sm:text-[17px]">
                MediConnect
              </p>
              <p className="truncate text-xs font-normal text-slate-400">
                Hospital Operations &amp; Governance
              </p>
            </div>
          </div>

          <span className="inline-flex shrink-0 items-center gap-1.5 rounded-full border border-slate-700/70 bg-slate-900/60 px-2.5 py-1 text-[11px] font-medium text-slate-300 md:hidden">
            <span className="h-1.5 w-1.5 rounded-full bg-teal-400" aria-hidden="true" />
            Admin Portal
          </span>
        </div>

        {/* Center Architectural Command Center Visual */}
        <div className="relative z-10 my-auto hidden py-6 md:flex md:flex-col md:items-center md:justify-center">
          <HospitalCommandVisual />
          <p className="mc-reveal-up mc-reveal-delay-2 mt-6 max-w-md text-center text-[13px] leading-relaxed text-slate-400">
            Unified clinical administration, department governance, and scheduling operations—built
            for high-trust hospital infrastructure.
          </p>
        </div>

        {/* Bottom-Left Footer */}
        <footer className="mc-reveal-up mc-reveal-delay-2 relative z-10 hidden items-center justify-between gap-4 border-t border-slate-800/80 pt-5 text-xs text-slate-400 md:flex">
          <span>© 2026 MediConnect</span>
          <span className="text-slate-400/90">Secure Hospital Operations Platform</span>
        </footer>
      </aside>

      {/* RIGHT PANEL — 3D BOOK-PAGE FLIP AUTHENTICATION STAGE */}
      <main
        id="main-content"
        ref={authPanelRef}
        onPointerMove={handleAuthPanelPointerMove}
        onPointerLeave={handleAuthPanelPointerLeave}
        className="relative flex w-full min-w-0 flex-1 flex-col items-center justify-center overflow-hidden px-4 py-8 sm:px-8 sm:py-10 md:w-[54%] md:px-10 lg:w-[46%] lg:px-12"
      >
        <div
          aria-hidden="true"
          className="mc-auth-grid pointer-events-none absolute inset-0 opacity-65"
        />
        <div
          aria-hidden="true"
          className="pointer-events-none absolute inset-0 bg-[radial-gradient(ellipse_at_top,rgba(14,124,123,0.06)_0%,transparent_58%)]"
        />
        <div
          aria-hidden="true"
          data-testid="auth-cursor-glow"
          className="mc-auth-spotlight-sheen pointer-events-none absolute inset-0 z-0"
        />

        {/* 3D Book Container */}
        <div ref={authCardRef} className="mc-book-stage mc-reveal-up mc-reveal-delay-1 relative z-10">
          <div
            data-testid="admin-login-book"
            data-flipped={isHospitalFace ? "true" : "false"}
            className="mc-book-card"
          >
            {/* ==================== FRONT PAGE: SUPER ADMIN (MICROSOFT ENTRA) ==================== */}
            <section
              ref={superFaceRef}
              aria-labelledby="superadmin-login-heading"
              aria-hidden={isHospitalFace}
              className={`mc-book-face mc-book-face-front flex flex-col rounded-[22px] border border-slate-200/90 bg-white p-6 shadow-[0_24px_55px_-20px_rgba(8,15,35,0.14),0_4px_16px_-2px_rgba(8,15,35,0.05)] sm:p-9 ${
                isHospitalFace ? "pointer-events-none" : ""
              }`}
            >
              <span aria-hidden="true" className="mc-book-spine mc-book-spine-left" />

              {/* Top Page Header & Flip Trigger */}
              <div className="flex items-center justify-between gap-2 pb-5">
                <div className="flex items-center gap-2 text-[11px] font-semibold uppercase tracking-[0.13em] text-[#0F4C5C]">
                  <span className="h-1.5 w-1.5 rounded-full bg-teal-600" aria-hidden="true" />
                  <span>Super Admin</span>
                </div>

                <button
                  type="button"
                  tabIndex={isHospitalFace ? -1 : 0}
                  onClick={() => switchFace("hospital")}
                  aria-label="Switch to Hospital Admin login"
                  className="mc-book-toggle inline-flex cursor-pointer items-center gap-1.5 rounded-full border border-teal-200/90 bg-teal-50/80 px-3 py-1.5 text-[11px] font-semibold text-[#0F4C5C] shadow-sm transition hover:border-teal-300 hover:bg-teal-100/80 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#0F4C5C] focus-visible:ring-offset-2"
                >
                  <span>Hospital Admin</span>
                  <ArrowRightIcon className="mc-book-toggle-arrow-right h-3.5 w-3.5" />
                </button>
              </div>

              {/* Heading */}
              <div className="text-center">
                <p className="text-[11px] font-semibold uppercase tracking-[0.14em] text-slate-400">
                  MEDICONNECT / ADMIN PORTAL
                </p>
                <h1
                  ref={superHeadingRef}
                  tabIndex={-1}
                  id="superadmin-login-heading"
                  className="mt-2 text-balance text-[23px] font-semibold leading-tight tracking-[-0.015em] text-[#080F23] focus:outline-none"
                >
                  Welcome to MediConnect
                </h1>
                <p className="mx-auto mt-2 max-w-[300px] text-pretty text-[13.5px] leading-relaxed text-slate-600">
                  Sign in to access your hospital administration workspace.
                </p>
              </div>

              {/* Security Information Rows */}
              <dl className="mt-6 divide-y divide-slate-200/75 rounded-xl border border-slate-200/85 bg-slate-50/70 px-4">
                {SECURITY_ROWS.map((row) => (
                  <div key={row.label} className="flex items-center gap-3.5 py-3">
                    <span
                      aria-hidden="true"
                      className={`flex h-8 w-8 shrink-0 items-center justify-center rounded-lg border ${
                        row.emphasis
                          ? "border-teal-200/80 bg-teal-50 text-teal-700"
                          : "border-slate-200 bg-white text-slate-500"
                      }`}
                    >
                      <svg
                        className="h-4 w-4"
                        viewBox="0 0 24 24"
                        fill="none"
                        stroke="currentColor"
                        strokeWidth="1.8"
                        strokeLinecap="round"
                        strokeLinejoin="round"
                      >
                        {row.icon}
                      </svg>
                    </span>
                    <div className="min-w-0">
                      <dt className="text-[10.5px] font-medium uppercase tracking-[0.08em] text-slate-500">
                        {row.label}
                      </dt>
                      <dd
                        className={`mt-0.5 text-[13px] font-semibold leading-snug ${
                          row.emphasis ? "text-[#0F4C5C]" : "text-slate-900"
                        }`}
                      >
                        {row.value}
                      </dd>
                    </div>
                  </div>
                ))}
              </dl>

              {errorBanner}

              {/* Microsoft Entra Primary CTA */}
              <div className="mt-6 space-y-2.5">
                <button
                  type="button"
                  tabIndex={isHospitalFace ? -1 : 0}
                  disabled={isBusy}
                  aria-busy={isBusy}
                  onClick={() => {
                    setDismissedError(null);
                    void signIn();
                  }}
                  className="flex h-12 w-full cursor-pointer items-center justify-center gap-3 rounded-xl bg-[#080F23] px-5 text-sm font-semibold text-white shadow-[0_10px_24px_-8px_rgba(8,15,35,0.45)] transition hover:-translate-y-px hover:bg-[#111E3E] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#0F4C5C] focus-visible:ring-offset-2 disabled:cursor-not-allowed disabled:opacity-65"
                >
                  {isBusy ? <SpinnerIcon /> : <MicrosoftLogo />}
                  <span>{isBusy ? "Connecting to Microsoft..." : "Continue with Microsoft"}</span>
                </button>

                {hasMultipleCachedAccounts && !showSwitchAccount && (
                  <button
                    type="button"
                    tabIndex={isHospitalFace ? -1 : 0}
                    disabled={isBusy}
                    onClick={() => {
                      setDismissedError(null);
                      void switchAccount();
                    }}
                    className="flex h-10 w-full cursor-pointer items-center justify-center rounded-xl border border-slate-200 bg-white px-4 text-xs font-semibold text-slate-700 transition hover:bg-slate-50 disabled:opacity-50"
                  >
                    Switch Microsoft Account
                  </button>
                )}

                {showSwitchAccount && (
                  <button
                    type="button"
                    tabIndex={isHospitalFace ? -1 : 0}
                    onClick={() => void signOut()}
                    className="flex h-10 w-full cursor-pointer items-center justify-center rounded-xl border border-slate-300 bg-white px-4 text-xs font-semibold text-slate-700 transition hover:bg-slate-50"
                  >
                    Sign Out &amp; Switch Account
                  </button>
                )}
              </div>

              {/* Security Footer */}
              <div className="mt-auto border-t border-slate-100 pt-5 text-center">
                <p className="flex items-center justify-center gap-1.5 text-xs font-medium text-slate-700">
                  <svg
                    className="h-3.5 w-3.5 text-slate-400"
                    viewBox="0 0 24 24"
                    fill="none"
                    stroke="currentColor"
                    strokeWidth="2"
                    aria-hidden="true"
                  >
                    <rect x="3" y="11" width="18" height="11" rx="2" />
                    <path d="M7 11V7a5 5 0 0 1 10 0v4" />
                  </svg>
                  Protected by Microsoft Entra ID
                </p>
                <p className="mt-1 text-[11.5px] leading-relaxed text-slate-500">
                  Passkey, Microsoft Authenticator (number matching), or verification code.
                </p>
                <div className="mt-3 rounded-lg border border-slate-200/80 bg-slate-50/70 px-3 py-2 text-left text-[11px] leading-relaxed text-slate-600">
                  <button
                    type="button"
                    tabIndex={isHospitalFace ? -1 : 0}
                    aria-expanded={passkeyHelpOpen}
                    aria-controls="passkey-help-panel"
                    onClick={() => setPasskeyHelpOpen((prev) => !prev)}
                    className="flex w-full cursor-pointer items-center justify-between text-left font-semibold text-slate-700 hover:text-slate-900 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#0F4C5C]"
                  >
                    <span>Can&apos;t use a passkey on this device?</span>
                    <span aria-hidden="true" className="ml-2 text-slate-400">
                      {passkeyHelpOpen ? "−" : "+"}
                    </span>
                  </button>
                  {passkeyHelpOpen && (
                    <p id="passkey-help-panel" className="mt-1.5">
                      Select <strong className="text-slate-800">&ldquo;Sign in another way&rdquo;</strong>{" "}
                      on the Microsoft prompt, or manage MFA in{" "}
                      <a
                        href="https://mysignins.microsoft.com/security-info"
                        target="_blank"
                        rel="noopener noreferrer"
                        tabIndex={isHospitalFace ? -1 : 0}
                        className="font-semibold text-[#0F4C5C] underline underline-offset-2 hover:text-teal-800"
                      >
                        Microsoft Security Info
                      </a>
                      .
                    </p>
                  )}
                </div>
              </div>
            </section>

            {/* ==================== BACK PAGE: HOSPITAL ADMIN (EMAIL + PASSWORD + SSO) ==================== */}
            <section
              ref={hospitalFaceRef}
              aria-labelledby="hospital-admin-login-heading"
              aria-hidden={!isHospitalFace}
              className={`mc-book-face mc-book-face-back flex flex-col rounded-[22px] border border-slate-200/90 bg-white p-6 shadow-[0_24px_55px_-20px_rgba(8,15,35,0.14),0_4px_16px_-2px_rgba(8,15,35,0.05)] sm:p-9 ${
                !isHospitalFace ? "pointer-events-none" : ""
              }`}
            >
              <span aria-hidden="true" className="mc-book-spine mc-book-spine-right" />

              {/* Top Page Header & Return Flip Trigger */}
              <div className="flex items-center justify-between gap-2 pb-5">
                <button
                  type="button"
                  tabIndex={isHospitalFace ? 0 : -1}
                  onClick={() => switchFace("super")}
                  aria-label="Switch to Super Admin login"
                  className="mc-book-toggle inline-flex cursor-pointer items-center gap-1.5 rounded-full border border-slate-200 bg-slate-50 px-3 py-1.5 text-[11px] font-semibold text-slate-700 shadow-sm transition hover:border-slate-300 hover:bg-slate-100 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#080F23] focus-visible:ring-offset-2"
                >
                  <ArrowLeftIcon className="mc-book-toggle-arrow-left h-3.5 w-3.5" />
                  <span>Super Admin</span>
                </button>

                <div className="flex items-center gap-2 text-[11px] font-semibold uppercase tracking-[0.13em] text-[#0F4C5C]">
                  <span className="h-1.5 w-1.5 rounded-full bg-teal-600" aria-hidden="true" />
                  <span>Hospital Admin</span>
                </div>
              </div>

              {/* Heading */}
              <div className="text-center">
                <p className="text-[11px] font-semibold uppercase tracking-[0.14em] text-slate-400">
                  MEDICONNECT / HOSPITAL OPERATIONS
                </p>
                <h2
                  id="hospital-admin-login-heading"
                  className="mt-2 text-balance text-[23px] font-semibold leading-tight tracking-[-0.015em] text-[#080F23]"
                >
                  Hospital Admin Sign In
                </h2>
                <p className="mx-auto mt-2 max-w-[300px] text-pretty text-[13.5px] leading-relaxed text-slate-600">
                  Sign in with your administrator credentials or single sign-on.
                </p>
              </div>

              {/* Email & Password Form */}
              <form onSubmit={handleLocalLogin} className="mt-6 space-y-3.5">
                {localError && (
                  <div
                    role="alert"
                    className="mc-error-enter rounded-xl border border-rose-200 bg-rose-50 px-3.5 py-2.5 text-xs text-rose-800"
                  >
                    {localError}
                  </div>
                )}

                <div>
                  <label
                    htmlFor="admin_login_email"
                    className="block text-xs font-semibold text-slate-700"
                  >
                    Administrator Email
                  </label>
                  <input
                    ref={hospitalEmailInputRef}
                    id="admin_login_email"
                    type="email"
                    required
                    tabIndex={isHospitalFace ? 0 : -1}
                    autoComplete="username"
                    placeholder="admin@hospital.org"
                    value={email}
                    onChange={(e) => setEmail(e.target.value)}
                    className="mt-1 w-full rounded-xl border border-slate-300 bg-white px-3.5 py-2.5 text-sm text-slate-900 placeholder:text-slate-400 transition focus:border-[#0F4C5C] focus:outline-none focus:ring-2 focus:ring-[#0F4C5C]/20"
                  />
                </div>

                <div>
                  <div className="flex items-center justify-between">
                    <label
                      htmlFor="admin_login_password"
                      className="block text-xs font-semibold text-slate-700"
                    >
                      Password
                    </label>
                    <Link
                      to="/forgot-password"
                      tabIndex={isHospitalFace ? 0 : -1}
                      className="text-xs font-medium text-[#0F4C5C] hover:underline"
                    >
                      Forgot password?
                    </Link>
                  </div>
                  <div className="relative mt-1">
                    <input
                      id="admin_login_password"
                      type={showPassword ? "text" : "password"}
                      required
                      tabIndex={isHospitalFace ? 0 : -1}
                      autoComplete="current-password"
                      value={password}
                      onChange={(e) => setPassword(e.target.value)}
                      className="w-full rounded-xl border border-slate-300 bg-white px-3.5 py-2.5 pr-14 text-sm text-slate-900 transition focus:border-[#0F4C5C] focus:outline-none focus:ring-2 focus:ring-[#0F4C5C]/20"
                    />
                    <button
                      type="button"
                      tabIndex={isHospitalFace ? 0 : -1}
                      onClick={() => setShowPassword((v) => !v)}
                      className="absolute right-3 top-2.5 text-xs font-medium text-slate-500 hover:text-slate-800"
                    >
                      {showPassword ? "Hide" : "Show"}
                    </button>
                  </div>
                </div>

                <label className="flex items-center gap-2 text-xs text-slate-600">
                  <input
                    type="checkbox"
                    tabIndex={isHospitalFace ? 0 : -1}
                    checked={rememberEmail}
                    onChange={(e) => setRememberEmail(e.target.checked)}
                    className="rounded border-slate-300 text-[#0F4C5C] focus:ring-[#0F4C5C]"
                  />
                  <span>Remember email on this device</span>
                </label>

                <button
                  type="submit"
                  tabIndex={isHospitalFace ? 0 : -1}
                  disabled={isBusy}
                  className="flex h-11 w-full cursor-pointer items-center justify-center rounded-xl bg-[#0F4C5C] px-4 text-sm font-semibold text-white shadow-[0_10px_24px_-10px_rgba(15,76,92,0.65)] transition hover:-translate-y-px hover:bg-teal-900 disabled:cursor-not-allowed disabled:opacity-60"
                >
                  {localSubmitting ? "Signing in..." : "Sign In as HospitalAdmin"}
                </button>
              </form>

              <div className="my-4 flex items-center gap-3 text-[11px] font-medium uppercase tracking-wider text-slate-400">
                <span className="h-px flex-1 bg-slate-200" />
                <span>OR</span>
                <span className="h-px flex-1 bg-slate-200" />
              </div>

              {/* SSO Options on Hospital Admin Face */}
              <div className="space-y-2.5">
                {googleEnabled && (
                  <button
                    type="button"
                    tabIndex={isHospitalFace ? 0 : -1}
                    disabled={isBusy}
                    onClick={() => void handleGoogleSignIn()}
                    className="flex h-11 w-full cursor-pointer items-center justify-center gap-2.5 rounded-xl border border-slate-300 bg-white px-4 text-sm font-semibold text-slate-800 transition hover:bg-slate-50 disabled:cursor-not-allowed disabled:opacity-60"
                  >
                    <GoogleLogo />
                    <span>{googleLoading ? "Redirecting to Google..." : "Continue with Google"}</span>
                  </button>
                )}

                <button
                  type="button"
                  tabIndex={isHospitalFace ? 0 : -1}
                  disabled={isBusy}
                  onClick={() => {
                    setDismissedError(null);
                    void signIn();
                  }}
                  className="flex h-11 w-full cursor-pointer items-center justify-center gap-2.5 rounded-xl bg-[#080F23] px-4 text-sm font-semibold text-white shadow-sm transition hover:bg-[#111E3E] disabled:cursor-not-allowed disabled:opacity-65"
                >
                  {isBusy ? <SpinnerIcon /> : <MicrosoftLogo />}
                  <span>{isBusy ? "Connecting to Microsoft..." : "Continue with Microsoft"}</span>
                </button>
              </div>

              <div className="mt-auto border-t border-slate-100 pt-4 text-center">
                <p className="text-[11.5px] text-slate-500">
                  Protected by MediConnect Argon2id &amp; Microsoft Entra ID
                </p>
              </div>
            </section>
          </div>

          {/* Subtle Page Indicator Dots below the Book */}
          <div className="mt-5 flex items-center justify-center gap-2" aria-label="Login page indicator">
            <button
              type="button"
              onClick={() => switchFace("super")}
              aria-label="Show Super Admin login page"
              aria-pressed={!isHospitalFace}
              className={`mc-book-page-dot h-1.5 cursor-pointer rounded-full ${
                !isHospitalFace ? "w-7 bg-[#080F23]" : "w-1.5 bg-slate-300 hover:bg-slate-400"
              }`}
            />
            <button
              type="button"
              onClick={() => switchFace("hospital")}
              aria-label="Show Hospital Admin login page"
              aria-pressed={isHospitalFace}
              className={`mc-book-page-dot h-1.5 cursor-pointer rounded-full ${
                isHospitalFace ? "w-7 bg-[#0F4C5C]" : "w-1.5 bg-slate-300 hover:bg-slate-400"
              }`}
            />
          </div>
        </div>

        {/* Compact Mobile Copyright Footer */}
        <footer className="relative z-10 mt-6 text-center text-[11px] text-slate-500 md:hidden">
          <p>© 2026 MediConnect · Secure Hospital Operations Platform</p>
        </footer>
      </main>
    </div>
  );
}
