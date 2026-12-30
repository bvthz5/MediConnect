import { Link } from "react-router-dom";
import { BrandMark } from "../../components/ui/BrandMark";
import {
  AlertCircleIcon,
  ArrowLeftIcon,
  HelpCircleIcon,
  LockIcon,
  MailIcon,
  UserIcon,
} from "../../components/ui/Icons";

const HELP_TOPICS = [
  {
    title: "Creating your patient account",
    description:
      "Register with your full name, email address, and a strong password. You will receive an email with a link to confirm your address before signing in.",
    actionLabel: "Create account",
    to: "/register",
    icon: UserIcon,
  },
  {
    title: "Verifying your email address",
    description:
      "If your verification link expired or did not arrive in your inbox, check your spam folder or request a fresh verification link.",
    actionLabel: "Resend verification email",
    to: "/verify-email",
    icon: MailIcon,
  },
  {
    title: "Resetting a forgotten password",
    description:
      "Cannot remember your password? Request a single-use reset link sent to your registered email address.",
    actionLabel: "Reset password",
    to: "/forgot-password",
    icon: LockIcon,
  },
  {
    title: "Signing in to your account",
    description:
      "Sign in with your email and password, or use Google sign-in if you have already verified your MediConnect account with the same email.",
    actionLabel: "Go to sign in",
    to: "/login",
    icon: HelpCircleIcon,
  },
] as const;

export function PatientHelpPage() {
  return (
    <div className="min-h-screen bg-[#F5F8FA] text-[#12304A]">
      <header className="sticky top-0 z-30 border-b border-[#E2E8EB] bg-white">
        <div className="mx-auto flex h-16 max-w-5xl items-center justify-between px-4 sm:px-6">
          <BrandMark to="/" subtitle="Patient Portal" compact />
          <div className="flex items-center gap-2.5">
            <Link
              to="/"
              className="inline-flex items-center gap-1.5 rounded-xl px-3 py-2 text-sm font-medium text-[#526575] hover:bg-[#F5F8FA] hover:text-[#12304A]"
            >
              <ArrowLeftIcon className="h-4 w-4" />
              Home
            </Link>
            <Link
              to="/login"
              className="inline-flex min-h-[40px] items-center rounded-xl bg-[#087F75] px-4 py-2 text-sm font-semibold text-white hover:bg-[#066B63]"
            >
              Sign in
            </Link>
          </div>
        </div>
      </header>

      <main className="mx-auto max-w-5xl px-4 py-12 sm:px-6">
        <div className="max-w-2xl">
          <p className="text-xs font-semibold uppercase tracking-wider text-[#087F75]">
            Help Centre
          </p>
          <h1 className="mt-2 text-3xl font-bold tracking-tight text-[#12304A]">
            How can we help you?
          </h1>
          <p className="mt-3 text-base text-[#526575]">
            Find clear guidance on creating your account, verifying your email, signing in, and
            managing your MediConnect patient profile.
          </p>
        </div>

        <div className="mt-10 grid gap-5 sm:grid-cols-2">
          {HELP_TOPICS.map((topic) => {
            const Icon = topic.icon;
            return (
              <div
                key={topic.title}
                className="flex flex-col justify-between rounded-2xl border border-[#E2E8EB] bg-white p-6"
              >
                <div>
                  <span className="inline-flex h-10 w-10 items-center justify-center rounded-xl bg-[#EAF7F5] text-[#087F75]">
                    <Icon className="h-5 w-5" />
                  </span>
                  <h2 className="mt-4 text-lg font-semibold text-[#12304A]">{topic.title}</h2>
                  <p className="mt-2 text-sm leading-relaxed text-[#526575]">{topic.description}</p>
                </div>
                <Link
                  to={topic.to}
                  className="mt-5 inline-flex items-center text-sm font-semibold text-[#087F75] hover:text-[#066B63]"
                >
                  {topic.actionLabel} &rarr;
                </Link>
              </div>
            );
          })}
        </div>

        <div
          role="note"
          className="mt-10 flex items-start gap-3.5 rounded-2xl border border-[#A86413]/25 bg-amber-50 p-5 text-sm text-amber-950"
        >
          <AlertCircleIcon className="mt-0.5 h-5 w-5 shrink-0 text-[#A86413]" />
          <p className="leading-relaxed">
            <strong className="font-semibold">Medical emergencies:</strong> If you or someone else is
            experiencing a medical emergency, please contact your local emergency services or visit
            the nearest emergency department immediately. Do not use the patient portal for urgent
            medical assistance.
          </p>
        </div>
      </main>
    </div>
  );
}
