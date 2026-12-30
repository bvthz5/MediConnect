import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { usePatientAuth } from "../../auth/PatientAuthContext";
import { Reveal } from "../../components/Motion";
import { BrandMark } from "../../components/ui/BrandMark";
import {
  AlertCircleIcon,
  ArrowRightIcon,
  BellIcon,
  CalendarIcon,
  ChevronDownIcon,
  HelpCircleIcon,
  LockIcon,
  MenuIcon,
  ShieldCheckIcon,
  SmartphoneIcon,
  UserIcon,
  XIcon,
} from "../../components/ui/Icons";

const PUBLIC_NAV_ITEMS = [
  { label: "Home", href: "#top" },
  { label: "Services", href: "#services" },
  { label: "How It Works", href: "#how-it-works" },
  { label: "Help", href: "#help" },
] as const;

const PATIENT_SERVICES = [
  {
    title: "Create your patient account",
    description:
      "Register with your email address to set up one secure account for participating MediConnect hospitals.",
    actionLabel: "Create account",
    to: "/register",
    icon: UserIcon,
  },
  {
    title: "Manage your profile",
    description:
      "Keep your contact details, emergency contact, and communication preferences accurate and up to date.",
    actionLabel: "Sign in to manage",
    to: "/login",
    icon: ShieldCheckIcon,
  },
  {
    title: "Notifications & reminders",
    description:
      "View account updates and manage your email and SMS reminder preferences from your dashboard.",
    actionLabel: "Sign in to view",
    to: "/login",
    icon: BellIcon,
  },
  {
    title: "Help & account recovery",
    description:
      "Need help signing in, verifying your email address, or resetting your password? Get step-by-step guidance.",
    actionLabel: "Visit help centre",
    to: "/help",
    icon: HelpCircleIcon,
  },
] as const;

const GETTING_STARTED_STEPS = [
  {
    number: "01",
    title: "Create an account",
    description:
      "Register with your email address and confirm it using the verification link sent to your inbox.",
  },
  {
    number: "02",
    title: "Complete your profile",
    description:
      "Add your personal details, contact information, and communication preferences at your own pace.",
  },
  {
    number: "03",
    title: "Manage your care",
    description:
      "Sign in anytime from your computer or mobile phone to access your personal patient dashboard.",
  },
] as const;

const TRUST_PILLARS = [
  {
    title: "One patient account",
    description:
      "Access participating MediConnect hospital services without creating a separate account for every visit.",
    icon: CalendarIcon,
  },
  {
    title: "Your information, protected",
    description:
      "Your personal details are kept behind your verified account, and you control your reminder preferences.",
    icon: LockIcon,
  },
  {
    title: "Available whenever you need it",
    description:
      "Designed for clear, comfortable reading and easy navigation on your mobile phone, tablet, or computer.",
    icon: SmartphoneIcon,
  },
] as const;

const FAQ_ITEMS = [
  {
    id: "create-account",
    question: "How do I create a MediConnect patient account?",
    answer:
      "Select Create account, enter your name, email address, and a strong password, and agree to the Privacy Policy and Terms of Use. We will send a verification link to your email address. Once verified, sign in to complete your patient profile.",
  },
  {
    id: "google-signin",
    question: "How does Continue with Google work for patients?",
    answer:
      "After you register and verify your email address with MediConnect, you can sign in using Google with the same email address if Google sign-in is enabled for your portal.",
  },
  {
    id: "resend-verification",
    question: "What if I didn't receive my email verification link?",
    answer:
      "Check your spam or junk folder first. If you still cannot find the email or the link has expired, open the Verify Email page and enter your registered email address to request a fresh link.",
  },
  {
    id: "forgot-password",
    question: "What should I do if I forget my password?",
    answer:
      "Select Forgot password on the Sign in page and enter your email address. If an account matches, you will receive a link to choose a new password.",
  },
  {
    id: "upcoming-services",
    question: "Can I book appointments and view medical records right now?",
    answer:
      "You can create your patient account, complete your profile, manage your communication preferences, and view notifications today. Hospital and doctor directories, online appointment booking, prescriptions, and clinical records will be enabled as participating hospitals connect those services.",
  },
] as const;

export function PatientLandingPage() {
  const { isAuthenticated } = usePatientAuth();
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);
  const [openFaqId, setOpenFaqId] = useState<string | null>(FAQ_ITEMS[0].id);

  useEffect(() => {
    if (!mobileMenuOpen) return;
    const handleKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        setMobileMenuOpen(false);
      }
    };
    window.addEventListener("keydown", handleKeyDown);
    return () => window.removeEventListener("keydown", handleKeyDown);
  }, [mobileMenuOpen]);

  return (
    <div id="top" className="min-h-screen bg-[#F5F8FA] text-[#12304A]">
      <a
        href="#main-content"
        className="sr-only focus:not-sr-only focus:fixed focus:left-4 focus:top-4 focus:z-50 focus:rounded-lg focus:bg-[#12304A] focus:px-4 py-2 text-sm font-semibold text-white"
      >
        Skip to main content
      </a>

      {/* Sticky Header */}
      <header className="sticky top-0 z-40 border-b border-[#E2E8EB] bg-white/95 backdrop-blur-xs">
        <div className="mx-auto flex h-16 max-w-7xl items-center justify-between gap-4 px-4 sm:h-[72px] sm:px-6 lg:px-8">
          <BrandMark to="/" subtitle="Patient Portal" />

          <nav aria-label="Primary navigation" className="hidden items-center gap-1 md:flex">
            {PUBLIC_NAV_ITEMS.map((item) => (
              <a
                key={item.href}
                href={item.href}
                className="rounded-lg px-3.5 py-2 text-sm font-medium text-[#526575] transition-colors hover:bg-[#EAF7F5]/70 hover:text-[#12304A] focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#087F75]"
              >
                {item.label}
              </a>
            ))}
          </nav>

          <div className="hidden items-center gap-2.5 md:flex">
            {isAuthenticated ? (
              <Link
                to="/dashboard"
                className="inline-flex min-h-[42px] items-center gap-2 rounded-xl bg-[#087F75] px-4 py-2 text-sm font-semibold text-white shadow-xs transition-colors hover:bg-[#066B63] focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#087F75]"
              >
                Go to Dashboard
                <ArrowRightIcon className="h-4 w-4" />
              </Link>
            ) : (
              <>
                <Link
                  to="/login"
                  className="inline-flex min-h-[42px] items-center justify-center rounded-xl border border-[#E2E8EB] bg-white px-4 py-2 text-sm font-semibold text-[#12304A] transition-colors hover:bg-[#F5F8FA] focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#087F75]"
                >
                  Sign in
                </Link>
                <Link
                  to="/register"
                  className="inline-flex min-h-[42px] items-center justify-center rounded-xl bg-[#087F75] px-4 py-2 text-sm font-semibold text-white shadow-xs transition-colors hover:bg-[#066B63] focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#087F75]"
                >
                  Create account
                </Link>
              </>
            )}
          </div>

          <button
            type="button"
            aria-label={mobileMenuOpen ? "Close navigation menu" : "Open navigation menu"}
            aria-expanded={mobileMenuOpen}
            aria-controls="mobile-public-nav"
            onClick={() => setMobileMenuOpen((prev) => !prev)}
            className="inline-flex h-11 w-11 items-center justify-center rounded-xl border border-[#E2E8EB] bg-white text-[#12304A] transition-colors hover:bg-[#F5F8FA] focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#087F75] md:hidden"
          >
            {mobileMenuOpen ? <XIcon className="h-5 w-5" /> : <MenuIcon className="h-5 w-5" />}
          </button>
        </div>

        {/* Mobile Navigation Panel */}
        {mobileMenuOpen && (
          <div
            id="mobile-public-nav"
            className="border-t border-[#E2E8EB] bg-white px-4 pb-5 pt-3 shadow-md md:hidden"
          >
            <nav aria-label="Mobile navigation" className="flex flex-col space-y-1">
              {PUBLIC_NAV_ITEMS.map((item) => (
                <a
                  key={item.href}
                  href={item.href}
                  onClick={() => setMobileMenuOpen(false)}
                  className="rounded-xl px-3.5 py-3 text-base font-medium text-[#12304A] hover:bg-[#EAF7F5]/60"
                >
                  {item.label}
                </a>
              ))}
            </nav>
            <div className="mt-4 flex flex-col gap-2.5 border-t border-[#E2E8EB] pt-4">
              {isAuthenticated ? (
                <Link
                  to="/dashboard"
                  onClick={() => setMobileMenuOpen(false)}
                  className="inline-flex min-h-[44px] items-center justify-center rounded-xl bg-[#087F75] px-4 py-2.5 text-sm font-semibold text-white hover:bg-[#066B63]"
                >
                  Go to Dashboard
                </Link>
              ) : (
                <>
                  <Link
                    to="/register"
                    onClick={() => setMobileMenuOpen(false)}
                    className="inline-flex min-h-[44px] items-center justify-center rounded-xl bg-[#087F75] px-4 py-2.5 text-sm font-semibold text-white hover:bg-[#066B63]"
                  >
                    Create account
                  </Link>
                  <Link
                    to="/login"
                    onClick={() => setMobileMenuOpen(false)}
                    className="inline-flex min-h-[44px] items-center justify-center rounded-xl border border-[#E2E8EB] bg-white px-4 py-2.5 text-sm font-semibold text-[#12304A] hover:bg-[#F5F8FA]"
                  >
                    Sign in
                  </Link>
                </>
              )}
            </div>
          </div>
        )}
      </header>

      <main id="main-content">
        {/* Hero Section */}
        <section className="border-b border-[#E2E8EB] bg-white">
          <div className="mx-auto grid max-w-7xl items-center gap-10 px-4 py-12 sm:px-6 sm:py-16 lg:grid-cols-12 lg:gap-12 lg:px-8 lg:py-20">
            <div className="mc-animate-hero lg:col-span-6">
              <p className="inline-flex items-center gap-2 rounded-full bg-[#EAF7F5] px-3.5 py-1.5 text-xs font-semibold tracking-wide text-[#087F75]">
                MediConnect Patient Portal
              </p>

              <h1 className="mt-5 text-4xl font-bold tracking-tight text-[#12304A] sm:text-5xl sm:leading-[1.12]">
                Your health, connected.
              </h1>

              <p className="mt-5 max-w-xl text-base leading-relaxed text-[#526575] sm:text-lg">
                Access care across participating hospitals, manage your profile and appointments,
                and keep your health information in one secure place.
              </p>

              <div className="mt-8 flex flex-col gap-3 sm:flex-row sm:items-center">
                {isAuthenticated ? (
                  <Link
                    to="/dashboard"
                    className="inline-flex min-h-[48px] items-center justify-center gap-2 rounded-xl bg-[#087F75] px-6 py-3 text-base font-semibold text-white shadow-xs transition-colors hover:bg-[#066B63] focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#087F75]"
                  >
                    Open your dashboard
                    <ArrowRightIcon className="h-4 w-4" />
                  </Link>
                ) : (
                  <>
                    <Link
                      to="/register"
                      className="inline-flex min-h-[48px] items-center justify-center gap-2 rounded-xl bg-[#087F75] px-6 py-3 text-base font-semibold text-white shadow-xs transition-colors hover:bg-[#066B63] focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#087F75]"
                    >
                      Create account
                      <ArrowRightIcon className="h-4 w-4" />
                    </Link>
                    <Link
                      to="/login"
                      className="inline-flex min-h-[48px] items-center justify-center rounded-xl border border-[#D4DFE5] bg-white px-6 py-3 text-base font-semibold text-[#12304A] transition-colors hover:bg-[#F5F8FA] focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#087F75]"
                    >
                      Sign in
                    </Link>
                  </>
                )}
              </div>

              {!isAuthenticated && (
                <p className="mt-4 text-sm text-[#5F7180]">
                  Already verified?{" "}
                  <Link
                    to="/login"
                    className="font-semibold text-[#087F75] underline-offset-4 hover:underline"
                  >
                    Sign in to your account
                  </Link>{" "}
                  or{" "}
                  <Link
                    to="/verify-email"
                    className="font-medium text-[#12304A] underline-offset-4 hover:underline"
                  >
                    resend verification email
                  </Link>
                  .
                </p>
              )}
            </div>

            <div className="mc-animate-hero lg:col-span-6" style={{ animationDelay: "90ms" }}>
              <div className="overflow-hidden rounded-2xl border border-[#E2E8EB] bg-[#F5F8FA] shadow-sm">
                <img
                  src="/images/hero-consultation.jpg"
                  alt="A doctor speaking warmly with a patient during a consultation in a bright hospital room"
                  className="aspect-[4/3] w-full object-cover"
                  loading="eager"
                />
              </div>
            </div>
          </div>
        </section>

        {/* Quick Patient Services */}
        <section id="services" className="py-16 sm:py-20">
          <div className="mx-auto max-w-7xl px-4 sm:px-6 lg:px-8">
            <Reveal>
              <div className="max-w-2xl">
                <p className="text-xs font-semibold uppercase tracking-wider text-[#087F75]">
                  Patient Services
                </p>
                <h2 className="mt-2 text-2xl font-bold tracking-tight text-[#12304A] sm:text-3xl">
                  What you can do with MediConnect
                </h2>
                <p className="mt-3 text-base text-[#526575]">
                  Start with your verified patient account to keep your personal details,
                  communication preferences, and notifications organised in one place.
                </p>
              </div>
            </Reveal>

            <div className="mt-10 grid gap-5 sm:grid-cols-2 lg:grid-cols-4">
              {PATIENT_SERVICES.map((service, index) => {
                const Icon = service.icon;
                return (
                  <Reveal key={service.title} delayMs={index * 60}>
                    <Link
                      to={service.to}
                      className="mc-card-elevate group flex h-full flex-col justify-between rounded-2xl border border-[#E2E8EB] bg-white p-6 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#087F75]"
                    >
                      <div>
                        <span className="inline-flex h-11 w-11 items-center justify-center rounded-xl bg-[#EAF7F5] text-[#087F75]">
                          <Icon className="h-5 w-5" />
                        </span>
                        <h3 className="mt-5 text-lg font-semibold text-[#12304A]">
                          {service.title}
                        </h3>
                        <p className="mt-2 text-sm leading-relaxed text-[#526575]">
                          {service.description}
                        </p>
                      </div>
                      <span className="mt-6 inline-flex items-center gap-1.5 text-sm font-semibold text-[#087F75] group-hover:text-[#066B63]">
                        {service.actionLabel}
                        <ArrowRightIcon className="h-4 w-4 transition-transform group-hover:translate-x-0.5" />
                      </span>
                    </Link>
                  </Reveal>
                );
              })}
            </div>

            <Reveal delayMs={120}>
              <div className="mt-8 rounded-2xl border border-[#E2E8EB] bg-white p-5 sm:flex sm:items-center sm:justify-between sm:gap-6 sm:px-6">
                <div className="max-w-3xl">
                  <p className="text-sm font-semibold text-[#12304A]">
                    More hospital services coming soon
                  </p>
                  <p className="mt-1 text-sm text-[#526575]">
                    Online doctor search, hospital directories, appointment booking, prescriptions,
                    and clinical records will appear in your patient dashboard as participating
                    hospitals enable them.
                  </p>
                </div>
                <Link
                  to="/help"
                  className="mt-3 inline-flex shrink-0 items-center gap-1.5 text-sm font-semibold text-[#087F75] hover:text-[#066B63] sm:mt-0"
                >
                  Learn more
                  <ArrowRightIcon className="h-4 w-4" />
                </Link>
              </div>
            </Reveal>
          </div>
        </section>

        {/* How It Works — 3 Simple Steps */}
        <section id="how-it-works" className="border-y border-[#E2E8EB] bg-white py-16 sm:py-20">
          <div className="mx-auto max-w-7xl px-4 sm:px-6 lg:px-8">
            <Reveal>
              <div className="max-w-2xl">
                <p className="text-xs font-semibold uppercase tracking-wider text-[#087F75]">
                  Getting Started
                </p>
                <h2 className="mt-2 text-2xl font-bold tracking-tight text-[#12304A] sm:text-3xl">
                  Getting started is simple
                </h2>
                <p className="mt-3 text-base text-[#526575]">
                  Set up your MediConnect patient account in three straightforward steps.
                </p>
              </div>
            </Reveal>

            <ol className="mt-10 grid gap-6 md:grid-cols-3">
              {GETTING_STARTED_STEPS.map((step, index) => (
                <Reveal key={step.number} delayMs={index * 70}>
                  <li className="h-full rounded-2xl border border-[#E2E8EB] bg-[#F5F8FA] p-6 sm:p-7">
                    <span className="inline-flex h-10 w-10 items-center justify-center rounded-xl bg-[#087F75] text-sm font-bold text-white">
                      {step.number}
                    </span>
                    <h3 className="mt-5 text-lg font-semibold text-[#12304A]">{step.title}</h3>
                    <p className="mt-2 text-sm leading-relaxed text-[#526575]">
                      {step.description}
                    </p>
                  </li>
                </Reveal>
              ))}
            </ol>
          </div>
        </section>

        {/* Privacy & Trust Section */}
        <section id="privacy" className="py-16 sm:py-20">
          <div className="mx-auto max-w-7xl px-4 sm:px-6 lg:px-8">
            <Reveal>
              <div className="max-w-2xl">
                <p className="text-xs font-semibold uppercase tracking-wider text-[#087F75]">
                  Healthcare Made Easier
                </p>
                <h2 className="mt-2 text-2xl font-bold tracking-tight text-[#12304A] sm:text-3xl">
                  One account. More connected care.
                </h2>
                <p className="mt-3 text-base text-[#526575]">
                  Built to give patients a calm, reliable way to manage their personal healthcare
                  account without unnecessary complexity.
                </p>
              </div>
            </Reveal>

            <div className="mt-10 grid gap-6 md:grid-cols-3">
              {TRUST_PILLARS.map((pillar, index) => {
                const Icon = pillar.icon;
                return (
                  <Reveal key={pillar.title} delayMs={index * 70}>
                    <div className="h-full rounded-2xl border border-[#E2E8EB] bg-white p-6 sm:p-7">
                      <span className="inline-flex h-11 w-11 items-center justify-center rounded-xl bg-[#EAF7F5] text-[#087F75]">
                        <Icon className="h-5 w-5" />
                      </span>
                      <h3 className="mt-5 text-lg font-semibold text-[#12304A]">{pillar.title}</h3>
                      <p className="mt-2 text-sm leading-relaxed text-[#526575]">
                        {pillar.description}
                      </p>
                    </div>
                  </Reveal>
                );
              })}
            </div>
          </div>
        </section>

        {/* Frequently Asked Questions */}
        <section id="faq" className="border-t border-[#E2E8EB] bg-white py-16 sm:py-20">
          <div className="mx-auto max-w-4xl px-4 sm:px-6 lg:px-8">
            <Reveal>
              <div className="text-center">
                <p className="text-xs font-semibold uppercase tracking-wider text-[#087F75]">
                  Common Questions
                </p>
                <h2 className="mt-2 text-2xl font-bold tracking-tight text-[#12304A] sm:text-3xl">
                  Frequently asked questions
                </h2>
              </div>
            </Reveal>

            <div className="mt-10 divide-y divide-[#E2E8EB] rounded-2xl border border-[#E2E8EB] bg-white">
              {FAQ_ITEMS.map((item) => {
                const isOpen = openFaqId === item.id;
                const panelId = `faq-panel-${item.id}`;
                return (
                  <div key={item.id} className="px-5 sm:px-6">
                    <h3>
                      <button
                        type="button"
                        aria-expanded={isOpen}
                        aria-controls={panelId}
                        onClick={() => setOpenFaqId(isOpen ? null : item.id)}
                        className="flex w-full items-center justify-between gap-4 py-5 text-left text-base font-semibold text-[#12304A] transition-colors hover:text-[#087F75] focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#087F75]"
                      >
                        <span>{item.question}</span>
                        <ChevronDownIcon
                          className={`h-5 w-5 shrink-0 text-[#526575] transition-transform duration-200 ${
                            isOpen ? "rotate-180 text-[#087F75]" : ""
                          }`}
                        />
                      </button>
                    </h3>
                    {isOpen && (
                      <div id={panelId} className="pb-5 pr-8 text-sm leading-relaxed text-[#526575]">
                        {item.answer}
                      </div>
                    )}
                  </div>
                );
              })}
            </div>
          </div>
        </section>

        {/* Help & Emergency Notice + Final CTA */}
        <section id="help" className="border-t border-[#E2E8EB] bg-[#F5F8FA] py-16 sm:py-20">
          <div className="mx-auto max-w-7xl space-y-8 px-4 sm:px-6 lg:px-8">
            <Reveal>
              <div className="rounded-2xl border border-[#E2E8EB] bg-white p-6 sm:p-10">
                <div className="flex flex-col justify-between gap-6 lg:flex-row lg:items-center">
                  <div className="max-w-2xl">
                    <h2 className="text-2xl font-bold tracking-tight text-[#12304A]">
                      Ready to manage your care online?
                    </h2>
                    <p className="mt-2 text-base text-[#526575]">
                      Create your patient account in minutes, or sign in to continue where you left
                      off.
                    </p>
                  </div>
                  <div className="flex flex-col gap-3 sm:flex-row">
                    {isAuthenticated ? (
                      <Link
                        to="/dashboard"
                        className="inline-flex min-h-[46px] items-center justify-center gap-2 rounded-xl bg-[#087F75] px-6 py-2.5 text-sm font-semibold text-white hover:bg-[#066B63]"
                      >
                        Go to Dashboard
                        <ArrowRightIcon className="h-4 w-4" />
                      </Link>
                    ) : (
                      <>
                        <Link
                          to="/register"
                          className="inline-flex min-h-[46px] items-center justify-center rounded-xl bg-[#087F75] px-6 py-2.5 text-sm font-semibold text-white hover:bg-[#066B63]"
                        >
                          Create account
                        </Link>
                        <Link
                          to="/login"
                          className="inline-flex min-h-[46px] items-center justify-center rounded-xl border border-[#E2E8EB] bg-white px-6 py-2.5 text-sm font-semibold text-[#12304A] hover:bg-[#F5F8FA]"
                        >
                          Sign in
                        </Link>
                      </>
                    )}
                    <Link
                      to="/help"
                      className="inline-flex min-h-[46px] items-center justify-center rounded-xl border border-[#E2E8EB] bg-white px-5 py-2.5 text-sm font-semibold text-[#526575] hover:bg-[#F5F8FA] hover:text-[#12304A]"
                    >
                      Visit help centre
                    </Link>
                  </div>
                </div>
              </div>
            </Reveal>

            {/* Medical Emergency Notice */}
            <div
              role="note"
              aria-label="Medical emergency notice"
              className="flex items-start gap-3.5 rounded-2xl border border-[#A86413]/25 bg-amber-50/80 p-5 text-sm text-amber-950"
            >
              <AlertCircleIcon className="mt-0.5 h-5 w-5 shrink-0 text-[#A86413]" />
              <p className="leading-relaxed">
                <strong className="font-semibold">For medical emergencies:</strong> Contact your
                local emergency services immediately. Do not use the MediConnect patient portal for
                urgent medical assistance.
              </p>
            </div>
          </div>
        </section>
      </main>

      {/* Footer */}
      <footer className="border-t border-[#E2E8EB] bg-white">
        <div className="mx-auto max-w-7xl px-4 py-12 sm:px-6 lg:px-8">
          <div className="grid gap-10 sm:grid-cols-2 lg:grid-cols-4">
            <div className="space-y-3">
              <BrandMark to="/" subtitle="Patient Portal" compact />
              <p className="max-w-xs text-sm leading-relaxed text-[#526575]">
                Connecting patients with participating hospitals through one calm, accessible
                patient portal.
              </p>
            </div>

            <div>
              <h3 className="text-xs font-semibold uppercase tracking-wider text-[#12304A]">
                Account
              </h3>
              <ul className="mt-4 space-y-2.5 text-sm text-[#526575]">
                <li>
                  <Link to="/login" className="hover:text-[#087F75]">
                    Sign in
                  </Link>
                </li>
                <li>
                  <Link to="/register" className="hover:text-[#087F75]">
                    Create account
                  </Link>
                </li>
                <li>
                  <Link to="/verify-email" className="hover:text-[#087F75]">
                    Verify email
                  </Link>
                </li>
                <li>
                  <Link to="/forgot-password" className="hover:text-[#087F75]">
                    Reset password
                  </Link>
                </li>
              </ul>
            </div>

            <div>
              <h3 className="text-xs font-semibold uppercase tracking-wider text-[#12304A]">
                Support
              </h3>
              <ul className="mt-4 space-y-2.5 text-sm text-[#526575]">
                <li>
                  <Link to="/help" className="hover:text-[#087F75]">
                    Help centre
                  </Link>
                </li>
                <li>
                  <a href="#how-it-works" className="hover:text-[#087F75]">
                    How it works
                  </a>
                </li>
                <li>
                  <a href="#faq" className="hover:text-[#087F75]">
                    Frequently asked questions
                  </a>
                </li>
              </ul>
            </div>

            <div>
              <h3 className="text-xs font-semibold uppercase tracking-wider text-[#12304A]">
                Legal
              </h3>
              <ul className="mt-4 space-y-2.5 text-sm text-[#526575]">
                <li>
                  <Link to="/privacy" className="hover:text-[#087F75]">
                    Privacy Policy
                  </Link>
                </li>
                <li>
                  <Link to="/terms" className="hover:text-[#087F75]">
                    Terms of Use
                  </Link>
                </li>
              </ul>
            </div>
          </div>

          <div className="mt-10 border-t border-[#E2E8EB] pt-6 text-xs text-[#5F7180]">
            &copy; {new Date().getFullYear()} MediConnect. All rights reserved.
          </div>
        </div>
      </footer>
    </div>
  );
}
