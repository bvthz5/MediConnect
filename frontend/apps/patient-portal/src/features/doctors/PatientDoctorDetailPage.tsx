import { ApiRequestError } from "@mediconnect/api-client";
import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { Link, useParams } from "react-router-dom";
import { AnimatedPage, SkeletonLoader } from "../../components/Motion";
import { Avatar, EmptyState, ErrorState } from "../../components/ui/Primitives";
import { patientApiClient } from "../../lib/api";

export function PatientDoctorDetailPage() {
  const { doctorId } = useParams<{ doctorId: string }>();
  const [photoBroken, setPhotoBroken] = useState(false);

  const isValidId = Boolean(doctorId && /^\d+$/.test(doctorId) && Number(doctorId) > 0);
  const parsedDoctorId = isValidId ? Number(doctorId) : 0;

  const detailQuery = useQuery({
    queryKey: ["patient-doctor-detail", parsedDoctorId],
    queryFn: ({ signal }) => patientApiClient.getPatientDoctorDetail(parsedDoctorId, { signal }),
    enabled: isValidId,
    retry: false,
  });

  if (!isValidId) {
    return (
      <AnimatedPage>
        <EmptyState
          title="Doctor not found"
          description="The requested doctor identifier is invalid."
          action={
            <Link
              to="/doctors"
              className="inline-flex min-h-[44px] items-center justify-center rounded-xl bg-[#087F75] px-4 py-2.5 text-sm font-semibold text-white hover:bg-[#066B63]"
            >
              Back to doctors
            </Link>
          }
        />
      </AnimatedPage>
    );
  }

  if (detailQuery.isPending) {
    return (
      <div className="space-y-6" aria-busy="true" aria-label="Loading doctor profile">
        <SkeletonLoader className="h-36 w-full" />
        <SkeletonLoader className="h-44 w-full" />
      </div>
    );
  }

  if (detailQuery.isError || !detailQuery.data) {
    const isNotFound =
      detailQuery.error instanceof ApiRequestError && detailQuery.error.statusCode === 404;

    if (isNotFound) {
      return (
        <AnimatedPage>
          <EmptyState
            title="Doctor not found"
            description="This doctor is either inactive or not currently listed in the patient directory."
            action={
              <Link
                to="/doctors"
                className="inline-flex min-h-[44px] items-center justify-center rounded-xl bg-[#087F75] px-4 py-2.5 text-sm font-semibold text-white hover:bg-[#066B63]"
              >
                Back to doctors
              </Link>
            }
          />
        </AnimatedPage>
      );
    }

    return (
      <ErrorState
        title="Unable to load doctor profile"
        description={
          detailQuery.error instanceof Error
            ? detailQuery.error.message
            : "Please check your connection and try again."
        }
        onRetry={() => void detailQuery.refetch()}
      />
    );
  }

  const doctor = detailQuery.data;

  return (
    <AnimatedPage className="space-y-6">
      <nav aria-label="Breadcrumb">
        <Link
          to="/doctors"
          className="inline-flex min-h-[36px] items-center gap-1.5 text-sm font-semibold text-[#087F75] hover:text-[#066B63]"
        >
          <span aria-hidden="true">&larr;</span>
          Back to doctors
        </Link>
      </nav>

      <section className="rounded-2xl border border-[#E2E8EB] bg-white p-6 shadow-2xs sm:p-7">
        <div className="flex flex-col gap-4 sm:flex-row sm:items-start">
          {doctor.profile_photo_url && !photoBroken ? (
            <img
              src={
                doctor.profile_photo_url.startsWith("/api/")
                  ? `${import.meta.env.VITE_API_BASE_URL || "http://127.0.0.1:8000"}${doctor.profile_photo_url}`
                  : doctor.profile_photo_url
              }
              alt={doctor.full_name}
              onError={() => setPhotoBroken(true)}
              className="h-14 w-14 shrink-0 rounded-full border border-[#E2E8EB] bg-white object-cover"
            />
          ) : (
            <Avatar name={doctor.full_name} size="lg" />
          )}
          <div className="min-w-0 flex-1 space-y-2">
            <div className="flex flex-wrap items-center gap-2">
              <h1 className="text-2xl font-bold tracking-tight text-[#12304A] sm:text-3xl">
                {doctor.full_name}
              </h1>
              {doctor.is_online_enabled && (
                <span className="inline-flex rounded-full bg-[#EAF7F5] px-3 py-1 text-xs font-semibold text-[#087F75]">
                  Telehealth enabled
                </span>
              )}
            </div>
            {doctor.qualifications && (
              <p className="text-sm font-medium text-[#526575]">{doctor.qualifications}</p>
            )}
            <div className="flex flex-wrap gap-3 text-xs text-[#526575]">
              {doctor.experience_years !== null && (
                <span>{doctor.experience_years} years of experience</span>
              )}
              {doctor.languages_spoken.length > 0 && (
                <span>Languages: {doctor.languages_spoken.join(", ")}</span>
              )}
            </div>
            {doctor.profile_summary && (
              <p className="max-w-3xl pt-1 text-sm leading-relaxed text-[#526575]">
                {doctor.profile_summary}
              </p>
            )}
          </div>
        </div>
      </section>

      <div className="grid gap-6 lg:grid-cols-2">
        <section className="rounded-2xl border border-[#E2E8EB] bg-white p-6 shadow-2xs">
          <h2 className="text-base font-semibold text-[#12304A]">Hospital affiliations</h2>
          {doctor.hospitals.length > 0 ? (
            <ul className="mt-4 space-y-2.5">
              {doctor.hospitals.map((hosp) => (
                <li
                  key={hosp.hospital_id}
                  className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-[#E2E8EB] bg-[#F5F8FA] p-3.5"
                >
                  <div>
                    <Link
                      to={`/hospitals/${hosp.hospital_id}`}
                      className="text-sm font-semibold text-[#087F75] hover:underline"
                    >
                      {hosp.hospital_name}
                    </Link>
                    <p className="text-xs text-[#526575]">
                      {hosp.is_online_enabled ? "In-person & Online" : "In-person"}
                    </p>
                  </div>
                  <Link
                    to={`/appointments?doctor_id=${doctor.doctor_id}&hospital_id=${hosp.hospital_id}`}
                    className="inline-flex min-h-[36px] items-center justify-center rounded-lg bg-[#087F75] px-3 py-1.5 text-xs font-semibold text-white hover:bg-[#066B63]"
                  >
                    Book appointment
                  </Link>
                </li>
              ))}
            </ul>
          ) : (
            <p className="mt-3 text-sm text-[#5F7180]">No active hospital affiliations listed.</p>
          )}
        </section>

        <section className="rounded-2xl border border-[#E2E8EB] bg-white p-6 shadow-2xs">
          <h2 className="text-base font-semibold text-[#12304A]">
            Departments &amp; specializations
          </h2>
          {doctor.departments.length === 0 && doctor.specializations.length === 0 ? (
            <p className="mt-3 text-sm text-[#5F7180]">
              No departments or specializations listed.
            </p>
          ) : (
            <div className="mt-4 space-y-4">
              {doctor.departments.length > 0 && (
                <div>
                  <h3 className="text-xs font-semibold uppercase tracking-wider text-[#526575]">
                    Departments
                  </h3>
                  <div className="mt-2 flex flex-wrap gap-2">
                    {doctor.departments.map((dept) => (
                      <span
                        key={dept.department_id}
                        className="rounded-lg border border-[#E2E8EB] bg-[#F5F8FA] px-2.5 py-1 text-xs font-medium text-[#12304A]"
                      >
                        {dept.department_name}
                      </span>
                    ))}
                  </div>
                </div>
              )}
              {doctor.specializations.length > 0 && (
                <div>
                  <h3 className="text-xs font-semibold uppercase tracking-wider text-[#526575]">
                    Specializations
                  </h3>
                  <div className="mt-2 flex flex-wrap gap-2">
                    {doctor.specializations.map((spec) => (
                      <span
                        key={spec.specialization_id}
                        className="rounded-lg border border-[#087F75]/25 bg-[#EAF7F5] px-2.5 py-1 text-xs font-medium text-[#087F75]"
                      >
                        {spec.specialization_name}
                      </span>
                    ))}
                  </div>
                </div>
              )}
            </div>
          )}
        </section>
      </div>
    </AnimatedPage>
  );
}
