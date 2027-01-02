import { ApiRequestError } from "@mediconnect/api-client";
import type { PatientHospitalDirectoryItem } from "@mediconnect/shared-types";
import { useQuery } from "@tanstack/react-query";
import { useEffect, useMemo, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { AnimatedPage, SkeletonLoader } from "../../components/Motion";
import { ArrowRightIcon, HospitalIcon } from "../../components/ui/Icons";
import { Button, EmptyState, ErrorState } from "../../components/ui/Primitives";
import { patientApiClient } from "../../lib/api";

const PAGE_SIZE = 12;

function resolveHospitalLogoUrl(raw: string | null | undefined): string | null {
  if (!raw) return null;
  const trimmed = raw.trim();
  if (trimmed.startsWith("/api/v1/hospital/public/")) {
    const base = import.meta.env.VITE_API_BASE_URL || "http://127.0.0.1:8000";
    return `${base}${trimmed}`;
  }
  try {
    const parsed = new URL(trimmed);
    return parsed.protocol === "http:" || parsed.protocol === "https:" ? trimmed : null;
  } catch {
    return null;
  }
}

function HospitalLogo({
  logoUrl,
  hospitalName,
}: {
  logoUrl: string | null;
  hospitalName: string;
}) {
  const [broken, setBroken] = useState(false);
  const resolved = resolveHospitalLogoUrl(logoUrl);

  if (resolved && !broken) {
    return (
      <img
        src={resolved}
        alt={`${hospitalName} photo`}
        onError={() => setBroken(true)}
        className="aspect-square h-20 w-20 shrink-0 rounded-xl border border-[#E2E8EB] bg-white object-cover shadow-2xs"
      />
    );
  }

  return (
    <div className="flex aspect-square h-20 w-20 shrink-0 items-center justify-center rounded-xl border border-[#087F75]/15 bg-[#EAF7F5] text-[#087F75]">
      <HospitalIcon className="h-8 w-8" />
    </div>
  );
}

function formatLocation(hospital: PatientHospitalDirectoryItem): string | null {
  const parts = [hospital.city, hospital.district, hospital.state].filter(
    (part): part is string => Boolean(part && part.trim()),
  );
  return parts.length > 0 ? parts.join(", ") : null;
}

export function PatientHospitalsPage() {
  const [searchParams, setSearchParams] = useSearchParams();

  const urlQ = searchParams.get("q") ?? "";
  const urlCity = searchParams.get("city") ?? "";
  const urlDistrict = searchParams.get("district") ?? "";
  const urlType = searchParams.get("hospital_type") ?? "";
  const urlDeptId = searchParams.get("department_id") ?? "";
  const urlSpecId = searchParams.get("specialization_id") ?? "";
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

  const parsedDeptId = /^\d+$/.test(urlDeptId) ? Number.parseInt(urlDeptId, 10) : undefined;
  const parsedSpecId = /^\d+$/.test(urlSpecId) ? Number.parseInt(urlSpecId, 10) : undefined;

  const queryParams = useMemo(
    () => ({
      q: urlQ || undefined,
      city: urlCity || undefined,
      district: urlDistrict || undefined,
      hospital_type: urlType || undefined,
      department_id: parsedDeptId,
      specialization_id: parsedSpecId,
      page: currentPage,
      page_size: PAGE_SIZE,
    }),
    [urlQ, urlCity, urlDistrict, urlType, parsedDeptId, parsedSpecId, currentPage],
  );

  const hospitalsQuery = useQuery({
    queryKey: ["patient-hospitals", queryParams],
    queryFn: ({ signal }) => patientApiClient.listPatientHospitals(queryParams, { signal }),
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
    urlQ || urlCity || urlDistrict || urlType || parsedDeptId || parsedSpecId,
  );

  const filters = hospitalsQuery.data?.filters;
  const items = hospitalsQuery.data?.items ?? [];
  const meta = hospitalsQuery.data?.meta;

  return (
    <AnimatedPage className="space-y-6">
      <section className="rounded-2xl border border-[#E2E8EB] bg-white p-6 shadow-2xs sm:p-7">
        <p className="text-xs font-semibold uppercase tracking-wider text-[#087F75]">
          Participating Network
        </p>
        <h1 className="mt-1.5 text-2xl font-bold tracking-tight text-[#12304A] sm:text-3xl">
          Explore hospitals
        </h1>
        <p className="mt-1.5 max-w-2xl text-sm leading-relaxed text-[#526575]">
          Find participating healthcare providers and explore their available departments and
          specializations.
        </p>
      </section>

      {/* Search & Filters */}
      <section
        aria-label="Hospital search and filters"
        className="rounded-2xl border border-[#E2E8EB] bg-white p-5 shadow-2xs"
      >
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-6">
          <div className="sm:col-span-2 lg:col-span-2">
            <label htmlFor="hospital-search" className="block text-xs font-semibold text-[#526575]">
              Search by hospital name
            </label>
            <input
              id="hospital-search"
              type="search"
              value={searchInput}
              onChange={(e) => setSearchInput(e.target.value)}
              placeholder="e.g. City Care, Apollo..."
              className="mt-1.5 block min-h-[44px] w-full rounded-xl border border-[#D4DFE5] bg-white px-3.5 py-2 text-sm text-[#12304A] focus:border-[#087F75] focus:outline-none focus:ring-2 focus:ring-[#087F75]/20"
            />
          </div>

          <div>
            <label htmlFor="filter-city" className="block text-xs font-semibold text-[#526575]">
              City
            </label>
            <select
              id="filter-city"
              value={urlCity}
              onChange={(e) => updateFilter("city", e.target.value)}
              className="mt-1.5 block min-h-[44px] w-full rounded-xl border border-[#D4DFE5] bg-white px-3 py-2 text-sm text-[#12304A] focus:border-[#087F75] focus:outline-none focus:ring-2 focus:ring-[#087F75]/20"
            >
              <option value="">All cities</option>
              {(filters?.cities ?? []).map((city) => (
                <option key={city} value={city}>
                  {city}
                </option>
              ))}
            </select>
          </div>

          <div>
            <label htmlFor="filter-type" className="block text-xs font-semibold text-[#526575]">
              Hospital type
            </label>
            <select
              id="filter-type"
              value={urlType}
              onChange={(e) => updateFilter("hospital_type", e.target.value)}
              className="mt-1.5 block min-h-[44px] w-full rounded-xl border border-[#D4DFE5] bg-white px-3 py-2 text-sm text-[#12304A] focus:border-[#087F75] focus:outline-none focus:ring-2 focus:ring-[#087F75]/20"
            >
              <option value="">All types</option>
              {(filters?.hospital_types ?? []).map((type) => (
                <option key={type} value={type}>
                  {type}
                </option>
              ))}
            </select>
          </div>

          <div>
            <label
              htmlFor="filter-department"
              className="block text-xs font-semibold text-[#526575]"
            >
              Department
            </label>
            <select
              id="filter-department"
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
              htmlFor="filter-specialization"
              className="block text-xs font-semibold text-[#526575]"
            >
              Specialization
            </label>
            <select
              id="filter-specialization"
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

        {(filters?.districts.length || hasActiveFilters) && (
          <div className="mt-3 flex flex-wrap items-center justify-between gap-3 border-t border-[#E2E8EB] pt-3">
            <div className="flex flex-wrap items-center gap-3">
              {Boolean(filters?.districts.length) && (
                <div className="flex items-center gap-2">
                  <label htmlFor="filter-district" className="text-xs font-semibold text-[#526575]">
                    District:
                  </label>
                  <select
                    id="filter-district"
                    value={urlDistrict}
                    onChange={(e) => updateFilter("district", e.target.value)}
                    className="min-h-[36px] rounded-lg border border-[#D4DFE5] bg-white px-2.5 py-1 text-xs text-[#12304A] focus:border-[#087F75] focus:outline-none focus:ring-2 focus:ring-[#087F75]/20"
                  >
                    <option value="">All districts</option>
                    {filters?.districts.map((dist) => (
                      <option key={dist} value={dist}>
                        {dist}
                      </option>
                    ))}
                  </select>
                </div>
              )}
              {meta && (
                <p className="text-xs font-medium text-[#526575]">
                  Showing {items.length} of {meta.total_items} hospital
                  {meta.total_items === 1 ? "" : "s"}
                </p>
              )}
            </div>

            {hasActiveFilters && (
              <Button variant="ghost" onClick={clearAllFilters} className="min-h-[36px] px-3 py-1 text-xs">
                Clear filters
              </Button>
            )}
          </div>
        )}
      </section>

      {/* Results */}
      {hospitalsQuery.isPending ? (
        <div
          className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3"
          aria-busy="true"
          aria-label="Loading hospitals"
        >
          {Array.from({ length: 6 }).map((_, idx) => (
            <SkeletonLoader key={idx} className="h-56 w-full" />
          ))}
        </div>
      ) : hospitalsQuery.isError ? (
        <ErrorState
          title="Unable to load hospitals"
          description={
            hospitalsQuery.error instanceof ApiRequestError
              ? hospitalsQuery.error.message
              : hospitalsQuery.error instanceof Error
                ? hospitalsQuery.error.message
                : "Please check your connection and try again."
          }
          onRetry={() => void hospitalsQuery.refetch()}
        />
      ) : items.length === 0 ? (
        hasActiveFilters ? (
          <EmptyState
            title="No hospitals match your filters"
            description="Try adjusting your search term or clearing one or more filters to see available hospitals."
            action={
              <Button variant="secondary" onClick={clearAllFilters}>
                Clear filters
              </Button>
            }
          />
        ) : (
          <EmptyState
            title="No participating hospitals available"
            description="Active MediConnect hospitals will appear here once they are onboarded."
          />
        )
      ) : (
        <>
          <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">
            {items.map((hospital) => {
              const locationText = formatLocation(hospital);
              const visibleSpecs = hospital.specializations.slice(0, 3);
              const remainingSpecs = Math.max(0, hospital.specializations.length - visibleSpecs.length);

              return (
                <article
                  key={hospital.hospital_id}
                  className="flex flex-col justify-between rounded-2xl border border-[#E2E8EB] bg-white p-5 shadow-2xs transition-colors hover:border-[#CFD9DF]"
                >
                  <div className="space-y-3.5">
                    <div className="flex items-start gap-3.5">
                      <HospitalLogo
                        logoUrl={hospital.logo_url}
                        hospitalName={hospital.hospital_name}
                      />
                      <div className="min-w-0 flex-1">
                        <h2 className="truncate text-base font-semibold text-[#12304A]">
                          {hospital.hospital_name}
                        </h2>
                        <div className="mt-1 flex flex-wrap items-center gap-1.5">
                          {hospital.hospital_type && (
                            <span className="inline-flex rounded-full bg-[#EAF7F5] px-2.5 py-0.5 text-[11px] font-semibold text-[#087F75]">
                              {hospital.hospital_type}
                            </span>
                          )}
                          {locationText && (
                            <span className="text-xs text-[#526575]">{locationText}</span>
                          )}
                        </div>
                      </div>
                    </div>

                    {hospital.short_description && (
                      <p className="line-clamp-3 text-sm leading-relaxed text-[#526575]">
                        {hospital.short_description}
                      </p>
                    )}

                    {visibleSpecs.length > 0 && (
                      <div className="flex flex-wrap gap-1.5">
                        {visibleSpecs.map((spec) => (
                          <span
                            key={spec.specialization_id}
                            className="inline-flex rounded-lg border border-[#E2E8EB] bg-[#F5F8FA] px-2.5 py-1 text-xs font-medium text-[#12304A]"
                          >
                            {spec.specialization_name}
                          </span>
                        ))}
                        {remainingSpecs > 0 && (
                          <span className="inline-flex rounded-lg border border-[#E2E8EB] bg-white px-2.5 py-1 text-xs font-medium text-[#526575]">
                            +{remainingSpecs} more
                          </span>
                        )}
                      </div>
                    )}
                  </div>

                  <div className="mt-5 flex items-center justify-between border-t border-[#E2E8EB] pt-3.5">
                    <span className="text-xs text-[#526575]">
                      {hospital.departments.length} department
                      {hospital.departments.length === 1 ? "" : "s"}
                    </span>
                    <Link
                      to={`/hospitals/${hospital.hospital_id}`}
                      className="inline-flex min-h-[36px] items-center gap-1.5 rounded-lg px-2.5 py-1.5 text-sm font-semibold text-[#087F75] hover:bg-[#EAF7F5]/60 hover:text-[#066B63]"
                    >
                      View details
                      <ArrowRightIcon className="h-4 w-4" />
                    </Link>
                  </div>
                </article>
              );
            })}
          </div>

          {meta && meta.total_pages > 1 && (
            <nav
              aria-label="Hospitals pagination"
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
