import { Link } from "react-router-dom";
import { BrandMark } from "../../components/ui/BrandMark";
import { ArrowLeftIcon } from "../../components/ui/Icons";

export function PatientPrivacyPage() {
  return (
    <div className="min-h-screen bg-[#F5F8FA] text-[#12304A]">
      <header className="sticky top-0 z-30 border-b border-[#E2E8EB] bg-white">
        <div className="mx-auto flex h-16 max-w-4xl items-center justify-between px-4 sm:px-6">
          <BrandMark to="/" subtitle="Patient Portal" compact />
          <Link
            to="/"
            className="inline-flex items-center gap-1.5 rounded-xl px-3 py-2 text-sm font-medium text-[#526575] hover:bg-[#F5F8FA] hover:text-[#12304A]"
          >
            <ArrowLeftIcon className="h-4 w-4" />
            Back to home
          </Link>
        </div>
      </header>

      <main className="mx-auto max-w-4xl px-4 py-12 sm:px-6">
        <article className="space-y-6 rounded-2xl border border-[#E2E8EB] bg-white p-6 sm:p-10">
          <div>
            <p className="text-xs font-semibold uppercase tracking-wider text-[#087F75]">
              Privacy Notice · Version 1.0
            </p>
            <h1 className="mt-2 text-3xl font-bold tracking-tight text-[#12304A]">
              MediConnect Patient Privacy Policy
            </h1>
            <p className="mt-2 text-sm text-[#5F7180]">
              How we collect, use, and protect your personal information in the Patient Portal.
            </p>
          </div>

          <section className="space-y-2">
            <h2 className="text-lg font-semibold text-[#12304A]">1. Information you provide</h2>
            <p className="text-sm leading-relaxed text-[#526575]">
              When you create a MediConnect patient account, we collect your name, email address,
              and account credentials. During profile setup, you may provide your date of birth,
              mobile number, address, emergency contact, and communication preferences.
            </p>
          </section>

          <section className="space-y-2">
            <h2 className="text-lg font-semibold text-[#12304A]">2. How your information is used</h2>
            <p className="text-sm leading-relaxed text-[#526575]">
              Your account details are used to verify your identity, maintain your patient profile
              across participating hospitals, and send notifications or reminders according to the
              preferences you choose.
            </p>
          </section>

          <section className="space-y-2">
            <h2 className="text-lg font-semibold text-[#12304A]">3. Your choices and preferences</h2>
            <p className="text-sm leading-relaxed text-[#526575]">
              You can review and update your personal details and optional email or SMS reminder
              preferences anytime from your Patient Profile once signed in.
            </p>
          </section>

          <section className="space-y-2">
            <h2 className="text-lg font-semibold text-[#12304A]">4. Account security</h2>
            <p className="text-sm leading-relaxed text-[#526575]">
              Please keep your password confidential and sign out when using a shared device. You
              can update your password anytime from Settings or reset it if you suspect unauthorised
              access.
            </p>
          </section>
        </article>
      </main>
    </div>
  );
}
