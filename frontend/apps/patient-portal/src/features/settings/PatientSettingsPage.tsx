import { useState, type FormEvent } from "react";
import { Link } from "react-router-dom";
import { usePatientAuth } from "../../auth/PatientAuthContext";
import { AnimatedPage } from "../../components/Motion";
import {
  PasswordField,
  PasswordStrengthIndicator,
} from "../../components/auth/AuthPrimitives";
import { Alert, Button, PageHeader } from "../../components/ui/Primitives";
import { patientApiClient } from "../../lib/api";
import { isPasswordPolicySatisfied } from "../auth/passwordPolicy";

export function PatientSettingsPage() {
  const { principal, hasLocalSession, setLocalSessionToken, signOut } = usePatientAuth();

  const [currentPassword, setCurrentPassword] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [feedback, setFeedback] = useState<{ type: "success" | "error"; message: string } | null>(
    null,
  );

  const handlePasswordChange = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (submitting) return;
    setFeedback(null);
    if (!currentPassword) {
      setFeedback({ type: "error", message: "Please enter your current password." });
      return;
    }
    if (!isPasswordPolicySatisfied(newPassword)) {
      setFeedback({
        type: "error",
        message: "New password does not satisfy all security requirements.",
      });
      return;
    }
    if (newPassword !== confirmPassword) {
      setFeedback({ type: "error", message: "New passwords do not match." });
      return;
    }

    setSubmitting(true);
    try {
      const res = await patientApiClient.changePatientPassword({
        current_password: currentPassword,
        new_password: newPassword,
        confirm_password: confirmPassword,
      });
      setLocalSessionToken(res.access_token);
      setCurrentPassword("");
      setNewPassword("");
      setConfirmPassword("");
      setFeedback({ type: "success", message: res.message });
    } catch (err) {
      setFeedback({
        type: "error",
        message: err instanceof Error ? err.message : "Unable to update password.",
      });
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <AnimatedPage className="space-y-6">
      <PageHeader
        eyebrow="Account"
        title="Privacy & Security"
        description={`Signed in as ${principal?.email ?? "—"}`}
      />

      {hasLocalSession && (
        <section className="rounded-2xl border border-[#E2E8EB] bg-white p-6 shadow-2xs sm:p-7">
          <h2 className="text-base font-bold text-[#12304A]">Change password</h2>
          <p className="mt-1 text-sm text-[#526575]">
            For your security, updating your password will sign you out of other devices.
          </p>

          {feedback && (
            <Alert tone={feedback.type} className="mt-4">
              {feedback.message}
            </Alert>
          )}

          <form onSubmit={(e) => void handlePasswordChange(e)} className="mt-5 max-w-md space-y-4">
            <PasswordField
              id="cur-pw"
              label="Current password"
              autoComplete="current-password"
              value={currentPassword}
              onChange={(e) => setCurrentPassword(e.target.value)}
            />
            <PasswordField
              id="new-pw"
              label="New password"
              autoComplete="new-password"
              value={newPassword}
              onChange={(e) => setNewPassword(e.target.value)}
            />
            <PasswordStrengthIndicator password={newPassword} />
            <PasswordField
              id="conf-pw"
              label="Confirm new password"
              autoComplete="new-password"
              value={confirmPassword}
              onChange={(e) => setConfirmPassword(e.target.value)}
            />
            <Button type="submit" loading={submitting}>
              {submitting ? "Updating..." : "Update password"}
            </Button>
          </form>
        </section>
      )}

      <section className="rounded-2xl border border-[#E2E8EB] bg-white p-6 shadow-2xs sm:p-7">
        <h2 className="text-base font-bold text-[#12304A]">Privacy &amp; policies</h2>
        <p className="mt-1 text-sm text-[#526575]">
          Review your communication consents or read our patient privacy policy.
        </p>
        <div className="mt-4 flex flex-wrap gap-3">
          <Link
            to="/profile"
            className="inline-flex min-h-[42px] items-center rounded-xl border border-[#E2E8EB] bg-white px-4 py-2 text-sm font-semibold text-[#12304A] hover:bg-[#F5F8FA]"
          >
            Manage consents
          </Link>
          <Link
            to="/privacy"
            className="inline-flex min-h-[42px] items-center rounded-xl border border-[#E2E8EB] bg-white px-4 py-2 text-sm font-semibold text-[#12304A] hover:bg-[#F5F8FA]"
          >
            Privacy Policy
          </Link>
        </div>
      </section>

      <section className="rounded-2xl border border-[#E2E8EB] bg-white p-6 shadow-2xs sm:p-7">
        <h2 className="text-base font-bold text-[#12304A]">Sign out</h2>
        <p className="mt-1 text-sm text-[#526575]">
          End your active MediConnect session on this device.
        </p>
        <Button variant="danger" onClick={() => void signOut()} className="mt-4">
          Sign out
        </Button>
      </section>
    </AnimatedPage>
  );
}
