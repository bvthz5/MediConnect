import { AdminIcon } from "../../../components/AdminIcon";
import type { SectionProps } from "./HospitalProfileSection";

export function HospitalAddressSection({ register, errors, disabled }: SectionProps) {
  const line1Error = errors.address?.line1?.message;
  const line2Error = errors.address?.line2?.message;
  const cityError = errors.address?.city?.message;
  const stateError = errors.address?.state?.message;
  const countryError = errors.address?.country?.message;
  const postalError = errors.address?.postal_code?.message;

  const fieldClass = (hasError: boolean) =>
    `mt-1.5 block w-full rounded-xl border bg-white px-3.5 py-2.5 text-sm text-[#14213D] placeholder:text-slate-400 transition focus:outline-none focus:ring-2 disabled:cursor-not-allowed disabled:bg-slate-50 ${
      hasError
        ? "border-rose-400 focus:border-rose-500 focus:ring-rose-200"
        : "border-[#E5EAF1] focus:border-teal-600 focus:ring-teal-500/20"
    }`;

  return (
    <section
      aria-labelledby="hospital-address-heading"
      className="rounded-2xl border border-[#E5EAF1] bg-white p-5 shadow-[0_1px_2px_rgba(20,33,61,0.04)] sm:p-6"
    >
      <div className="flex items-start gap-3">
        <span
          aria-hidden="true"
          className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-sky-50 text-sky-700"
        >
          <AdminIcon name="layers" className="h-5 w-5" />
        </span>
        <div>
          <h3 id="hospital-address-heading" className="text-[15px] font-semibold text-[#14213D]">
            Registered Address
          </h3>
          <p className="mt-0.5 text-xs text-[#64748B]">
            Primary physical location of the hospital facility.
          </p>
        </div>
      </div>

      <div className="mt-5 grid gap-5 sm:grid-cols-2">
        <div className="sm:col-span-2">
          <label
            htmlFor="hospital-address-line1"
            className="block text-xs font-semibold text-[#14213D]"
          >
            Address Line 1 <span className="text-rose-600">*</span>
          </label>
          <input
            id="hospital-address-line1"
            type="text"
            maxLength={250}
            disabled={disabled}
            placeholder="e.g. 100 Medical Center Parkway"
            aria-invalid={Boolean(line1Error)}
            aria-describedby={line1Error ? "hospital-address-line1-error" : undefined}
            {...register("address.line1")}
            className={fieldClass(Boolean(line1Error))}
          />
          {line1Error && (
            <p
              id="hospital-address-line1-error"
              role="alert"
              className="mt-1.5 text-xs text-rose-700"
            >
              {line1Error}
            </p>
          )}
        </div>

        <div className="sm:col-span-2">
          <label
            htmlFor="hospital-address-line2"
            className="block text-xs font-semibold text-[#14213D]"
          >
            Address Line 2 <span className="font-normal text-[#64748B]">(Optional)</span>
          </label>
          <input
            id="hospital-address-line2"
            type="text"
            maxLength={250}
            disabled={disabled}
            placeholder="Suite, building, or wing"
            aria-invalid={Boolean(line2Error)}
            aria-describedby={line2Error ? "hospital-address-line2-error" : undefined}
            {...register("address.line2")}
            className={fieldClass(Boolean(line2Error))}
          />
          {line2Error && (
            <p
              id="hospital-address-line2-error"
              role="alert"
              className="mt-1.5 text-xs text-rose-700"
            >
              {line2Error}
            </p>
          )}
        </div>

        <div>
          <label
            htmlFor="hospital-address-city"
            className="block text-xs font-semibold text-[#14213D]"
          >
            City <span className="text-rose-600">*</span>
          </label>
          <input
            id="hospital-address-city"
            type="text"
            maxLength={100}
            disabled={disabled}
            placeholder="e.g. Austin"
            aria-invalid={Boolean(cityError)}
            aria-describedby={cityError ? "hospital-address-city-error" : undefined}
            {...register("address.city")}
            className={fieldClass(Boolean(cityError))}
          />
          {cityError && (
            <p
              id="hospital-address-city-error"
              role="alert"
              className="mt-1.5 text-xs text-rose-700"
            >
              {cityError}
            </p>
          )}
        </div>

        <div>
          <label
            htmlFor="hospital-address-state"
            className="block text-xs font-semibold text-[#14213D]"
          >
            State <span className="text-rose-600">*</span>
          </label>
          <input
            id="hospital-address-state"
            type="text"
            maxLength={100}
            disabled={disabled}
            placeholder="e.g. TX"
            aria-invalid={Boolean(stateError)}
            aria-describedby={stateError ? "hospital-address-state-error" : undefined}
            {...register("address.state")}
            className={fieldClass(Boolean(stateError))}
          />
          {stateError && (
            <p
              id="hospital-address-state-error"
              role="alert"
              className="mt-1.5 text-xs text-rose-700"
            >
              {stateError}
            </p>
          )}
        </div>

        <div>
          <label
            htmlFor="hospital-address-country"
            className="block text-xs font-semibold text-[#14213D]"
          >
            Country <span className="text-rose-600">*</span>
          </label>
          <input
            id="hospital-address-country"
            type="text"
            maxLength={100}
            disabled={disabled}
            placeholder="e.g. United States"
            aria-invalid={Boolean(countryError)}
            aria-describedby={countryError ? "hospital-address-country-error" : undefined}
            {...register("address.country")}
            className={fieldClass(Boolean(countryError))}
          />
          {countryError && (
            <p
              id="hospital-address-country-error"
              role="alert"
              className="mt-1.5 text-xs text-rose-700"
            >
              {countryError}
            </p>
          )}
        </div>

        <div>
          <label
            htmlFor="hospital-address-postal"
            className="block text-xs font-semibold text-[#14213D]"
          >
            Postal Code <span className="text-rose-600">*</span>
          </label>
          <input
            id="hospital-address-postal"
            type="text"
            maxLength={20}
            disabled={disabled}
            placeholder="e.g. 78701"
            aria-invalid={Boolean(postalError)}
            aria-describedby={postalError ? "hospital-address-postal-error" : undefined}
            {...register("address.postal_code")}
            className={fieldClass(Boolean(postalError))}
          />
          {postalError && (
            <p
              id="hospital-address-postal-error"
              role="alert"
              className="mt-1.5 text-xs text-rose-700"
            >
              {postalError}
            </p>
          )}
        </div>
      </div>
    </section>
  );
}
