import { ApiRequestError } from "@mediconnect/api-client";
import type {
  DoctorMfaEnrollResponse,
  DoctorMfaStatusResponse,
} from "@mediconnect/shared-types";
import { useEffect, useRef, useState, type FormEvent } from "react";
import QRCode from "qrcode";
import { useNavigate } from "react-router-dom";
import { useDoctorAuth } from "../../auth/useDoctorAuth";
import { doctorApiClient } from "../../lib/api";
import { DoctorBrandPanel } from "./DoctorBrandPanel";
import { DoctorLoginLayout } from "./DoctorLoginLayout";

/** Doctor Portal TOTP MFA setup, verification, and recovery-code screen (/auth/mfa). */
export function DoctorMfaPage() {
  const navigate = useNavigate();
  const { completePasswordChange, signOut } = useDoctorAuth();

  const [mfaStatus, setMfaStatus] = useState<DoctorMfaStatusResponse | null>(null);
  const [enrollment, setEnrollment] = useState<DoctorMfaEnrollResponse | null>(null);
  const [qrDataUrl, setQrDataUrl] = useState<string | null>(null);
  const [code, setCode] = useState("");
  const [recoveryMode, setRecoveryMode] = useState(false);
  const [recoveryCodeInput, setRecoveryCodeInput] = useState("");
  const [issuedRecoveryCodes, setIssuedRecoveryCodes] = useState<string[] | null>(null);
  const [verifiedDone, setVerifiedDone] = useState(false);
  const [isLoading, setIsLoading] = useState(true);
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const successHeadingRef = useRef<HTMLHeadingElement | null>(null);

  useEffect(() => {
    if (!enrollment?.otpauth_uri) {
      setQrDataUrl(null);
      return;
    }
    let active = true;
    QRCode.toDataURL(enrollment.otpauth_uri, { width: 180, margin: 1 })
      .then((url) => {
        if (active) setQrDataUrl(url);
      })
      .catch(() => {
        if (active) setQrDataUrl(null);
      });
    return () => {
      active = false;
    };
  }, [enrollment?.otpauth_uri]);

  useEffect(() => {
    if (verifiedDone) {
      successHeadingRef.current?.focus();
    }
  }, [verifiedDone]);

  useEffect(() => {
    let active = true;
    doctorApiClient
      .getDoctorMfaStatus()
      .then((res) => {
        if (!active) return;
        setMfaStatus(res);
        if (res.mfa_verified) {
          setVerifiedDone(true);
        }
      })
      .catch((err) => {
        if (active) {
          setError(
            err instanceof ApiRequestError
              ? err.message
              : "Unable to load two-factor authentication status.",
          );
        }
      })
      .finally(() => {
        if (active) setIsLoading(false);
      });
    return () => {
      active = false;
    };
  }, []);

  const handleStartEnroll = async () => {
    setError(null);
    setIsSubmitting(true);
    try {
      const res = await doctorApiClient.enrollDoctorMfa();
      setEnrollment(res);
    } catch (err) {
      setError(
        err instanceof ApiRequestError
          ? err.message
          : "Unable to start authenticator enrollment.",
      );
    } finally {
      setIsSubmitting(false);
    }
  };

  const handleVerify = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (isSubmitting) return;
    setError(null);
    setIsSubmitting(true);
    try {
      const res = recoveryMode
        ? await doctorApiClient.verifyDoctorMfaRecovery({
            recovery_code: recoveryCodeInput.trim(),
          })
        : await doctorApiClient.verifyDoctorMfa({ code: code.trim() });
      await completePasswordChange(res.access_token);
      if (res.recovery_codes && res.recovery_codes.length > 0) {
        setIssuedRecoveryCodes(res.recovery_codes);
      }
      setVerifiedDone(true);
    } catch (err) {
      setError(
        err instanceof ApiRequestError
          ? err.message
          : "Verification failed. Check the code and try again.",
      );
    } finally {
      setIsSubmitting(false);
    }
  };

  return (
    <DoctorLoginLayout brandPanel={<DoctorBrandPanel />}>
      <section className="w-full max-w-[440px] rounded-2xl border border-slate-200/90 bg-white p-6 shadow-[0_20px_50px_-24px_rgba(15,23,42,0.22)] sm:p-8">
        <span className="inline-flex items-center gap-1.5 rounded-full border border-teal-600/20 bg-teal-50 px-2.5 py-1 text-[11px] font-semibold tracking-wide text-teal-800">
          Two-Factor Authentication
        </span>

        {isLoading ? (
          <div className="py-10 text-center text-xs text-slate-500">
            Checking security status...
          </div>
        ) : verifiedDone ? (
          <div className="mt-4 space-y-4">
            <div className="flex items-center gap-3">
              <div
                className="flex h-11 w-11 shrink-0 items-center justify-center rounded-full bg-emerald-50 text-emerald-700 ring-1 ring-emerald-200"
                aria-hidden="true"
              >
                <svg className="h-6 w-6" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2">
                  <path strokeLinecap="round" strokeLinejoin="round" d="M5 13l4 4L19 7" />
                </svg>
              </div>
              <div>
                <h1
                  ref={successHeadingRef}
                  tabIndex={-1}
                  className="text-xl font-semibold text-slate-900 focus:outline-none"
                >
                  Verification Successful
                </h1>
                <p className="text-xs text-slate-600">
                  Your two-factor authentication is now active.
                </p>
              </div>
            </div>

            <ul className="space-y-2 rounded-xl border border-slate-200 bg-slate-50/80 p-3.5 text-xs text-slate-700">
              <li className="flex items-center gap-2">
                <span className="h-2 w-2 rounded-full bg-emerald-600" aria-hidden="true" />
                Identity verified
              </li>
              <li className="flex items-center gap-2">
                <span className="h-2 w-2 rounded-full bg-emerald-600" aria-hidden="true" />
                Authenticator verified
              </li>
              <li className="flex items-center gap-2">
                <span className="h-2 w-2 rounded-full bg-emerald-600" aria-hidden="true" />
                Account security configured
              </li>
            </ul>

            {issuedRecoveryCodes ? (
              <div className="rounded-xl border border-amber-200 bg-amber-50 p-3 text-left">
                <p className="text-xs font-semibold text-amber-950">
                  Save your single-use recovery codes
                </p>
                <p className="mt-1 text-[11px] text-amber-900">
                  These codes are shown only once. Store them securely offline in case you lose
                  access to your authenticator device.
                </p>
                <div className="mt-2 grid grid-cols-2 gap-1.5 font-mono text-xs text-slate-900">
                  {issuedRecoveryCodes.map((rc) => (
                    <span
                      key={rc}
                      className="rounded border border-amber-200 bg-white px-2 py-1 text-center"
                    >
                      {rc}
                    </span>
                  ))}
                </div>
              </div>
            ) : (
              <p className="rounded-xl border border-slate-200 bg-slate-50 px-3.5 py-2.5 text-[11px] text-slate-600">
                Recovery code reminder: keep your single-use backup codes stored offline in a
                secure location.
              </p>
            )}

            <button
              type="button"
              onClick={() => navigate("/", { replace: true })}
              className="w-full rounded-xl bg-[#0B1D33] py-2.5 text-sm font-semibold text-white transition-colors hover:bg-[#122B4A] focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-teal-700 motion-reduce:transition-none"
            >
              Continue to Doctor Dashboard
            </button>
          </div>
        ) : (
          <div className="mt-4 space-y-4">
            <h1 className="text-xl font-semibold text-slate-900">Protect your account</h1>
            <p className="text-xs leading-relaxed text-slate-600">
              {mfaStatus?.totp_enrolled
                ? "Enter the 6-digit code from your authenticator application."
                : "Set up two-factor authentication using your authenticator application."}
            </p>

            {error && (
              <div
                role="alert"
                className="rounded-xl border border-rose-200 bg-rose-50 px-3.5 py-2.5 text-xs text-rose-800"
              >
                {error}
              </div>
            )}

            {!mfaStatus?.totp_enrolled && !enrollment && (
              <button
                type="button"
                disabled={isSubmitting}
                onClick={() => void handleStartEnroll()}
                className="w-full rounded-xl bg-teal-700 py-2.5 text-sm font-semibold text-white hover:bg-teal-800 disabled:opacity-60"
              >
                {isSubmitting ? "Preparing setup..." : "Set Up Authenticator App"}
              </button>
            )}

            {enrollment && (
              <div className="space-y-3 rounded-xl border border-slate-200 bg-slate-50 p-3.5 text-xs">
                {qrDataUrl && (
                  <div className="flex flex-col items-center gap-1.5 rounded-lg border border-slate-200 bg-white p-3">
                    <img
                      src={qrDataUrl}
                      alt="Authenticator QR code"
                      width={180}
                      height={180}
                      className="h-[180px] w-[180px]"
                    />
                    <span className="text-[11px] text-slate-500">
                      Scan with your authenticator app
                    </span>
                  </div>
                )}
                <p className="font-semibold text-slate-800">Manual setup key</p>
                <p className="break-all rounded border border-slate-200 bg-white px-2.5 py-1.5 font-mono text-[11px] text-slate-900">
                  {enrollment.secret}
                </p>
                <p className="text-[11px] text-slate-500">
                  Add this key in Microsoft Authenticator, Google Authenticator, or 1Password, then
                  enter the 6-digit code below.
                </p>
              </div>
            )}

            {(mfaStatus?.totp_enrolled || enrollment) && (
              <form onSubmit={handleVerify} className="space-y-3">
                {recoveryMode ? (
                  <div>
                    <label htmlFor="mfa-recovery" className="block text-xs font-medium text-slate-700">
                      Recovery Code
                    </label>
                    <input
                      id="mfa-recovery"
                      type="text"
                      required
                      value={recoveryCodeInput}
                      onChange={(e) => setRecoveryCodeInput(e.target.value)}
                      placeholder="XXXX-XXXX"
                      className="mt-1 h-11 w-full rounded-xl border border-slate-300 px-3.5 font-mono text-sm"
                    />
                  </div>
                ) : (
                  <div>
                    <label htmlFor="mfa-totp-code" className="block text-xs font-medium text-slate-700">
                      6-Digit Verification Code
                    </label>
                    <input
                      id="mfa-totp-code"
                      type="text"
                      inputMode="numeric"
                      autoComplete="one-time-code"
                      required
                      value={code}
                      onChange={(e) => setCode(e.target.value)}
                      placeholder="000000"
                      className="mt-1 h-11 w-full rounded-xl border border-slate-300 px-3.5 font-mono text-sm tracking-widest"
                    />
                  </div>
                )}

                <button
                  type="submit"
                  disabled={isSubmitting}
                  className="w-full rounded-xl bg-[#0B1D33] py-2.5 text-sm font-semibold text-white hover:bg-[#122B4A] disabled:opacity-60"
                >
                  {isSubmitting ? "Verifying..." : "Verify and Continue"}
                </button>

                {mfaStatus?.totp_enrolled && (
                  <button
                    type="button"
                    onClick={() => {
                      setRecoveryMode((prev) => !prev);
                      setError(null);
                    }}
                    className="w-full text-center text-xs font-medium text-teal-700 hover:underline"
                  >
                    {recoveryMode ? "Use 6-digit authenticator code" : "Use a recovery code instead"}
                  </button>
                )}
              </form>
            )}

            <button
              type="button"
              onClick={() => void signOut()}
              className="w-full text-center text-xs text-slate-500 hover:text-slate-800"
            >
              Sign out and return to login
            </button>
          </div>
        )}
      </section>
    </DoctorLoginLayout>
  );
}
