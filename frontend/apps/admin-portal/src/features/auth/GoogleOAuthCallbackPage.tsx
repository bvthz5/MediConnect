import { useEffect, useState } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import {
  completeHospitalAdminGoogleCallback,
  type HospitalAdminAuthLoginResponse,
} from "../../auth/hospitalAdminSession";
import { useAdminAuth } from "../../auth/useAdminAuth";

// Deduplicate React StrictMode double-mounts / concurrent renders for the same OAuth callback.
const inFlightGoogleCallbacks = new Map<string, Promise<HospitalAdminAuthLoginResponse>>();

export function GoogleOAuthCallbackPage() {
  const [searchParams] = useSearchParams();
  const navigate = useNavigate();
  const { completeLocalAdminLogin } = useAdminAuth();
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
    let pending = inFlightGoogleCallbacks.get(requestKey);
    if (!pending) {
      pending = completeHospitalAdminGoogleCallback(code, state);
      inFlightGoogleCallbacks.set(requestKey, pending);
    }

    let cancelled = false;
    pending
      .then((res) => {
        if (typeof window !== "undefined" && window.location.search) {
          window.history.replaceState({}, document.title, window.location.pathname);
        }
        if (cancelled) return;
        completeLocalAdminLogin?.(res.access_token);
        navigate("/", { replace: true });
      })
      .catch((err) => {
        if (typeof window !== "undefined" && window.location.search) {
          window.history.replaceState({}, document.title, window.location.pathname);
        }
        if (!cancelled) {
          setError(err instanceof Error ? err.message : "Google Sign-In verification failed.");
        }
      });

    return () => {
      cancelled = true;
    };
  }, [completeLocalAdminLogin, navigate, searchParams]);

  return (
    <div className="flex min-h-screen items-center justify-center bg-[#060D24] px-4 py-12 text-slate-100">
      <div className="w-full max-w-md rounded-2xl border border-slate-700/70 bg-[#0B1739] p-8 text-center shadow-2xl">
        {error ? (
          <div className="space-y-4">
            <h1 className="text-lg font-semibold text-white">Google Sign-In Failed</h1>
            <p className="rounded-lg border border-rose-500/40 bg-rose-500/10 p-3 text-xs text-rose-200">
              {error}
            </p>
            <Link
              to="/login"
              className="block w-full rounded-lg bg-teal-500 py-2.5 text-sm font-semibold text-slate-950 hover:bg-teal-400"
            >
              Back to Sign In
            </Link>
          </div>
        ) : (
          <div className="space-y-2">
            <h1 className="text-lg font-semibold text-white">Completing Google Sign-In...</h1>
            <p className="text-xs text-slate-400">
              Verifying your Google identity and hospital administrator permissions.
            </p>
          </div>
        )}
      </div>
    </div>
  );
}
