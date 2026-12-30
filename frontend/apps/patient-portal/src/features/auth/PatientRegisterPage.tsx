import { useState, type FormEvent } from "react";
import { Link } from "react-router-dom";
import {
  AuthCard,
  AuthLayout,
  AuthStatusScreen,
  FormField,
  PasswordField,
  PasswordStrengthIndicator,
} from "../../components/auth/AuthPrimitives";
import { Alert, Button } from "../../components/ui/Primitives";
import { patientApiClient } from "../../lib/api";
import { isPasswordPolicySatisfied } from "./passwordPolicy";

export function PatientRegisterPage() {
  const [firstName, setFirstName] = useState("");
  const [lastName, setLastName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [agreeTerms, setAgreeTerms] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [registeredMessage, setRegisteredMessage] = useState<string | null>(null);

  const handleSubmit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (submitting) return;
    setError(null);

    const trimmedFirst = firstName.trim();
    const trimmedLast = lastName.trim();
    if (!trimmedFirst || !trimmedLast) {
      setError("Please enter both your first name and last name.");
      return;
    }
    const trimmedEmail = email.trim().toLowerCase();
    if (!trimmedEmail || !trimmedEmail.includes("@")) {
      setError("Please enter a valid email address.");
      return;
    }
    if (!isPasswordPolicySatisfied(password)) {
      setError("Your password does not meet all security requirements.");
      return;
    }
    if (password !== confirmPassword) {
      setError("Password and confirmation password do not match.");
      return;
    }
    if (!agreeTerms) {
      setError("Please agree to the Terms of Use and Privacy Policy to create an account.");
      return;
    }

    setSubmitting(true);
    try {
      const res = await patientApiClient.registerPatientLocal({
        full_name: `${trimmedFirst} ${trimmedLast}`.trim(),
        email: trimmedEmail,
        password,
        confirm_password: confirmPassword,
        privacy_consent: true,
        terms_consent: true,
      });
      setRegisteredMessage(res.message);
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Unable to create your account. Please try again.",
      );
    } finally {
      setSubmitting(false);
    }
  };

  if (registeredMessage) {
    return (
      <AuthStatusScreen
        title="Check your email"
        message={registeredMessage}
        tone="info"
        actions={
          <>
            <Link
              to="/login"
              className="inline-flex min-h-[44px] items-center justify-center rounded-xl bg-[#087F75] px-4 py-2.5 text-sm font-semibold text-white hover:bg-[#066B63]"
            >
              I&apos;ve verified my email — Sign in
            </Link>
            <Link
              to="/verify-email"
              className="inline-flex min-h-[44px] items-center justify-center rounded-xl border border-[#E2E8EB] bg-white px-4 py-2.5 text-sm font-semibold text-[#12304A] hover:bg-[#F5F8FA]"
            >
              Didn&apos;t receive the email? Resend verification
            </Link>
          </>
        }
      />
    );
  }

  return (
    <AuthLayout
      panelTitle="Create your patient account."
      panelSubtitle="Start your MediConnect healthcare journey. Once your email is verified, you can complete your profile and manage your preferences in one place."
    >
      <AuthCard
        eyebrow="Step 1 of 2 — Account setup"
        title="Create your account"
        subtitle="Enter your name, email address, and a secure password to get started."
      >
        {error && <Alert tone="error">{error}</Alert>}

        <form onSubmit={(e) => void handleSubmit(e)} className="space-y-4" noValidate>
          <div className="grid gap-4 sm:grid-cols-2">
            <FormField id="reg-first-name" label="First name">
              <input
                id="reg-first-name"
                type="text"
                autoComplete="given-name"
                required
                value={firstName}
                onChange={(e) => setFirstName(e.target.value)}
                placeholder="Asha"
                className="block min-h-[44px] w-full rounded-xl border border-[#D4DFE5] bg-white px-3.5 py-2.5 text-sm text-[#12304A] shadow-2xs focus:border-[#087F75] focus:outline-none focus:ring-2 focus:ring-[#087F75]/20"
              />
            </FormField>
            <FormField id="reg-last-name" label="Last name">
              <input
                id="reg-last-name"
                type="text"
                autoComplete="family-name"
                required
                value={lastName}
                onChange={(e) => setLastName(e.target.value)}
                placeholder="Nair"
                className="block min-h-[44px] w-full rounded-xl border border-[#D4DFE5] bg-white px-3.5 py-2.5 text-sm text-[#12304A] shadow-2xs focus:border-[#087F75] focus:outline-none focus:ring-2 focus:ring-[#087F75]/20"
              />
            </FormField>
          </div>

          <FormField id="reg-email" label="Email address">
            <input
              id="reg-email"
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
            id="reg-password"
            label="Password"
            autoComplete="new-password"
            required
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            placeholder="Create a strong password"
          />

          <PasswordStrengthIndicator password={password} />

          <PasswordField
            id="reg-confirm"
            label="Confirm password"
            autoComplete="new-password"
            required
            value={confirmPassword}
            onChange={(e) => setConfirmPassword(e.target.value)}
            placeholder="Re-enter your password"
          />

          <label className="flex items-start gap-2.5 text-xs leading-relaxed text-[#526575]">
            <input
              type="checkbox"
              checked={agreeTerms}
              onChange={(e) => setAgreeTerms(e.target.checked)}
              className="mt-0.5 h-4 w-4 rounded border-[#D4DFE5] text-[#087F75] focus:ring-[#087F75]"
            />
            <span>
              I agree to the MediConnect{" "}
              <Link to="/terms" className="font-semibold text-[#087F75] underline">
                Terms of Use
              </Link>{" "}
              and{" "}
              <Link to="/privacy" className="font-semibold text-[#087F75] underline">
                Privacy Policy
              </Link>
              .
            </span>
          </label>

          <Button type="submit" loading={submitting} className="w-full">
            {submitting ? "Creating account..." : "Create account"}
          </Button>
        </form>

        <p className="border-t border-[#E2E8EB] pt-4 text-center text-xs text-[#526575]">
          Already have an account?{" "}
          <Link to="/login" className="font-semibold text-[#087F75] hover:text-[#066B63]">
            Sign in
          </Link>
        </p>
      </AuthCard>
    </AuthLayout>
  );
}
