import type { HospitalConfigurationFormValues } from "@mediconnect/validation";
import type { FieldErrors, UseFormRegister } from "react-hook-form";
import { AdminIcon } from "../../../components/AdminIcon";

export interface SectionProps {
  register: UseFormRegister<HospitalConfigurationFormValues>;
  errors: FieldErrors<HospitalConfigurationFormValues>;
  disabled?: boolean;
}

export function HospitalProfileSection({ register, errors, disabled }: SectionProps) {
  const nameError = errors.profile?.name?.message;
  const regError = errors.profile?.registration_number?.message;

  return (
    <section
      aria-labelledby="hospital-profile-heading"
      className="rounded-2xl border border-[#E5EAF1] bg-white p-5 shadow-[0_1px_2px_rgba(20,33,61,0.04)] sm:p-6"
    >
      <div className="flex items-start gap-3">
        <span
          aria-hidden="true"
          className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-[#14233D]/[0.07] text-[#14233D]"
        >
          <AdminIcon name="building" className="h-5 w-5" />
        </span>
        <div>
          <h3 id="hospital-profile-heading" className="text-[15px] font-semibold text-[#14213D]">
            Hospital Profile
          </h3>
          <p className="mt-0.5 text-xs text-[#64748B]">
            Official facility identity and regulatory registration details.
          </p>
        </div>
      </div>

      <div className="mt-5 grid gap-5 sm:grid-cols-2">
        <div>
          <label
            htmlFor="hospital-profile-name"
            className="block text-xs font-semibold text-[#14213D]"
          >
            Hospital Name <span className="text-rose-600">*</span>
          </label>
          <input
            id="hospital-profile-name"
            type="text"
            maxLength={150}
            disabled={disabled}
            placeholder="e.g. MediConnect General Hospital"
            aria-invalid={Boolean(nameError)}
            aria-describedby={nameError ? "hospital-profile-name-error" : undefined}
            {...register("profile.name")}
            className={`mt-1.5 block w-full rounded-xl border bg-white px-3.5 py-2.5 text-sm text-[#14213D] placeholder:text-slate-400 transition focus:outline-none focus:ring-2 disabled:cursor-not-allowed disabled:bg-slate-50 ${
              nameError
                ? "border-rose-400 focus:border-rose-500 focus:ring-rose-200"
                : "border-[#E5EAF1] focus:border-teal-600 focus:ring-teal-500/20"
            }`}
          />
          {nameError && (
            <p id="hospital-profile-name-error" role="alert" className="mt-1.5 text-xs text-rose-700">
              {nameError}
            </p>
          )}
        </div>

        <div>
          <label
            htmlFor="hospital-profile-reg"
            className="block text-xs font-semibold text-[#14213D]"
          >
            Registration Number <span className="text-rose-600">*</span>
          </label>
          <input
            id="hospital-profile-reg"
            type="text"
            maxLength={80}
            disabled={disabled}
            placeholder="e.g. REG-2026-001"
            aria-invalid={Boolean(regError)}
            aria-describedby={regError ? "hospital-profile-reg-error" : undefined}
            {...register("profile.registration_number")}
            className={`mt-1.5 block w-full rounded-xl border bg-white px-3.5 py-2.5 text-sm text-[#14213D] placeholder:text-slate-400 transition focus:outline-none focus:ring-2 disabled:cursor-not-allowed disabled:bg-slate-50 ${
              regError
                ? "border-rose-400 focus:border-rose-500 focus:ring-rose-200"
                : "border-[#E5EAF1] focus:border-teal-600 focus:ring-teal-500/20"
            }`}
          />
          {regError && (
            <p id="hospital-profile-reg-error" role="alert" className="mt-1.5 text-xs text-rose-700">
              {regError}
            </p>
          )}
        </div>
      </div>
    </section>
  );
}
