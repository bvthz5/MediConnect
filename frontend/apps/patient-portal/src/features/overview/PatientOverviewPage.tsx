import { useIsAuthenticated, useMsal } from "@azure/msal-react";
import { ApiRequestError } from "@mediconnect/api-client";
import { StatePanel, StatusBadge, SurfaceCard } from "@mediconnect/ui";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";
import { patientApiClient } from "../../lib/api";

export function PatientOverviewPage() {
  const isAuthenticated = useIsAuthenticated();
  const { instance, accounts } = useMsal();
  const queryClient = useQueryClient();
  const activeAccount = instance.getActiveAccount() ?? accounts[0] ?? null;
  const identityQueryKey = [
    "patient-identity-me",
    activeAccount?.homeAccountId ?? activeAccount?.username ?? "none",
  ] as const;

  const [firstName, setFirstName] = useState("");
  const [lastName, setLastName] = useState("");
  const [privacyAccepted, setPrivacyAccepted] = useState(false);
  const [smsConsent, setSmsConsent] = useState(false);
  const [emailConsent, setEmailConsent] = useState(false);
  const [formError, setFormError] = useState<string | null>(null);

  const healthQuery = useQuery({
    queryKey: ["api-health"],
    queryFn: () => patientApiClient.getApiHealth(),
    retry: false,
  });

  const principalQuery = useQuery({
    queryKey: identityQueryKey,
    queryFn: () => patientApiClient.getCurrentPrincipal(),
    enabled: isAuthenticated,
    retry: false,
  });

  const onboardingMutation = useMutation({
    mutationFn: () =>
      patientApiClient.registerPatient({
        first_name: firstName.trim(),
        last_name: lastName.trim(),
        privacy_notice_accepted: privacyAccepted,
        sms_reminders_consent: smsConsent,
        email_reminders_consent: emailConsent,
      }),
    onSuccess: () => {
      setFormError(null);
      void queryClient.invalidateQueries({ queryKey: identityQueryKey });
    },
    onError: (err) => {
      setFormError(
        err instanceof Error ? err.message : "Unable to complete patient profile registration.",
      );
    },
  });

  const needsOnboarding =
    isAuthenticated &&
    principalQuery.isError &&
    principalQuery.error instanceof ApiRequestError &&
    principalQuery.error.statusCode === 401;

  const handleOnboardingSubmit = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    setFormError(null);
    if (!firstName.trim() || !lastName.trim()) {
      setFormError("Please enter both your first name and last name.");
      return;
    }
    if (!privacyAccepted) {
      setFormError("You must acknowledge the MediConnect Privacy Notice (v1.0) to continue.");
      return;
    }
    onboardingMutation.mutate();
  };

  return (
    <div className="space-y-6">
      <SurfaceCard
        title="Patient Portal — Microsoft Entra External ID"
        description="Independent React + TypeScript + Vite portal using MSAL Authorization Code + PKCE and delegated Patient API access tokens."
        action={
          <StatusBadge tone={isAuthenticated ? "success" : "neutral"}>
            {isAuthenticated ? "Entra Session Active" : "Not Signed In"}
          </StatusBadge>
        }
      >
        <dl className="grid gap-4 text-sm sm:grid-cols-3">
          <div className="rounded-lg bg-slate-50 p-3">
            <dt className="text-xs font-medium text-slate-500">Identity Provider</dt>
            <dd className="mt-1 font-medium text-slate-900">Microsoft Entra External ID</dd>
          </div>
          <div className="rounded-lg bg-slate-50 p-3">
            <dt className="text-xs font-medium text-slate-500">API Boundary</dt>
            <dd className="mt-1 font-medium text-slate-900">/api/v1/ (FastAPI Modular Monolith)</dd>
          </div>
          <div className="rounded-lg bg-slate-50 p-3">
            <dt className="text-xs font-medium text-slate-500">Planned Capabilities</dt>
            <dd className="mt-1 font-medium text-slate-900">
              Doctor discovery, atomic booking, prescriptions, telehealth
            </dd>
          </div>
        </dl>
      </SurfaceCard>

      <SurfaceCard
        title="Backend Identity Verification (/api/v1/identity/me)"
        description="Verifies the delegated Patient API access token against FastAPI and MediConnectDev."
      >
        {!isAuthenticated && (
          <StatePanel
            variant="empty"
            title="Sign in to verify your Patient API token"
            description="Once signed in through Microsoft Entra External ID, the portal acquires an access_as_user token and verifies it with FastAPI."
          />
        )}
        {isAuthenticated && principalQuery.isPending && (
          <StatePanel
            variant="loading"
            title="Verifying API access token..."
            description="Calling GET /api/v1/identity/me with the Patient API bearer token."
          />
        )}
        {isAuthenticated && principalQuery.isError && !needsOnboarding && (
          <StatePanel
            variant="error"
            title="Backend Identity Verification Failed"
            description={principalQuery.error.message}
          />
        )}
        {needsOnboarding && (
          <form onSubmit={handleOnboardingSubmit} className="space-y-4">
            <StatePanel
              variant="empty"
              title="Complete Your MediConnect Patient Profile"
              description="Your Entra External ID sign-in succeeded. Complete your profile and acknowledge the Privacy Notice (v1.0) to finish onboarding."
            />

            <div className="grid gap-4 sm:grid-cols-2">
              <label className="block text-sm">
                <span className="font-medium text-slate-700">First name</span>
                <input
                  type="text"
                  required
                  maxLength={100}
                  value={firstName}
                  onChange={(e) => setFirstName(e.target.value)}
                  className="mt-1 w-full rounded-md border border-slate-300 px-3 py-2 text-sm text-slate-900 focus:border-[#0f4c5c] focus:outline-none"
                />
              </label>

              <label className="block text-sm">
                <span className="font-medium text-slate-700">Last name</span>
                <input
                  type="text"
                  required
                  maxLength={100}
                  value={lastName}
                  onChange={(e) => setLastName(e.target.value)}
                  className="mt-1 w-full rounded-md border border-slate-300 px-3 py-2 text-sm text-slate-900 focus:border-[#0f4c5c] focus:outline-none"
                />
              </label>
            </div>

            <div className="space-y-2 rounded-lg border border-slate-200 bg-slate-50 p-3 text-sm">
              <label className="flex items-start gap-2">
                <input
                  type="checkbox"
                  checked={privacyAccepted}
                  onChange={(e) => setPrivacyAccepted(e.target.checked)}
                  className="mt-1"
                />
                <span className="text-slate-800">
                  I acknowledge the MediConnect Privacy Notice (Version 1.0).{" "}
                  <span className="font-medium text-rose-700">*</span>
                </span>
              </label>

              <label className="flex items-start gap-2">
                <input
                  type="checkbox"
                  checked={smsConsent}
                  onChange={(e) => setSmsConsent(e.target.checked)}
                  className="mt-1"
                />
                <span className="text-slate-600">
                  Optional: Send me appointment reminders via SMS.
                </span>
              </label>

              <label className="flex items-start gap-2">
                <input
                  type="checkbox"
                  checked={emailConsent}
                  onChange={(e) => setEmailConsent(e.target.checked)}
                  className="mt-1"
                />
                <span className="text-slate-600">
                  Optional: Send me appointment reminders via email.
                </span>
              </label>
            </div>

            {formError && (
              <p role="alert" className="text-sm text-rose-700">
                {formError}
              </p>
            )}

            <button
              type="submit"
              disabled={onboardingMutation.isPending}
              className="rounded-lg bg-[#0f4c5c] px-4 py-2 text-sm font-medium text-white hover:bg-[#0c3c49] disabled:opacity-60"
            >
              {onboardingMutation.isPending ? "Creating Patient Profile..." : "Complete Registration"}
            </button>
          </form>
        )}
        {isAuthenticated && principalQuery.isSuccess && (
          <StatePanel
            variant="success"
            title={`Patient Identity Provisioned (${principalQuery.data.display_name ?? principalQuery.data.subject_id})`}
            description={`Provider: ${principalQuery.data.identity_provider} · Roles: ${principalQuery.data.roles.join(", ") || "None"} · Patient ID: ${principalQuery.data.patient_id ?? "Pending"}`}
          />
        )}
      </SurfaceCard>

      <SurfaceCard
        title="Backend API Connectivity"
        description="Live verification against FastAPI /api/v1/health via @mediconnect/api-client and TanStack Query."
      >
        {healthQuery.isPending && (
          <StatePanel
            variant="loading"
            title="Checking MediConnect API..."
            description="Contacting /api/v1/health to verify local or staging API availability."
          />
        )}
        {healthQuery.isError && (
          <StatePanel
            variant="error"
            title="API Currently Unreachable"
            description={healthQuery.error.message}
          />
        )}
        {healthQuery.isSuccess && (
          <StatePanel
            variant="success"
            title={`${healthQuery.data.service} v${healthQuery.data.version} Connected`}
            description={`Environment: ${healthQuery.data.environment} · Registered backend modules: ${healthQuery.data.registered_modules.length}`}
          />
        )}
      </SurfaceCard>
    </div>
  );
}
