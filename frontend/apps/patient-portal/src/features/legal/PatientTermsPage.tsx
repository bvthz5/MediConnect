import { Link } from "react-router-dom";
import { BrandMark } from "../../components/ui/BrandMark";
import { ArrowLeftIcon } from "../../components/ui/Icons";

export function PatientTermsPage() {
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
              Terms of Use · Version 1.0
            </p>
            <h1 className="mt-2 text-3xl font-bold tracking-tight text-[#12304A]">
              MediConnect Patient Portal Terms of Use
            </h1>
            <p className="mt-2 text-sm text-[#5F7180]">
              Please review these terms before using your MediConnect patient account.
            </p>
          </div>

          <section className="space-y-2">
            <h2 className="text-lg font-semibold text-[#12304A]">1. Not for medical emergencies</h2>
            <p className="text-sm leading-relaxed text-[#526575]">
              The MediConnect Patient Portal is not intended for urgent or emergency medical care.
              If you have a medical emergency, contact your local emergency services immediately.
            </p>
          </section>

          <section className="space-y-2">
            <h2 className="text-lg font-semibold text-[#12304A]">2. Your account responsibility</h2>
            <p className="text-sm leading-relaxed text-[#526575]">
              You agree to provide accurate contact information and keep your login credentials
              secure. Do not share your password with anyone else.
            </p>
          </section>

          <section className="space-y-2">
            <h2 className="text-lg font-semibold text-[#12304A]">3. Participating hospital services</h2>
            <p className="text-sm leading-relaxed text-[#526575]">
              Available portal features depend on the services enabled by participating hospitals.
              Clinical care, diagnosis, and medical advice are provided solely by qualified
              healthcare professionals at your treating hospital.
            </p>
          </section>
        </article>
      </main>
    </div>
  );
}
