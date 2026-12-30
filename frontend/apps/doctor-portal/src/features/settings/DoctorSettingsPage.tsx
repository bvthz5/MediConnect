import type {
  CredentialDocumentCategory,
  DoctorPreferenceUpdateRequest,
} from "@mediconnect/shared-types";
import { StatePanel, StatusBadge, useTenantContext } from "@mediconnect/ui";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useState, type FormEvent } from "react";
import { useNavigate } from "react-router-dom";
import { useDoctorAuth } from "../../auth/useDoctorAuth";
import { doctorApiClient } from "../../lib/api";

type SettingsTab = "general" | "security" | "credentials" | "support";

const DEFAULT_PREFERENCES: DoctorPreferenceUpdateRequest = {
  notify_appointments: true,
  notify_investigations: true,
  notify_leave_decisions: true,
  notify_credentials: true,
  compact_schedule_view: false,
  preferred_language: "en",
  date_format: "DD/MM/YYYY",
  time_format: "12h",
  theme_preference: "light",
};

const FAQ_ITEMS = [
  {
    q: "How do I update my verified medical registration number?",
    a: "Verified medical registration numbers and hospital-approved credentials are protected from self-service modification. Contact your Hospital Administrator to request an audited credential update.",
  },
  {
    q: "How do I amend an issued electronic prescription?",
    a: "Issued prescriptions are immutable clinical records. Open the prescription in Electronic Prescriptions and choose Amend Prescription to issue a superseding record.",
  },
  {
    q: "What happens when I report emergency unavailability?",
    a: "Reporting emergency unavailability immediately protects your open slots and notifies hospital operations regarding any booked appointments.",
  },
  {
    q: "How do I reset or regenerate MFA recovery codes?",
    a: "Use the MFA Settings card under Security to verify your authenticator status or regenerate single-use recovery codes.",
  },
];

export function DoctorSettingsPage() {
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const { signOut } = useDoctorAuth();
  const { selectedHospitalId } = useTenantContext();
  const [activeTab, setActiveTab] = useState<SettingsTab>("general");
  const [prefs, setPrefs] = useState<DoctorPreferenceUpdateRequest>(DEFAULT_PREFERENCES);
  const [prefsSaved, setPrefsSaved] = useState(false);
  const [prefsError, setPrefsError] = useState<string | null>(null);
  const [recoveryCodes, setRecoveryCodes] = useState<string[] | null>(null);
  const [credCategory, setCredCategory] = useState<CredentialDocumentCategory>("Qualification");
  const [credTitle, setCredTitle] = useState("");
  const [credFile, setCredFile] = useState<File | null>(null);
  const [credError, setCredError] = useState<string | null>(null);

  const preferencesQuery = useQuery({
    queryKey: ["doctor-preferences", selectedHospitalId],
    queryFn: () =>
      typeof doctorApiClient.getDoctorPreferences === "function"
        ? doctorApiClient.getDoctorPreferences()
        : Promise.resolve({
            hospital_id: selectedHospitalId ?? 0,
            ...DEFAULT_PREFERENCES,
            updated_at: null,
          }),
    enabled: selectedHospitalId !== null,
    retry: false,
  });

  useEffect(() => {
    if (preferencesQuery.data) {
      setPrefs({
        notify_appointments: preferencesQuery.data.notify_appointments,
        notify_investigations: preferencesQuery.data.notify_investigations,
        notify_leave_decisions: preferencesQuery.data.notify_leave_decisions,
        notify_credentials: preferencesQuery.data.notify_credentials,
        compact_schedule_view: preferencesQuery.data.compact_schedule_view,
        preferred_language: preferencesQuery.data.preferred_language,
        date_format: preferencesQuery.data.date_format,
        time_format: preferencesQuery.data.time_format,
        theme_preference: preferencesQuery.data.theme_preference,
      });
    }
  }, [preferencesQuery.data]);

  const loginActivityQuery = useQuery({
    queryKey: ["doctor-login-activity", selectedHospitalId],
    queryFn: () =>
      typeof doctorApiClient.getDoctorLoginActivity === "function"
        ? doctorApiClient.getDoctorLoginActivity(15)
        : Promise.resolve({ items: [], total: 0 }),
    enabled: selectedHospitalId !== null && activeTab === "security",
    retry: false,
  });

  const savePrefsMutation = useMutation({
    mutationFn: (next: DoctorPreferenceUpdateRequest) =>
      doctorApiClient.updateDoctorPreferences(next),
    onSuccess: (updated) => {
      queryClient.setQueryData(["doctor-preferences", selectedHospitalId], updated);
      setPrefsError(null);
      setPrefsSaved(true);
      window.setTimeout(() => setPrefsSaved(false), 2000);
    },
    onError: (err) => {
      setPrefsError(err instanceof Error ? err.message : "Unable to save preferences.");
    },
  });

  const principalQuery = useQuery({
    queryKey: ["doctor-settings-principal"],
    queryFn: () => doctorApiClient.getCurrentPrincipal(),
    retry: false,
  });

  const mfaQuery = useQuery({
    queryKey: ["doctor-settings-mfa"],
    queryFn: () => doctorApiClient.getDoctorMfaStatus(),
    retry: false,
  });

  const profileQuery = useQuery({
    queryKey: ["doctor-settings-profile", selectedHospitalId],
    queryFn: () => doctorApiClient.getDoctorProfile(),
    enabled: selectedHospitalId !== null,
    retry: false,
  });

  const credentialsQuery = useQuery({
    queryKey: ["doctor-credential-documents", selectedHospitalId],
    queryFn: () => doctorApiClient.listDoctorCredentialDocuments(),
    enabled: selectedHospitalId !== null,
    retry: false,
  });

  const uploadCredentialMutation = useMutation({
    mutationFn: () => {
      if (!credFile) throw new Error("Select a PDF or image credential file.");
      return doctorApiClient.uploadDoctorCredentialDocument({
        document_category: credCategory,
        title: credTitle.trim(),
        file: credFile,
      });
    },
    onSuccess: async () => {
      setCredError(null);
      setCredTitle("");
      setCredFile(null);
      await queryClient.invalidateQueries({
        queryKey: ["doctor-credential-documents", selectedHospitalId],
      });
    },
    onError: (err) => {
      setCredError(err instanceof Error ? err.message : "Unable to upload credential document.");
    },
  });

  const deleteCredentialMutation = useMutation({
    mutationFn: (credentialDocumentId: number) =>
      doctorApiClient.deleteDoctorCredentialDocument(credentialDocumentId),
    onSuccess: async () => {
      setCredError(null);
      await queryClient.invalidateQueries({
        queryKey: ["doctor-credential-documents", selectedHospitalId],
      });
    },
    onError: (err) => {
      setCredError(err instanceof Error ? err.message : "Unable to remove credential document.");
    },
  });

  const handleUploadCredential = (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    if (credTitle.trim().length < 2 || !credFile) {
      setCredError("Provide a document title and select a PDF/PNG/JPEG/WebP file.");
      return;
    }
    uploadCredentialMutation.mutate();
  };

  const handleDownloadCredential = async (credentialDocumentId: number, filename: string) => {
    try {
      const blob = await doctorApiClient.downloadDoctorCredentialDocument(credentialDocumentId);
      const url = URL.createObjectURL(blob);
      const link = document.createElement("a");
      link.href = url;
      link.download = filename;
      document.body.appendChild(link);
      link.click();
      link.remove();
      URL.revokeObjectURL(url);
    } catch (err) {
      setCredError(err instanceof Error ? err.message : "Unable to download document.");
    }
  };

  const regenerateCodesMutation = useMutation({
    mutationFn: () => doctorApiClient.regenerateDoctorMfaRecoveryCodes(),
    onSuccess: (res) => {
      setRecoveryCodes(res.recovery_codes);
    },
  });

  const updatePref = <K extends keyof DoctorPreferenceUpdateRequest>(
    key: K,
    value: DoctorPreferenceUpdateRequest[K],
  ) => {
    const next: DoctorPreferenceUpdateRequest = { ...prefs, [key]: value };
    setPrefs(next);
    if (typeof doctorApiClient.updateDoctorPreferences === "function") {
      savePrefsMutation.mutate(next);
    } else {
      setPrefsSaved(true);
      window.setTimeout(() => setPrefsSaved(false), 2000);
    }
  };

  return (
    <div className="space-y-6">
      <section className="rounded-xl border border-[#E5EAF0] bg-white p-5 shadow-xs">
        <h1 className="text-lg font-bold text-[#14243A]">Settings, Security &amp; Support</h1>
        <p className="mt-0.5 text-xs text-[#66758A]">
          Manage workspace preferences, active session security, MFA, protected credentials, and
          clinical support resources.
        </p>

        <div
          role="tablist"
          aria-label="Doctor settings sections"
          className="mt-4 flex flex-wrap gap-2 border-t border-[#E5EAF0] pt-4"
        >
          {(
            [
              ["general", "General & Affiliations"],
              ["security", "Security & MFA"],
              ["credentials", "Qualifications & Credentials"],
              ["support", "Help & Support"],
            ] as const
          ).map(([id, label]) => (
            <button
              key={id}
              type="button"
              role="tab"
              aria-selected={activeTab === id}
              onClick={() => setActiveTab(id)}
              className={`rounded-lg px-3.5 py-2 text-xs font-semibold transition-colors ${
                activeTab === id
                  ? "bg-[#0B6F70] text-white"
                  : "border border-[#E5EAF0] bg-[#F8FAFC] text-[#475569] hover:text-[#14243A]"
              }`}
            >
              {label}
            </button>
          ))}
        </div>
      </section>

      {activeTab === "general" && (
        <div className="grid gap-6 lg:grid-cols-2">
          <section className="rounded-xl border border-[#E5EAF0] bg-white p-6 shadow-xs space-y-4">
            <div className="flex items-center justify-between">
              <h2 className="text-base font-semibold text-[#14243A]">
                Personal &amp; Notification Preferences
              </h2>
              {prefsSaved && <StatusBadge tone="success">Saved</StatusBadge>}
            </div>
            {prefsError && (
              <p role="alert" className="text-xs font-medium text-rose-700">
                {prefsError}
              </p>
            )}
            <div className="space-y-3 text-xs">
              <label className="flex items-center justify-between gap-3 rounded-lg border border-[#E5EAF0] bg-[#F8FAFC] p-3">
                <span className="font-medium text-[#14243A]">
                  Appointment booking &amp; cancellation alerts
                </span>
                <input
                  type="checkbox"
                  checked={prefs.notify_appointments}
                  onChange={(e) => updatePref("notify_appointments", e.target.checked)}
                  className="h-4 w-4 accent-[#0B6F70]"
                />
              </label>
              <label className="flex items-center justify-between gap-3 rounded-lg border border-[#E5EAF0] bg-[#F8FAFC] p-3">
                <span className="font-medium text-[#14243A]">
                  Investigation result availability alerts
                </span>
                <input
                  type="checkbox"
                  checked={prefs.notify_investigations}
                  onChange={(e) => updatePref("notify_investigations", e.target.checked)}
                  className="h-4 w-4 accent-[#0B6F70]"
                />
              </label>
              <label className="flex items-center justify-between gap-3 rounded-lg border border-[#E5EAF0] bg-[#F8FAFC] p-3">
                <span className="font-medium text-[#14243A]">
                  Hospital leave &amp; availability decision alerts
                </span>
                <input
                  type="checkbox"
                  checked={prefs.notify_leave_decisions}
                  onChange={(e) => updatePref("notify_leave_decisions", e.target.checked)}
                  className="h-4 w-4 accent-[#0B6F70]"
                />
              </label>
              <label className="flex items-center justify-between gap-3 rounded-lg border border-[#E5EAF0] bg-[#F8FAFC] p-3">
                <span className="font-medium text-[#14243A]">
                  Credential verification decision alerts
                </span>
                <input
                  type="checkbox"
                  checked={prefs.notify_credentials}
                  onChange={(e) => updatePref("notify_credentials", e.target.checked)}
                  className="h-4 w-4 accent-[#0B6F70]"
                />
              </label>
              <label className="flex items-center justify-between gap-3 rounded-lg border border-[#E5EAF0] bg-[#F8FAFC] p-3">
                <span className="font-medium text-[#14243A]">Compact daily schedule layout</span>
                <input
                  type="checkbox"
                  checked={prefs.compact_schedule_view}
                  onChange={(e) => updatePref("compact_schedule_view", e.target.checked)}
                  className="h-4 w-4 accent-[#0B6F70]"
                />
              </label>
              <div className="grid gap-3 pt-2 sm:grid-cols-2">
                <label className="block">
                  <span className="font-medium text-[#14243A]">Language</span>
                  <select
                    value={prefs.preferred_language}
                    onChange={(e) => updatePref("preferred_language", e.target.value)}
                    className="mt-1 w-full rounded-lg border border-[#CBD5E1] bg-white px-2.5 py-1.5"
                  >
                    <option value="en">English (US)</option>
                    <option value="en-GB">English (UK)</option>
                    <option value="en-IN">English (India)</option>
                  </select>
                </label>
                <label className="block">
                  <span className="font-medium text-[#14243A]">Date Format</span>
                  <select
                    value={prefs.date_format}
                    onChange={(e) => updatePref("date_format", e.target.value)}
                    className="mt-1 w-full rounded-lg border border-[#CBD5E1] bg-white px-2.5 py-1.5"
                  >
                    <option value="DD/MM/YYYY">DD/MM/YYYY</option>
                    <option value="MM/DD/YYYY">MM/DD/YYYY</option>
                    <option value="YYYY-MM-DD">YYYY-MM-DD</option>
                  </select>
                </label>
                <label className="block">
                  <span className="font-medium text-[#14243A]">Time Format</span>
                  <select
                    value={prefs.time_format}
                    onChange={(e) =>
                      updatePref("time_format", e.target.value as "12h" | "24h")
                    }
                    className="mt-1 w-full rounded-lg border border-[#CBD5E1] bg-white px-2.5 py-1.5"
                  >
                    <option value="12h">12-hour (AM/PM)</option>
                    <option value="24h">24-hour (Clinical)</option>
                  </select>
                </label>
                <label className="block">
                  <span className="font-medium text-[#14243A]">Theme Preference</span>
                  <select
                    value={prefs.theme_preference}
                    onChange={(e) =>
                      updatePref(
                        "theme_preference",
                        e.target.value as "light" | "dark" | "system",
                      )
                    }
                    className="mt-1 w-full rounded-lg border border-[#CBD5E1] bg-white px-2.5 py-1.5"
                  >
                    <option value="light">Light (Default Clinical)</option>
                    <option value="system">System Preference</option>
                    <option value="dark">Dark (Stored Preference)</option>
                  </select>
                </label>
              </div>
            </div>
          </section>

          <section className="rounded-xl border border-[#E5EAF0] bg-white p-6 shadow-xs space-y-4">
            <h2 className="text-base font-semibold text-[#14243A]">Hospital Affiliations</h2>
            {principalQuery.isPending ? (
              <p className="text-xs text-[#66758A]">Loading hospital affiliations...</p>
            ) : principalQuery.isError ? (
              <StatePanel
                variant="error"
                title="Unable to Load Affiliations"
                description="Could not retrieve your authorized hospital memberships."
              />
            ) : (principalQuery.data?.hospital_memberships?.length ?? 0) === 0 ? (
              <StatePanel
                variant="empty"
                title="No Hospital Affiliations"
                description="No active hospital memberships are linked to your account."
              />
            ) : (
              <ul className="space-y-2">
                {principalQuery.data!.hospital_memberships!.map((m) => (
                  <li
                    key={m.hospital_id}
                    className="flex items-center justify-between rounded-lg border border-[#E5EAF0] bg-[#F8FAFC] px-3.5 py-2.5 text-xs"
                  >
                    <div>
                      <p className="font-semibold text-[#14243A]">{m.hospital_name}</p>
                      <p className="text-[#66758A]">Hospital ID #{m.hospital_id}</p>
                    </div>
                    <StatusBadge tone={m.hospital_id === selectedHospitalId ? "success" : "neutral"}>
                      {m.hospital_id === selectedHospitalId ? "Active Workspace" : "Affiliated"}
                    </StatusBadge>
                  </li>
                ))}
              </ul>
            )}
          </section>
        </div>
      )}

      {activeTab === "security" && (
        <div className="grid gap-6 lg:grid-cols-2">
          <section className="rounded-xl border border-[#E5EAF0] bg-white p-6 shadow-xs space-y-4">
            <div className="flex items-center justify-between">
              <h2 className="text-base font-semibold text-[#14243A]">
                Active Session &amp; Device Assurance
              </h2>
              <StatusBadge tone={principalQuery.data?.mfa_verified ? "success" : "warning"}>
                {principalQuery.data?.mfa_verified ? "MFA Verified" : "Check MFA"}
              </StatusBadge>
            </div>
            <dl className="grid gap-2.5 text-xs sm:grid-cols-2">
              <div className="rounded-lg bg-[#F8FAFC] p-3">
                <dt className="text-[#66758A]">Auth Provider</dt>
                <dd className="mt-1 font-semibold text-[#14243A]">
                  {principalQuery.data?.auth_method ?? "Unavailable"}
                </dd>
              </div>
              <div className="rounded-lg bg-[#F8FAFC] p-3">
                <dt className="text-[#66758A]">Subject Reference</dt>
                <dd className="mt-1 truncate font-mono text-[11px] text-[#14243A]">
                  {principalQuery.data?.subject_id ?? "Unavailable"}
                </dd>
              </div>
            </dl>
            <p className="text-xs text-[#66758A]">
              Active session is bound to your current browser token. Multi-device session revocation
              is managed by your identity provider.
            </p>
            <div className="flex flex-wrap gap-2.5 pt-1">
              {principalQuery.data?.auth_method === "local_password" ? (
                <button
                  type="button"
                  onClick={() => navigate("/auth/change-password")}
                  className="rounded-lg border border-[#CBD5E1] bg-white px-3.5 py-2 text-xs font-semibold text-[#14243A] hover:bg-slate-50"
                >
                  Password Management
                </button>
              ) : (
                <span className="inline-flex items-center rounded-lg border border-[#E5EAF0] bg-[#F8FAFC] px-3 py-2 text-xs text-[#526575]">
                  Password is managed by your organization&apos;s identity provider (
                  {principalQuery.data?.auth_method === "entra"
                    ? "Microsoft Entra ID"
                    : principalQuery.data?.auth_method === "google_oauth"
                      ? "Google"
                      : "External SSO"}
                  ).
                </span>
              )}
              <button
                type="button"
                onClick={() => void signOut()}
                className="rounded-lg border border-rose-300 bg-rose-50 px-3.5 py-2 text-xs font-semibold text-rose-800 hover:bg-rose-100"
              >
                Sign Out Current Session
              </button>
            </div>

            <div className="border-t border-[#E5EAF0] pt-4 space-y-2">
              <h3 className="text-xs font-semibold uppercase tracking-wide text-[#66758A]">
                Recent Login &amp; Security Activity
              </h3>
              {loginActivityQuery.isPending ? (
                <p className="text-xs text-[#66758A]">Loading audit activity...</p>
              ) : (loginActivityQuery.data?.items.length ?? 0) === 0 ? (
                <p className="text-xs text-[#66758A]">
                  No recent authentication audit events recorded for this account.
                </p>
              ) : (
                <ul className="space-y-1.5 max-h-48 overflow-y-auto text-xs">
                  {loginActivityQuery.data!.items.map((ev) => (
                    <li
                      key={ev.audit_event_id}
                      className="rounded-lg border border-[#E5EAF0] bg-[#F8FAFC] px-3 py-2"
                    >
                      <div className="flex items-center justify-between gap-2">
                        <span className="font-semibold text-[#14243A]">{ev.event_type}</span>
                        <span className="text-[10px] text-[#66758A]">
                          {new Date(ev.occurred_at).toLocaleString()}
                        </span>
                      </div>
                      <p className="mt-0.5 text-[11px] text-[#475569]">{ev.event_summary}</p>
                    </li>
                  ))}
                </ul>
              )}
            </div>
          </section>

          <section className="rounded-xl border border-[#E5EAF0] bg-white p-6 shadow-xs space-y-4">
            <h2 className="text-base font-semibold text-[#14243A]">
              Multi-Factor Authentication (MFA)
            </h2>
            {mfaQuery.isPending ? (
              <p className="text-xs text-[#66758A]">Loading MFA status...</p>
            ) : mfaQuery.isError ? (
              <StatePanel
                variant="error"
                title="Unable to Load MFA Status"
                description="Could not retrieve your MFA enrollment details."
              />
            ) : (
              <div className="space-y-3 text-xs">
                <div className="flex items-center justify-between rounded-lg bg-[#F8FAFC] p-3">
                  <span className="font-medium text-[#14243A]">Authenticator Enrollment</span>
                  <StatusBadge tone={mfaQuery.data?.totp_enrolled ? "success" : "warning"}>
                    {mfaQuery.data?.totp_enrolled ? "Enrolled" : "Not Enrolled"}
                  </StatusBadge>
                </div>
                <div className="flex flex-wrap gap-2.5">
                  <button
                    type="button"
                    onClick={() => navigate("/auth/mfa")}
                    className="rounded-lg bg-[#0B6F70] px-3.5 py-2 text-xs font-semibold text-white hover:bg-[#075557]"
                  >
                    Manage MFA Settings
                  </button>
                  {mfaQuery.data?.totp_enrolled && (
                    <button
                      type="button"
                      disabled={regenerateCodesMutation.isPending}
                      onClick={() => regenerateCodesMutation.mutate()}
                      className="rounded-lg border border-[#CBD5E1] bg-white px-3.5 py-2 text-xs font-semibold text-[#14243A] hover:bg-slate-50"
                    >
                      {regenerateCodesMutation.isPending
                        ? "Regenerating..."
                        : "Regenerate Recovery Codes"}
                    </button>
                  )}
                </div>
                {recoveryCodes && (
                  <div className="rounded-lg border border-amber-200 bg-amber-50 p-3">
                    <p className="font-semibold text-amber-900">
                      New Recovery Codes (store securely):
                    </p>
                    <p className="mt-1 font-mono text-[11px] text-amber-950">
                      {recoveryCodes.join(" · ")}
                    </p>
                  </div>
                )}
              </div>
            )}
          </section>
        </div>
      )}

      {activeTab === "credentials" && (
        <section className="rounded-xl border border-[#E5EAF0] bg-white p-6 shadow-xs space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <h2 className="text-base font-semibold text-[#14243A]">
                Protected Medical Credentials &amp; Qualifications
              </h2>
              <p className="mt-0.5 text-xs text-[#66758A]">
                Verified registration numbers and hospital-approved credentials are protected from
                self-service tampering.
              </p>
            </div>
            <StatusBadge tone="success">Credential Protected</StatusBadge>
          </div>

          {selectedHospitalId === null ? (
            <StatePanel
              variant="empty"
              title="No Active Hospital Selected"
              description="Select a hospital in the header to view your hospital-scoped credentials."
            />
          ) : profileQuery.isPending ? (
            <p className="text-xs text-[#66758A]">Loading credentials...</p>
          ) : profileQuery.isError ? (
            <StatePanel
              variant="error"
              title="Unable to Load Credentials"
              description="Could not retrieve your doctor profile credentials."
            />
          ) : profileQuery.data ? (
            <div className="space-y-4 text-xs">
              <dl className="grid gap-3 sm:grid-cols-3">
                <div className="rounded-lg bg-[#F8FAFC] p-3">
                  <dt className="text-[#66758A]">Medical Registration No.</dt>
                  <dd className="mt-1 font-semibold text-[#14243A]">
                    {profileQuery.data.professional_registration_no}
                  </dd>
                </div>
                <div className="rounded-lg bg-[#F8FAFC] p-3">
                  <dt className="text-[#66758A]">Hospital Roster Status</dt>
                  <dd className="mt-1 font-semibold text-[#16866B]">
                    {profileQuery.data.hospital_doctor_status}
                  </dd>
                </div>
                <div className="rounded-lg bg-[#F8FAFC] p-3">
                  <dt className="text-[#66758A]">Account Status</dt>
                  <dd className="mt-1 font-semibold text-[#14243A]">
                    {profileQuery.data.account_status}
                  </dd>
                </div>
              </dl>

              <div className="rounded-lg border border-[#E5EAF0] bg-[#F8FAFC] p-4">
                <p className="font-semibold text-[#14243A]">
                  Verified Specializations &amp; Departments
                </p>
                <p className="mt-1 text-[#475569]">
                  Specializations:{" "}
                  {profileQuery.data.specializations.map((s) => s.specialization_name).join(", ") ||
                    "None assigned"}
                </p>
                <p className="mt-0.5 text-[#475569]">
                  Departments:{" "}
                  {profileQuery.data.departments.map((d) => d.department_name).join(", ") ||
                    "None assigned"}
                </p>
              </div>

              <div className="rounded-xl border border-[#E5EAF0] bg-[#F8FAFC] p-4 space-y-3">
                <h3 className="text-sm font-semibold text-[#14243A]">
                  Upload Qualification &amp; Medical Registration Documents
                </h3>
                <form onSubmit={handleUploadCredential} className="grid gap-3 sm:grid-cols-4 items-end">
                  <div>
                    <label htmlFor="cred-category" className="block font-semibold text-[#14243A]">
                      Category
                    </label>
                    <select
                      id="cred-category"
                      value={credCategory}
                      onChange={(e) => setCredCategory(e.target.value as CredentialDocumentCategory)}
                      className="mt-1 w-full rounded-lg border border-[#CBD5E1] bg-white px-2.5 py-1.5"
                    >
                      <option value="Qualification">Qualification</option>
                      <option value="MedicalRegistration">Medical Registration</option>
                      <option value="BoardCertificate">Board Certificate</option>
                      <option value="Other">Other</option>
                    </select>
                  </div>
                  <div>
                    <label htmlFor="cred-title" className="block font-semibold text-[#14243A]">
                      Document Title
                    </label>
                    <input
                      id="cred-title"
                      type="text"
                      value={credTitle}
                      onChange={(e) => setCredTitle(e.target.value)}
                      placeholder="e.g., Medical License 2026"
                      className="mt-1 w-full rounded-lg border border-[#CBD5E1] bg-white px-2.5 py-1.5"
                    />
                  </div>
                  <div>
                    <label htmlFor="cred-file" className="block font-semibold text-[#14243A]">
                      File (PDF/Image)
                    </label>
                    <input
                      id="cred-file"
                      type="file"
                      accept=".pdf,image/png,image/jpeg,image/webp"
                      onChange={(e) => setCredFile(e.target.files?.[0] ?? null)}
                      className="mt-1 w-full text-[11px]"
                    />
                  </div>
                  <button
                    type="submit"
                    disabled={uploadCredentialMutation.isPending}
                    className="rounded-lg bg-[#0B6F70] px-3.5 py-2 font-semibold text-white hover:bg-[#075557] disabled:opacity-60"
                  >
                    {uploadCredentialMutation.isPending ? "Uploading..." : "Upload Document"}
                  </button>
                </form>

                {credError && (
                  <p role="alert" className="text-xs font-medium text-rose-700">
                    {credError}
                  </p>
                )}

                <div className="space-y-2 pt-2">
                  <p className="font-semibold text-[#14243A]">
                    Submitted Credential Documents ({credentialsQuery.data?.total ?? 0})
                  </p>
                  {(credentialsQuery.data?.items.length ?? 0) === 0 ? (
                    <p className="text-[#66758A]">No credential documents uploaded yet.</p>
                  ) : (
                    <ul className="space-y-2">
                      {credentialsQuery.data!.items.map((doc) => (
                        <li
                          key={doc.credential_document_id}
                          className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-[#E5EAF0] bg-white px-3 py-2"
                        >
                          <div>
                            <p className="font-semibold text-[#14243A]">
                              {doc.title} ({doc.document_category})
                            </p>
                            <p className="text-[11px] text-[#66758A]">{doc.original_file_name}</p>
                            {doc.reviewer_notes && (
                              <p
                                className={`mt-1 text-[11px] ${
                                  doc.verification_status === "Rejected"
                                    ? "font-medium text-rose-700"
                                    : "text-[#475569]"
                                }`}
                              >
                                Reviewer note: {doc.reviewer_notes}
                              </p>
                            )}
                            {doc.reviewed_at && (
                              <p className="text-[10px] text-[#66758A]">
                                Reviewed {new Date(doc.reviewed_at).toLocaleString()}
                              </p>
                            )}
                          </div>
                          <div className="flex items-center gap-2">
                            <StatusBadge
                              tone={
                                doc.verification_status === "Verified"
                                  ? "success"
                                  : doc.verification_status === "Rejected"
                                    ? "danger"
                                    : "warning"
                              }
                            >
                              {doc.verification_status}
                            </StatusBadge>
                            <button
                              type="button"
                              onClick={() =>
                                void handleDownloadCredential(
                                  doc.credential_document_id,
                                  doc.original_file_name,
                                )
                              }
                              className="rounded border border-[#CBD5E1] px-2 py-1 text-[11px] font-semibold text-[#14243A]"
                            >
                              Download
                            </button>
                            {doc.verification_status !== "Verified" && (
                              <button
                                type="button"
                                disabled={deleteCredentialMutation.isPending}
                                onClick={() =>
                                  deleteCredentialMutation.mutate(doc.credential_document_id)
                                }
                                className="rounded border border-rose-200 bg-rose-50 px-2 py-1 text-[11px] font-semibold text-rose-700"
                              >
                                Remove
                              </button>
                            )}
                          </div>
                        </li>
                      ))}
                    </ul>
                  )}
                </div>
              </div>
            </div>
          ) : null}
        </section>
      )}

      {activeTab === "support" && (
        <div className="grid gap-6 lg:grid-cols-2">
          <section className="rounded-xl border border-[#E5EAF0] bg-white p-6 shadow-xs space-y-3 text-xs">
            <h2 className="text-base font-semibold text-[#14243A]">Clinical Support Contacts</h2>
            <p className="text-[#475569]">
              For credential amendments, hospital roster updates, or urgent clinical access issues,
              reach out to your Hospital IT Administrator or MediConnect Support:
            </p>
            <div className="rounded-lg bg-[#F8FAFC] p-3.5 space-y-1">
              <p className="font-semibold text-[#14243A]">MediConnect Clinical Helpdesk</p>
              <p className="text-[#475569]">Email: support@mediconnect.health</p>
              <p className="text-[#475569]">Hours: 24/7 Priority Clinical Operations Support</p>
            </div>
          </section>

          <section className="rounded-xl border border-[#E5EAF0] bg-white p-6 shadow-xs space-y-3">
            <h2 className="text-base font-semibold text-[#14243A]">Frequently Asked Questions</h2>
            <div className="space-y-2.5 text-xs">
              {FAQ_ITEMS.map((item) => (
                <div key={item.q} className="rounded-lg border border-[#E5EAF0] bg-[#F8FAFC] p-3.5">
                  <p className="font-semibold text-[#14243A]">{item.q}</p>
                  <p className="mt-1 text-[#475569]">{item.a}</p>
                </div>
              ))}
            </div>
          </section>
        </div>
      )}
    </div>
  );
}
