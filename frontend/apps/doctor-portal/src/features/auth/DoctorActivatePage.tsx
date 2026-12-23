import { ApiRequestError } from "@mediconnect/api-client";
import type { DoctorActivationStatusResponse } from "@mediconnect/shared-types";
import { useEffect, useId, useState, type FormEvent } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import { doctorApiClient } from "../../lib/api";
import { DoctorBrandPanel } from "./DoctorBrandPanel";
import { DoctorLoginLayout } from "./DoctorLoginLayout";
import { PasswordRequirementsList } from "./PasswordRequirementsList";
import { isPasswordPolicySatisfied } from "./passwordPolicy";

/** Dedicated Doctor Invitation Activation & Initial Password Setup page (/auth/activate). */
export function DoctorActivatePage() {
  const [searchParams] = useSearchParams();
  const navigate = useNavigate();
  const token = searchParams.get("token")?.trim() ?? "";

  const passwordId = useId();
  const confirmId = useId();

  const [tokenState, setTokenState] = useState<DoctorActivationStatusResponse | null>(null);
  const [isChecking, setIsChecking] = useState(true);
  const [password, setPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    async function verifyToken() {
      if (!token) {
        if (active) {
          setTokenState({
            status: "invalid",
            email_masked: null,
            hospital_name: null,
            doctor_name: null,
            expires_at: null,
            detail: "No activation token was provided in the invitation link.",
          });
          setIsChecking(false);
        }
        return;
      }
      try {
        const res = await doctorApiClient.getDoctorActivationStatus(token);
        if (active) {
          setTokenState(res);
        }
      } catch (err) {
        if (active) {
          setTokenState({
            status: "invalid",
            email_masked: null,
            hospital_name: null,
            doctor_name: null,
            expires_at: null,
            detail:
              err instanceof ApiRequestError
                ? err.message
                : "Unable to verify invitation link.",
          });
        }
      } finally {
        if (active) {
          setIsChecking(false);
        }
      }
    }
    void verifyToken();
    return () => {
      active = false;
    };
  }, [token]);

  const handleSubmit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (isSubmitting) return;

    if (!isPasswordPolicySatisfied(password)) {
      setErrorMessage("Please satisfy all password strength requirements below.");
      return;
    }
    if (password !== confirmPassword) {
      setErrorMessage("Password and confirmation password do not match.");
      return;
    }

    setErrorMessage(null);
    setIsSubmitting(true);
    try {
      await doctorApiClient.activateDoctorAccount({
        token,
        password,
        confirm_password: confirmPassword,
      });
      navigate("/login?activated=1", { replace: true });
    } catch (err) {
      setErrorMessage(
        err instanceof ApiRequestError
          ? err.message
          : "Unable to activate your account. Please request a new invitation.",
      );
    } finally {
      setIsSubmitting(false);
    }
  };

  return (
    <DoctorLoginLayout brandPanel={<DoctorBrandPanel />}>
      <section
        aria-labelledby="doctor-activate-heading"
        className="w-full max-w-[440px] rounded-2xl border border-slate-200/90 bg-white p-6 shadow-[0_20px_50px_-24px_rgba(15,23,42,0.22)] sm:p-8"
      >
        <span className="inline-flex items-center gap-1.5 rounded-full border border-teal-600/20 bg-teal-50 px-2.5 py-1 text-[11px] font-semibold tracking-wide text-teal-800">
          Doctor Account Activation
        </span>

        {isChecking ? (
          <div className="py-10 text-center">
            <div className="mx-auto h-7 w-7 animate-spin rounded-full border-2 border-teal-600 border-t-transparent" />
            <p className="mt-3 text-sm font-medium text-slate-700">
              Verifying your invitation link...
            </p>
          </div>
        ) : tokenState && tokenState.status !== "valid" ? (
          <div className="mt-4">
            <h1
              id="doctor-activate-heading"
              className="text-xl font-bold tracking-tight text-[#0B1D33]"
            >
              {tokenState.status === "expired"
                ? "Invitation Expired"
                : tokenState.status === "revoked"
                  ? "Invitation Revoked"
                  : tokenState.status === "consumed"
                    ? "Account Already Activated"
                    : "Invalid Activation Link"}
            </h1>
            <div
              role="alert"
              className="mt-3 rounded-xl border border-amber-200 bg-amber-50 p-3.5 text-xs leading-relaxed text-amber-950"
            >
              {tokenState.detail}
            </div>
            {tokenState.hospital_name ? (
              <p className="mt-3 text-xs text-slate-600">
                Hospital: <span className="font-semibold">{tokenState.hospital_name}</span>
              </p>
            ) : null}
            <div className="mt-6">
              <Link
                to="/login"
                className="inline-flex w-full items-center justify-center rounded-xl bg-[#0B1D33] px-4 py-2.5 text-sm font-semibold text-white transition hover:bg-[#122B4A]"
              >
                Return to Doctor Sign In
              </Link>
            </div>
          </div>
        ) : (
          <>
            <h1
              id="doctor-activate-heading"
              className="mt-4 text-2xl font-bold tracking-tight text-[#0B1D33]"
            >
              Activate Your Account
            </h1>
            <p className="mt-1.5 text-sm text-slate-600">
              Create your MediConnect password to join{" "}
              <span className="font-semibold text-slate-900">
                {tokenState?.hospital_name ?? "your hospital"}
              </span>
              .
            </p>

            {tokenState?.email_masked ? (
              <div className="mt-4 rounded-xl border border-slate-200 bg-slate-50 px-3.5 py-2.5 text-xs text-slate-700">
                Account: <span className="font-semibold">{tokenState.email_masked}</span>
              </div>
            ) : null}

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
                  htmlFor={passwordId}
                  className="block text-xs font-semibold uppercase tracking-wider text-slate-700"
                >
                  New Password
                </label>
                <div className="relative mt-1.5">
                  <input
                    id={passwordId}
                    type={showPassword ? "text" : "password"}
                    autoComplete="new-password"
                    value={password}
                    onChange={(e) => setPassword(e.target.value)}
                    disabled={isSubmitting}
                    placeholder="Create a strong password"
                    className="block w-full rounded-xl border border-slate-300 bg-white py-2.5 pl-3.5 pr-16 text-sm text-slate-900 focus:border-teal-600 focus:outline-none focus:ring-2 focus:ring-teal-500/25"
                  />
                  <button
                    type="button"
                    onClick={() => setShowPassword((p) => !p)}
                    className="absolute inset-y-0 right-0 px-3 text-xs font-medium text-slate-600 hover:text-slate-900"
                  >
                    {showPassword ? "Hide" : "Show"}
                  </button>
                </div>
              </div>

              <div>
                <label
                  htmlFor={confirmId}
                  className="block text-xs font-semibold uppercase tracking-wider text-slate-700"
                >
                  Confirm Password
                </label>
                <input
                  id={confirmId}
                  type={showPassword ? "text" : "password"}
                  autoComplete="new-password"
                  value={confirmPassword}
                  onChange={(e) => setConfirmPassword(e.target.value)}
                  disabled={isSubmitting}
                  placeholder="Re-enter your password"
                  className="mt-1.5 block w-full rounded-xl border border-slate-300 bg-white px-3.5 py-2.5 text-sm text-slate-900 focus:border-teal-600 focus:outline-none focus:ring-2 focus:ring-teal-500/25"
                />
              </div>

              <PasswordRequirementsList password={password} />

              <button
                type="submit"
                disabled={isSubmitting}
                className="w-full rounded-xl bg-[#0B1D33] px-4 py-2.5 text-sm font-semibold text-white transition hover:bg-[#122B4A] focus:outline-none focus:ring-2 focus:ring-teal-500 focus:ring-offset-2 disabled:opacity-60"
              >
                {isSubmitting ? "Activating Account..." : "Activate Account & Set Password"}
              </button>
            </form>
          </>
        )}
      </section>
    </DoctorLoginLayout>
  );
}
