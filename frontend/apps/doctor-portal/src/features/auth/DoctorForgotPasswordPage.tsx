import { ApiRequestError } from "@mediconnect/api-client";
import { useId, useState, type FormEvent } from "react";
import { Link } from "react-router-dom";
import { doctorApiClient } from "../../lib/api";
import { DoctorBrandPanel } from "./DoctorBrandPanel";
import { DoctorLoginLayout } from "./DoctorLoginLayout";

/** Forgot Password page (/auth/forgot-password) with anti-enumeration generic response. */
export function DoctorForgotPasswordPage() {
  const emailId = useId();
  const [email, setEmail] = useState("");
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [submittedMessage, setSubmittedMessage] = useState<string | null>(null);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);

  const handleSubmit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (isSubmitting) return;
    const trimmed = email.trim().toLowerCase();
    if (!trimmed || !trimmed.includes("@")) {
      setErrorMessage("Enter a valid clinical email address.");
      return;
    }

    setErrorMessage(null);
    setIsSubmitting(true);
    try {
      const res = await doctorApiClient.forgotDoctorPassword({ email: trimmed });
      setSubmittedMessage(res.message);
    } catch (err) {
      setErrorMessage(
        err instanceof ApiRequestError
          ? err.message
          : "Unable to submit password reset request. Please try again.",
      );
    } finally {
      setIsSubmitting(false);
    }
  };

  return (
    <DoctorLoginLayout brandPanel={<DoctorBrandPanel />}>
      <section
        aria-labelledby="doctor-forgot-heading"
        className="w-full max-w-[430px] rounded-2xl border border-slate-200/90 bg-white p-6 shadow-[0_20px_50px_-24px_rgba(15,23,42,0.22)] sm:p-8"
      >
        <span className="inline-flex items-center gap-1.5 rounded-full border border-teal-600/20 bg-teal-50 px-2.5 py-1 text-[11px] font-semibold tracking-wide text-teal-800">
          Password Recovery
        </span>

        <h1
          id="doctor-forgot-heading"
          className="mt-4 text-2xl font-bold tracking-tight text-[#0B1D33]"
        >
          Reset Your Password
        </h1>
        <p className="mt-1.5 text-sm text-slate-600">
          Enter your clinical email address and we will send a single-use reset link if an active
          MediConnect password account exists.
        </p>

        {submittedMessage ? (
          <div className="mt-5 space-y-4">
            <div
              role="status"
              className="rounded-xl border border-teal-200 bg-teal-50 p-3.5 text-xs leading-relaxed text-teal-950"
            >
              {submittedMessage}
            </div>
            <Link
              to="/login"
              className="inline-flex w-full items-center justify-center rounded-xl bg-[#0B1D33] px-4 py-2.5 text-sm font-semibold text-white transition hover:bg-[#122B4A]"
            >
              Back to Doctor Sign In
            </Link>
          </div>
        ) : (
          <form onSubmit={(e) => void handleSubmit(e)} noValidate className="mt-5 space-y-4">
            {errorMessage ? (
              <div
                role="alert"
                className="rounded-xl border border-rose-200 bg-rose-50 p-3 text-xs font-medium text-rose-900"
              >
                {errorMessage}
              </div>
            ) : null}

            <div>
              <label
                htmlFor={emailId}
                className="block text-xs font-semibold uppercase tracking-wider text-slate-700"
              >
                Clinical Email
              </label>
              <input
                id={emailId}
                type="email"
                autoComplete="email"
                placeholder="doctor@hospital.org"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                disabled={isSubmitting}
                className="mt-1.5 block w-full rounded-xl border border-slate-300 bg-white px-3.5 py-2.5 text-sm text-slate-900 focus:border-teal-600 focus:outline-none focus:ring-2 focus:ring-teal-500/25"
              />
            </div>

            <button
              type="submit"
              disabled={isSubmitting}
              className="w-full rounded-xl bg-[#0B1D33] px-4 py-2.5 text-sm font-semibold text-white transition hover:bg-[#122B4A] disabled:opacity-60"
            >
              {isSubmitting ? "Sending Reset Link..." : "Send Reset Link"}
            </button>

            <div className="text-center">
              <Link
                to="/login"
                className="text-xs font-medium text-teal-700 hover:underline"
              >
                Back to Sign In
              </Link>
            </div>
          </form>
        )}
      </section>
    </DoctorLoginLayout>
  );
}
