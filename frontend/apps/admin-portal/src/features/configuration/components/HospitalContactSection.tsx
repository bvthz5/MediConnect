import { AdminIcon } from "../../../components/AdminIcon";
import type { SectionProps } from "./HospitalProfileSection";

export function HospitalContactSection({ register, errors, disabled }: SectionProps) {
  const emailError = errors.contact?.email?.message;
  const phoneError = errors.contact?.phone?.message;

  return (
    <section
      aria-labelledby="hospital-contact-heading"
      className="rounded-2xl border border-[#E5EAF1] bg-white p-5 shadow-[0_1px_2px_rgba(20,33,61,0.04)] sm:p-6"
    >
      <div className="flex items-start gap-3">
        <span
          aria-hidden="true"
          className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-teal-50 text-teal-700"
        >
          <AdminIcon name="activity" className="h-5 w-5" />
        </span>
        <div>
          <h3 id="hospital-contact-heading" className="text-[15px] font-semibold text-[#14213D]">
            Contact Information
          </h3>
          <p className="mt-0.5 text-xs text-[#64748B]">
            Official administrative communication channels for the hospital.
          </p>
        </div>
      </div>

      <div className="mt-5 grid gap-5 sm:grid-cols-2">
        <div>
          <label
            htmlFor="hospital-contact-email"
            className="block text-xs font-semibold text-[#14213D]"
          >
            Official Email <span className="text-rose-600">*</span>
          </label>
          <input
            id="hospital-contact-email"
            type="email"
            maxLength={254}
            disabled={disabled}
            placeholder="admin@hospital.org"
            aria-invalid={Boolean(emailError)}
            aria-describedby={emailError ? "hospital-contact-email-error" : undefined}
            {...register("contact.email")}
            className={`mt-1.5 block w-full rounded-xl border bg-white px-3.5 py-2.5 text-sm text-[#14213D] placeholder:text-slate-400 transition focus:outline-none focus:ring-2 disabled:cursor-not-allowed disabled:bg-slate-50 ${
              emailError
                ? "border-rose-400 focus:border-rose-500 focus:ring-rose-200"
                : "border-[#E5EAF1] focus:border-teal-600 focus:ring-teal-500/20"
            }`}
          />
          {emailError && (
            <p
              id="hospital-contact-email-error"
              role="alert"
              className="mt-1.5 text-xs text-rose-700"
            >
              {emailError}
            </p>
          )}
        </div>

        <div>
          <label
            htmlFor="hospital-contact-phone"
            className="block text-xs font-semibold text-[#14213D]"
          >
            Telephone Number <span className="text-rose-600">*</span>
          </label>
          <input
            id="hospital-contact-phone"
            type="tel"
            maxLength={20}
            disabled={disabled}
            placeholder="+1 555 234 5678"
            aria-invalid={Boolean(phoneError)}
            aria-describedby={phoneError ? "hospital-contact-phone-error" : undefined}
            {...register("contact.phone")}
            className={`mt-1.5 block w-full rounded-xl border bg-white px-3.5 py-2.5 text-sm text-[#14213D] placeholder:text-slate-400 transition focus:outline-none focus:ring-2 disabled:cursor-not-allowed disabled:bg-slate-50 ${
              phoneError
                ? "border-rose-400 focus:border-rose-500 focus:ring-rose-200"
                : "border-[#E5EAF1] focus:border-teal-600 focus:ring-teal-500/20"
            }`}
          />
          {phoneError && (
            <p
              id="hospital-contact-phone-error"
              role="alert"
              className="mt-1.5 text-xs text-rose-700"
            >
              {phoneError}
            </p>
          )}
        </div>
      </div>
    </section>
  );
}
