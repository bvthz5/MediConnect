import { useEffect, useState, type FormEvent } from "react";
import { Link, useSearchParams } from "react-router-dom";
import {
  AuthCard,
  AuthLayout,
  AuthStatusScreen,
  FormField,
} from "../../components/auth/AuthPrimitives";
import { Alert, Button } from "../../components/ui/Primitives";
import { patientApiClient } from "../../lib/api";

const RESEND_COOLDOWN_SECONDS = 60;

export function PatientVerifyEmailPage() {
  const [searchParams] = useSearchParams();
  const urlToken = searchParams.get("token")?.trim() ?? "";

  const [verifying, setVerifying] = useState(Boolean(urlToken));
  const [verifySuccess, setVerifySuccess] = useState<string | null>(null);
  const [verifyError, setVerifyError] = useState<string | null>(null);

  const [resendEmail, setResendEmail] = useState("");
  const [resending, setResending] = useState(false);
  const [resendFeedback, setResendFeedback] = useState<string | null>(null);
  const [resendError, setResendError] = useState<string | null>(null);
  const [cooldownSeconds, setCooldownSeconds] = useState(0);

  useEffect(() => {
    if (cooldownSeconds <= 0) return;
    const timer = window.setInterval(() => {
      setCooldownSeconds((prev) => (prev <= 1 ? 0 : prev - 1));
    }, 1000);
    return () => window.clearInterval(timer);
  }, [cooldownSeconds]);

  useEffect(() => {
    if (!urlToken) {
      return;
    }
    let active = true;
    setVerifying(true);
    setVerifyError(null);
    patientApiClient
      .verifyPatientEmail({ token: urlToken })
      .then((res) => {
        if (active) {
          setVerifySuccess(res.message);
        }
      })
      .catch((err) => {
        if (active) {
          setVerifyError(
            err instanceof Error
              ? err.message
              : "This verification link is invalid or has expired. You can request a new one below.",
          );
        }
      })
      .finally(() => {
        if (active) {
          setVerifying(false);
        }
      });
    return () => {
      active = false;
    };
  }, [urlToken]);

  const handleResend = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (resending || cooldownSeconds > 0) return;
    setResendFeedback(null);
    setResendError(null);
    if (!resendEmail.trim() || !resendEmail.includes("@")) {
      setResendError("Please enter a valid email address.");
      return;
    }
    setResending(true);
    try {
      const res = await patientApiClient.resendPatientVerification({
        email: resendEmail.trim().toLowerCase(),
      });
      setResendFeedback(res.message);
      setCooldownSeconds(RESEND_COOLDOWN_SECONDS);
    } catch (err) {
      setResendError(
        err instanceof Error ? err.message : "Unable to resend verification email right now.",
      );
    } finally {
      setResending(false);
    }
  };

  if (verifySuccess) {
    return (
      <AuthStatusScreen
        title="Email verified"
        message={verifySuccess}
        tone="success"
        actions={
          <Link
            to="/login"
            className="inline-flex min-h-[44px] items-center justify-center rounded-xl bg-[#087F75] px-4 py-2.5 text-sm font-semibold text-white hover:bg-[#066B63]"
          >
            Continue to sign in
          </Link>
        }
      />
    );
  }

  return (
    <AuthLayout
      panelTitle="Verify your email address."
      panelSubtitle="Confirming your email protects your MediConnect account and ensures you receive important updates."
    >
      <AuthCard
        eyebrow="Step 2 of 2 — Verification"
        title="Verify your email"
        subtitle="Need a new verification link? Enter the email address you used to create your account."
      >
        {verifying && <Alert tone="info">Verifying your email address...</Alert>}

        {verifyError && <Alert tone="error">{verifyError}</Alert>}

        <form onSubmit={(e) => void handleResend(e)} className="space-y-4" noValidate>
          {resendFeedback && <Alert tone="success">{resendFeedback}</Alert>}
          {resendError && <Alert tone="error">{resendError}</Alert>}

          <FormField id="resend-email" label="Email address">
            <input
              id="resend-email"
              type="email"
              autoComplete="email"
              required
              value={resendEmail}
              onChange={(e) => setResendEmail(e.target.value)}
              placeholder="name@example.com"
              className="block min-h-[44px] w-full rounded-xl border border-[#D4DFE5] bg-white px-3.5 py-2.5 text-sm text-[#12304A] focus:border-[#087F75] focus:outline-none focus:ring-2 focus:ring-[#087F75]/20"
            />
          </FormField>

          <Button
            type="submit"
            variant="primary"
            loading={resending}
            disabled={cooldownSeconds > 0}
            className="w-full"
          >
            {resending
              ? "Sending..."
              : cooldownSeconds > 0
                ? `Resend available in ${cooldownSeconds}s`
                : "Resend verification email"}
          </Button>
        </form>

        <div className="border-t border-[#E2E8EB] pt-4 text-center text-xs text-[#526575]">
          <Link to="/login" className="font-semibold text-[#087F75] hover:text-[#066B63]">
            Back to sign in
          </Link>
        </div>
      </AuthCard>
    </AuthLayout>
  );
}
