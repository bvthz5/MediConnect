import { zodResolver } from "@hookform/resolvers/zod";
import { useMsal } from "@azure/msal-react";
import { StatePanel, StatusBadge } from "@mediconnect/ui";
import { patientProfileFormSchema, type PatientProfileFormValues } from "@mediconnect/validation";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useState } from "react";
import { useForm } from "react-hook-form";
import { Avatar, Button } from "../../components/ui/Primitives";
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

const INPUT_CLASS =
  "mt-1.5 block min-h-[44px] w-full rounded-xl border border-[#D4DFE5] bg-white px-3.5 py-2.5 text-sm text-[#12304A] shadow-2xs transition focus:border-[#087F75] focus:outline-none focus:ring-2 focus:ring-[#087F75]/20";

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
      void queryClient.invalidateQueries({ queryKey: ["patient-dashboard"] });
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
        message: "Your communication preferences have been saved.",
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

  const fullName = profileQuery.data
    ? `${profileQuery.data.first_name} ${profileQuery.data.last_name}`.trim()
    : "Patient";

  return (
    <div className="space-y-6">
      {/* Personal Information */}
      <section className="rounded-2xl border border-[#E2E8EB] bg-white p-6 shadow-2xs sm:p-7">
        <div className="flex flex-wrap items-center justify-between gap-4 border-b border-[#E2E8EB] pb-5">
          <div className="flex items-center gap-3.5">
            {profileQuery.data && <Avatar name={fullName} size="md" />}
            <div>
              <h1 className="text-xl font-bold tracking-tight text-[#12304A]">Patient Profile</h1>
              <p className="mt-0.5 text-sm text-[#526575]">
                Review and update your personal and contact information.
              </p>
            </div>
          </div>
          {profileQuery.data && (
            <StatusBadge tone={profileQuery.data.is_active ? "success" : "warning"}>
              {profileQuery.data.is_active ? "Active" : "Inactive"}
            </StatusBadge>
          )}
        </div>

        <div className="mt-6">
          {profileQuery.isPending && (
            <div className="space-y-3" aria-busy="true" aria-label="Loading patient profile">
              <div className="h-4 w-1/3 animate-pulse rounded bg-slate-200" />
              <div className="grid gap-4 sm:grid-cols-2">
                <div className="h-11 animate-pulse rounded-xl bg-slate-100" />
                <div className="h-11 animate-pulse rounded-xl bg-slate-100" />
                <div className="h-11 animate-pulse rounded-xl bg-slate-100" />
                <div className="h-11 animate-pulse rounded-xl bg-slate-100" />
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
              <dl className="grid gap-4 rounded-xl border border-[#E2E8EB] bg-[#F5F8FA] p-4 text-sm sm:grid-cols-2">
                <div>
                  <dt className="text-xs font-medium text-[#5F7180]">Account Status</dt>
                  <dd className="mt-1 font-semibold text-[#12304A]">
                    {profileQuery.data.is_active ? "Active" : "Inactive"}
                  </dd>
                </div>
                <div>
                  <dt className="text-xs font-medium text-[#5F7180]">Profile Created</dt>
                  <dd className="mt-1 font-semibold text-[#12304A]">
                    {formatDateTime(profileQuery.data.created_at)}
                  </dd>
                </div>
              </dl>

              <div className="grid gap-4 sm:grid-cols-2">
                <div>
                  <label htmlFor="first_name" className="block text-sm font-medium text-[#12304A]">
                    First name
                  </label>
                  <input
                    id="first_name"
                    type="text"
                    {...register("first_name")}
                    aria-invalid={Boolean(errors.first_name)}
                    className={INPUT_CLASS}
                  />
                  {errors.first_name && (
                    <p role="alert" className="mt-1 text-xs font-medium text-[#C43C45]">
                      {errors.first_name.message}
                    </p>
                  )}
                </div>

                <div>
                  <label htmlFor="last_name" className="block text-sm font-medium text-[#12304A]">
                    Last name
                  </label>
                  <input
                    id="last_name"
                    type="text"
                    {...register("last_name")}
                    aria-invalid={Boolean(errors.last_name)}
                    className={INPUT_CLASS}
                  />
                  {errors.last_name && (
                    <p role="alert" className="mt-1 text-xs font-medium text-[#C43C45]">
                      {errors.last_name.message}
                    </p>
                  )}
                </div>

                <div>
                  <label
                    htmlFor="date_of_birth"
                    className="block text-sm font-medium text-[#12304A]"
                  >
                    Date of birth
                  </label>
                  <input
                    id="date_of_birth"
                    type="date"
                    {...register("date_of_birth")}
                    aria-invalid={Boolean(errors.date_of_birth)}
                    className={INPUT_CLASS}
                  />
                  {errors.date_of_birth && (
                    <p role="alert" className="mt-1 text-xs font-medium text-[#C43C45]">
                      {errors.date_of_birth.message}
                    </p>
                  )}
                </div>

                <div>
                  <label htmlFor="phone" className="block text-sm font-medium text-[#12304A]">
                    Phone number
                  </label>
                  <input
                    id="phone"
                    type="tel"
                    placeholder="+91 98765 43210"
                    {...register("phone")}
                    aria-invalid={Boolean(errors.phone)}
                    className={INPUT_CLASS}
                  />
                  {errors.phone && (
                    <p role="alert" className="mt-1 text-xs font-medium text-[#C43C45]">
                      {errors.phone.message}
                    </p>
                  )}
                </div>
              </div>

              {profileFeedback && (
                <StatePanel
                  variant={profileFeedback.type}
                  title={
                    profileFeedback.type === "success" ? "Profile Saved" : "Profile Update Failed"
                  }
                  description={profileFeedback.message}
                />
              )}

              <div className="flex items-center gap-3 pt-1">
                <Button
                  type="submit"
                  loading={profileMutation.isPending}
                  disabled={!isDirty}
                >
                  {profileMutation.isPending ? "Saving Profile..." : "Save Profile"}
                </Button>
              </div>
            </form>
          )}
        </div>
      </section>

      {/* Communication Preferences & Consents */}
      <section className="rounded-2xl border border-[#E2E8EB] bg-white p-6 shadow-2xs sm:p-7">
        <div className="border-b border-[#E2E8EB] pb-5">
          <h2 className="text-lg font-bold tracking-tight text-[#12304A]">
            Communication Preferences &amp; Consents
          </h2>
          <p className="mt-0.5 text-sm text-[#526575]">
            Choose how you would like to receive appointment reminders and view your saved privacy
            acknowledgements.
          </p>
        </div>

        <div className="mt-6">
          {consentsQuery.isPending && (
            <div className="space-y-3" aria-busy="true" aria-label="Loading consent preferences">
              <div className="h-12 animate-pulse rounded-xl bg-slate-100" />
              <div className="h-12 animate-pulse rounded-xl bg-slate-100" />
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
                <div className="rounded-xl border border-[#E2E8EB] bg-[#F5F8FA] p-4">
                  <p className="text-xs font-medium text-[#5F7180]">Privacy Policy (v1.0)</p>
                  <div className="mt-2">
                    <StatusBadge
                      tone={
                        consentsQuery.data.current_preferences.PrivacyNotice ? "success" : "neutral"
                      }
                    >
                      {consentsQuery.data.current_preferences.PrivacyNotice
                        ? "Acknowledged"
                        : "Pending"}
                    </StatusBadge>
                  </div>
                </div>
                <div className="rounded-xl border border-[#E2E8EB] bg-[#F5F8FA] p-4">
                  <p className="text-xs font-medium text-[#5F7180]">SMS Reminders</p>
                  <div className="mt-2">
                    <StatusBadge tone={savedSms ? "success" : "neutral"}>
                      {savedSms ? "Granted" : "Not Granted"}
                    </StatusBadge>
                  </div>
                </div>
                <div className="rounded-xl border border-[#E2E8EB] bg-[#F5F8FA] p-4">
                  <p className="text-xs font-medium text-[#5F7180]">Email Reminders</p>
                  <div className="mt-2">
                    <StatusBadge tone={savedEmail ? "success" : "neutral"}>
                      {savedEmail ? "Granted" : "Not Granted"}
                    </StatusBadge>
                  </div>
                </div>
              </div>

              <fieldset className="space-y-3.5 rounded-xl border border-[#E2E8EB] p-4 sm:p-5">
                <legend className="px-1 text-sm font-semibold text-[#12304A]">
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
                    className="mt-1 h-4 w-4 rounded border-[#D4DFE5] text-[#087F75] focus:ring-[#087F75]"
                  />
                  <span>
                    <span className="font-medium text-[#12304A]">SMS appointment reminders</span>
                    <span className="block text-xs text-[#526575]">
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
                    className="mt-1 h-4 w-4 rounded border-[#D4DFE5] text-[#087F75] focus:ring-[#087F75]"
                  />
                  <span>
                    <span className="font-medium text-[#12304A]">Email appointment reminders</span>
                    <span className="block text-xs text-[#526575]">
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
                  className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-[#A86413]/30 bg-amber-50 p-4 text-sm text-amber-950"
                >
                  <p>
                    Confirm saving your updated reminder preferences? Previous choices remain in
                    your history.
                  </p>
                  <div className="flex items-center gap-2">
                    <Button
                      loading={consentMutation.isPending}
                      onClick={() => consentMutation.mutate()}
                      className="min-h-[38px] px-4 py-1.5 text-xs"
                    >
                      {consentMutation.isPending ? "Recording..." : "Confirm & Save"}
                    </Button>
                    <Button
                      variant="secondary"
                      disabled={consentMutation.isPending}
                      onClick={() => setConfirmingConsent(false)}
                      className="min-h-[38px] px-3 py-1.5 text-xs"
                    >
                      Cancel
                    </Button>
                  </div>
                </div>
              ) : (
                <Button
                  disabled={consentMutation.isPending || !hasConsentChanges}
                  onClick={() => setConfirmingConsent(true)}
                >
                  Save Consent Preferences
                </Button>
              )}

              <div className="space-y-3 pt-2">
                <h3 className="text-sm font-semibold text-[#12304A]">Consent History</h3>
                {consentsQuery.data.history.length === 0 ? (
                  <StatePanel
                    variant="empty"
                    title="No Consent History Recorded"
                    description="Your privacy acknowledgements and reminder preference changes will appear here."
                  />
                ) : (
                  <div className="overflow-x-auto rounded-xl border border-[#E2E8EB]">
                    <table className="min-w-full divide-y divide-[#E2E8EB] text-left text-sm">
                      <thead className="bg-[#F5F8FA] text-xs font-semibold uppercase tracking-wide text-[#526575]">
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
                      <tbody className="divide-y divide-[#E2E8EB] bg-white">
                        {consentsQuery.data.history.map((item) => (
                          <tr key={item.consent_id}>
                            <td className="px-4 py-3 font-medium text-[#12304A]">
                              <ConsentLabel consentType={item.consent_type} />
                            </td>
                            <td className="px-4 py-3">
                              <StatusBadge tone={item.is_granted ? "success" : "neutral"}>
                                {item.is_granted ? "Granted" : "Withdrawn"}
                              </StatusBadge>
                            </td>
                            <td className="px-4 py-3 text-[#526575]">v{item.policy_version}</td>
                            <td className="px-4 py-3 text-[#526575]">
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
        </div>
      </section>
    </div>
  );
}
