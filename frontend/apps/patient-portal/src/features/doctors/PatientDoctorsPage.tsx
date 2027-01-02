import { ApiRequestError } from "@mediconnect/api-client";
import { useQuery } from "@tanstack/react-query";
import { useEffect, useMemo, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { AnimatedPage, SkeletonLoader } from "../../components/Motion";
import { ArrowRightIcon, StethoscopeIcon } from "../../components/ui/Icons";
import { Avatar, Button, EmptyState, ErrorState } from "../../components/ui/Primitives";
import { patientApiClient } from "../../lib/api";

const PAGE_SIZE = 12;

function DoctorAvatar({
  photoUrl,
  fullName,
}: {
  photoUrl?: string | null;
  fullName: string;
}) {
  const [broken, setBroken] = useState(false);
  if (photoUrl && !broken) {
    const src = photoUrl.startsWith("/api/")
      ? `${import.meta.env.VITE_API_BASE_URL || "http://127.0.0.1:8000"}${photoUrl}`
      : photoUrl;
    return (
      <img
        src={src}
        alt={fullName}
        onError={() => setBroken(true)}
        className="h-12 w-12 shrink-0 rounded-full border border-[#E2E8EB] bg-white object-cover"
      />
    );
  }
  return <Avatar name={fullName} size="lg" />;
}

export function PatientDoctorsPage() {
  const [searchParams, setSearchParams] = useSearchParams();

  const urlQ = searchParams.get("q") ?? "";
  const urlHospitalId = searchParams.get("hospital_id") ?? "";
  const urlDeptId = searchParams.get("department_id") ?? "";
  const urlSpecId = searchParams.get("specialization_id") ?? "";
  const urlOnlineOnly = searchParams.get("online_only") === "true";
  const rawPage = Number.parseInt(searchParams.get("page") ?? "1", 10);
  const currentPage = Number.isFinite(rawPage) && rawPage >= 1 ? rawPage : 1;

  const [searchInput, setSearchInput] = useState(urlQ);

  useEffect(() => {
    setSearchInput(urlQ);
  }, [urlQ]);

  useEffect(() => {
    const timer = window.setTimeout(() => {
      const trimmed = searchInput.trim();
      if (trimmed === urlQ) return;
      const next = new URLSearchParams(searchParams);
      if (trimmed) {
        next.set("q", trimmed);
      } else {
        next.delete("q");
      }
      next.delete("page");
      setSearchParams(next, { replace: true });
    }, 300);
    return () => window.clearTimeout(timer);
  }, [searchInput, searchParams, setSearchParams, urlQ]);

  const parsedHospitalId = /^\d+$/.test(urlHospitalId)
    ? Number.parseInt(urlHospitalId, 10)
    : undefined;
  const parsedDeptId = /^\d+$/.test(urlDeptId) ? Number.parseInt(urlDeptId, 10) : undefined;
  const parsedSpecId = /^\d+$/.test(urlSpecId) ? Number.parseInt(urlSpecId, 10) : undefined;

  const queryParams = useMemo(
    () => ({
      q: urlQ || undefined,
      hospital_id: parsedHospitalId,
      department_id: parsedDeptId,
      specialization_id: parsedSpecId,
      online_only: urlOnlineOnly || undefined,
      page: currentPage,
      page_size: PAGE_SIZE,
    }),
    [urlQ, parsedHospitalId, parsedDeptId, parsedSpecId, urlOnlineOnly, currentPage],
  );

  const doctorsQuery = useQuery({
    queryKey: ["patient-doctors", queryParams],
    queryFn: ({ signal }) => patientApiClient.listPatientDoctors(queryParams, { signal }),
    retry: false,
  });

  const updateFilter = (key: string, value: string) => {
    const next = new URLSearchParams(searchParams);
    if (value) {
      next.set(key, value);
    } else {
      next.delete(key);
    }
    next.delete("page");
    setSearchParams(next);
  };

  const setPage = (nextPage: number) => {
    const next = new URLSearchParams(searchParams);
    if (nextPage <= 1) {
      next.delete("page");
    } else {
      next.set("page", String(nextPage));
    }
    setSearchParams(next);
  };

  const clearAllFilters = () => {
    setSearchInput("");
    setSearchParams(new URLSearchParams());
  };

  const hasActiveFilters = Boolean(
    urlQ || parsedHospitalId || parsedDeptId || parsedSpecId || urlOnlineOnly,
  );

  const filters = doctorsQuery.data?.filters;
  const items = doctorsQuery.data?.items ?? [];
  const meta = doctorsQuery.data?.meta;

  return (
    <AnimatedPage className="space-y-6">
      <section className="rounded-2xl border border-[#E2E8EB] bg-white p-6 shadow-2xs sm:p-7">
        <p className="text-xs font-semibold uppercase tracking-wider text-[#087F75]">
          Clinical Specialists
        </p>
        <h1 className="mt-1.5 text-2xl font-bold tracking-tight text-[#12304A] sm:text-3xl">
          Find a doctor
        </h1>
        <p className="mt-1.5 max-w-2xl text-sm leading-relaxed text-[#526575]">
          Browse active doctors across participating MediConnect hospitals by specialty, department,
          or consultation mode.
        </p>
      </section>

      <section
        aria-label="Doctor search and filters"
        className="rounded-2xl border border-[#E2E8EB] bg-white p-5 shadow-2xs"
      >
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-5">
          <div className="sm:col-span-2 lg:col-span-2">
            <label htmlFor="doctor-search" className="block text-xs font-semibold text-[#526575]">
              Search by doctor name
            </label>
            <input
              id="doctor-search"
              type="search"
              value={searchInput}
              onChange={(e) => setSearchInput(e.target.value)}
              placeholder="e.g. Dr. Nair, Sharma..."
              className="mt-1.5 block min-h-[44px] w-full rounded-xl border border-[#D4DFE5] bg-white px-3.5 py-2 text-sm text-[#12304A] focus:border-[#087F75] focus:outline-none focus:ring-2 focus:ring-[#087F75]/20"
            />
          </div>

          <div>
            <label
              htmlFor="doctor-filter-hospital"
              className="block text-xs font-semibold text-[#526575]"
            >
              Hospital
            </label>
            <select
              id="doctor-filter-hospital"
              value={parsedHospitalId ? String(parsedHospitalId) : ""}
              onChange={(e) => updateFilter("hospital_id", e.target.value)}
              className="mt-1.5 block min-h-[44px] w-full rounded-xl border border-[#D4DFE5] bg-white px-3 py-2 text-sm text-[#12304A] focus:border-[#087F75] focus:outline-none focus:ring-2 focus:ring-[#087F75]/20"
            >
              <option value="">All hospitals</option>
              {(filters?.hospitals ?? []).map((hosp) => (
                <option key={hosp.hospital_id} value={String(hosp.hospital_id)}>
                  {hosp.hospital_name}
                </option>
              ))}
            </select>
          </div>

          <div>
            <label
              htmlFor="doctor-filter-department"
              className="block text-xs font-semibold text-[#526575]"
            >
              Department
            </label>
            <select
              id="doctor-filter-department"
              value={parsedDeptId ? String(parsedDeptId) : ""}
              onChange={(e) => updateFilter("department_id", e.target.value)}
              className="mt-1.5 block min-h-[44px] w-full rounded-xl border border-[#D4DFE5] bg-white px-3 py-2 text-sm text-[#12304A] focus:border-[#087F75] focus:outline-none focus:ring-2 focus:ring-[#087F75]/20"
            >
              <option value="">All departments</option>
              {(filters?.departments ?? []).map((dept) => (
                <option key={dept.department_id} value={String(dept.department_id)}>
                  {dept.department_name}
                </option>
              ))}
            </select>
          </div>

          <div>
            <label
              htmlFor="doctor-filter-specialization"
              className="block text-xs font-semibold text-[#526575]"
            >
              Specialization
            </label>
            <select
              id="doctor-filter-specialization"
              value={parsedSpecId ? String(parsedSpecId) : ""}
              onChange={(e) => updateFilter("specialization_id", e.target.value)}
              className="mt-1.5 block min-h-[44px] w-full rounded-xl border border-[#D4DFE5] bg-white px-3 py-2 text-sm text-[#12304A] focus:border-[#087F75] focus:outline-none focus:ring-2 focus:ring-[#087F75]/20"
            >
              <option value="">All specializations</option>
              {(filters?.specializations ?? []).map((spec) => (
                <option key={spec.specialization_id} value={String(spec.specialization_id)}>
                  {spec.specialization_name}
                </option>
              ))}
            </select>
          </div>
        </div>

        <div className="mt-3 flex flex-wrap items-center justify-between gap-3 border-t border-[#E2E8EB] pt-3">
          <div className="flex flex-wrap items-center gap-4">
            <label className="inline-flex cursor-pointer items-center gap-2 text-xs font-medium text-[#12304A]">
              <input
                type="checkbox"
                checked={urlOnlineOnly}
                onChange={(e) => updateFilter("online_only", e.target.checked ? "true" : "")}
                className="h-4 w-4 rounded border-[#D4DFE5] text-[#087F75] focus:ring-[#087F75]"
              />
              Online telehealth available
            </label>
            {meta && (
              <p className="text-xs font-medium text-[#526575]">
                Showing {items.length} of {meta.total_items} doctor
                {meta.total_items === 1 ? "" : "s"}
              </p>
            )}
          </div>

          {hasActiveFilters && (
            <Button
              variant="ghost"
              onClick={clearAllFilters}
              className="min-h-[36px] px-3 py-1 text-xs"
            >
              Clear filters
            </Button>
          )}
        </div>
      </section>

      {doctorsQuery.isPending ? (
        <div
          className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3"
          aria-busy="true"
          aria-label="Loading doctors"
        >
          {Array.from({ length: 6 }).map((_, idx) => (
            <SkeletonLoader key={idx} className="h-56 w-full" />
          ))}
        </div>
      ) : doctorsQuery.isError ? (
        <ErrorState
          title="Unable to load doctors"
          description={
            doctorsQuery.error instanceof ApiRequestError
              ? doctorsQuery.error.message
              : doctorsQuery.error instanceof Error
                ? doctorsQuery.error.message
                : "Please check your connection and try again."
          }
          onRetry={() => void doctorsQuery.refetch()}
        />
      ) : items.length === 0 ? (
        hasActiveFilters ? (
          <EmptyState
            title="No doctors match your filters"
            description="Try adjusting your search or clearing filters to view available doctors."
            action={
              <Button variant="secondary" onClick={clearAllFilters}>
                Clear filters
              </Button>
            }
          />
        ) : (
          <EmptyState
            title="No doctors available yet"
            description="Active doctors will appear here once they are onboarded at participating hospitals."
          />
        )
      ) : (
        <>
          <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">
            {items.map((doc) => (
              <article
                key={doc.doctor_id}
                className="flex flex-col justify-between rounded-2xl border border-[#E2E8EB] bg-white p-5 shadow-2xs transition-colors hover:border-[#CFD9DF]"
              >
                <div className="space-y-3.5">
                  <div className="flex items-start gap-3.5">
                    <DoctorAvatar photoUrl={doc.profile_photo_url} fullName={doc.full_name} />
                    <div className="min-w-0 flex-1">
                      <h2 className="truncate text-base font-semibold text-[#12304A]">
                        {doc.full_name}
                      </h2>
                      {doc.qualifications && (
                        <p className="truncate text-xs font-medium text-[#526575]">
                          {doc.qualifications}
                        </p>
                      )}
                      <div className="mt-1.5 flex flex-wrap items-center gap-1.5">
                        {doc.experience_years !== null && (
                          <span className="inline-flex rounded-full bg-[#F5F8FA] px-2.5 py-0.5 text-[11px] font-medium text-[#12304A]">
                            {doc.experience_years} yrs experience
                          </span>
                        )}
                        {doc.is_online_enabled && (
                          <span className="inline-flex rounded-full bg-[#EAF7F5] px-2.5 py-0.5 text-[11px] font-semibold text-[#087F75]">
                            Telehealth
                          </span>
                        )}
                      </div>
                    </div>
                  </div>

                  {doc.hospitals.length > 0 && (
                    <p className="text-xs text-[#526575]">
                      <span className="font-semibold text-[#12304A]">Hospitals:</span>{" "}
                      {doc.hospitals.map((h) => h.hospital_name).join(", ")}
                    </p>
                  )}

                  {doc.specializations.length > 0 && (
                    <div className="flex flex-wrap gap-1.5">
                      {doc.specializations.slice(0, 3).map((spec) => (
                        <span
                          key={spec.specialization_id}
                          className="inline-flex rounded-lg border border-[#E2E8EB] bg-[#F5F8FA] px-2.5 py-1 text-xs font-medium text-[#12304A]"
                        >
                          {spec.specialization_name}
                        </span>
                      ))}
                    </div>
                  )}
                </div>

                <div className="mt-5 flex items-center justify-between border-t border-[#E2E8EB] pt-3.5">
                  <span className="inline-flex items-center gap-1.5 text-xs text-[#526575]">
                    <StethoscopeIcon className="h-3.5 w-3.5 text-[#087F75]" />
                    {doc.languages_spoken.length > 0
                      ? doc.languages_spoken.slice(0, 2).join(", ")
                      : "In-person care"}
                  </span>
                  <Link
                    to={`/doctors/${doc.doctor_id}`}
                    className="inline-flex min-h-[36px] items-center gap-1.5 rounded-lg px-2.5 py-1.5 text-sm font-semibold text-[#087F75] hover:bg-[#EAF7F5]/60 hover:text-[#066B63]"
                  >
                    View profile
                    <ArrowRightIcon className="h-4 w-4" />
                  </Link>
                </div>
              </article>
            ))}
          </div>

          {meta && meta.total_pages > 1 && (
            <nav
              aria-label="Doctors pagination"
              className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-[#E2E8EB] bg-white px-5 py-3.5 shadow-2xs"
            >
              <p className="text-xs font-medium text-[#526575]">
                Page {meta.page} of {meta.total_pages}
              </p>
              <div className="flex items-center gap-2">
                <Button
                  variant="secondary"
                  disabled={!meta.has_previous}
                  onClick={() => setPage(meta.page - 1)}
                  className="min-h-[38px] px-3.5 py-1.5 text-xs"
                >
                  Previous
                </Button>
                <Button
                  variant="secondary"
                  disabled={!meta.has_next}
                  onClick={() => setPage(meta.page + 1)}
                  className="min-h-[38px] px-3.5 py-1.5 text-xs"
                >
                  Next
                </Button>
              </div>
            </nav>
          )}
        </>
      )}
    </AnimatedPage>
  );
}
