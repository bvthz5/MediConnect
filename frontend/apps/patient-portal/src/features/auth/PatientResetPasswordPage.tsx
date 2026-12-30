import { useState, type FormEvent } from "react";
import { Link, useSearchParams } from "react-router-dom";
import {
  AuthCard,
  AuthLayout,
  AuthStatusScreen,
  PasswordField,
  PasswordStrengthIndicator,
} from "../../components/auth/AuthPrimitives";
import { Alert, Button } from "../../components/ui/Primitives";
import { patientApiClient } from "../../lib/api";
import { isPasswordPolicySatisfied } from "./passwordPolicy";

export function PatientResetPasswordPage() {
  const [searchParams] = useSearchParams();
  const token = searchParams.get("token")?.trim() ?? "";

  const [newPassword, setNewPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [successMessage, setSuccessMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const handleSubmit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (submitting) return;
    setError(null);
    if (!token) {
      setError("Password reset token is missing from the link.");
      return;
    }
    if (!isPasswordPolicySatisfied(newPassword)) {
      setError("Your new password does not meet all security requirements.");
      return;
    }
    if (newPassword !== confirmPassword) {
      setError("New password and confirmation password do not match.");
      return;
    }

    setSubmitting(true);
    try {
      const res = await patientApiClient.resetPatientPassword({
        token,
        new_password: newPassword,
        confirm_password: confirmPassword,
      });
      setSuccessMessage(res.message);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Unable to reset password.");
    } finally {
      setSubmitting(false);
    }
  };

  if (successMessage) {
    return (
      <AuthStatusScreen
        title="Password updated"
        message={successMessage}
        tone="success"
        actions={
          <Link
            to="/login"
            className="inline-flex min-h-[44px] items-center justify-center rounded-xl bg-[#087F75] px-4 py-2.5 text-sm font-semibold text-white hover:bg-[#066B63]"
          >
            Sign in with new password
          </Link>
        }
      />
    );
  }

  return (
    <AuthLayout
      panelTitle="Choose a new password."
      panelSubtitle="For your security, you will be signed out of other devices after updating your password."
    >
      <AuthCard
        eyebrow="Account Recovery"
        title="Reset password"
        subtitle="Enter and confirm your new password below."
      >
        {!token && (
          <Alert tone="error">
            This password reset link is missing a token.{" "}
            <Link to="/forgot-password" className="font-semibold underline">
              Request a new reset link
            </Link>
            .
          </Alert>
        )}

        {error && <Alert tone="error">{error}</Alert>}

        <form onSubmit={(e) => void handleSubmit(e)} className="space-y-4" noValidate>
          <PasswordField
            id="reset-password"
            label="New password"
            autoComplete="new-password"
            required
            value={newPassword}
            onChange={(e) => setNewPassword(e.target.value)}
          />

          <PasswordStrengthIndicator password={newPassword} />

          <PasswordField
            id="reset-confirm"
            label="Confirm new password"
            autoComplete="new-password"
            required
            value={confirmPassword}
            onChange={(e) => setConfirmPassword(e.target.value)}
          />

          <Button type="submit" loading={submitting} disabled={!token} className="w-full">
            {submitting ? "Updating password..." : "Reset password"}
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
