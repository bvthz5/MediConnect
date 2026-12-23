import { ApiRequestError } from "@mediconnect/api-client";
import { useId, useState, type FormEvent } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import { doctorApiClient } from "../../lib/api";
import { DoctorBrandPanel } from "./DoctorBrandPanel";
import { DoctorLoginLayout } from "./DoctorLoginLayout";
import { PasswordRequirementsList } from "./PasswordRequirementsList";
import { isPasswordPolicySatisfied } from "./passwordPolicy";

/** Dedicated Password Reset page (/auth/reset-password?token=...). */
export function DoctorResetPasswordPage() {
  const [searchParams] = useSearchParams();
  const navigate = useNavigate();
  const token = searchParams.get("token")?.trim() ?? "";

  const newId = useId();
  const confirmId = useId();

  const [newPassword, setNewPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);

  const handleSubmit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (isSubmitting) return;

    if (!token) {
      setErrorMessage("Missing password reset token. Please request a new reset link.");
      return;
    }
    if (!isPasswordPolicySatisfied(newPassword)) {
      setErrorMessage("Please satisfy all password strength requirements.");
      return;
    }
    if (newPassword !== confirmPassword) {
      setErrorMessage("Password and confirmation password do not match.");
      return;
    }

    setErrorMessage(null);
    setIsSubmitting(true);
    try {
      await doctorApiClient.resetDoctorPassword({
        token,
        new_password: newPassword,
        confirm_password: confirmPassword,
      });
      navigate("/login?reset=1", { replace: true });
    } catch (err) {
      setErrorMessage(
        err instanceof ApiRequestError
          ? err.message
          : "Unable to reset password. Your reset link may have expired.",
      );
    } finally {
      setIsSubmitting(false);
    }
  };

  return (
    <DoctorLoginLayout brandPanel={<DoctorBrandPanel />}>
      <section
        aria-labelledby="doctor-reset-heading"
        className="w-full max-w-[440px] rounded-2xl border border-slate-200/90 bg-white p-6 shadow-[0_20px_50px_-24px_rgba(15,23,42,0.22)] sm:p-8"
      >
        <span className="inline-flex items-center gap-1.5 rounded-full border border-teal-600/20 bg-teal-50 px-2.5 py-1 text-[11px] font-semibold tracking-wide text-teal-800">
          Password Reset
        </span>

        <h1
          id="doctor-reset-heading"
          className="mt-4 text-2xl font-bold tracking-tight text-[#0B1D33]"
        >
          Set New Password
        </h1>
        <p className="mt-1.5 text-sm text-slate-600">
          Choose a strong new password for your MediConnect Doctor Portal account.
        </p>

        {!token ? (
          <div className="mt-5 space-y-4">
            <div
              role="alert"
              className="rounded-xl border border-amber-200 bg-amber-50 p-3.5 text-xs text-amber-950"
            >
              This password reset link is missing a token or is invalid.
            </div>
            <Link
              to="/auth/forgot-password"
              className="inline-flex w-full items-center justify-center rounded-xl bg-[#0B1D33] px-4 py-2.5 text-sm font-semibold text-white"
            >
              Request a New Reset Link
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
              <div className="flex items-center justify-between">
                <label
                  htmlFor={newId}
                  className="block text-xs font-semibold uppercase tracking-wider text-slate-700"
                >
                  New Password
                </label>
                <button
                  type="button"
                  onClick={() => setShowPassword((p) => !p)}
                  className="text-xs font-medium text-teal-700 hover:underline"
                >
                  {showPassword ? "Hide" : "Show"}
                </button>
              </div>
              <input
                id={newId}
                type={showPassword ? "text" : "password"}
                autoComplete="new-password"
                value={newPassword}
                onChange={(e) => setNewPassword(e.target.value)}
                disabled={isSubmitting}
                className="mt-1.5 block w-full rounded-xl border border-slate-300 bg-white px-3.5 py-2.5 text-sm text-slate-900 focus:border-teal-600 focus:outline-none focus:ring-2 focus:ring-teal-500/25"
              />
            </div>

            <div>
              <label
                htmlFor={confirmId}
                className="block text-xs font-semibold uppercase tracking-wider text-slate-700"
              >
                Confirm New Password
              </label>
              <input
                id={confirmId}
                type={showPassword ? "text" : "password"}
                autoComplete="new-password"
                value={confirmPassword}
                onChange={(e) => setConfirmPassword(e.target.value)}
                disabled={isSubmitting}
                className="mt-1.5 block w-full rounded-xl border border-slate-300 bg-white px-3.5 py-2.5 text-sm text-slate-900 focus:border-teal-600 focus:outline-none focus:ring-2 focus:ring-teal-500/25"
              />
            </div>

            <PasswordRequirementsList password={newPassword} />

            <button
              type="submit"
              disabled={isSubmitting}
              className="w-full rounded-xl bg-[#0B1D33] px-4 py-2.5 text-sm font-semibold text-white transition hover:bg-[#122B4A] disabled:opacity-60"
            >
              {isSubmitting ? "Resetting Password..." : "Reset Password"}
            </button>
          </form>
        )}
      </section>
    </DoctorLoginLayout>
  );
}
