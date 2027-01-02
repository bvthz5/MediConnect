import { ApiRequestError } from "@mediconnect/api-client";
import type { HospitalProfileUpdateRequest } from "@mediconnect/shared-types";
import { StatePanel, useTenantContext } from "@mediconnect/ui";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useMemo, useState, type FormEvent } from "react";
import { DashboardCard } from "../overview/components/DashboardCard";
import {
  PageHeader,
  SemanticBadge,
} from "../platform/components/PlatformPrimitives";
import { useToast } from "../platform/components/ToastProvider";
import { adminApiClient } from "../../lib/api";
import { fetchHospitalProfile, hospitalKeys, updateHospitalProfile } from "./hospitalApi";

const HOSPITAL_TYPES = [
  "General Hospital",
  "Multi-Specialty",
  "Specialty Clinic",
  "Teaching Hospital",
  "Diagnostic Center",
  "Outpatient Center",
] as const;

const COMMON_TIMEZONES = [
  "UTC",
  "Asia/Kolkata",
  "America/New_York",
  "America/Chicago",
  "America/Los_Angeles",
  "Europe/London",
  "Europe/Berlin",
  "Asia/Singapore",
  "Asia/Dubai",
  "Australia/Sydney",
] as const;

interface ProfileFormState {
  hospital_name: string;
  registration_number: string;
  hospital_type: string;
  description: string;
  logo_url: string;
  email: string;
  phone: string;
  website: string;
  emergency_phone: string;
  emergency_email: string;
  line1: string;
  line2: string;
  city: string;
  district: string;
  state: string;
  country: string;
  postal_code: string;
  latitude: string;
  longitude: string;
  timezone: string;
}

const EMPTY_FORM: ProfileFormState = {
  hospital_name: "",
  registration_number: "",
  hospital_type: "",
  description: "",
  logo_url: "",
  email: "",
  phone: "",
  website: "",
  emergency_phone: "",
  emergency_email: "",
  line1: "",
  line2: "",
  city: "",
  district: "",
  state: "",
  country: "",
  postal_code: "",
  latitude: "",
  longitude: "",
  timezone: "UTC",
};

export function HospitalProfilePage() {
  const { selectedHospitalId } = useTenantContext();
  const queryClient = useQueryClient();
  const { pushToast } = useToast();

  const [form, setForm] = useState<ProfileFormState>(EMPTY_FORM);
  const [baseline, setBaseline] = useState<ProfileFormState>(EMPTY_FORM);
  const [coordsUnlocked, setCoordsUnlocked] = useState(false);
  const [previewCoords, setPreviewCoords] = useState<{ lat: number; lon: number } | null>(null);
  const [fieldErrors, setFieldErrors] = useState<Record<string, string>>({});
  const [confirmSaveOpen, setConfirmSaveOpen] = useState(false);

  const mapDisabled = import.meta.env.VITE_MAP_PROVIDER === "disabled";

  const profileQuery = useQuery({
    queryKey: hospitalKeys.profile(selectedHospitalId),
    queryFn: fetchHospitalProfile,
    enabled: selectedHospitalId !== null,
    retry: false,
  });

  useEffect(() => {
    if (profileQuery.data) {
      const p = profileQuery.data;
      const next: ProfileFormState = {
        hospital_name: p.hospital_name ?? "",
        registration_number: p.registration_number ?? "",
        hospital_type: p.hospital_type ?? "",
        description: p.description ?? "",
        logo_url: p.logo_url ?? "",
        email: p.email ?? "",
        phone: p.phone ?? "",
        website: p.website ?? "",
        emergency_phone: p.emergency_phone ?? "",
        emergency_email: p.emergency_email ?? "",
        line1: p.line1 ?? "",
        line2: p.line2 ?? "",
        city: p.city ?? "",
        district: p.district ?? "",
        state: p.state ?? "",
        country: p.country ?? "",
        postal_code: p.postal_code ?? "",
        latitude: p.latitude !== null && p.latitude !== undefined ? String(p.latitude) : "",
        longitude: p.longitude !== null && p.longitude !== undefined ? String(p.longitude) : "",
        timezone: p.timezone ?? "UTC",
      };
      setForm(next);
      setBaseline(next);
      setFieldErrors({});
      setCoordsUnlocked(false);
      if (p.latitude !== null && p.longitude !== null) {
        setPreviewCoords({ lat: p.latitude, lon: p.longitude });
      } else {
        setPreviewCoords(null);
      }
    }
  }, [profileQuery.data]);

  const isDirty = useMemo(
    () => JSON.stringify(form) !== JSON.stringify(baseline),
    [form, baseline],
  );

  useEffect(() => {
    if (!isDirty) return;
    const onBeforeUnload = (e: BeforeUnloadEvent) => {
      e.preventDefault();
      e.returnValue = "";
    };
    window.addEventListener("beforeunload", onBeforeUnload);
    return () => window.removeEventListener("beforeunload", onBeforeUnload);
  }, [isDirty]);

  const saveMutation = useMutation({
    mutationFn: (payload: HospitalProfileUpdateRequest) => updateHospitalProfile(payload),
    onSuccess: (updated) => {
      queryClient.setQueryData(hospitalKeys.profile(selectedHospitalId), updated);
      setConfirmSaveOpen(false);
      setCoordsUnlocked(false);
      pushToast({ tone: "success", title: "Hospital profile & location updated." });
    },
    onError: (err) => {
      setConfirmSaveOpen(false);
      if (err instanceof ApiRequestError) {
        pushToast({ tone: "error", title: "Save failed", description: err.message });
      } else {
        pushToast({ tone: "error", title: "Unable to save hospital profile." });
      }
    },
  });

  const [imageError, setImageError] = useState<string | null>(null);
  const [imagePreviewBroken, setImagePreviewBroken] = useState(false);

  const uploadImageMutation = useMutation({
    mutationFn: (file: File) => adminApiClient.uploadHospitalProfileImage(file),
    onSuccess: (updated) => {
      setImageError(null);
      setImagePreviewBroken(false);
      setForm((f) => ({ ...f, logo_url: updated.logo_url ?? "" }));
      queryClient.setQueryData(["hospital-profile", selectedHospitalId], updated);
      pushToast({ title: "Hospital image uploaded.", tone: "success" });
    },
    onError: (err) => {
      setImageError(err instanceof Error ? err.message : "Unable to upload hospital image.");
    },
  });

  const deleteImageMutation = useMutation({
    mutationFn: () => adminApiClient.deleteHospitalProfileImage(),
    onSuccess: (updated) => {
      setImageError(null);
      setImagePreviewBroken(false);
      setForm((f) => ({ ...f, logo_url: updated.logo_url ?? "" }));
      queryClient.setQueryData(["hospital-profile", selectedHospitalId], updated);
      pushToast({ title: "Hospital image removed.", tone: "success" });
    },
    onError: (err) => {
      setImageError(err instanceof Error ? err.message : "Unable to remove hospital image.");
    },
  });

  const handleHospitalImageSelect = (event: React.ChangeEvent<HTMLInputElement>) => {
    const file = event.target.files?.[0];
    event.target.value = "";
    if (!file) return;
    if (!["image/png", "image/jpeg", "image/webp"].includes(file.type)) {
      setImageError("Select a PNG, JPEG, or WebP image.");
      return;
    }
    if (file.size > 2 * 1024 * 1024) {
      setImageError("Hospital image must be 2 MB or smaller.");
      return;
    }
    setImageError(null);
    uploadImageMutation.mutate(file);
  };

  const validateForm = (): HospitalProfileUpdateRequest | null => {
    const errs: Record<string, string> = {};
    if (form.hospital_name.trim().length < 2) errs.hospital_name = "Hospital name is required.";
    if (form.registration_number.trim().length < 2) {
      errs.registration_number = "Registration number is required.";
    }
    if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(form.email.trim())) {
      errs.email = "Enter a valid official email address.";
    }
    if (form.phone.trim().length < 7) errs.phone = "Enter a valid primary phone number.";
    if (form.line1.trim().length < 2) errs.line1 = "Address line 1 is required.";
    if (form.city.trim().length < 2) errs.city = "City is required.";
    if (form.state.trim().length < 2) errs.state = "State/Province is required.";
    if (form.country.trim().length < 2) errs.country = "Country is required.";
    if (form.postal_code.trim().length < 2) errs.postal_code = "Postal code is required.";

    if (form.website.trim() && !/^https?:\/\//i.test(form.website.trim())) {
      errs.website = "Website must start with https:// or http://.";
    }
    if (
      form.logo_url.trim() &&
      !form.logo_url.trim().startsWith("/api/v1/hospital/public/") &&
      !/^https?:\/\//i.test(form.logo_url.trim())
    ) {
      errs.logo_url = "Logo URL must start with https:// or http://.";
    }
    if (
      form.emergency_email.trim() &&
      !/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(form.emergency_email.trim())
    ) {
      errs.emergency_email = "Enter a valid emergency email address.";
    }

    const hasLat = form.latitude.trim().length > 0;
    const hasLon = form.longitude.trim().length > 0;
    let parsedLat: number | null = null;
    let parsedLon: number | null = null;

    if (hasLat !== hasLon) {
      errs.coordinates = "Provide both latitude and longitude together, or leave both blank.";
    } else if (hasLat && hasLon) {
      const latNum = Number(form.latitude.trim());
      const lonNum = Number(form.longitude.trim());
      if (!Number.isFinite(latNum) || latNum < -90 || latNum > 90) {
        errs.latitude = "Latitude must be between -90 and 90.";
      } else {
        parsedLat = latNum;
      }
      if (!Number.isFinite(lonNum) || lonNum < -180 || lonNum > 180) {
        errs.longitude = "Longitude must be between -180 and 180.";
      } else {
        parsedLon = lonNum;
      }
    }

    setFieldErrors(errs);
    if (Object.keys(errs).length > 0) {
      return null;
    }

    return {
      hospital_name: form.hospital_name.trim(),
      registration_number: form.registration_number.trim(),
      hospital_type: form.hospital_type.trim() || null,
      description: form.description.trim() || null,
      logo_url: form.logo_url.trim() || null,
      email: form.email.trim().toLowerCase(),
      phone: form.phone.trim(),
      website: form.website.trim() || null,
      emergency_phone: form.emergency_phone.trim() || null,
      emergency_email: form.emergency_email.trim().toLowerCase() || null,
      line1: form.line1.trim(),
      line2: form.line2.trim() || null,
      city: form.city.trim(),
      district: form.district.trim() || null,
      state: form.state.trim(),
      country: form.country.trim(),
      postal_code: form.postal_code.trim(),
      latitude: parsedLat,
      longitude: parsedLon,
      timezone: form.timezone.trim() || "UTC",
    };
  };

  const handlePreviewMap = () => {
    const latNum = Number(form.latitude.trim());
    const lonNum = Number(form.longitude.trim());
    if (
      form.latitude.trim() &&
      form.longitude.trim() &&
      Number.isFinite(latNum) &&
      Number.isFinite(lonNum) &&
      latNum >= -90 &&
      latNum <= 90 &&
      lonNum >= -180 &&
      lonNum <= 180
    ) {
      setPreviewCoords({ lat: latNum, lon: lonNum });
      setFieldErrors((prev) => {
        const copy = { ...prev };
        delete copy.latitude;
        delete copy.longitude;
        delete copy.coordinates;
        return copy;
      });
    } else {
      setFieldErrors((prev) => ({
        ...prev,
        coordinates: "Enter valid latitude (-90..90) and longitude (-180..180) to preview.",
      }));
    }
  };

  const handleSubmit = (e: FormEvent) => {
    e.preventDefault();
    const valid = validateForm();
    if (valid) {
      setConfirmSaveOpen(true);
    }
  };

  if (profileQuery.isPending) {
    return (
      <StatePanel
        variant="loading"
        title="Loading Hospital Profile & Location..."
        description="Retrieving verified facility identity, address, and coordinates."
      />
    );
  }

  if (profileQuery.isError) {
    return (
      <StatePanel
        variant="error"
        title="Unable to Load Hospital Profile"
        description={profileQuery.error.message}
        action={
          <button
            type="button"
            onClick={() => void profileQuery.refetch()}
            className="rounded-lg bg-[#06272E] px-4 py-2 text-xs font-semibold text-white hover:bg-[#0B3C47]"
          >
            Retry
          </button>
        }
      />
    );
  }

  const profile = profileQuery.data;
  const formattedAddress = [
    form.line1,
    form.line2,
    form.city,
    form.district,
    form.state,
    form.postal_code,
    form.country,
  ]
    .filter((s) => s.trim().length > 0)
    .join(", ");

  const osmEmbedUrl =
    previewCoords && !mapDisabled
      ? `https://www.openstreetmap.org/export/embed.html?bbox=${previewCoords.lon - 0.015}%2C${previewCoords.lat - 0.015}%2C${previewCoords.lon + 0.015}%2C${previewCoords.lat + 0.015}&layer=mapnik&marker=${previewCoords.lat}%2C${previewCoords.lon}`
      : null;

  return (
    <div className="space-y-6">
      <PageHeader
        title="Hospital Profile & Location"
        description="Manage facility identity, emergency contacts, physical address, and verified map coordinates."
        actions={
          <div className="flex items-center gap-2">
            <SemanticBadge tone={profile.hospital_status === "Active" ? "success" : "warning"}>
              {profile.hospital_status}
            </SemanticBadge>
            <span className="rounded-md border border-slate-200 bg-white px-2.5 py-1 font-mono text-xs text-slate-600">
              {profile.hospital_code}
            </span>
          </div>
        }
      />

      {isDirty && (
        <div
          role="status"
          className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-amber-200 bg-amber-50 px-4 py-2.5 text-xs text-amber-900"
        >
          <span>You have unsaved changes to the hospital profile.</span>
          <button
            type="button"
            onClick={() => {
              setForm(baseline);
              setFieldErrors({});
            }}
            className="font-semibold underline hover:text-amber-950"
          >
            Discard changes
          </button>
        </div>
      )}

      <form onSubmit={handleSubmit} className="grid gap-6 lg:grid-cols-3">
        <div className="space-y-6 lg:col-span-2">
          <DashboardCard
            title="General Hospital Information"
            description="Platform tenant code and operational status are controlled by SuperAdmin governance."
          >
            <div className="grid gap-4 sm:grid-cols-2">
              <div>
                <label htmlFor="profile-hospital-name" className="block text-xs font-semibold text-slate-700">
                  Hospital Name <span className="text-rose-600">*</span>
                </label>
                <input
                  id="profile-hospital-name"
                  name="hospital_name"
                  type="text"
                  readOnly
                  value={form.hospital_name}
                  className="mt-1 w-full rounded-lg border border-slate-200 bg-slate-50 px-3 py-2 text-sm text-slate-700"
                />
                <p className="mt-1 text-[11px] text-slate-500">
                  SuperAdmin-governed. Request a rename in Hospital Configuration.
                </p>
              </div>

              <div>
                <label htmlFor="profile-registration-number" className="block text-xs font-semibold text-slate-700">
                  Registration Number <span className="text-rose-600">*</span>
                </label>
                <input
                  id="profile-registration-number"
                  name="registration_number"
                  type="text"
                  readOnly
                  value={form.registration_number}
                  className="mt-1 w-full rounded-lg border border-slate-200 bg-slate-50 px-3 py-2 text-sm text-slate-700"
                />
              </div>

              <div>
                <label htmlFor="profile-hospital-type" className="block text-xs font-semibold text-slate-700">
                  Hospital Type
                </label>
                <select
                  id="profile-hospital-type"
                  name="hospital_type"
                  value={form.hospital_type}
                  onChange={(e) => setForm((f) => ({ ...f, hospital_type: e.target.value }))}
                  className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm focus:border-teal-600 focus:outline-none"
                >
                  <option value="">Select type...</option>
                  {HOSPITAL_TYPES.map((t) => (
                    <option key={t} value={t}>
                      {t}
                    </option>
                  ))}
                </select>
              </div>

              <div>
                <label htmlFor="profile-logo-url" className="block text-xs font-semibold text-slate-700">
                  Hospital Image / Logo
                </label>
                <div className="mt-1.5 flex flex-wrap items-center gap-3">
                  {form.logo_url.trim() && !imagePreviewBroken ? (
                    <img
                      src={
                        form.logo_url.trim().startsWith("/api/")
                          ? `${import.meta.env.VITE_API_BASE_URL || "http://127.0.0.1:8000"}${form.logo_url.trim()}`
                          : form.logo_url.trim()
                      }
                      alt="Hospital preview"
                      onError={() => setImagePreviewBroken(true)}
                      className="h-12 w-12 rounded-xl border border-slate-200 bg-white object-cover"
                    />
                  ) : (
                    <div className="flex h-12 w-12 items-center justify-center rounded-xl border border-dashed border-slate-300 bg-slate-50 text-[11px] font-semibold text-slate-400">
                      No Img
                    </div>
                  )}
                  <label className="cursor-pointer rounded-lg border border-teal-700 bg-teal-50 px-3 py-1.5 text-xs font-semibold text-teal-800 hover:bg-teal-100">
                    {uploadImageMutation.isPending ? "Uploading..." : "Upload Image"}
                    <input
                      type="file"
                      accept="image/png,image/jpeg,image/webp"
                      onChange={handleHospitalImageSelect}
                      className="sr-only"
                    />
                  </label>
                  {form.logo_url.trim() && (
                    <button
                      type="button"
                      disabled={deleteImageMutation.isPending}
                      onClick={() => deleteImageMutation.mutate()}
                      className="text-xs font-semibold text-rose-700 hover:underline"
                    >
                      {deleteImageMutation.isPending ? "Removing..." : "Remove Image"}
                    </button>
                  )}
                </div>
                {imageError && <p className="mt-1 text-xs text-rose-600">{imageError}</p>}
                <input
                  id="profile-logo-url"
                  name="logo_url"
                  type="text"
                  placeholder="Or paste https://... image URL"
                  value={form.logo_url}
                  onChange={(e) => {
                    setImagePreviewBroken(false);
                    setForm((f) => ({ ...f, logo_url: e.target.value }));
                  }}
                  className="mt-2 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm focus:border-teal-600 focus:outline-none"
                />
                {fieldErrors.logo_url && (
                  <p className="mt-1 text-xs text-rose-600">{fieldErrors.logo_url}</p>
                )}
              </div>

              <div className="sm:col-span-2">
                <label htmlFor="profile-description" className="block text-xs font-semibold text-slate-700">
                  Description
                </label>
                <textarea
                  id="profile-description"
                  name="description"
                  rows={3}
                  value={form.description}
                  onChange={(e) => setForm((f) => ({ ...f, description: e.target.value }))}
                  className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm focus:border-teal-600 focus:outline-none"
                  placeholder="Brief overview of clinical services and facility scope..."
                />
              </div>
            </div>
          </DashboardCard>

          <DashboardCard
            title="Contact & Emergency Desk"
            description="Official administrative and 24/7 emergency contact channels."
          >
            <div className="grid gap-4 sm:grid-cols-2">
              <div>
                <label htmlFor="profile-email" className="block text-xs font-semibold text-slate-700">
                  Official Email <span className="text-rose-600">*</span>
                </label>
                <input
                  id="profile-email"
                  name="email"
                  autoComplete="email"
                  type="email"
                  value={form.email}
                  onChange={(e) => setForm((f) => ({ ...f, email: e.target.value }))}
                  className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm focus:border-teal-600 focus:outline-none"
                />
                {fieldErrors.email && (
                  <p className="mt-1 text-xs text-rose-600">{fieldErrors.email}</p>
                )}
              </div>

              <div>
                <label htmlFor="profile-phone" className="block text-xs font-semibold text-slate-700">
                  Primary Contact Number <span className="text-rose-600">*</span>
                </label>
                <input
                  id="profile-phone"
                  name="phone"
                  autoComplete="tel"
                  type="tel"
                  value={form.phone}
                  onChange={(e) => setForm((f) => ({ ...f, phone: e.target.value }))}
                  className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm focus:border-teal-600 focus:outline-none"
                />
                {fieldErrors.phone && (
                  <p className="mt-1 text-xs text-rose-600">{fieldErrors.phone}</p>
                )}
              </div>

              <div>
                <label htmlFor="profile-website" className="block text-xs font-semibold text-slate-700">
                  Website
                </label>
                <input
                  id="profile-website"
                  name="website"
                  autoComplete="url"
                  type="url"
                  placeholder="https://..."
                  value={form.website}
                  onChange={(e) => setForm((f) => ({ ...f, website: e.target.value }))}
                  className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm focus:border-teal-600 focus:outline-none"
                />
                {fieldErrors.website && (
                  <p className="mt-1 text-xs text-rose-600">{fieldErrors.website}</p>
                )}
              </div>

              <div>
                <label htmlFor="profile-emergency-phone" className="block text-xs font-semibold text-slate-700">
                  Emergency Contact Phone
                </label>
                <input
                  id="profile-emergency-phone"
                  name="emergency_phone"
                  autoComplete="tel"
                  type="tel"
                  value={form.emergency_phone}
                  onChange={(e) => setForm((f) => ({ ...f, emergency_phone: e.target.value }))}
                  className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm focus:border-teal-600 focus:outline-none"
                />
              </div>

              <div className="sm:col-span-2">
                <label htmlFor="profile-emergency-email" className="block text-xs font-semibold text-slate-700">
                  Emergency Desk Email
                </label>
                <input
                  id="profile-emergency-email"
                  name="emergency_email"
                  autoComplete="email"
                  type="email"
                  value={form.emergency_email}
                  onChange={(e) => setForm((f) => ({ ...f, emergency_email: e.target.value }))}
                  className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm focus:border-teal-600 focus:outline-none"
                />
                {fieldErrors.emergency_email && (
                  <p className="mt-1 text-xs text-rose-600">{fieldErrors.emergency_email}</p>
                )}
              </div>
            </div>
          </DashboardCard>

          <DashboardCard title="Facility Address & Timezone">
            <div className="grid gap-4 sm:grid-cols-2">
              <div className="sm:col-span-2">
                <label htmlFor="profile-address-line1" className="block text-xs font-semibold text-slate-700">
                  Address Line 1 <span className="text-rose-600">*</span>
                </label>
                <input
                  id="profile-address-line1"
                  name="line1"
                  autoComplete="address-line1"
                  type="text"
                  value={form.line1}
                  onChange={(e) => setForm((f) => ({ ...f, line1: e.target.value }))}
                  className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm focus:border-teal-600 focus:outline-none"
                />
                {fieldErrors.line1 && (
                  <p className="mt-1 text-xs text-rose-600">{fieldErrors.line1}</p>
                )}
              </div>

              <div className="sm:col-span-2">
                <label htmlFor="profile-address-line2" className="block text-xs font-semibold text-slate-700">
                  Address Line 2
                </label>
                <input
                  id="profile-address-line2"
                  name="line2"
                  autoComplete="address-line2"
                  type="text"
                  value={form.line2}
                  onChange={(e) => setForm((f) => ({ ...f, line2: e.target.value }))}
                  className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm focus:border-teal-600 focus:outline-none"
                />
              </div>

              <div>
                <label htmlFor="profile-city" className="block text-xs font-semibold text-slate-700">
                  City <span className="text-rose-600">*</span>
                </label>
                <input
                  id="profile-city"
                  name="city"
                  autoComplete="address-level2"
                  type="text"
                  value={form.city}
                  onChange={(e) => setForm((f) => ({ ...f, city: e.target.value }))}
                  className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm focus:border-teal-600 focus:outline-none"
                />
                {fieldErrors.city && (
                  <p className="mt-1 text-xs text-rose-600">{fieldErrors.city}</p>
                )}
              </div>

              <div>
                <label htmlFor="profile-district" className="block text-xs font-semibold text-slate-700">
                  District
                </label>
                <input
                  id="profile-district"
                  name="district"
                  type="text"
                  value={form.district}
                  onChange={(e) => setForm((f) => ({ ...f, district: e.target.value }))}
                  className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm focus:border-teal-600 focus:outline-none"
                />
              </div>

              <div>
                <label htmlFor="profile-state" className="block text-xs font-semibold text-slate-700">
                  State / Province <span className="text-rose-600">*</span>
                </label>
                <input
                  id="profile-state"
                  name="state"
                  autoComplete="address-level1"
                  type="text"
                  value={form.state}
                  onChange={(e) => setForm((f) => ({ ...f, state: e.target.value }))}
                  className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm focus:border-teal-600 focus:outline-none"
                />
                {fieldErrors.state && (
                  <p className="mt-1 text-xs text-rose-600">{fieldErrors.state}</p>
                )}
              </div>

              <div>
                <label htmlFor="profile-country" className="block text-xs font-semibold text-slate-700">
                  Country <span className="text-rose-600">*</span>
                </label>
                <input
                  id="profile-country"
                  name="country"
                  autoComplete="country-name"
                  type="text"
                  value={form.country}
                  onChange={(e) => setForm((f) => ({ ...f, country: e.target.value }))}
                  className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm focus:border-teal-600 focus:outline-none"
                />
                {fieldErrors.country && (
                  <p className="mt-1 text-xs text-rose-600">{fieldErrors.country}</p>
                )}
              </div>

              <div>
                <label htmlFor="profile-postal-code" className="block text-xs font-semibold text-slate-700">
                  Postal Code <span className="text-rose-600">*</span>
                </label>
                <input
                  id="profile-postal-code"
                  name="postal_code"
                  autoComplete="postal-code"
                  type="text"
                  value={form.postal_code}
                  onChange={(e) => setForm((f) => ({ ...f, postal_code: e.target.value }))}
                  className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm focus:border-teal-600 focus:outline-none"
                />
                {fieldErrors.postal_code && (
                  <p className="mt-1 text-xs text-rose-600">{fieldErrors.postal_code}</p>
                )}
              </div>

              <div>
                <label htmlFor="profile-timezone" className="block text-xs font-semibold text-slate-700">
                  Hospital Timezone <span className="text-rose-600">*</span>
                </label>
                <select
                  id="profile-timezone"
                  name="timezone"
                  value={form.timezone}
                  onChange={(e) => setForm((f) => ({ ...f, timezone: e.target.value }))}
                  className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm focus:border-teal-600 focus:outline-none"
                >
                  {COMMON_TIMEZONES.map((tz) => (
                    <option key={tz} value={tz}>
                      {tz}
                    </option>
                  ))}
                </select>
              </div>
            </div>
          </DashboardCard>
        </div>

        <div className="space-y-6">
          <DashboardCard
            title="Location & Interactive Map"
            description="Coordinates are locked by default to prevent accidental changes."
          >
            <div className="space-y-4">
              <div className="flex items-center justify-between rounded-lg border border-slate-200 bg-slate-50 px-3 py-2 text-xs">
                <span className="font-medium text-slate-700">
                  {coordsUnlocked ? "Coordinate editing unlocked" : "Coordinates locked"}
                </span>
                <button
                  type="button"
                  onClick={() => setCoordsUnlocked((v) => !v)}
                  className="font-semibold text-teal-700 hover:text-teal-900"
                >
                  {coordsUnlocked ? "Lock" : "Unlock to Edit"}
                </button>
              </div>

              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label htmlFor="profile-latitude" className="block text-xs font-semibold text-slate-700">
                    Latitude
                  </label>
                  <input
                    id="profile-latitude"
                    name="latitude"
                    type="text"
                    disabled={!coordsUnlocked}
                    placeholder="e.g. 12.9716"
                    value={form.latitude}
                    onChange={(e) => setForm((f) => ({ ...f, latitude: e.target.value }))}
                    className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 font-mono text-xs disabled:bg-slate-100"
                  />
                  {fieldErrors.latitude && (
                    <p className="mt-1 text-xs text-rose-600">{fieldErrors.latitude}</p>
                  )}
                </div>
                <div>
                  <label htmlFor="profile-longitude" className="block text-xs font-semibold text-slate-700">
                    Longitude
                  </label>
                  <input
                    id="profile-longitude"
                    name="longitude"
                    type="text"
                    disabled={!coordsUnlocked}
                    placeholder="e.g. 77.5946"
                    value={form.longitude}
                    onChange={(e) => setForm((f) => ({ ...f, longitude: e.target.value }))}
                    className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 font-mono text-xs disabled:bg-slate-100"
                  />
                  {fieldErrors.longitude && (
                    <p className="mt-1 text-xs text-rose-600">{fieldErrors.longitude}</p>
                  )}
                </div>
              </div>

              {fieldErrors.coordinates && (
                <p className="text-xs text-rose-600">{fieldErrors.coordinates}</p>
              )}

              <button
                type="button"
                onClick={handlePreviewMap}
                className="w-full rounded-lg border border-teal-300 bg-teal-50 px-3 py-2 text-xs font-semibold text-teal-900 hover:bg-teal-100"
              >
                Preview Location on Map
              </button>

              {osmEmbedUrl ? (
                <div className="overflow-hidden rounded-xl border border-slate-200">
                  <iframe
                    title="Hospital Map Location"
                    src={osmEmbedUrl}
                    className="h-56 w-full border-0"
                    loading="lazy"
                  />
                </div>
              ) : (
                <div className="flex h-44 flex-col items-center justify-center rounded-xl border border-dashed border-slate-300 bg-slate-50 p-4 text-center">
                  <p className="text-xs font-semibold text-slate-700">
                    {mapDisabled ? "Map Provider Unavailable" : "No Coordinates Selected"}
                  </p>
                  <p className="mt-1 text-[11px] text-slate-500">
                    {mapDisabled
                      ? "Interactive map tiles are disabled in this environment. You can still enter and save verified coordinates above."
                      : "Unlock coordinates, enter verified latitude & longitude, and click Preview Location."}
                  </p>
                </div>
              )}

              <div className="rounded-lg border border-slate-200 bg-slate-50 p-3 text-xs">
                <p className="font-semibold text-slate-700">Formatted Address</p>
                <p className="mt-1 text-slate-600">
                  {formattedAddress || "Complete the address fields to preview."}
                </p>
              </div>
            </div>
          </DashboardCard>

          <DashboardCard title="Save Profile Changes">
            <div className="space-y-3">
              <button
                type="submit"
                disabled={saveMutation.isPending}
                className="w-full rounded-lg bg-[#06272E] px-4 py-2.5 text-xs font-semibold text-white hover:bg-[#0B3C47] disabled:opacity-60"
              >
                {saveMutation.isPending ? "Saving Profile..." : "Save Hospital Profile"}
              </button>
              <button
                type="button"
                disabled={!isDirty || saveMutation.isPending}
                onClick={() => {
                  setForm(baseline);
                  setFieldErrors({});
                }}
                className="w-full rounded-lg border border-slate-300 bg-white px-4 py-2 text-xs font-medium text-slate-700 hover:bg-slate-50 disabled:opacity-50"
              >
                Cancel Changes
              </button>
            </div>
          </DashboardCard>
        </div>
      </form>

      {confirmSaveOpen && (
        <div
          role="dialog"
          aria-modal="true"
          aria-label="Confirm Hospital Profile Update"
          className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/40 p-4"
        >
          <div className="w-full max-w-md rounded-2xl border border-slate-200 bg-white p-6 shadow-xl">
            <h2 className="text-base font-semibold text-slate-900">
              Confirm Hospital Profile Update
            </h2>
            <p className="mt-2 text-xs text-slate-600">
              Saving will update the official profile, contact details, and location for{" "}
              <span className="font-semibold">{form.hospital_name}</span> and record an immutable
              audit event.
            </p>
            <div className="mt-5 flex justify-end gap-2">
              <button
                type="button"
                onClick={() => setConfirmSaveOpen(false)}
                className="rounded-lg border border-slate-300 px-3.5 py-2 text-xs font-medium text-slate-700 hover:bg-slate-50"
              >
                Cancel
              </button>
              <button
                type="button"
                disabled={saveMutation.isPending}
                onClick={() => {
                  const payload = validateForm();
                  if (payload) {
                    saveMutation.mutate(payload);
                  }
                }}
                className="rounded-lg bg-[#06272E] px-4 py-2 text-xs font-semibold text-white hover:bg-[#0B3C47]"
              >
                {saveMutation.isPending ? "Saving..." : "Confirm & Save"}
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
