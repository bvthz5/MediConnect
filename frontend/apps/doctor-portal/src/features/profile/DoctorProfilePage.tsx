import { StatePanel, StatusBadge, useTenantContext, type BadgeTone } from "@mediconnect/ui";
import type {
  DoctorSelfProfileResponse,
  DoctorSelfProfileUpdateRequest,
} from "@mediconnect/shared-types";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useId, useState, type ChangeEvent, type FormEvent } from "react";
import { Link } from "react-router-dom";
import { doctorApiClient } from "../../lib/api";
import { resolveDoctorDisplayName } from "../../utils/doctorName";

const MAX_PROFILE_SUMMARY_LENGTH = 1000;
const MAX_PHOTO_BYTES = 2 * 1024 * 1024;

interface DoctorPracticeExtras {
  qualifications: string;
  experienceYears: string;
  languagesSpoken: string;
}

function getStatusTone(status: string): BadgeTone {
  const normalized = status.trim().toLowerCase();
  if (normalized === "active") return "success";
  if (normalized === "pending" || normalized === "invited") return "warning";
  if (normalized === "suspended" || normalized === "inactive" || normalized === "revoked") {
    return "danger";
  }
  return "neutral";
}

function formatIsoDate(value: string | null): string | null {
  if (!value) return null;
  const parsed = new Date(value);
  if (Number.isNaN(parsed.getTime())) return null;
  return parsed.toLocaleDateString(undefined, {
    year: "numeric",
    month: "short",
    day: "numeric",
  });
}

function ProfileLoadingSkeleton() {
  return (
    <div
      role="status"
      aria-label="Loading doctor profile"
      className="space-y-6 animate-pulse"
    >
      <div className="rounded-xl border border-[#E5EAF0] bg-white p-6">
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div className="space-y-2.5">
            <div className="h-3 w-32 rounded bg-slate-200" />
            <div className="h-7 w-64 rounded bg-slate-200" />
            <div className="h-4 w-48 rounded bg-slate-100" />
          </div>
          <div className="flex gap-2">
            <div className="h-6 w-24 rounded-full bg-slate-200" />
            <div className="h-6 w-32 rounded-full bg-slate-100" />
          </div>
        </div>
      </div>
      <div className="grid gap-6 lg:grid-cols-2">
        <div className="h-64 rounded-xl border border-[#E5EAF0] bg-white p-6" />
        <div className="h-64 rounded-xl border border-[#E5EAF0] bg-white p-6" />
      </div>
    </div>
  );
}

interface ProfileDetailsContentProps {
  profile: DoctorSelfProfileResponse;
  selectedHospitalId: number;
}

function ProfileDetailsContent({ profile, selectedHospitalId }: ProfileDetailsContentProps) {
  const queryClient = useQueryClient();
  const summaryInputId = useId();
  const summaryHelpId = useId();

  const [isEditing, setIsEditing] = useState(false);
  const [summaryDraft, setSummaryDraft] = useState(profile.profile_summary ?? "");
  const [photoUrl, setPhotoUrl] = useState<string | null>(null);
  const [photoError, setPhotoError] = useState<string | null>(null);
  const [extras, setExtras] = useState<DoctorPracticeExtras>(() => ({
    qualifications: profile.qualifications ?? "",
    experienceYears:
      profile.experience_years !== undefined && profile.experience_years !== null
        ? String(profile.experience_years)
        : "",
    languagesSpoken: profile.languages_spoken ?? "",
  }));
  const [extrasSaved, setExtrasSaved] = useState(false);

  useEffect(() => {
    setExtras({
      qualifications: profile.qualifications ?? "",
      experienceYears:
        profile.experience_years !== undefined && profile.experience_years !== null
          ? String(profile.experience_years)
          : "",
      languagesSpoken: profile.languages_spoken ?? "",
    });
  }, [profile.qualifications, profile.experience_years, profile.languages_spoken]);

  useEffect(() => {
    if (!profile.has_profile_photo || typeof doctorApiClient.getDoctorProfilePhoto !== "function") {
      setPhotoUrl(null);
      return;
    }
    let active = true;
    let objectUrl: string | null = null;
    void doctorApiClient
      .getDoctorProfilePhoto()
      .then((blob) => {
        if (!active) return;
        objectUrl = URL.createObjectURL(blob);
        setPhotoUrl(objectUrl);
      })
      .catch(() => {
        if (active) setPhotoUrl(null);
      });
    return () => {
      active = false;
      if (objectUrl) URL.revokeObjectURL(objectUrl);
    };
  }, [profile.has_profile_photo, selectedHospitalId]);

  const uploadPhotoMutation = useMutation({
    mutationFn: (file: File) => doctorApiClient.uploadDoctorProfilePhoto(file),
    onSuccess: async (updatedProfile) => {
      queryClient.setQueryData(["doctor-profile", selectedHospitalId], updatedProfile);
      await queryClient.invalidateQueries({ queryKey: ["doctor-profile", selectedHospitalId] });
      setPhotoError(null);
    },
    onError: (err) => {
      setPhotoError(err instanceof Error ? err.message : "Unable to upload profile photo.");
    },
  });

  const deletePhotoMutation = useMutation({
    mutationFn: () => doctorApiClient.deleteDoctorProfilePhoto(),
    onSuccess: async () => {
      setPhotoUrl(null);
      setPhotoError(null);
      await queryClient.invalidateQueries({ queryKey: ["doctor-profile", selectedHospitalId] });
    },
    onError: (err) => {
      setPhotoError(err instanceof Error ? err.message : "Unable to remove profile photo.");
    },
  });

  const handlePhotoSelect = (event: ChangeEvent<HTMLInputElement>) => {
    const file = event.target.files?.[0];
    if (!file) return;
    if (!["image/png", "image/jpeg", "image/webp"].includes(file.type)) {
      setPhotoError("Select a PNG, JPEG, or WebP image for your profile photo.");
      return;
    }
    if (file.size > MAX_PHOTO_BYTES) {
      setPhotoError("Profile photo must be 2 MB or smaller.");
      return;
    }
    setPhotoError(null);
    uploadPhotoMutation.mutate(file);
  };

  const handleRemovePhoto = () => {
    setPhotoError(null);
    deletePhotoMutation.mutate();
  };

  const extrasMutation = useMutation({
    mutationFn: (payload: DoctorSelfProfileUpdateRequest) =>
      doctorApiClient.updateDoctorProfile(payload),
    onSuccess: async (updatedProfile) => {
      queryClient.setQueryData(["doctor-profile", selectedHospitalId], updatedProfile);
      await queryClient.invalidateQueries({ queryKey: ["doctor-profile", selectedHospitalId] });
      setExtrasSaved(true);
      setSaveErrorMessage(null);
      window.setTimeout(() => setExtrasSaved(false), 2500);
    },
    onError: (err) => {
      setSaveErrorMessage(
        err instanceof Error ? err.message : "Unable to save practice details.",
      );
    },
  });

  const handleSaveExtras = (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    const trimmedYears = extras.experienceYears.trim();
    const parsedYears = trimmedYears ? Number.parseInt(trimmedYears, 10) : null;
    if (trimmedYears && (Number.isNaN(parsedYears) || (parsedYears ?? -1) < 0 || (parsedYears ?? 99) > 80)) {
      setSaveErrorMessage("Experience years must be a whole number between 0 and 80.");
      return;
    }
    extrasMutation.mutate({
      qualifications: extras.qualifications.trim() || null,
      experience_years: parsedYears,
      languages_spoken: extras.languagesSpoken.trim() || null,
    });
  };
  const [validationError, setValidationError] = useState<string | null>(null);
  const [saveSuccessMessage, setSaveSuccessMessage] = useState<string | null>(null);
  const [saveErrorMessage, setSaveErrorMessage] = useState<string | null>(null);

  const updateMutation = useMutation({
    mutationFn: (payload: DoctorSelfProfileUpdateRequest) =>
      doctorApiClient.updateDoctorProfile(payload),
    onSuccess: async (updatedProfile) => {
      queryClient.setQueryData(["doctor-profile", selectedHospitalId], updatedProfile);
      await queryClient.invalidateQueries({
        queryKey: ["doctor-profile", selectedHospitalId],
      });
      setIsEditing(false);
      setSummaryDraft(updatedProfile.profile_summary ?? "");
      setValidationError(null);
      setSaveErrorMessage(null);
      setSaveSuccessMessage("Your clinical summary has been updated.");
    },
    onError: (err) => {
      setSaveSuccessMessage(null);
      setSaveErrorMessage(
        err instanceof Error ? err.message : "Unable to save profile changes. Please try again.",
      );
    },
  });

  const displayFullName = resolveDoctorDisplayName(profile.full_name);
  const joinedLabel = formatIsoDate(profile.joined_at);
  const activatedLabel = formatIsoDate(profile.activated_at);
  const trimmedDraftLength = summaryDraft.trim().length;

  const handleStartEdit = () => {
    setSummaryDraft(profile.profile_summary ?? "");
    setValidationError(null);
    setSaveErrorMessage(null);
    setSaveSuccessMessage(null);
    setIsEditing(true);
  };

  const handleCancelEdit = () => {
    if (updateMutation.isPending) return;
    setSummaryDraft(profile.profile_summary ?? "");
    setValidationError(null);
    setSaveErrorMessage(null);
    setIsEditing(false);
  };

  const handleSubmit = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (updateMutation.isPending) return;

    const normalized = summaryDraft.trim();
    if (normalized.length > MAX_PROFILE_SUMMARY_LENGTH) {
      setValidationError(
        `Clinical summary must be ${MAX_PROFILE_SUMMARY_LENGTH} characters or fewer.`,
      );
      return;
    }

    setValidationError(null);
    setSaveErrorMessage(null);
    updateMutation.mutate({
      profile_summary: normalized.length > 0 ? normalized : null,
    });
  };

  return (
    <div className="space-y-6">
      {saveSuccessMessage && (
        <StatePanel
          variant="success"
          title="Profile updated"
          description={saveSuccessMessage}
        />
      )}

      <section className="rounded-xl border border-[#E5EAF0] bg-white p-6 shadow-xs">
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div className="flex items-start gap-4">
            <div className="flex h-16 w-16 shrink-0 items-center justify-center overflow-hidden rounded-2xl border border-[#E5EAF0] bg-[#EAF7F5] text-lg font-bold text-[#0B6F70]">
              {photoUrl ? (
                <img
                  src={photoUrl}
                  alt={displayFullName}
                  className="h-full w-full object-cover"
                />
              ) : (
                <span>
                  {`${profile.first_name[0] ?? ""}${profile.last_name[0] ?? ""}`.toUpperCase() ||
                    "DR"}
                </span>
              )}
            </div>
            <div>
              <p className="text-xs font-semibold tracking-wider text-[#0B6F70] uppercase">
                Authenticated Clinician Profile
              </p>
              <h1 className="mt-1 text-2xl font-bold tracking-tight text-[#14243A]">
                {displayFullName}
              </h1>
              <p className="mt-1 text-sm text-[#66758A]">
                {profile.hospital_name}{" "}
                <span className="text-xs font-medium text-slate-400">
                  ({profile.hospital_code})
                </span>
              </p>
              <div className="mt-2 flex flex-wrap items-center gap-2 text-xs">
                <label className="cursor-pointer font-semibold text-[#0B6F70] hover:underline">
                  Upload Photo
                  <input
                    type="file"
                    accept="image/png,image/jpeg,image/webp"
                    onChange={handlePhotoSelect}
                    className="sr-only"
                  />
                </label>
                {photoUrl && (
                  <button
                    type="button"
                    onClick={handleRemovePhoto}
                    className="font-semibold text-rose-700 hover:underline"
                  >
                    Remove Photo
                  </button>
                )}
              </div>
              {photoError && <p className="mt-1 text-xs text-rose-700">{photoError}</p>}
            </div>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <StatusBadge tone={getStatusTone(profile.account_status)}>
              Account: {profile.account_status}
            </StatusBadge>
            <StatusBadge tone={profile.is_online_enabled ? "info" : "neutral"}>
              {profile.is_online_enabled ? "Telehealth Available" : "Telehealth Disabled"}
            </StatusBadge>
            {!isEditing && (
              <button
                type="button"
                onClick={handleStartEdit}
                className="rounded-lg bg-[#0B6F70] px-3.5 py-1.5 text-xs font-semibold text-white transition hover:bg-[#075557] focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#0B6F70]"
              >
                Edit Profile
              </button>
            )}
          </div>
        </div>
      </section>

      <div className="grid gap-6 lg:grid-cols-2">
        <section className="rounded-xl border border-[#E5EAF0] bg-white p-6 shadow-xs">
          <h2 className="text-base font-semibold text-[#14243A]">
            Identity &amp; Credential Details
          </h2>
          <p className="mt-1 text-xs text-[#66758A]">
            Credential and hospital assignment records are managed by your hospital administrator.
          </p>

          <dl className="mt-5 divide-y divide-slate-100 text-sm">
            <div className="grid grid-cols-3 gap-3 py-3">
              <dt className="font-medium text-[#66758A]">Full Name</dt>
              <dd className="col-span-2 font-semibold text-[#14243A]">{displayFullName}</dd>
            </div>
            <div className="grid grid-cols-3 gap-3 py-3">
              <dt className="font-medium text-[#66758A]">Email Address</dt>
              <dd className="col-span-2 break-all text-[#14243A]">
                {profile.email ?? "Not provided"}
              </dd>
            </div>
            <div className="grid grid-cols-3 gap-3 py-3">
              <dt className="font-medium text-[#66758A]">Registration No.</dt>
              <dd className="col-span-2 font-mono text-xs font-semibold text-[#14243A]">
                {profile.professional_registration_no}
              </dd>
            </div>
            <div className="grid grid-cols-3 gap-3 py-3">
              <dt className="font-medium text-[#66758A]">Hospital Name</dt>
              <dd className="col-span-2 font-medium text-[#14243A]">{profile.hospital_name}</dd>
            </div>
            <div className="grid grid-cols-3 gap-3 py-3">
              <dt className="font-medium text-[#66758A]">Telehealth Availability</dt>
              <dd className="col-span-2">
                <StatusBadge tone={profile.is_online_enabled ? "info" : "neutral"}>
                  {profile.is_online_enabled ? "Available" : "Unavailable"}
                </StatusBadge>
              </dd>
            </div>
            <div className="grid grid-cols-3 gap-3 py-3">
              <dt className="font-medium text-[#66758A]">Account Status</dt>
              <dd className="col-span-2 flex flex-wrap items-center gap-2">
                <StatusBadge tone={getStatusTone(profile.account_status)}>
                  {profile.account_status}
                </StatusBadge>
                {profile.hospital_doctor_status !== profile.account_status && (
                  <StatusBadge tone={getStatusTone(profile.hospital_doctor_status)}>
                    Roster: {profile.hospital_doctor_status}
                  </StatusBadge>
                )}
              </dd>
            </div>
            {(joinedLabel || activatedLabel) && (
              <div className="grid grid-cols-3 gap-3 py-3">
                <dt className="font-medium text-[#66758A]">Onboarding Dates</dt>
                <dd className="col-span-2 space-y-0.5 text-xs text-[#66758A]">
                  {joinedLabel && <p>Hospital joined: {joinedLabel}</p>}
                  {activatedLabel && <p>Account activated: {activatedLabel}</p>}
                </dd>
              </div>
            )}
          </dl>

          {isEditing ? (
            <form
              onSubmit={handleSubmit}
              noValidate
              className="mt-5 rounded-lg border border-[#0B6F70]/25 bg-[#F5F7F9] p-4"
            >
              <div className="flex items-center justify-between gap-2">
                <label
                  htmlFor={summaryInputId}
                  className="text-xs font-semibold tracking-wide text-[#14243A] uppercase"
                >
                  Clinical Summary
                </label>
                <span
                  id={summaryHelpId}
                  className={`text-xs font-medium ${
                    trimmedDraftLength > MAX_PROFILE_SUMMARY_LENGTH
                      ? "text-rose-700"
                      : "text-[#66758A]"
                  }`}
                >
                  {trimmedDraftLength} / {MAX_PROFILE_SUMMARY_LENGTH}
                </span>
              </div>
              <textarea
                id={summaryInputId}
                rows={4}
                value={summaryDraft}
                onChange={(event) => {
                  setSummaryDraft(event.target.value);
                  if (validationError) setValidationError(null);
                }}
                aria-describedby={summaryHelpId}
                aria-invalid={validationError !== null}
                disabled={updateMutation.isPending}
                placeholder="Describe your clinical focus, procedures, or consultation background..."
                className="mt-2 w-full rounded-lg border border-[#D4DCE6] bg-white px-3 py-2 text-sm text-[#14243A] placeholder:text-slate-400 focus:border-[#0B6F70] focus:outline-none disabled:cursor-not-allowed disabled:bg-slate-100"
              />
              {validationError && (
                <p role="alert" className="mt-2 text-xs font-medium text-rose-700">
                  {validationError}
                </p>
              )}
              {saveErrorMessage && (
                <div
                  role="alert"
                  className="mt-2 rounded-md border border-rose-200 bg-rose-50 px-3 py-2 text-xs font-medium text-rose-900"
                >
                  {saveErrorMessage}
                </div>
              )}
              <div className="mt-3 flex flex-wrap items-center justify-end gap-2">
                <button
                  type="button"
                  onClick={handleCancelEdit}
                  disabled={updateMutation.isPending}
                  className="rounded-lg border border-[#D4DCE6] bg-white px-3.5 py-1.5 text-xs font-semibold text-[#14243A] transition hover:bg-slate-50 disabled:cursor-not-allowed disabled:opacity-60"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={updateMutation.isPending}
                  className="rounded-lg bg-[#0B6F70] px-4 py-1.5 text-xs font-semibold text-white transition hover:bg-[#075557] disabled:cursor-not-allowed disabled:opacity-60"
                >
                  {updateMutation.isPending ? "Saving..." : "Save Changes"}
                </button>
              </div>
            </form>
          ) : (
            <div className="mt-4 rounded-lg border border-slate-100 bg-[#F5F7F9] p-3.5">
              <p className="text-xs font-semibold tracking-wide text-[#66758A] uppercase">
                Clinical Summary
              </p>
              <p className="mt-1 text-sm leading-relaxed text-[#14243A]">
                {profile.profile_summary ?? "No clinical summary added yet."}
              </p>
            </div>
          )}
        </section>

        <div className="space-y-6">
          <section className="rounded-xl border border-[#E5EAF0] bg-white p-6 shadow-xs">
            <div className="flex items-center justify-between gap-2">
              <h2 className="text-base font-semibold text-[#14243A]">Assigned Departments</h2>
              <span className="rounded-full bg-[#EAF7F5] px-2.5 py-0.5 text-xs font-semibold text-[#0B6F70]">
                {profile.departments.length}
              </span>
            </div>
            <p className="mt-1 text-xs text-[#66758A]">
              Departments linked to your practice at {profile.hospital_name}.
            </p>

            {profile.departments.length === 0 ? (
              <StatePanel
                variant="empty"
                title="No departments assigned"
                description="Your hospital administrator has not assigned you to a clinical department yet."
                className="mt-4"
              />
            ) : (
              <ul className="mt-4 space-y-2.5">
                {profile.departments.map((department) => (
                  <li
                    key={department.department_id}
                    className="flex items-center justify-between gap-3 rounded-lg border border-[#E5EAF0] bg-[#F5F7F9] px-3.5 py-2.5"
                  >
                    <span className="text-sm font-semibold text-[#14243A]">
                      {department.department_name}
                    </span>
                    <StatusBadge tone={department.is_active ? "success" : "neutral"}>
                      {department.is_active ? "Active" : "Inactive"}
                    </StatusBadge>
                  </li>
                ))}
              </ul>
            )}
          </section>

          <section className="rounded-xl border border-[#E5EAF0] bg-white p-6 shadow-xs">
            <div className="flex items-center justify-between gap-2">
              <h2 className="text-base font-semibold text-[#14243A]">
                Assigned Specializations
              </h2>
              <span className="rounded-full bg-[#EAF7F5] px-2.5 py-0.5 text-xs font-semibold text-[#0B6F70]">
                {profile.specializations.length}
              </span>
            </div>
            <p className="mt-1 text-xs text-[#66758A]">
              Clinical specializations verified for your profile.
            </p>

            {profile.specializations.length === 0 ? (
              <StatePanel
                variant="empty"
                title="No specializations assigned"
                description="No clinical specializations are currently assigned to your profile."
                className="mt-4"
              />
            ) : (
              <ul className="mt-4 space-y-2.5">
                {profile.specializations.map((specialization) => (
                  <li
                    key={specialization.specialization_id}
                    className="flex items-center justify-between gap-3 rounded-lg border border-[#E5EAF0] bg-[#F5F7F9] px-3.5 py-2.5"
                  >
                    <div className="flex flex-col">
                      <span className="text-sm font-semibold text-[#14243A]">
                        {specialization.specialization_name}
                      </span>
                      <span className="text-[11px] text-[#66758A]">
                        {specialization.source_type === "HospitalLocal"
                          ? "Hospital specialization"
                          : "Standard specialization"}
                      </span>
                    </div>
                    <StatusBadge tone={specialization.is_active ? "success" : "neutral"}>
                      {specialization.is_active ? "Active" : "Inactive"}
                    </StatusBadge>
                  </li>
                ))}
              </ul>
            )}
          </section>

          <section className="rounded-xl border border-[#E5EAF0] bg-white p-6 shadow-xs space-y-4">
            <div className="flex items-center justify-between gap-2">
              <div>
                <h2 className="text-base font-semibold text-[#14243A]">
                  Qualifications, Experience &amp; Languages
                </h2>
                <p className="mt-0.5 text-xs text-[#66758A]">
                  Practice details and protected onboarding credential verification status.
                </p>
              </div>
              <StatusBadge tone="success">Verified: {profile.doctor_status}</StatusBadge>
            </div>

            <form onSubmit={handleSaveExtras} className="space-y-3 text-xs">
              <div>
                <label
                  htmlFor="profile-qualifications"
                  className="block font-semibold text-[#14243A]"
                >
                  Professional Qualifications
                </label>
                <input
                  id="profile-qualifications"
                  type="text"
                  value={extras.qualifications}
                  onChange={(e) => setExtras((prev) => ({ ...prev, qualifications: e.target.value }))}
                  placeholder="e.g., MBBS, MD (Internal Medicine)"
                  className="mt-1 w-full rounded-lg border border-[#CBD5E1] bg-white px-3 py-2 text-[#14243A]"
                />
              </div>
              <div className="grid gap-3 sm:grid-cols-2">
                <div>
                  <label
                    htmlFor="profile-experience"
                    className="block font-semibold text-[#14243A]"
                  >
                    Years of Experience
                  </label>
                  <input
                    id="profile-experience"
                    type="text"
                    value={extras.experienceYears}
                    onChange={(e) =>
                      setExtras((prev) => ({ ...prev, experienceYears: e.target.value }))
                    }
                    placeholder="e.g., 10 years"
                    className="mt-1 w-full rounded-lg border border-[#CBD5E1] bg-white px-3 py-2 text-[#14243A]"
                  />
                </div>
                <div>
                  <label
                    htmlFor="profile-languages"
                    className="block font-semibold text-[#14243A]"
                  >
                    Languages Spoken
                  </label>
                  <input
                    id="profile-languages"
                    type="text"
                    value={extras.languagesSpoken}
                    onChange={(e) =>
                      setExtras((prev) => ({ ...prev, languagesSpoken: e.target.value }))
                    }
                    placeholder="e.g., English, Hindi, Malayalam"
                    className="mt-1 w-full rounded-lg border border-[#CBD5E1] bg-white px-3 py-2 text-[#14243A]"
                  />
                </div>
              </div>
              <div className="flex flex-wrap items-center justify-between gap-2">
                <span className="text-[11px] text-[#66758A]">
                  {extrasSaved ? "Practice details saved." : "Stored locally for your profile."}
                </span>
                <button
                  type="submit"
                  className="rounded-lg bg-[#0B6F70] px-3.5 py-1.5 font-semibold text-white hover:bg-[#075557]"
                >
                  Save Practice Details
                </button>
              </div>
            </form>

            <div className="rounded-lg border border-[#E5EAF0] bg-[#F8FAFC] p-3.5 text-xs text-[#475569]">
              <p className="font-semibold text-[#14243A]">
                Protected Onboarding &amp; Credential Documents
              </p>
              <p className="mt-1">
                Verified medical registration ({profile.professional_registration_no}) and
                hospital-verified qualification records are protected from unauthorized modification.{" "}
                <Link to="/settings" className="font-semibold text-[#0B6F70] hover:underline">
                  View in Settings &amp; Security
                </Link>
                .
              </p>
            </div>
          </section>
        </div>
      </div>
    </div>
  );
}

export function DoctorProfilePage() {
  const { selectedHospitalId } = useTenantContext();

  const profileQuery = useQuery({
    queryKey: ["doctor-profile", selectedHospitalId],
    queryFn: () => doctorApiClient.getDoctorProfile(),
    enabled: selectedHospitalId !== null,
  });

  if (selectedHospitalId === null) {
    return (
      <StatePanel
        variant="empty"
        title="No active hospital selected"
        description="Select a hospital from the workspace selector to view your clinician profile."
      />
    );
  }

  if (profileQuery.isPending) {
    return <ProfileLoadingSkeleton />;
  }

  if (profileQuery.isError) {
    const errorMessage =
      profileQuery.error instanceof Error
        ? profileQuery.error.message
        : "Unable to load your doctor profile from the server.";
    return (
      <StatePanel
        variant="error"
        title="Could not load doctor profile"
        description={errorMessage}
        action={
          <button
            type="button"
            onClick={() => void profileQuery.refetch()}
            className="rounded-lg bg-[#14243A] px-3.5 py-1.5 text-xs font-semibold text-white transition hover:bg-[#1E3352]"
          >
            Retry
          </button>
        }
      />
    );
  }

  if (!profileQuery.data) {
    return (
      <StatePanel
        variant="empty"
        title="Doctor profile unavailable"
        description="No clinician profile data was returned for the active hospital."
      />
    );
  }

  return (
    <ProfileDetailsContent
      profile={profileQuery.data}
      selectedHospitalId={selectedHospitalId}
    />
  );
}
