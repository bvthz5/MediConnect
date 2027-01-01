import { useEffect, useRef, useState } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import { usePatientAuth } from "../../auth/PatientAuthContext";
import { AuthStatusScreen } from "../../components/auth/AuthPrimitives";

export function PatientGoogleCallbackPage() {
  const [searchParams] = useSearchParams();
  const navigate = useNavigate();
  const { completeGoogleLogin } = usePatientAuth();
  const [error, setError] = useState<string | null>(null);
  const attemptedRef = useRef(false);

  useEffect(() => {
    if (attemptedRef.current) {
      return;
    }
    attemptedRef.current = true;

    const oauthError = searchParams.get("error");
    if (oauthError) {
      setError(
        oauthError === "access_denied"
          ? "You cancelled Google sign-in. No changes were made to your account."
          : "Google sign-in could not be completed. Please try again.",
      );
      return;
    }

    const code = searchParams.get("code");
    const state = searchParams.get("state");
    if (!code || !state) {
      setError("Missing Google authorization parameters. Please try signing in again.");
      return;
    }

    completeGoogleLogin(code, state)
      .then((res) => {
        navigate(res.onboarding_completed ? "/dashboard" : "/onboarding", { replace: true });
      })
      .catch((err) => {
        setError(err instanceof Error ? err.message : "Google sign-in failed.");
      });
  }, [completeGoogleLogin, navigate, searchParams]);

  if (error) {
    return (
      <AuthStatusScreen
        title="Google sign-in issue"
        message={error}
        tone="error"
        actions={
          <>
            <Link
              to="/login"
              className="inline-flex min-h-[44px] items-center justify-center rounded-xl bg-[#087F75] px-4 py-2.5 text-sm font-semibold text-white hover:bg-[#066B63]"
            >
              Back to sign in
            </Link>
            <Link
              to="/register"
              className="inline-flex min-h-[44px] items-center justify-center rounded-xl border border-[#E2E8EB] bg-white px-4 py-2.5 text-sm font-semibold text-[#12304A] hover:bg-[#F5F8FA]"
            >
              Create patient account
            </Link>
          </>
        }
      />
    );
  }

  return (
    <AuthStatusScreen
      title="Signing you in..."
      message="Verifying your Google account with MediConnect."
      tone="info"
      actions={null}
    />
  );
}
