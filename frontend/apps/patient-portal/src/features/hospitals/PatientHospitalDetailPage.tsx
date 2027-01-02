import { ApiRequestError } from "@mediconnect/api-client";
import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { Link, useParams } from "react-router-dom";
import { AnimatedPage, SkeletonLoader } from "../../components/Motion";
import { HospitalIcon, MailIcon, PhoneIcon } from "../../components/ui/Icons";
import { EmptyState, ErrorState } from "../../components/ui/Primitives";
import { patientApiClient } from "../../lib/api";

function haversineDistanceKm(
  lat1: number,
  lon1: number,
  lat2: number,
  lon2: number,
): number {
  const toRad = (deg: number) => (deg * Math.PI) / 180;
  const R = 6371;
  const dLat = toRad(lat2 - lat1);
  const dLon = toRad(lon2 - lon1);
  const a =
    Math.sin(dLat / 2) ** 2 +
    Math.cos(toRad(lat1)) * Math.cos(toRad(lat2)) * Math.sin(dLon / 2) ** 2;
  return R * 2 * Math.atan2(Math.sqrt(a), Math.sqrt(1 - a));
}

function isSafeHttpUrl(raw: string | null | undefined): raw is string {
  if (!raw) return false;
  if (raw.trim().startsWith("/api/v1/hospital/public/")) return true;
  try {
    const parsed = new URL(raw);
    return parsed.protocol === "http:" || parsed.protocol === "https:";
  } catch {
    return false;
  }
}

function resolveLogoUrl(raw: string): string {
  const trimmed = raw.trim();
  if (trimmed.startsWith("/api/v1/hospital/public/")) {
    const base = import.meta.env.VITE_API_BASE_URL || "http://127.0.0.1:8000";
    return `${base}${trimmed}`;
  }
  return trimmed;
}

export function PatientHospitalDetailPage() {
  const { hospitalId } = useParams<{ hospitalId: string }>();
  const [logoBroken, setLogoBroken] = useState(false);
  const [userCoords, setUserCoords] = useState<{ lat: number; lon: number } | null>(null);
  const [geoLoading, setGeoLoading] = useState(false);
  const [geoError, setGeoError] = useState<string | null>(null);

  const isValidId = Boolean(hospitalId && /^\d+$/.test(hospitalId) && Number(hospitalId) > 0);
  const parsedHospitalId = isValidId ? Number(hospitalId) : 0;

  const detailQuery = useQuery({
    queryKey: ["patient-hospital-detail", parsedHospitalId],
    queryFn: ({ signal }) => patientApiClient.getPatientHospitalDetail(parsedHospitalId, { signal }),
    enabled: isValidId,
    retry: false,
  });

  if (!isValidId) {
    return (
      <AnimatedPage className="space-y-4">
        <EmptyState
          title="Hospital not found"
          description="The requested hospital identifier is invalid or no longer available."
          action={
            <Link
              to="/hospitals"
              className="inline-flex min-h-[44px] items-center justify-center rounded-xl bg-[#087F75] px-4 py-2.5 text-sm font-semibold text-white hover:bg-[#066B63]"
            >
              Back to hospitals
            </Link>
          }
        />
      </AnimatedPage>
    );
  }

  if (detailQuery.isPending) {
    return (
      <div className="space-y-6" aria-busy="true" aria-label="Loading hospital details">
        <SkeletonLoader className="h-36 w-full" />
        <div className="grid gap-6 lg:grid-cols-2">
          <SkeletonLoader className="h-48 w-full" />
          <SkeletonLoader className="h-48 w-full" />
        </div>
      </div>
    );
  }

  if (detailQuery.isError || !detailQuery.data) {
    const isNotFound =
      detailQuery.error instanceof ApiRequestError && detailQuery.error.statusCode === 404;

    if (isNotFound) {
      return (
        <AnimatedPage className="space-y-4">
          <EmptyState
            title="Hospital not found"
            description="This hospital is either inactive or not currently listed in the patient directory."
            action={
              <Link
                to="/hospitals"
                className="inline-flex min-h-[44px] items-center justify-center rounded-xl bg-[#087F75] px-4 py-2.5 text-sm font-semibold text-white hover:bg-[#066B63]"
              >
                Back to hospitals
              </Link>
            }
          />
        </AnimatedPage>
      );
    }

    return (
      <ErrorState
        title="Unable to load hospital details"
        description={
          detailQuery.error instanceof Error
            ? detailQuery.error.message
            : "Please check your connection and try again."
        }
        onRetry={() => void detailQuery.refetch()}
      />
    );
  }

  const hospital = detailQuery.data;
  const addressParts = [
    hospital.line1,
    hospital.line2,
    [hospital.city, hospital.district, hospital.state].filter(Boolean).join(", "),
    [hospital.postal_code, hospital.country].filter(Boolean).join(" "),
  ].filter((part): part is string => Boolean(part && part.trim()));

  const safeWebsite = isSafeHttpUrl(hospital.website) ? hospital.website : null;
  const hasCoords =
    typeof hospital.latitude === "number" &&
    typeof hospital.longitude === "number" &&
    Number.isFinite(hospital.latitude) &&
    Number.isFinite(hospital.longitude);
  const locationQuery = addressParts.length > 0
    ? `${hospital.hospital_name}, ${addressParts.join(", ")}`
    : hospital.hospital_name;
  const googleMapsUrl = hasCoords
    ? `https://www.google.com/maps/search/?api=1&query=${hospital.latitude},${hospital.longitude}`
    : `https://www.google.com/maps/search/?api=1&query=${encodeURIComponent(locationQuery)}`;
  const directionsUrl = hasCoords
    ? userCoords
      ? `https://www.google.com/maps/dir/?api=1&origin=${userCoords.lat},${userCoords.lon}&destination=${hospital.latitude},${hospital.longitude}`
      : `https://www.google.com/maps/dir/?api=1&destination=${hospital.latitude},${hospital.longitude}`
    : userCoords
      ? `https://www.google.com/maps/dir/?api=1&origin=${userCoords.lat},${userCoords.lon}&destination=${encodeURIComponent(locationQuery)}`
      : `https://www.google.com/maps/dir/?api=1&destination=${encodeURIComponent(locationQuery)}`;

  const embedMapUrl = hasCoords
    ? `https://maps.google.com/maps?q=${hospital.latitude},${hospital.longitude}&z=15&output=embed`
    : `https://maps.google.com/maps?q=${encodeURIComponent(locationQuery)}&z=14&output=embed`;

  const distanceKm =
    hasCoords && userCoords
      ? haversineDistanceKm(
          userCoords.lat,
          userCoords.lon,
          hospital.latitude as number,
          hospital.longitude as number,
        )
      : null;

  const handleCheckDistance = () => {
    setGeoError(null);
    if (!navigator.geolocation) {
      setGeoError("Location access is not supported by your browser.");
      return;
    }
    setGeoLoading(true);
    navigator.geolocation.getCurrentPosition(
      (pos) => {
        setUserCoords({ lat: pos.coords.latitude, lon: pos.coords.longitude });
        setGeoLoading(false);
      },
      (err) => {
        setGeoError(err.message || "Unable to access your current location.");
        setGeoLoading(false);
      },
      { enableHighAccuracy: false, timeout: 10000 },
    );
  };

  return (
    <AnimatedPage className="space-y-6">
      <nav aria-label="Breadcrumb">
        <Link
          to="/hospitals"
          className="inline-flex min-h-[36px] items-center gap-1.5 text-sm font-semibold text-[#087F75] hover:text-[#066B63]"
        >
          <span aria-hidden="true">&larr;</span>
          Back to hospitals
        </Link>
      </nav>

      {/* Header Card */}
      <section className="rounded-2xl border border-[#E2E8EB] bg-white p-6 shadow-2xs sm:p-7">
        <div className="flex flex-col gap-5 sm:flex-row sm:items-start">
          {isSafeHttpUrl(hospital.logo_url) && !logoBroken ? (
            <img
              src={resolveLogoUrl(hospital.logo_url)}
              alt={`${hospital.hospital_name} photo`}
              onError={() => setLogoBroken(true)}
              className="aspect-square h-28 w-28 shrink-0 rounded-2xl border border-[#E2E8EB] bg-white object-cover shadow-2xs sm:h-32 sm:w-32"
            />
          ) : (
            <div className="flex aspect-square h-28 w-28 shrink-0 items-center justify-center rounded-2xl border border-[#087F75]/15 bg-[#EAF7F5] text-[#087F75] sm:h-32 sm:w-32">
              <HospitalIcon className="h-12 w-12" />
            </div>
          )}

          <div className="min-w-0 flex-1 space-y-2">
            <div className="flex flex-wrap items-center gap-2">
              <h1 className="text-2xl font-bold tracking-tight text-[#12304A] sm:text-3xl">
                {hospital.hospital_name}
              </h1>
              {hospital.hospital_type && (
                <span className="inline-flex rounded-full bg-[#EAF7F5] px-3 py-1 text-xs font-semibold text-[#087F75]">
                  {hospital.hospital_type}
                </span>
              )}
            </div>
            <p className="text-xs font-medium text-[#526575]">Timezone: {hospital.timezone}</p>
            {hospital.description ? (
              <p className="max-w-3xl text-sm leading-relaxed text-[#526575]">
                {hospital.description}
              </p>
            ) : (
              <p className="text-sm text-[#5F7180]">
                No public hospital description has been provided yet.
              </p>
            )}
            <div className="pt-2">
              <Link
                to={`/doctors?hospital_id=${hospital.hospital_id}`}
                className="inline-flex min-h-[40px] items-center justify-center rounded-xl bg-[#087F75] px-4 py-2 text-sm font-semibold text-white hover:bg-[#066B63]"
              >
                View doctors at this hospital
              </Link>
            </div>
          </div>
        </div>
      </section>

      {/* Location, Contact & Interactive Map */}
      <div className="grid gap-6 lg:grid-cols-2">
        <section className="rounded-2xl border border-[#E2E8EB] bg-white p-6 shadow-2xs">
          <h2 className="text-base font-semibold text-[#12304A]">Location &amp; Distance</h2>
          {addressParts.length > 0 ? (
            <address className="mt-3 space-y-1 text-sm not-italic leading-relaxed text-[#526575]">
              {addressParts.map((line, index) => (
                <p key={index}>{line}</p>
              ))}
            </address>
          ) : (
            <p className="mt-3 text-sm text-[#5F7180]">
              Address details are not available for this hospital.
            </p>
          )}
          {hasCoords && (
            <p className="mt-2 font-mono text-xs text-[#5F7180]">
              Coordinates: {hospital.latitude?.toFixed(5)}, {hospital.longitude?.toFixed(5)}
            </p>
          )}

          <div className="mt-4 flex flex-wrap items-center gap-2.5">
            <button
              type="button"
              disabled={geoLoading}
              onClick={handleCheckDistance}
              className="inline-flex min-h-[38px] items-center justify-center rounded-xl border border-[#087F75] bg-[#EAF7F5] px-3.5 py-1.5 text-xs font-semibold text-[#087F75] hover:bg-[#d7f0ec] disabled:opacity-60"
            >
              {geoLoading ? "Detecting location..." : "Check Distance from My Location"}
            </button>
            <a
              href={directionsUrl}
              target="_blank"
              rel="noopener noreferrer"
              className="inline-flex min-h-[38px] items-center justify-center rounded-xl bg-[#087F75] px-3.5 py-1.5 text-xs font-semibold text-white hover:bg-[#066B63]"
            >
              Get Directions
            </a>
            <a
              href={googleMapsUrl}
              target="_blank"
              rel="noopener noreferrer"
              className="inline-flex min-h-[38px] items-center justify-center rounded-xl border border-[#E2E8EB] bg-white px-3.5 py-1.5 text-xs font-semibold text-[#12304A] hover:bg-[#F5F8FA]"
            >
              Open in Maps
            </a>
          </div>

          {distanceKm !== null && (
            <div className="mt-3 rounded-xl border border-emerald-200 bg-emerald-50 px-3.5 py-2.5 text-xs font-semibold text-emerald-900">
              Estimated straight-line distance from you: {distanceKm.toFixed(1)} km (approx.{" "}
              {Math.max(5, Math.round((distanceKm / 30) * 60))} mins drive)
            </div>
          )}
          {userCoords && !hasCoords && (
            <p className="mt-2 text-xs text-[#526575]">
              Your location is active — click <strong>Get Directions</strong> to see exact travel
              distance and route in Maps.
            </p>
          )}
          {geoError && <p className="mt-2 text-xs font-medium text-[#C43C45]">{geoError}</p>}
        </section>

        <section className="rounded-2xl border border-[#E2E8EB] bg-white p-6 shadow-2xs">
          <h2 className="text-base font-semibold text-[#12304A]">Contact &amp; Emergency Details</h2>
          {hospital.phone ||
          hospital.email ||
          hospital.emergency_phone ||
          safeWebsite ? (
            <dl className="mt-3 space-y-2.5 text-sm">
              {hospital.phone && (
                <div className="flex items-center gap-2.5 text-[#526575]">
                  <PhoneIcon className="h-4 w-4 shrink-0 text-[#087F75]" />
                  <dt className="font-medium text-[#12304A]">Reception:</dt>
                  <dd>{hospital.phone}</dd>
                </div>
              )}
              {hospital.email && (
                <div className="flex items-center gap-2.5 text-[#526575]">
                  <MailIcon className="h-4 w-4 shrink-0 text-[#087F75]" />
                  <dt className="font-medium text-[#12304A]">Email:</dt>
                  <dd>{hospital.email}</dd>
                </div>
              )}
              {hospital.emergency_phone && (
                <div className="flex items-center gap-2.5 text-rose-700">
                  <PhoneIcon className="h-4 w-4 shrink-0 text-rose-600" />
                  <dt className="font-semibold">24/7 Emergency:</dt>
                  <dd className="font-semibold">{hospital.emergency_phone}</dd>
                </div>
              )}
              {safeWebsite && (
                <div>
                  <dt className="sr-only">Website</dt>
                  <dd>
                    <a
                      href={safeWebsite}
                      target="_blank"
                      rel="noopener noreferrer"
                      className="font-semibold text-[#087F75] underline hover:text-[#066B63]"
                    >
                      Visit hospital website
                    </a>
                  </dd>
                </div>
              )}
            </dl>
          ) : (
            <p className="mt-3 text-sm text-[#5F7180]">
              Public contact details are not available for this hospital.
            </p>
          )}
        </section>
      </div>

      {/* Interactive Hospital Map */}
      <section className="overflow-hidden rounded-2xl border border-[#E2E8EB] bg-white p-6 shadow-2xs">
        <div className="flex flex-wrap items-center justify-between gap-2 pb-4">
          <div>
            <h2 className="text-base font-semibold text-[#12304A]">Hospital Location Map</h2>
            <p className="text-xs text-[#526575]">
              View {hospital.hospital_name} on the map or open turn-by-turn directions.
            </p>
          </div>
          <a
            href={googleMapsUrl}
            target="_blank"
            rel="noopener noreferrer"
            className="text-xs font-semibold text-[#087F75] hover:underline"
          >
            View larger map &rarr;
          </a>
        </div>
        <div className="overflow-hidden rounded-xl border border-[#E2E8EB] bg-[#F5F8FA]">
          <iframe
            title={`${hospital.hospital_name} map`}
            src={embedMapUrl}
            loading="lazy"
            referrerPolicy="no-referrer-when-downgrade"
            className="h-72 w-full border-0 sm:h-80"
          />
        </div>
      </section>

      {/* Departments & Specializations */}
      <div className="grid gap-6 lg:grid-cols-2">
        <section className="rounded-2xl border border-[#E2E8EB] bg-white p-6 shadow-2xs">
          <h2 className="text-base font-semibold text-[#12304A]">Departments</h2>
          {hospital.departments.length > 0 ? (
            <ul className="mt-4 space-y-3">
              {hospital.departments.map((dept) => (
                <li
                  key={dept.department_id}
                  className="rounded-xl border border-[#E2E8EB] bg-[#F5F8FA] p-3.5"
                >
                  <p className="text-sm font-semibold text-[#12304A]">{dept.department_name}</p>
                  {dept.description && (
                    <p className="mt-1 text-xs leading-relaxed text-[#526575]">
                      {dept.description}
                    </p>
                  )}
                </li>
              ))}
            </ul>
          ) : (
            <p className="mt-3 text-sm text-[#5F7180]">
              No active departments are currently listed for this hospital.
            </p>
          )}
        </section>

        <section className="rounded-2xl border border-[#E2E8EB] bg-white p-6 shadow-2xs">
          <h2 className="text-base font-semibold text-[#12304A]">Clinical specializations</h2>
          {hospital.specializations.length > 0 ? (
            <ul className="mt-4 space-y-3">
              {hospital.specializations.map((spec) => (
                <li
                  key={spec.specialization_id}
                  className="rounded-xl border border-[#E2E8EB] bg-[#F5F8FA] p-3.5"
                >
                  <p className="text-sm font-semibold text-[#12304A]">{spec.specialization_name}</p>
                  {spec.description && (
                    <p className="mt-1 text-xs leading-relaxed text-[#526575]">
                      {spec.description}
                    </p>
                  )}
                </li>
              ))}
            </ul>
          ) : (
            <p className="mt-3 text-sm text-[#5F7180]">
              No active clinical specializations are currently listed for this hospital.
            </p>
          )}
        </section>
      </div>
    </AnimatedPage>
  );
}
