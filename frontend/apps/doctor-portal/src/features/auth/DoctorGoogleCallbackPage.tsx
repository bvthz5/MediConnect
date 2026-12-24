import { ApiRequestError } from "@mediconnect/api-client";
import type { DoctorPasswordLoginResponse } from "@mediconnect/shared-types";
import { useEffect, useState } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import { useDoctorAuth } from "../../auth/useDoctorAuth";
import { doctorApiClient } from "../../lib/api";
import { DoctorBrandPanel } from "./DoctorBrandPanel";
import { DoctorLoginLayout } from "./DoctorLoginLayout";

// Deduplicate React StrictMode double-mounts for single-use OAuth authorization codes.
const inFlightDoctorGoogleCallbacks = new Map<string, Promise<DoctorPasswordLoginResponse>>();

/** Handles Google OAuth 2.0 callback for Doctor Portal (/auth/google/callback). */
export function DoctorGoogleCallbackPage() {
  const [searchParams] = useSearchParams();
  const navigate = useNavigate();
  const { completePasswordChange } = useDoctorAuth();
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    const code = searchParams.get("code") ?? "";
    const state = searchParams.get("state") ?? "";
    const oauthError = searchParams.get("error");

    if (oauthError) {
      setError(`Google Sign-In was cancelled or denied (${oauthError}).`);
      return;
    }
    if (!code || !state) {
      setError("Google OAuth callback is missing required authorization parameters.");
      return;
    }

    const requestKey = `${state}:${code}`;
    let pending = inFlightDoctorGoogleCallbacks.get(requestKey);
    if (!pending) {
      pending = doctorApiClient.completeDoctorGoogleCallback({ code, state });
      inFlightDoctorGoogleCallbacks.set(requestKey, pending);
    }

    let cancelled = false;
    pending
      .then(async (res) => {
        if (typeof window !== "undefined" && window.location.search) {
          window.history.replaceState({}, document.title, window.location.pathname);
        }
        if (cancelled) return;
        await completePasswordChange(res.access_token);
        if (res.mfa_required && !res.mfa_verified) {
          navigate("/auth/mfa", { replace: true });
        } else {
          navigate("/", { replace: true });
        }
      })
      .catch((err) => {
        if (typeof window !== "undefined" && window.location.search) {
          window.history.replaceState({}, document.title, window.location.pathname);
        }
        if (!cancelled) {
          if (err instanceof ApiRequestError) {
            if (err.errorCode === "AUTH_METHOD_NOT_ALLOWED") {
              setError("Google sign-in was not enabled for this doctor invitation.");
            } else if (err.errorCode === "GOOGLE_LINK_REQUIRED") {
              setError(
                "This Google account is not linked to an active doctor profile. Sign in with your existing method or use an authorized invitation.",
              );
            } else if (err.errorCode === "NO_ACTIVE_MEMBERSHIP") {
              setError("No active hospital membership was found for your doctor account.");
            } else if (err.statusCode === 0) {
              setError("Unable to reach the authentication server. Check your connection and try again.");
            } else {
              setError(err.message);
            }
          } else {
            setError("Google Sign-In verification failed. Please return to login and try again.");
          }
        }
      });

    return () => {
      cancelled = true;
    };
  }, [completePasswordChange, navigate, searchParams]);

  return (
    <DoctorLoginLayout brandPanel={<DoctorBrandPanel />}>
      <section className="w-full max-w-[440px] rounded-2xl border border-slate-200/90 bg-white p-6 text-center shadow-[0_20px_50px_-24px_rgba(15,23,42,0.22)] sm:p-8">
        {error ? (
          <div className="space-y-4">
            <h1 className="text-lg font-semibold text-slate-900">Google Sign-In Failed</h1>
            <p className="rounded-xl border border-rose-200 bg-rose-50 p-3 text-xs text-rose-800">
              {error}
            </p>
            <Link
              to="/login"
              className="block w-full rounded-xl bg-[#0B1D33] py-2.5 text-sm font-semibold text-white hover:bg-[#122B4A]"
            >
              Back to Sign In
            </Link>
          </div>
        ) : (
          <div className="space-y-2 py-6">
            <h1 className="text-lg font-semibold text-slate-900">Completing Google Sign-In...</h1>
            <p className="text-xs text-slate-500">
              Verifying your Google identity and active hospital membership.
            </p>
          </div>
        )}
      </section>
    </DoctorLoginLayout>
  );
}
