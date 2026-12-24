import { useEffect, useState, type FormEvent } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import {
  activateHospitalAdminAccount,
  getHospitalAdminActivationStatus,
  type HospitalAdminActivationStatusResponse,
} from "../../auth/hospitalAdminSession";

export function HospitalAdminActivatePage() {
  const [searchParams] = useSearchParams();
  const navigate = useNavigate();
  const token = searchParams.get("token")?.trim() ?? "";

  const [statusInfo, setStatusInfo] = useState<HospitalAdminActivationStatusResponse | null>(null);
  const [checking, setChecking] = useState(true);
  const [password, setPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [acceptTerms, setAcceptTerms] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);
  const [successMessage, setSuccessMessage] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    if (!token) {
      setStatusInfo({
        status: "invalid",
        email_masked: null,
        hospital_name: null,
        admin_name: null,
        expires_at: null,
        detail: "Activation token is missing from the URL.",
      });
      setChecking(false);
      return;
    }
    setChecking(true);
    getHospitalAdminActivationStatus(token)
      .then((res) => {
        if (!cancelled) setStatusInfo(res);
      })
      .catch((err) => {
        if (!cancelled) {
          setStatusInfo({
            status: "invalid",
            email_masked: null,
            hospital_name: null,
            admin_name: null,
            expires_at: null,
            detail: err instanceof Error ? err.message : "Unable to verify activation link.",
          });
        }
      })
      .finally(() => {
        if (!cancelled) setChecking(false);
      });
    return () => {
      cancelled = true;
    };
  }, [token]);

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    setErrorMessage(null);
    if (password !== confirmPassword) {
      setErrorMessage("Password and confirmation password do not match.");
      return;
    }
    if (!acceptTerms) {
      setErrorMessage("Please accept the MediConnect administrator access terms.");
      return;
    }
    setSubmitting(true);
    try {
      const res = await activateHospitalAdminAccount({
        token,
        password,
        confirm_password: confirmPassword,
        accept_terms: acceptTerms,
      });
      setSuccessMessage(res.message);
      window.setTimeout(() => {
        navigate("/login", { replace: true });
      }, 1500);
    } catch (err) {
      setErrorMessage(err instanceof Error ? err.message : "Activation failed.");
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="flex min-h-screen items-center justify-center bg-[#060D24] px-4 py-12 text-slate-100">
      <div className="w-full max-w-md rounded-2xl border border-slate-700/70 bg-[#0B1739] p-8 shadow-2xl">
        <div className="mb-6 flex items-center gap-3">
          <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-teal-600 font-bold text-white">
            +
          </div>
          <div>
            <h1 className="text-lg font-semibold text-white">Hospital Administrator Activation</h1>
            <p className="text-xs text-slate-400">MediConnect Healthcare Platform</p>
          </div>
        </div>

        {checking ? (
          <p className="text-sm text-slate-300">Verifying activation link...</p>
        ) : successMessage ? (
          <div className="space-y-4">
            <div className="rounded-lg border border-teal-500/40 bg-teal-500/10 p-4 text-sm text-teal-200">
              {successMessage}
            </div>
            <Link
              to="/login"
              className="block w-full rounded-lg bg-teal-500 py-2.5 text-center text-sm font-semibold text-slate-950 hover:bg-teal-400"
            >
              Continue to Sign In
            </Link>
          </div>
        ) : statusInfo?.status !== "valid" ? (
          <div className="space-y-4">
            <div className="rounded-lg border border-rose-500/40 bg-rose-500/10 p-4 text-sm text-rose-200">
              {statusInfo?.detail ?? "This activation link is no longer valid."}
            </div>
            <Link
              to="/login"
              className="block w-full rounded-lg border border-slate-600 py-2.5 text-center text-sm font-medium text-slate-200 hover:bg-slate-800"
            >
              Back to Sign In
            </Link>
          </div>
        ) : (
          <form onSubmit={handleSubmit} className="space-y-4">
            <div className="rounded-lg border border-slate-700 bg-slate-900/60 p-3.5 text-xs text-slate-300">
              <p>
                <span className="text-slate-400">Administrator:</span>{" "}
                <strong className="text-white">{statusInfo.admin_name}</strong> (
                {statusInfo.email_masked})
              </p>
              {statusInfo.hospital_name && (
                <p className="mt-1">
                  <span className="text-slate-400">Hospital:</span>{" "}
                  <strong className="text-teal-300">{statusInfo.hospital_name}</strong>
                </p>
              )}
            </div>

            {errorMessage && (
              <div
                role="alert"
                className="rounded-lg border border-rose-500/40 bg-rose-500/10 p-3 text-xs text-rose-200"
              >
                {errorMessage}
              </div>
            )}

            <div>
              <label htmlFor="ha_act_pw" className="block text-xs font-medium text-slate-300">
                Create Password
              </label>
              <div className="relative mt-1">
                <input
                  id="ha_act_pw"
                  type={showPassword ? "text" : "password"}
                  required
                  minLength={12}
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  className="w-full rounded-lg border border-slate-600 bg-slate-900/80 px-3 py-2 text-sm text-white focus:border-teal-400 focus:outline-none"
                />
                <button
                  type="button"
                  onClick={() => setShowPassword((v) => !v)}
                  className="absolute right-2.5 top-2 text-xs text-slate-400 hover:text-slate-200"
                >
                  {showPassword ? "Hide" : "Show"}
                </button>
              </div>
              <p className="mt-1 text-[11px] text-slate-400">
                Use at least 12 characters including uppercase, lowercase, number, and symbol.
              </p>
            </div>

            <div>
              <label htmlFor="ha_act_cpw" className="block text-xs font-medium text-slate-300">
                Confirm Password
              </label>
              <input
                id="ha_act_cpw"
                type={showPassword ? "text" : "password"}
                required
                minLength={12}
                value={confirmPassword}
                onChange={(e) => setConfirmPassword(e.target.value)}
                className="mt-1 w-full rounded-lg border border-slate-600 bg-slate-900/80 px-3 py-2 text-sm text-white focus:border-teal-400 focus:outline-none"
              />
            </div>

            <label className="flex items-start gap-2 text-xs text-slate-300">
              <input
                type="checkbox"
                checked={acceptTerms}
                onChange={(e) => setAcceptTerms(e.target.checked)}
                className="mt-0.5 rounded border-slate-600"
              />
              <span>
                I acknowledge MediConnect healthcare security policies and accept responsibility for
                hospital administrator access.
              </span>
            </label>

            <button
              type="submit"
              disabled={submitting}
              className="w-full rounded-lg bg-teal-500 py-2.5 text-sm font-semibold text-slate-950 hover:bg-teal-400 disabled:opacity-50"
            >
              {submitting ? "Activating Account..." : "Activate HospitalAdmin Account"}
            </button>
          </form>
        )}
      </div>
    </div>
  );
}
