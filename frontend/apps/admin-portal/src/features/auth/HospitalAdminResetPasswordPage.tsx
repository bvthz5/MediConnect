import { useState, type FormEvent } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { resetHospitalAdminPassword } from "../../auth/hospitalAdminSession";

export function HospitalAdminResetPasswordPage() {
  const [searchParams] = useSearchParams();
  const token = searchParams.get("token")?.trim() ?? "";

  const [newPassword, setNewPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [message, setMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    setError(null);
    if (!token) {
      setError("Password reset token is missing.");
      return;
    }
    if (newPassword !== confirmPassword) {
      setError("New password and confirmation password do not match.");
      return;
    }
    setSubmitting(true);
    try {
      const res = await resetHospitalAdminPassword({
        token,
        new_password: newPassword,
        confirm_password: confirmPassword,
      });
      setMessage(res.message);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Unable to reset password.");
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="flex min-h-screen items-center justify-center bg-[#060D24] px-4 py-12 text-slate-100">
      <div className="w-full max-w-md rounded-2xl border border-slate-700/70 bg-[#0B1739] p-8 shadow-2xl">
        <h1 className="text-lg font-semibold text-white">Create New Password</h1>
        <p className="mt-1 text-xs text-slate-400">
          Set a new password for your MediConnect Hospital Administrator account.
        </p>

        {message ? (
          <div className="mt-6 space-y-4">
            <div className="rounded-lg border border-teal-500/40 bg-teal-500/10 p-4 text-sm text-teal-200">
              {message}
            </div>
            <Link
              to="/login"
              className="block w-full rounded-lg bg-teal-500 py-2.5 text-center text-sm font-semibold text-slate-950 hover:bg-teal-400"
            >
              Sign In with New Password
            </Link>
          </div>
        ) : (
          <form onSubmit={handleSubmit} className="mt-6 space-y-4">
            {error && (
              <div
                role="alert"
                className="rounded-lg border border-rose-500/40 bg-rose-500/10 p-3 text-xs text-rose-200"
              >
                {error}
              </div>
            )}
            <div>
              <label htmlFor="ha_reset_pw" className="block text-xs font-medium text-slate-300">
                New Password
              </label>
              <input
                id="ha_reset_pw"
                type="password"
                required
                minLength={12}
                value={newPassword}
                onChange={(e) => setNewPassword(e.target.value)}
                className="mt-1 w-full rounded-lg border border-slate-600 bg-slate-900/80 px-3 py-2 text-sm text-white focus:border-teal-400 focus:outline-none"
              />
            </div>
            <div>
              <label htmlFor="ha_reset_cpw" className="block text-xs font-medium text-slate-300">
                Confirm New Password
              </label>
              <input
                id="ha_reset_cpw"
                type="password"
                required
                minLength={12}
                value={confirmPassword}
                onChange={(e) => setConfirmPassword(e.target.value)}
                className="mt-1 w-full rounded-lg border border-slate-600 bg-slate-900/80 px-3 py-2 text-sm text-white focus:border-teal-400 focus:outline-none"
              />
            </div>
            <button
              type="submit"
              disabled={submitting}
              className="w-full rounded-lg bg-teal-500 py-2.5 text-sm font-semibold text-slate-950 hover:bg-teal-400 disabled:opacity-50"
            >
              {submitting ? "Updating Password..." : "Reset Password"}
            </button>
          </form>
        )}
      </div>
    </div>
  );
}
