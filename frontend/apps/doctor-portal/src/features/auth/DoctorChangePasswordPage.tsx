import { ApiRequestError } from "@mediconnect/api-client";
import { useId, useState, type FormEvent } from "react";
import { useNavigate } from "react-router-dom";
import { useDoctorAuth } from "../../auth/useDoctorAuth";
import { doctorApiClient } from "../../lib/api";
import { formatDoctorDisplayName } from "../../utils/doctorName";
import { DoctorBrandPanel } from "./DoctorBrandPanel";
import { DoctorLoginLayout } from "./DoctorLoginLayout";
import { PasswordRequirementsList } from "./PasswordRequirementsList";
import { isPasswordPolicySatisfied } from "./passwordPolicy";

/** Mandatory first-login or voluntary password change screen (/auth/change-password). */
export function DoctorChangePasswordPage() {
  const navigate = useNavigate();
  const { completePasswordChange, signOut, displayName } = useDoctorAuth();
  const formattedDisplayName = formatDoctorDisplayName(displayName);

  const currentId = useId();
  const newId = useId();
  const confirmId = useId();

  const [currentPassword, setCurrentPassword] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);

  const handleSubmit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (isSubmitting) return;

    if (!currentPassword) {
      setErrorMessage("Enter your current password.");
      return;
    }
    if (!isPasswordPolicySatisfied(newPassword)) {
      setErrorMessage("Please satisfy all password strength requirements.");
      return;
    }
    if (newPassword !== confirmPassword) {
      setErrorMessage("New password and confirmation password do not match.");
      return;
    }

    setErrorMessage(null);
    setIsSubmitting(true);
    try {
      const res = await doctorApiClient.changeDoctorPassword({
        current_password: currentPassword,
        new_password: newPassword,
        confirm_password: confirmPassword,
      });
      await completePasswordChange(res.access_token);
      navigate("/", { replace: true });
    } catch (err) {
      setErrorMessage(
        err instanceof ApiRequestError
          ? err.message
          : "Unable to update password. Please try again.",
      );
    } finally {
      setIsSubmitting(false);
    }
  };

  return (
    <DoctorLoginLayout brandPanel={<DoctorBrandPanel />}>
      <section
        aria-labelledby="doctor-change-pw-heading"
        className="w-full max-w-[440px] rounded-2xl border border-slate-200/90 bg-white p-6 shadow-[0_20px_50px_-24px_rgba(15,23,42,0.22)] sm:p-8"
      >
        <span className="inline-flex items-center gap-1.5 rounded-full border border-amber-500/30 bg-amber-50 px-2.5 py-1 text-[11px] font-semibold tracking-wide text-amber-900">
          Security Action Required
        </span>

        <h1
          id="doctor-change-pw-heading"
          className="mt-4 text-2xl font-bold tracking-tight text-[#0B1D33]"
        >
          Update Your Password
        </h1>
        <p className="mt-1.5 text-sm text-slate-600">
          {formattedDisplayName ? `Signed in as ${formattedDisplayName}. ` : ""}
          Create a permanent password before accessing your clinical workspace.
        </p>

        {errorMessage ? (
          <div
            role="alert"
            className="mt-4 rounded-xl border border-rose-200 bg-rose-50 p-3 text-xs font-medium text-rose-900"
          >
            {errorMessage}
          </div>
        ) : null}

        <form onSubmit={(e) => void handleSubmit(e)} noValidate className="mt-5 space-y-4">
          <div>
            <label
              htmlFor={currentId}
              className="block text-xs font-semibold uppercase tracking-wider text-slate-700"
            >
              Current Password
            </label>
            <input
              id={currentId}
              type={showPassword ? "text" : "password"}
              autoComplete="current-password"
              value={currentPassword}
              onChange={(e) => setCurrentPassword(e.target.value)}
              disabled={isSubmitting}
              className="mt-1.5 block w-full rounded-xl border border-slate-300 bg-white px-3.5 py-2.5 text-sm text-slate-900 focus:border-teal-600 focus:outline-none focus:ring-2 focus:ring-teal-500/25"
            />
          </div>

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
                {showPassword ? "Hide passwords" : "Show passwords"}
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

          <div className="flex flex-col gap-2 pt-1">
            <button
              type="submit"
              disabled={isSubmitting}
              className="w-full rounded-xl bg-[#0B1D33] px-4 py-2.5 text-sm font-semibold text-white transition hover:bg-[#122B4A] focus:outline-none focus:ring-2 focus:ring-teal-500 focus:ring-offset-2 disabled:opacity-60"
            >
              {isSubmitting ? "Updating Password..." : "Save Password & Continue"}
            </button>
            <button
              type="button"
              onClick={() => void signOut()}
              disabled={isSubmitting}
              className="w-full rounded-xl border border-slate-300 bg-white px-4 py-2 text-xs font-medium text-slate-700 hover:bg-slate-50"
            >
              Sign Out
            </button>
          </div>
        </form>
      </section>
    </DoctorLoginLayout>
  );
}
