import { useState, type FormEvent } from "react";
import { Link } from "react-router-dom";
import { forgotHospitalAdminPassword } from "../../auth/hospitalAdminSession";

export function HospitalAdminForgotPasswordPage() {
  const [email, setEmail] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [message, setMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    setError(null);
    setSubmitting(true);
    try {
      const res = await forgotHospitalAdminPassword(email.trim());
      setMessage(res.message);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Unable to process password reset request.");
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="flex min-h-screen items-center justify-center bg-[#060D24] px-4 py-12 text-slate-100">
      <div className="w-full max-w-md rounded-2xl border border-slate-700/70 bg-[#0B1739] p-8 shadow-2xl">
        <h1 className="text-lg font-semibold text-white">Reset Administrator Password</h1>
        <p className="mt-1 text-xs text-slate-400">
          Enter your Hospital Administrator email to receive a single-use password reset link.
        </p>

        {message ? (
          <div className="mt-6 space-y-4">
            <div className="rounded-lg border border-teal-500/40 bg-teal-500/10 p-4 text-sm text-teal-200">
              {message}
            </div>
            <Link
              to="/login"
              className="block w-full rounded-lg border border-slate-600 py-2.5 text-center text-sm font-medium text-slate-200 hover:bg-slate-800"
            >
              Return to Sign In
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
              <label htmlFor="ha_forgot_email" className="block text-xs font-medium text-slate-300">
                Email Address
              </label>
              <input
                id="ha_forgot_email"
                type="email"
                required
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                className="mt-1 w-full rounded-lg border border-slate-600 bg-slate-900/80 px-3 py-2 text-sm text-white focus:border-teal-400 focus:outline-none"
              />
            </div>
            <button
              type="submit"
              disabled={submitting}
              className="w-full rounded-lg bg-teal-500 py-2.5 text-sm font-semibold text-slate-950 hover:bg-teal-400 disabled:opacity-50"
            >
              {submitting ? "Sending Reset Link..." : "Send Password Reset Link"}
            </button>
            <Link
              to="/login"
              className="block text-center text-xs text-slate-400 hover:text-slate-200"
            >
              Back to Sign In
            </Link>
          </form>
        )}
      </div>
    </div>
  );
}
