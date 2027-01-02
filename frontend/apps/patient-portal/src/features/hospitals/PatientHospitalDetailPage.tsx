import { ApiRequestError } from "@mediconnect/api-client";
import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { Link, useParams } from "react-router-dom";
import { AnimatedPage, SkeletonLoader } from "../../components/Motion";
import { HospitalIcon, MailIcon, PhoneIcon } from "../../components/ui/Icons";
import { EmptyState, ErrorState } from "../../components/ui/Primitives";
import { patientApiClient } from "../../lib/api";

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
        <div className="flex flex-col gap-4 sm:flex-row sm:items-start">
          {isSafeHttpUrl(hospital.logo_url) && !logoBroken ? (
            <img
              src={resolveLogoUrl(hospital.logo_url)}
              alt={`${hospital.hospital_name} logo`}
              onError={() => setLogoBroken(true)}
              className="h-16 w-16 shrink-0 rounded-2xl border border-[#E2E8EB] bg-white object-cover"
            />
          ) : (
            <div className="flex h-16 w-16 shrink-0 items-center justify-center rounded-2xl bg-[#EAF7F5] text-[#087F75]">
              <HospitalIcon className="h-8 w-8" />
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

      {/* Location & Contact */}
      <div className="grid gap-6 lg:grid-cols-2">
        <section className="rounded-2xl border border-[#E2E8EB] bg-white p-6 shadow-2xs">
          <h2 className="text-base font-semibold text-[#12304A]">Location</h2>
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
        </section>

        <section className="rounded-2xl border border-[#E2E8EB] bg-white p-6 shadow-2xs">
          <h2 className="text-base font-semibold text-[#12304A]">Contact details</h2>
          {hospital.phone || hospital.email || safeWebsite ? (
            <dl className="mt-3 space-y-2.5 text-sm">
              {hospital.phone && (
                <div className="flex items-center gap-2.5 text-[#526575]">
                  <PhoneIcon className="h-4 w-4 shrink-0 text-[#087F75]" />
                  <dt className="sr-only">Phone</dt>
                  <dd>{hospital.phone}</dd>
                </div>
              )}
              {hospital.email && (
                <div className="flex items-center gap-2.5 text-[#526575]">
                  <MailIcon className="h-4 w-4 shrink-0 text-[#087F75]" />
                  <dt className="sr-only">Email</dt>
                  <dd>{hospital.email}</dd>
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
