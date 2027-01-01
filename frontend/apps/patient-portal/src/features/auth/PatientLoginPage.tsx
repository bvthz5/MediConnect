import { useQuery } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";
import { Link, useLocation, useNavigate } from "react-router-dom";
import { usePatientAuth } from "../../auth/PatientAuthContext";
import {
  AuthCard,
  AuthDivider,
  AuthLayout,
  FormField,
  PasswordField,
  SocialLoginButton,
} from "../../components/auth/AuthPrimitives";
import { Alert, Button } from "../../components/ui/Primitives";
import { patientApiClient } from "../../lib/api";

export function PatientLoginPage() {
  const navigate = useNavigate();
  const location = useLocation();
  const { signInWithPassword, authError, clearAuthError } = usePatientAuth();

  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [googleLoading, setGoogleLoading] = useState(false);

  const intendedDestination =
    (location.state as { from?: string } | null)?.from ?? "/dashboard";

  const googleConfigQuery = useQuery({
    queryKey: ["patient-google-config"],
    queryFn: () => patientApiClient.getPatientGoogleConfig(),
    retry: false,
  });

  const handleSubmit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (submitting) return;
    setError(null);
    clearAuthError();

    const trimmedEmail = email.trim();
    if (!trimmedEmail || !trimmedEmail.includes("@")) {
      setError("Please enter a valid email address.");
      return;
    }
    if (!password) {
      setError("Please enter your password.");
      return;
    }

    setSubmitting(true);
    try {
      const res = await signInWithPassword(trimmedEmail, password);
      const safeTarget =
        intendedDestination.startsWith("/") &&
        !intendedDestination.startsWith("//") &&
        intendedDestination !== "/login"
          ? intendedDestination
          : "/dashboard";
      navigate(res.onboarding_completed ? safeTarget : "/onboarding", { replace: true });
    } catch (err) {
      setError(err instanceof Error ? err.message : "Unable to sign in. Please try again.");
    } finally {
      setSubmitting(false);
    }
  };

  const handleGoogleLogin = async () => {
    if (googleLoading) return;
    setError(null);
    clearAuthError();
    setGoogleLoading(true);
    try {
      const { authorize_url } = await patientApiClient.authorizePatientGoogle();
      window.location.assign(authorize_url);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Unable to start Google sign-in.");
      setGoogleLoading(false);
    }
  };

  const displayError = error ?? authError;

  return (
    <AuthLayout
      panelTitle="Your care, connected."
      panelSubtitle="One account for your MediConnect healthcare journey across participating hospitals."
    >
      <AuthCard
        eyebrow="Patient Portal"
        title="Welcome back"
        subtitle="Sign in to manage your healthcare account and preferences."
      >
        {displayError && (
          <Alert tone="error">
            <p>{displayError}</p>
            {displayError.toLowerCase().includes("verify") && (
              <Link
                to="/verify-email"
                className="mt-2 inline-block text-xs font-semibold text-rose-950 underline"
              >
                Resend verification email
              </Link>
            )}
          </Alert>
        )}

        <form onSubmit={(e) => void handleSubmit(e)} className="space-y-4" noValidate>
          <FormField id="login-email" label="Email address">
            <input
              id="login-email"
              type="email"
              autoComplete="email"
              required
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              placeholder="name@example.com"
              className="block min-h-[44px] w-full rounded-xl border border-[#D4DFE5] bg-white px-3.5 py-2.5 text-sm text-[#12304A] shadow-2xs focus:border-[#087F75] focus:outline-none focus:ring-2 focus:ring-[#087F75]/20"
            />
          </FormField>

          <PasswordField
            id="login-password"
            label="Password"
            autoComplete="current-password"
            required
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            placeholder="Enter your password"
            rightSlot={
              <Link
                to="/forgot-password"
                className="text-xs font-semibold text-[#087F75] hover:text-[#066B63]"
              >
                Forgot password?
              </Link>
            }
          />

          <Button type="submit" loading={submitting} className="w-full">
            {submitting ? "Signing in..." : "Sign in"}
          </Button>
        </form>

        {googleConfigQuery.data?.enabled && (
          <div className="space-y-3">
            <AuthDivider />
            <SocialLoginButton
              loading={googleLoading}
              onClick={() => void handleGoogleLogin()}
            />
            <p className="text-center text-xs text-[#5F7180]">
              Available for registered and email-verified MediConnect patient accounts.
            </p>
          </div>
        )}

        <div className="space-y-2 border-t border-[#E2E8EB] pt-4 text-center text-xs text-[#526575]">
          <p>
            New to MediConnect?{" "}
            <Link to="/register" className="font-semibold text-[#087F75] hover:text-[#066B63]">
              Create an account
            </Link>
          </p>
          <p className="flex items-center justify-center gap-3">
            <Link to="/verify-email" className="font-medium hover:text-[#12304A]">
              Verify email
            </Link>
            <span aria-hidden="true">&middot;</span>
            <Link to="/help" className="font-medium hover:text-[#12304A]">
              Need help signing in?
            </Link>
          </p>
        </div>
      </AuthCard>
    </AuthLayout>
  );
}
