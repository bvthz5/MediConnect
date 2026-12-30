import { useState, type FormEvent } from "react";
import { Link } from "react-router-dom";
import {
  AuthCard,
  AuthLayout,
  AuthStatusScreen,
  FormField,
} from "../../components/auth/AuthPrimitives";
import { Alert, Button } from "../../components/ui/Primitives";
import { patientApiClient } from "../../lib/api";

export function PatientForgotPasswordPage() {
  const [email, setEmail] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [submittedMessage, setSubmittedMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const handleSubmit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (submitting) return;
    setError(null);
    if (!email.trim() || !email.includes("@")) {
      setError("Please enter a valid email address.");
      return;
    }

    setSubmitting(true);
    try {
      const res = await patientApiClient.requestPatientPasswordReset({
        email: email.trim().toLowerCase(),
      });
      setSubmittedMessage(res.message);
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Unable to process password reset request.",
      );
    } finally {
      setSubmitting(false);
    }
  };

  if (submittedMessage) {
    return (
      <AuthStatusScreen
        title="Check your email"
        message={submittedMessage}
        tone="info"
        actions={
          <Link
            to="/login"
            className="inline-flex min-h-[44px] items-center justify-center rounded-xl bg-[#087F75] px-4 py-2.5 text-sm font-semibold text-white hover:bg-[#066B63]"
          >
            Return to sign in
          </Link>
        }
      />
    );
  }

  return (
    <AuthLayout
      panelTitle="Recover your account."
      panelSubtitle="Enter your registered email address and we will send a time-limited link to choose a new password."
    >
      <AuthCard
        eyebrow="Account Recovery"
        title="Forgot password"
        subtitle="Enter your email address to receive password reset instructions."
      >
        {error && <Alert tone="error">{error}</Alert>}

        <form onSubmit={(e) => void handleSubmit(e)} className="space-y-4" noValidate>
          <FormField id="forgot-email" label="Email address">
            <input
              id="forgot-email"
              type="email"
              autoComplete="email"
              required
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              placeholder="name@example.com"
              className="block min-h-[44px] w-full rounded-xl border border-[#D4DFE5] bg-white px-3.5 py-2.5 text-sm text-[#12304A] focus:border-[#087F75] focus:outline-none focus:ring-2 focus:ring-[#087F75]/20"
            />
          </FormField>

          <Button type="submit" loading={submitting} className="w-full">
            {submitting ? "Sending reset link..." : "Send reset link"}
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
