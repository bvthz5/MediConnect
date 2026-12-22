import {
  useCallback,
  useEffect,
  useRef,
  useState,
  type PointerEvent,
  type ReactNode,
} from "react";
import { Link, Navigate } from "react-router-dom";
import { useAdminAuth } from "../../auth/useAdminAuth";
import { HospitalCommandVisual } from "./HospitalCommandVisual";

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
    icon: <path d="M16 21v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2M9 11a4 4 0 1 0 0-8 4 4 0 0 0 0 8ZM17 11l2 2 4-4" />,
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
    switchAccount,
    clearAuthError,
    signOut,
    retryVerification,
  } = useAdminAuth();
  const [dismissedError, setDismissedError] = useState<string | null>(null);
  const authPanelRef = useRef<HTMLElement | null>(null);
  const authCardRef = useRef<HTMLElement | null>(null);
  const isBusy = status === "loading" || isSigningIn;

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

  return (
    <div className="flex min-h-screen w-full flex-col overflow-x-hidden bg-[#F8FAFC] md:flex-row lg:h-screen lg:overflow-hidden">
      <a
        href="#main-content"
        className="sr-only focus:not-sr-only focus:fixed focus:left-4 focus:top-4 focus:z-50 focus:rounded-lg focus:bg-[#080F23] focus:px-3.5 py-2 text-xs font-medium text-white shadow-lg"
      >
        Skip to authentication
      </a>

      {/* LEFT PANEL — HOSPITAL COMMAND CENTER (54% desktop, 46% tablet, compact header mobile) */}
      <aside
        aria-label="MediConnect Hospital Command Center overview"
        className="relative flex w-full min-w-0 flex-col justify-between overflow-hidden bg-[#080F23] px-4 py-4 text-white sm:px-6 sm:py-5 md:w-[46%] md:px-8 md:py-9 lg:w-[54%] lg:px-14 lg:py-11"
      >
        {/* Subtle technical blueprint grid & restrained radial illumination */}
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
        {/* Subtle right edge architectural hairline */}
        <div
          aria-hidden="true"
          className="pointer-events-none absolute inset-y-0 right-0 hidden w-px bg-gradient-to-b from-transparent via-slate-700/60 to-transparent md:block"
        />

        {/* Top Branding */}
        <div className="relative z-10 flex min-w-0 items-center justify-between gap-2 sm:gap-4 mc-reveal-up">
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

        {/* Center Architectural Command Center Visual (hidden on small mobile) */}
        <div className="relative z-10 my-auto hidden py-6 md:flex md:flex-col md:items-center md:justify-center">
          <HospitalCommandVisual />

          <p className="mc-reveal-up mc-reveal-delay-2 mt-6 max-w-md text-center text-[13px] leading-relaxed text-slate-400">
            Unified clinical administration, department governance, and scheduling operations—built
            for high-trust hospital infrastructure.
          </p>
        </div>

        {/* Bottom-Left Enterprise Footer (visible tablet/desktop) */}
        <footer className="relative z-10 hidden items-center justify-between gap-4 border-t border-slate-800/80 pt-5 text-xs text-slate-400 md:flex mc-reveal-up mc-reveal-delay-2">
          <span>© 2026 MediConnect</span>
          <span className="text-slate-400/90">Secure Hospital Operations Platform</span>
        </footer>
      </aside>

      {/* RIGHT PANEL — AUTHENTICATION EXPERIENCE (46% desktop, 54% tablet, full-width mobile) */}
      <main
        id="main-content"
        ref={authPanelRef}
        onPointerMove={handleAuthPanelPointerMove}
        onPointerLeave={handleAuthPanelPointerLeave}
        className="relative flex w-full min-w-0 flex-1 flex-col items-center justify-center overflow-hidden px-4 py-8 sm:px-8 sm:py-10 md:w-[54%] md:px-10 lg:w-[46%] lg:px-14"
      >
        {/* Subtle warm-white architectural dot grid & soft radial illumination */}
        <div
          aria-hidden="true"
          className="mc-auth-grid pointer-events-none absolute inset-0 opacity-65"
        />
        <div
          aria-hidden="true"
          className="pointer-events-none absolute inset-0 bg-[radial-gradient(ellipse_at_top,rgba(14,124,123,0.05)_0%,transparent_58%)]"
        />

        {/* Soft, plain cursor glow in the brand teal; sits behind the card */}
        <div
          aria-hidden="true"
          data-testid="auth-cursor-glow"
          className="mc-auth-spotlight-sheen pointer-events-none absolute inset-0 z-0"
        />

        {/* Centered Enterprise Authentication Card */}
        <section
          ref={authCardRef}
          aria-labelledby="admin-login-heading"
          className="mc-reveal-up mc-reveal-delay-1 relative z-10 w-full max-w-[440px] rounded-[20px] border border-slate-200/90 bg-white p-5 shadow-[0_22px_50px_-18px_rgba(8,15,35,0.10),0_4px_14px_-2px_rgba(8,15,35,0.04)] sm:p-10"
        >
          {/* Top Eyebrow */}
          <div className="flex items-center justify-center gap-2 text-[11px] font-semibold uppercase tracking-[0.14em] text-[#0F4C5C]">
            <span className="h-1.5 w-1.5 rounded-full bg-teal-600" aria-hidden="true" />
            <span>MEDICONNECT / ADMIN PORTAL</span>
          </div>

          {/* Primary Heading & Supporting Copy */}
          <h1
            id="admin-login-heading"
            className="mt-3 text-balance text-center text-[22px] font-semibold leading-tight tracking-[-0.015em] text-[#080F23] sm:text-2xl"
          >
            Welcome to MediConnect
          </h1>
          <p className="mx-auto mt-2 max-w-[320px] text-pretty text-center text-sm leading-relaxed text-slate-600">
            Sign in to access your hospital administration workspace.
          </p>

          {/* Security Information Section */}
          <dl className="mt-7 divide-y divide-slate-200/75 rounded-xl border border-slate-200/85 bg-slate-50/70 px-4">
            {SECURITY_ROWS.map((row) => (
              <div key={row.label} className="flex items-center gap-3.5 py-3.5">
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
                  <dt className="text-[11px] font-medium uppercase tracking-[0.08em] text-slate-500">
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

          {/* Accessible Structured Error / Onboarding Recovery Card */}
          {visibleError && (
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
                      Signed in as{" "}
                      <span className="font-mono font-semibold">{signedInUsername}</span>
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
                    status === "invitation_pending"
                      ? "border-teal-200/80"
                      : "border-rose-200/70"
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
                        : "Retry Sign-In"}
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
                      className="rounded-lg border border-rose-300 bg-white px-3 py-1.5 text-[11px] font-semibold text-rose-800 transition hover:bg-rose-100/60 disabled:opacity-50"
                    >
                      Switch Account
                    </button>
                  )}
                  <button
                    type="button"
                    onClick={() => {
                      setDismissedError(null);
                      clearAuthError();
                    }}
                    className="rounded-lg px-2.5 py-1.5 text-[11px] font-semibold text-rose-700 transition hover:bg-rose-100/70"
                  >
                    Return to Login
                  </button>
                </div>
              )}
            </div>
          )}

          {/* Primary Microsoft Entra SSO Action */}
          <div className="mt-7 space-y-3">
            <button
              type="button"
              disabled={isBusy}
              aria-busy={isBusy}
              onClick={() => {
                setDismissedError(null);
                void signIn();
              }}
              className="group flex h-12 w-full cursor-pointer items-center justify-center gap-3 rounded-xl bg-[#080F23] px-5 text-sm font-semibold text-white shadow-[0_6px_18px_-6px_rgba(8,15,35,0.45)] transition-all duration-200 hover:-translate-y-0.5 hover:bg-[#101C3D] hover:shadow-[0_12px_24px_-8px_rgba(8,15,35,0.5)] active:translate-y-0 active:scale-[0.99] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#080F23] focus-visible:ring-offset-2 disabled:pointer-events-none disabled:cursor-not-allowed disabled:opacity-65"
            >
              {isBusy ? <SpinnerIcon /> : <MicrosoftLogo />}
              <span>{isBusy ? "Connecting to Microsoft..." : "Continue with Microsoft"}</span>
            </button>

            {hasMultipleCachedAccounts && !showSwitchAccount && (
              <button
                type="button"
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
                onClick={() => void signOut()}
                className="flex h-11 w-full cursor-pointer items-center justify-center rounded-xl border border-slate-300 bg-white px-4 text-xs font-semibold text-slate-700 transition hover:bg-slate-50 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#080F23] focus-visible:ring-offset-2"
              >
                Sign Out &amp; Switch Account
              </button>
            )}
          </div>

          {/* Security Footer */}
          <div className="mt-7 border-t border-slate-100 pt-5 text-center">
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
            <p className="mt-1 text-xs text-slate-500">
              Microsoft Entra provides your available verification methods—passkey, Microsoft
              Authenticator (number matching), or verification code.
            </p>
            <details className="mt-3 rounded-lg border border-slate-200/80 bg-slate-50/70 px-3 py-2 text-left text-[11px] leading-relaxed text-slate-600">
              <summary className="cursor-pointer font-semibold text-slate-700 hover:text-slate-900">
                Can&apos;t use a passkey on this device?
              </summary>
              <p className="mt-1.5">
                On the Microsoft sign-in prompt, select{" "}
                <strong className="text-slate-800">&ldquo;Sign in another way&rdquo;</strong> to
                choose Microsoft Authenticator push approval (number matching), a verification
                code, or another method enabled by your organization.
              </p>
              <p className="mt-1.5">
                Need to register or update your MFA method? Manage it in{" "}
                <a
                  href="https://mysignins.microsoft.com/security-info"
                  target="_blank"
                  rel="noopener noreferrer"
                  className="font-semibold text-[#0F4C5C] underline underline-offset-2 hover:text-teal-800"
                >
                  Microsoft Security Info
                </a>
                .
              </p>
            </details>
          </div>
        </section>

        {/* Compact Mobile Copyright Footer */}
        <footer className="relative z-10 mt-8 text-center text-[11px] text-slate-500 md:hidden">
          <p>© 2026 MediConnect · Secure Hospital Operations Platform</p>
        </footer>
      </main>
    </div>
  );
}
