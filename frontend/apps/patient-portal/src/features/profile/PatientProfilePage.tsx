import { zodResolver } from "@hookform/resolvers/zod";
import { useMsal } from "@azure/msal-react";
import { StatePanel, StatusBadge, SurfaceCard } from "@mediconnect/ui";
import { patientProfileFormSchema, type PatientProfileFormValues } from "@mediconnect/validation";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useState } from "react";
import { useForm } from "react-hook-form";
import { patientApiClient } from "../../lib/api";

function formatDateTime(iso: string): string {
  const parsed = new Date(iso);
  if (Number.isNaN(parsed.getTime())) {
    return iso;
  }
  return parsed.toLocaleString(undefined, {
    dateStyle: "medium",
    timeStyle: "short",
  });
}

function ConsentLabel({ consentType }: { consentType: string }) {
  if (consentType === "PrivacyNotice") {
    return <span>Privacy Notice</span>;
  }
  if (consentType === "SmsReminders") {
    return <span>SMS Appointment Reminders</span>;
  }
  if (consentType === "EmailReminders") {
    return <span>Email Appointment Reminders</span>;
  }
  return <span>{consentType}</span>;
}

export function PatientProfilePage() {
  const queryClient = useQueryClient();
  const { instance, accounts } = useMsal();
  const activeAccount = instance.getActiveAccount() ?? accounts[0] ?? null;
  const subjectScope = activeAccount?.homeAccountId ?? activeAccount?.username ?? "none";
  const profileQueryKey = ["patient-profile", subjectScope] as const;
  const consentsQueryKey = ["patient-consents", subjectScope] as const;

  const [profileFeedback, setProfileFeedback] = useState<{
    type: "success" | "error";
    message: string;
  } | null>(null);
  const [consentFeedback, setConsentFeedback] = useState<{
    type: "success" | "error";
    message: string;
  } | null>(null);

  const [smsDraft, setSmsDraft] = useState(false);
  const [emailDraft, setEmailDraft] = useState(false);
  const [confirmingConsent, setConfirmingConsent] = useState(false);

  const profileQuery = useQuery({
    queryKey: profileQueryKey,
    queryFn: () => patientApiClient.getMyPatientProfile(),
    retry: false,
  });

  const consentsQuery = useQuery({
    queryKey: consentsQueryKey,
    queryFn: () => patientApiClient.getMyPatientConsents(),
    retry: false,
  });

  const {
    register,
    handleSubmit,
    reset,
    formState: { errors, isDirty },
  } = useForm<PatientProfileFormValues>({
    resolver: zodResolver(patientProfileFormSchema),
    defaultValues: {
      first_name: "",
      last_name: "",
      date_of_birth: "",
      phone: "",
    },
  });

  useEffect(() => {
    if (profileQuery.data) {
      reset({
        first_name: profileQuery.data.first_name,
        last_name: profileQuery.data.last_name,
        date_of_birth: profileQuery.data.date_of_birth ?? "",
        phone: profileQuery.data.phone ?? "",
      });
    }
  }, [profileQuery.data, reset]);

  useEffect(() => {
    if (consentsQuery.data) {
      setSmsDraft(Boolean(consentsQuery.data.current_preferences.SmsReminders));
      setEmailDraft(Boolean(consentsQuery.data.current_preferences.EmailReminders));
      setConfirmingConsent(false);
    }
  }, [consentsQuery.data]);

  const profileMutation = useMutation({
    mutationFn: (values: PatientProfileFormValues) =>
      patientApiClient.updateMyPatientProfile({
        first_name: values.first_name.trim(),
        last_name: values.last_name.trim(),
        date_of_birth: values.date_of_birth.trim() === "" ? null : values.date_of_birth.trim(),
        phone: values.phone.trim() === "" ? null : values.phone.trim(),
      }),
    onSuccess: (updated) => {
      queryClient.setQueryData(profileQueryKey, updated);
      setProfileFeedback({
        type: "success",
        message: "Your patient profile has been updated.",
      });
    },
    onError: (err) => {
      setProfileFeedback({
        type: "error",
        message: err instanceof Error ? err.message : "Unable to update patient profile.",
      });
    },
  });

  const consentMutation = useMutation({
    mutationFn: () =>
      patientApiClient.updateMyPatientConsents({
        sms_reminders_consent: smsDraft,
        email_reminders_consent: emailDraft,
      }),
    onSuccess: (updated) => {
      queryClient.setQueryData(consentsQueryKey, updated);
      setConfirmingConsent(false);
      setConsentFeedback({
        type: "success",
        message: "Your communication consent preferences have been recorded.",
      });
    },
    onError: (err) => {
      setConfirmingConsent(false);
      setConsentFeedback({
        type: "error",
        message: err instanceof Error ? err.message : "Unable to update consent preferences.",
      });
    },
  });

  const savedSms = Boolean(consentsQuery.data?.current_preferences.SmsReminders);
  const savedEmail = Boolean(consentsQuery.data?.current_preferences.EmailReminders);
  const hasConsentChanges = smsDraft !== savedSms || emailDraft !== savedEmail;

  const onProfileSubmit = (values: PatientProfileFormValues) => {
    setProfileFeedback(null);
    profileMutation.mutate(values);
  };

  return (
    <div className="space-y-6">
      <SurfaceCard
        title="Patient Profile"
        description="Review and update your personal contact details. Changes are logged for healthcare audit compliance."
        action={
          profileQuery.data ? (
            <StatusBadge tone={profileQuery.data.is_active ? "success" : "warning"}>
              {profileQuery.data.is_active ? "Active" : "Inactive"}
            </StatusBadge>
          ) : undefined
        }
      >
        {profileQuery.isPending && (
          <div className="space-y-3" aria-busy="true" aria-label="Loading patient profile">
            <div className="h-4 w-1/3 animate-pulse rounded bg-slate-200" />
            <div className="grid gap-4 sm:grid-cols-2">
              <div className="h-10 animate-pulse rounded bg-slate-100" />
              <div className="h-10 animate-pulse rounded bg-slate-100" />
              <div className="h-10 animate-pulse rounded bg-slate-100" />
              <div className="h-10 animate-pulse rounded bg-slate-100" />
            </div>
          </div>
        )}

        {profileQuery.isError && (
          <StatePanel
            variant="error"
            title="Unable to Load Patient Profile"
            description={profileQuery.error.message}
          />
        )}

        {profileQuery.isSuccess && (
          <form onSubmit={handleSubmit(onProfileSubmit)} noValidate className="space-y-5">
            <dl className="grid gap-4 rounded-lg bg-slate-50 p-4 text-sm sm:grid-cols-2">
              <div>
                <dt className="text-xs font-medium text-slate-500">Account Status</dt>
                <dd className="mt-1 font-medium text-slate-900">
                  {profileQuery.data.is_active ? "Active" : "Inactive"}
                </dd>
              </div>
              <div>
                <dt className="text-xs font-medium text-slate-500">Profile Created</dt>
                <dd className="mt-1 font-medium text-slate-900">
                  {formatDateTime(profileQuery.data.created_at)}
                </dd>
              </div>
            </dl>

            <div className="grid gap-4 sm:grid-cols-2">
              <div>
                <label htmlFor="first_name" className="block text-sm font-medium text-slate-700">
                  First name
                </label>
                <input
                  id="first_name"
                  type="text"
                  {...register("first_name")}
                  aria-invalid={Boolean(errors.first_name)}
                  className="mt-1 w-full rounded-md border border-slate-300 px-3 py-2 text-sm text-slate-900 focus:border-[#0f4c5c] focus:outline-none"
                />
                {errors.first_name && (
                  <p role="alert" className="mt-1 text-xs text-rose-700">
                    {errors.first_name.message}
                  </p>
                )}
              </div>

              <div>
                <label htmlFor="last_name" className="block text-sm font-medium text-slate-700">
                  Last name
                </label>
                <input
                  id="last_name"
                  type="text"
                  {...register("last_name")}
                  aria-invalid={Boolean(errors.last_name)}
                  className="mt-1 w-full rounded-md border border-slate-300 px-3 py-2 text-sm text-slate-900 focus:border-[#0f4c5c] focus:outline-none"
                />
                {errors.last_name && (
                  <p role="alert" className="mt-1 text-xs text-rose-700">
                    {errors.last_name.message}
                  </p>
                )}
              </div>

              <div>
                <label htmlFor="date_of_birth" className="block text-sm font-medium text-slate-700">
                  Date of birth
                </label>
                <input
                  id="date_of_birth"
                  type="date"
                  {...register("date_of_birth")}
                  aria-invalid={Boolean(errors.date_of_birth)}
                  className="mt-1 w-full rounded-md border border-slate-300 px-3 py-2 text-sm text-slate-900 focus:border-[#0f4c5c] focus:outline-none"
                />
                {errors.date_of_birth && (
                  <p role="alert" className="mt-1 text-xs text-rose-700">
                    {errors.date_of_birth.message}
                  </p>
                )}
              </div>

              <div>
                <label htmlFor="phone" className="block text-sm font-medium text-slate-700">
                  Phone number
                </label>
                <input
                  id="phone"
                  type="tel"
                  placeholder="+91 98765 43210"
                  {...register("phone")}
                  aria-invalid={Boolean(errors.phone)}
                  className="mt-1 w-full rounded-md border border-slate-300 px-3 py-2 text-sm text-slate-900 focus:border-[#0f4c5c] focus:outline-none"
                />
                {errors.phone && (
                  <p role="alert" className="mt-1 text-xs text-rose-700">
                    {errors.phone.message}
                  </p>
                )}
              </div>
            </div>

            {profileFeedback && (
              <StatePanel
                variant={profileFeedback.type}
                title={profileFeedback.type === "success" ? "Profile Saved" : "Profile Update Failed"}
                description={profileFeedback.message}
              />
            )}

            <div className="flex items-center gap-3">
              <button
                type="submit"
                disabled={profileMutation.isPending || !isDirty}
                className="rounded-lg bg-[#0f4c5c] px-4 py-2 text-sm font-medium text-white hover:bg-[#0c3c49] disabled:cursor-not-allowed disabled:opacity-60"
              >
                {profileMutation.isPending ? "Saving Profile..." : "Save Profile"}
              </button>
            </div>
          </form>
        )}
      </SurfaceCard>

      <SurfaceCard
        title="Consent Management"
        description="Manage optional appointment reminder preferences. Every decision is appended to your immutable consent history."
      >
        {consentsQuery.isPending && (
          <div className="space-y-3" aria-busy="true" aria-label="Loading consent preferences">
            <div className="h-12 animate-pulse rounded bg-slate-100" />
            <div className="h-12 animate-pulse rounded bg-slate-100" />
          </div>
        )}

        {consentsQuery.isError && (
          <StatePanel
            variant="error"
            title="Unable to Load Consent Preferences"
            description={consentsQuery.error.message}
          />
        )}

        {consentsQuery.isSuccess && (
          <div className="space-y-6">
            <div className="grid gap-3 sm:grid-cols-3">
              <div className="rounded-lg border border-slate-200 bg-slate-50 p-3">
                <p className="text-xs font-medium text-slate-500">Privacy Notice (v1.0 Draft)</p>
                <div className="mt-1">
                  <StatusBadge
                    tone={consentsQuery.data.current_preferences.PrivacyNotice ? "success" : "neutral"}
                  >
                    {consentsQuery.data.current_preferences.PrivacyNotice
                      ? "Acknowledged"
                      : "Pending"}
                  </StatusBadge>
                </div>
              </div>
              <div className="rounded-lg border border-slate-200 bg-slate-50 p-3">
                <p className="text-xs font-medium text-slate-500">SMS Reminders</p>
                <div className="mt-1">
                  <StatusBadge tone={savedSms ? "success" : "neutral"}>
                    {savedSms ? "Granted" : "Not Granted"}
                  </StatusBadge>
                </div>
              </div>
              <div className="rounded-lg border border-slate-200 bg-slate-50 p-3">
                <p className="text-xs font-medium text-slate-500">Email Reminders</p>
                <div className="mt-1">
                  <StatusBadge tone={savedEmail ? "success" : "neutral"}>
                    {savedEmail ? "Granted" : "Not Granted"}
                  </StatusBadge>
                </div>
              </div>
            </div>

            <fieldset className="space-y-3 rounded-lg border border-slate-200 p-4">
              <legend className="px-1 text-sm font-medium text-slate-800">
                Reminder Preferences
              </legend>

              <label className="flex items-start gap-3 text-sm">
                <input
                  type="checkbox"
                  checked={smsDraft}
                  onChange={(e) => {
                    setConsentFeedback(null);
                    setConfirmingConsent(false);
                    setSmsDraft(e.target.checked);
                  }}
                  className="mt-1"
                />
                <span>
                  <span className="font-medium text-slate-900">SMS appointment reminders</span>
                  <span className="block text-xs text-slate-600">
                    Receive 24-hour and 1-hour appointment reminders by SMS.
                  </span>
                </span>
              </label>

              <label className="flex items-start gap-3 text-sm">
                <input
                  type="checkbox"
                  checked={emailDraft}
                  onChange={(e) => {
                    setConsentFeedback(null);
                    setConfirmingConsent(false);
                    setEmailDraft(e.target.checked);
                  }}
                  className="mt-1"
                />
                <span>
                  <span className="font-medium text-slate-900">Email appointment reminders</span>
                  <span className="block text-xs text-slate-600">
                    Receive appointment confirmations and reminders by email.
                  </span>
                </span>
              </label>
            </fieldset>

            {consentFeedback && (
              <StatePanel
                variant={consentFeedback.type}
                title={
                  consentFeedback.type === "success"
                    ? "Consent Preferences Saved"
                    : "Consent Update Failed"
                }
                description={consentFeedback.message}
              />
            )}

            {confirmingConsent ? (
              <div
                role="region"
                aria-label="Confirm consent update"
                className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-amber-200 bg-amber-50 p-4 text-sm text-amber-950"
              >
                <p>
                  Confirm recording your updated reminder consent preferences? Prior consent records
                  remain preserved in your history.
                </p>
                <div className="flex items-center gap-2">
                  <button
                    type="button"
                    disabled={consentMutation.isPending}
                    onClick={() => consentMutation.mutate()}
                    className="rounded-lg bg-[#0f4c5c] px-4 py-2 text-xs font-medium text-white hover:bg-[#0c3c49] disabled:opacity-60"
                  >
                    {consentMutation.isPending ? "Recording..." : "Confirm & Save"}
                  </button>
                  <button
                    type="button"
                    disabled={consentMutation.isPending}
                    onClick={() => setConfirmingConsent(false)}
                    className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-xs font-medium text-slate-700 hover:bg-slate-50"
                  >
                    Cancel
                  </button>
                </div>
              </div>
            ) : (
              <button
                type="button"
                disabled={consentMutation.isPending || !hasConsentChanges}
                onClick={() => setConfirmingConsent(true)}
                className="rounded-lg bg-[#0f4c5c] px-4 py-2 text-sm font-medium text-white hover:bg-[#0c3c49] disabled:cursor-not-allowed disabled:opacity-60"
              >
                Save Consent Preferences
              </button>
            )}

            <div className="space-y-3">
              <h3 className="text-sm font-semibold text-slate-900">Consent History</h3>
              {consentsQuery.data.history.length === 0 ? (
                <StatePanel
                  variant="empty"
                  title="No Consent History Recorded"
                  description="Consent acknowledgments and reminder preference changes will appear here."
                />
              ) : (
                <div className="overflow-x-auto rounded-lg border border-slate-200">
                  <table className="min-w-full divide-y divide-slate-200 text-left text-sm">
                    <thead className="bg-slate-50 text-xs font-semibold uppercase tracking-wide text-slate-600">
                      <tr>
                        <th scope="col" className="px-4 py-3">
                          Consent Type
                        </th>
                        <th scope="col" className="px-4 py-3">
                          Status
                        </th>
                        <th scope="col" className="px-4 py-3">
                          Policy Version
                        </th>
                        <th scope="col" className="px-4 py-3">
                          Recorded Date
                        </th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-200 bg-white">
                      {consentsQuery.data.history.map((item) => (
                        <tr key={item.consent_id}>
                          <td className="px-4 py-3 font-medium text-slate-900">
                            <ConsentLabel consentType={item.consent_type} />
                          </td>
                          <td className="px-4 py-3">
                            <StatusBadge tone={item.is_granted ? "success" : "neutral"}>
                              {item.is_granted ? "Granted" : "Withdrawn"}
                            </StatusBadge>
                          </td>
                          <td className="px-4 py-3 text-slate-700">v{item.policy_version}</td>
                          <td className="px-4 py-3 text-slate-600">
                            {formatDateTime(item.recorded_at)}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </div>
          </div>
        )}
      </SurfaceCard>
    </div>
  );
}
