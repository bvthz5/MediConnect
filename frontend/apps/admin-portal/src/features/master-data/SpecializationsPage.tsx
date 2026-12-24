import type { SpecializationResponse } from "@mediconnect/shared-types";
import { StatePanel, StatusBadge, useTenantContext } from "@mediconnect/ui";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { Link } from "react-router-dom";
import {
  addSpecialization,
  extractApiErrorMessage,
  fetchDepartments,
  fetchGlobalSpecializationCatalog,
  fetchSpecializations,
  masterDataKeys,
  type MasterDataStatusFilter,
  replaceSpecializationDepartments,
  setSpecializationActive,
  type SortDirection,
  type SpecializationSortBy,
  updateSpecialization,
} from "./masterDataApi";

const PAGE_SIZE = 10;

export function SpecializationsPage() {
  const queryClient = useQueryClient();
  const { selectedHospitalId: activeHospitalId, selectedHospital: activeHospital } =
    useTenantContext();

  const [search, setSearch] = useState("");
  const [statusFilter, setStatusFilter] = useState<MasterDataStatusFilter>("all");
  const [departmentFilter, setDepartmentFilter] = useState<number | null>(null);
  const [sortOption, setSortOption] = useState<"name_asc" | "name_desc" | "status_desc">(
    "name_asc",
  );
  const [page, setPage] = useState(1);

  const [banner, setBanner] = useState<{ kind: "success" | "error"; message: string } | null>(null);

  // Adopt Global Specialization modal state
  const [adoptOpen, setAdoptOpen] = useState(false);
  const [selectedCatalogSpecId, setSelectedCatalogSpecId] = useState<number | "">("");
  const [selectedAddDeptIds, setSelectedAddDeptIds] = useState<number[]>([]);

  // Create / Edit Hospital-Specific Specialization modal state
  const [localModalOpen, setLocalModalOpen] = useState(false);
  const [editingLocalSpec, setEditingLocalSpec] = useState<SpecializationResponse | null>(null);
  const [localName, setLocalName] = useState("");
  const [localDescription, setLocalDescription] = useState("");
  const [localIsActive, setLocalIsActive] = useState(true);
  const [localDeptIds, setLocalDeptIds] = useState<number[]>([]);
  const [localFormError, setLocalFormError] = useState<string | null>(null);

  // Specialization Details & Department Association modal state
  const [detailSpec, setDetailSpec] = useState<SpecializationResponse | null>(null);
  const [draftSpecDeptIds, setDraftSpecDeptIds] = useState<number[]>([]);
  const [detailError, setDetailError] = useState<string | null>(null);
  const [detailNotice, setDetailNotice] = useState<string | null>(null);

  // Activate / Deactivate confirmation modal state
  const [confirmToggle, setConfirmToggle] = useState<{
    specialization: SpecializationResponse;
    nextActive: boolean;
  } | null>(null);

  const sortBy: SpecializationSortBy =
    sortOption === "status_desc" ? "is_active" : "specialization_name";
  const sortDir: SortDirection = sortOption === "name_asc" ? "asc" : "desc";

  const queryParams = {
    search,
    status: statusFilter,
    departmentId: departmentFilter,
    sortBy,
    sortDir,
    page,
    pageSize: PAGE_SIZE,
  };

  const specializationsQuery = useQuery({
    queryKey: masterDataKeys.specializations(activeHospitalId, queryParams),
    queryFn: () => fetchSpecializations(queryParams),
    enabled: activeHospitalId !== null,
  });

  const departmentsQuery = useQuery({
    queryKey: masterDataKeys.departments(activeHospitalId, {
      search: "",
      status: "active",
      sortBy: "department_name",
      sortDir: "asc",
      page: 1,
      pageSize: 100,
    }),
    queryFn: () =>
      fetchDepartments({
        search: "",
        status: "active",
        sortBy: "department_name",
        sortDir: "asc",
        page: 1,
        pageSize: 100,
      }),
    enabled: activeHospitalId !== null,
  });

  const catalogQuery = useQuery({
    queryKey: masterDataKeys.specializationCatalog(activeHospitalId),
    queryFn: fetchGlobalSpecializationCatalog,
    enabled: activeHospitalId !== null && adoptOpen,
  });

  const invalidateSpecializations = async () => {
    await queryClient.invalidateQueries({
      queryKey: masterDataKeys.specializationsAll(activeHospitalId),
    });
    await queryClient.invalidateQueries({
      queryKey: masterDataKeys.departmentsAll(activeHospitalId),
    });
    await queryClient.invalidateQueries({
      queryKey: masterDataKeys.specializationCatalog(activeHospitalId),
    });
  };

  const adoptMutation = useMutation({
    mutationFn: (payload: { specialization_id: number; department_ids: number[] }) =>
      addSpecialization(payload),
    onSuccess: async (created) => {
      await invalidateSpecializations();
      setAdoptOpen(false);
      setSelectedCatalogSpecId("");
      setSelectedAddDeptIds([]);
      setBanner({
        kind: "success",
        message: `Global specialization "${created.specialization_name}" adopted for hospital.`,
      });
    },
  });

  const createLocalMutation = useMutation({
    mutationFn: (payload: {
      specialization_name: string;
      description: string | null;
      is_active: boolean;
      department_ids: number[];
    }) => addSpecialization(payload),
    onSuccess: async (created) => {
      await invalidateSpecializations();
      setLocalModalOpen(false);
      setEditingLocalSpec(null);
      setLocalFormError(null);
      setBanner({
        kind: "success",
        message: `Hospital specialization "${created.specialization_name}" created.`,
      });
    },
    onError: (err) => {
      setLocalFormError(
        extractApiErrorMessage(err, "Unable to create hospital specialization."),
      );
    },
  });

  const updateLocalMutation = useMutation({
    mutationFn: (input: {
      specializationId: number;
      specialization_name: string;
      description: string | null;
      is_active: boolean;
      department_ids: number[];
    }) =>
      updateSpecialization(input.specializationId, {
        specialization_name: input.specialization_name,
        description: input.description,
        is_active: input.is_active,
        department_ids: input.department_ids,
      }),
    onSuccess: async (updated) => {
      await invalidateSpecializations();
      setLocalModalOpen(false);
      setEditingLocalSpec(null);
      setLocalFormError(null);
      if (detailSpec?.specialization_id === updated.specialization_id) {
        setDetailSpec(updated);
        setDraftSpecDeptIds((updated.departments ?? []).map((d) => d.department_id));
      }
      setBanner({
        kind: "success",
        message: `Hospital specialization "${updated.specialization_name}" updated.`,
      });
    },
    onError: (err) => {
      setLocalFormError(
        extractApiErrorMessage(err, "Unable to update hospital specialization."),
      );
    },
  });

  const updateDeptsMutation = useMutation({
    mutationFn: (input: { specializationId: number; departmentIds: number[] }) =>
      replaceSpecializationDepartments(input.specializationId, input.departmentIds),
    onSuccess: async (updated) => {
      await invalidateSpecializations();
      setDetailSpec(updated);
      setDraftSpecDeptIds((updated.departments ?? []).map((d) => d.department_id));
      setDetailError(null);
      setDetailNotice(`Saved department links for "${updated.specialization_name}".`);
      setBanner({
        kind: "success",
        message: `Updated department associations for "${updated.specialization_name}".`,
      });
    },
    onError: (err) => {
      const msg = extractApiErrorMessage(err, "Unable to update department associations.");
      setDetailError(msg);
      setDetailNotice(null);
    },
  });

  const toggleMutation = useMutation({
    mutationFn: (input: { specializationId: number; nextActive: boolean }) =>
      setSpecializationActive(input.specializationId, input.nextActive),
    onSuccess: async (updated) => {
      await invalidateSpecializations();
      if (detailSpec?.specialization_id === updated.specialization_id) {
        setDetailSpec(updated);
      }
      setConfirmToggle(null);
      setBanner({
        kind: "success",
        message: `Specialization "${updated.specialization_name}" ${updated.is_active ? "activated" : "deactivated"}.`,
      });
    },
    onError: (err) => {
      setConfirmToggle(null);
      setBanner({
        kind: "error",
        message: extractApiErrorMessage(err, "Unable to update specialization status."),
      });
    },
  });

  const openDetailModal = (spec: SpecializationResponse) => {
    setDetailSpec(spec);
    setDraftSpecDeptIds((spec.departments ?? []).map((d) => d.department_id));
    setDetailError(null);
    setDetailNotice(null);
  };

  const openCreateLocalModal = () => {
    setBanner(null);
    setEditingLocalSpec(null);
    setLocalName("");
    setLocalDescription("");
    setLocalIsActive(true);
    setLocalDeptIds([]);
    setLocalFormError(null);
    setLocalModalOpen(true);
  };

  const openEditLocalModal = (spec: SpecializationResponse) => {
    setBanner(null);
    setEditingLocalSpec(spec);
    setLocalName(spec.specialization_name);
    setLocalDescription(spec.description ?? "");
    setLocalIsActive(spec.is_active);
    setLocalDeptIds((spec.departments ?? []).map((d) => d.department_id));
    setLocalFormError(null);
    setLocalModalOpen(true);
  };

  const handleLocalSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    setLocalFormError(null);
    const trimmedName = localName.trim();
    if (trimmedName.length < 2) {
      setLocalFormError("Specialization name must be at least 2 characters.");
      return;
    }
    const cleanDesc = localDescription.trim() || null;
    if (editingLocalSpec) {
      updateLocalMutation.mutate({
        specializationId: editingLocalSpec.specialization_id,
        specialization_name: trimmedName,
        description: cleanDesc,
        is_active: localIsActive,
        department_ids: localDeptIds,
      });
    } else {
      createLocalMutation.mutate({
        specialization_name: trimmedName,
        description: cleanDesc,
        is_active: localIsActive,
        department_ids: localDeptIds,
      });
    }
  };

  const activeDepartments = departmentsQuery.data?.items ?? [];
  const activeDeptIdSet = new Set(activeDepartments.map((d) => d.department_id));
  const data = specializationsQuery.data;
  const totalCount = (data?.active_count ?? 0) + (data?.inactive_count ?? 0);

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h2 className="text-xl font-semibold text-slate-900">Clinical Specializations</h2>
          <p className="mt-1 text-sm text-slate-600">
            Adopt global specializations or manage hospital-specific specializations for{" "}
            <span className="font-medium text-slate-800">
              {activeHospital?.hospital_name ?? "the active hospital"}
            </span>
            .
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <button
            type="button"
            onClick={() => {
              setBanner(null);
              adoptMutation.reset();
              setSelectedCatalogSpecId("");
              setSelectedAddDeptIds([]);
              setAdoptOpen(true);
            }}
            className="rounded-lg border border-teal-700 bg-white px-4 py-2 text-sm font-medium text-teal-800 shadow-sm hover:bg-teal-50 focus:outline-none focus:ring-2 focus:ring-teal-500"
          >
            Adopt Global Specialization
          </button>
          <button
            type="button"
            onClick={openCreateLocalModal}
            className="rounded-lg bg-teal-700 px-4 py-2 text-sm font-medium text-white shadow-sm hover:bg-teal-800 focus:outline-none focus:ring-2 focus:ring-teal-500"
          >
            Create Hospital Specialization
          </button>
        </div>
      </div>

      {banner && (
        <div
          role={banner.kind === "error" ? "alert" : "status"}
          className={
            banner.kind === "error"
              ? "flex items-center justify-between rounded-lg border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-800"
              : "flex items-center justify-between rounded-lg border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm text-emerald-800"
          }
        >
          <span>{banner.message}</span>
          <button
            type="button"
            onClick={() => setBanner(null)}
            className="ml-4 text-xs font-medium underline"
          >
            Dismiss
          </button>
        </div>
      )}

      <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
        <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
          <p className="text-xs font-medium uppercase tracking-wide text-slate-500">
            Configured Specializations
          </p>
          <p className="mt-1 text-2xl font-semibold text-slate-900">{totalCount}</p>
        </div>
        <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
          <p className="text-xs font-medium uppercase tracking-wide text-slate-500">Active</p>
          <p className="mt-1 text-2xl font-semibold text-emerald-700">{data?.active_count ?? 0}</p>
        </div>
        <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
          <p className="text-xs font-medium uppercase tracking-wide text-slate-500">Inactive</p>
          <p className="mt-1 text-2xl font-semibold text-slate-600">{data?.inactive_count ?? 0}</p>
        </div>
      </div>

      <div className="flex flex-wrap items-center gap-3 rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
        <div className="min-w-[220px] flex-1">
          <label htmlFor="spec-search" className="sr-only">
            Search specializations
          </label>
          <input
            id="spec-search"
            name="specialization_search"
            type="search"
            value={search}
            onChange={(e) => {
              setSearch(e.target.value);
              setPage(1);
            }}
            placeholder="Search by specialization name..."
            className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm text-slate-900 placeholder:text-slate-400 focus:border-teal-600 focus:outline-none focus:ring-1 focus:ring-teal-600"
          />
        </div>
        <div>
          <label htmlFor="spec-department-filter" className="sr-only">
            Filter by department
          </label>
          <select
            id="spec-department-filter"
            name="specialization_department_filter"
            value={departmentFilter ?? ""}
            onChange={(e) => {
              setDepartmentFilter(e.target.value ? Number(e.target.value) : null);
              setPage(1);
            }}
            className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-800 focus:border-teal-600 focus:outline-none focus:ring-1 focus:ring-teal-600"
          >
            <option value="">All departments</option>
            {activeDepartments.map((dept) => (
              <option key={dept.department_id} value={dept.department_id}>
                {dept.department_name}
              </option>
            ))}
          </select>
        </div>
        <div>
          <label htmlFor="spec-status-filter" className="sr-only">
            Filter by status
          </label>
          <select
            id="spec-status-filter"
            name="specialization_status_filter"
            value={statusFilter}
            onChange={(e) => {
              setStatusFilter(e.target.value as MasterDataStatusFilter);
              setPage(1);
            }}
            className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-800 focus:border-teal-600 focus:outline-none focus:ring-1 focus:ring-teal-600"
          >
            <option value="all">All statuses</option>
            <option value="active">Active only</option>
            <option value="inactive">Inactive only</option>
          </select>
        </div>
        <div>
          <label htmlFor="spec-sort" className="sr-only">
            Sort specializations
          </label>
          <select
            id="spec-sort"
            name="specialization_sort"
            value={sortOption}
            onChange={(e) => {
              setSortOption(e.target.value as "name_asc" | "name_desc" | "status_desc");
              setPage(1);
            }}
            className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-800 focus:border-teal-600 focus:outline-none focus:ring-1 focus:ring-teal-600"
          >
            <option value="name_asc">Name (A–Z)</option>
            <option value="name_desc">Name (Z–A)</option>
            <option value="status_desc">Active first</option>
          </select>
        </div>
      </div>

      {specializationsQuery.isLoading ? (
        <StatePanel
          variant="loading"
          title="Loading specializations"
          description="Fetching hospital specializations..."
        />
      ) : specializationsQuery.isError ? (
        <StatePanel
          variant="error"
          title="Unable to load specializations"
          description={extractApiErrorMessage(
            specializationsQuery.error,
            "Failed to fetch hospital specializations.",
          )}
          action={
            <button
              type="button"
              onClick={() => void specializationsQuery.refetch()}
              className="rounded-lg bg-slate-900 px-3 py-1.5 text-xs font-medium text-white hover:bg-slate-800"
            >
              Retry
            </button>
          }
        />
      ) : !data || data.items.length === 0 ? (
        <StatePanel
          variant="empty"
          title="No specializations configured"
          description={
            search || statusFilter !== "all" || departmentFilter !== null
              ? "No specializations match your current search or filter."
              : "Adopt a global specialization or create a hospital-specific specialization to enable doctor discovery."
          }
          action={
            <div className="flex flex-wrap justify-center gap-2">
              <button
                type="button"
                onClick={() => setAdoptOpen(true)}
                className="rounded-lg border border-teal-700 bg-white px-3 py-1.5 text-xs font-medium text-teal-800 hover:bg-teal-50"
              >
                Adopt Global Specialization
              </button>
              <button
                type="button"
                onClick={openCreateLocalModal}
                className="rounded-lg bg-teal-700 px-3 py-1.5 text-xs font-medium text-white hover:bg-teal-800"
              >
                Create Hospital Specialization
              </button>
            </div>
          }
        />
      ) : (
        <div className="overflow-hidden rounded-xl border border-slate-200 bg-white shadow-sm">
          <div className="overflow-x-auto">
            <table className="min-w-full divide-y divide-slate-200 text-left text-sm">
              <thead className="bg-slate-50 text-xs font-semibold uppercase tracking-wide text-slate-600">
                <tr>
                  <th className="px-4 py-3">Specialization</th>
                  <th className="px-4 py-3">Source</th>
                  <th className="px-4 py-3">Associated Departments</th>
                  <th className="px-4 py-3">Doctors</th>
                  <th className="px-4 py-3">Hospital Status</th>
                  <th className="px-4 py-3 text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {data.items.map((spec) => {
                  const isLocal = spec.source_type === "HospitalLocal";
                  return (
                    <tr key={spec.specialization_id} className="hover:bg-slate-50/70">
                      <td className="px-4 py-3">
                        <div className="font-medium text-slate-900">{spec.specialization_name}</div>
                        {spec.description && (
                          <div className="mt-0.5 text-xs text-slate-500">{spec.description}</div>
                        )}
                      </td>
                      <td className="px-4 py-3">
                        <span
                          className={
                            isLocal
                              ? "inline-flex items-center rounded-full border border-indigo-200 bg-indigo-50 px-2.5 py-0.5 text-[11px] font-medium text-indigo-800"
                              : "inline-flex items-center rounded-full border border-slate-200 bg-slate-100 px-2.5 py-0.5 text-[11px] font-medium text-slate-700"
                          }
                        >
                          {isLocal ? "Hospital-specific" : "Global"}
                        </span>
                      </td>
                      <td className="px-4 py-3">
                        {(spec.departments?.length ?? 0) > 0 ? (
                          <div className="flex flex-wrap gap-1">
                            {spec.departments!.map((d) => (
                              <span
                                key={d.department_id}
                                className="inline-flex rounded-full bg-slate-100 px-2 py-0.5 text-[11px] font-medium text-slate-700"
                              >
                                {d.department_name}
                              </span>
                            ))}
                          </div>
                        ) : (
                          <span className="text-xs text-slate-400">No departments linked</span>
                        )}
                      </td>
                      <td className="px-4 py-3 text-slate-700">{spec.doctor_count ?? 0}</td>
                      <td className="px-4 py-3">
                        <StatusBadge tone={spec.is_active ? "success" : "neutral"}>
                          {spec.is_active ? "Active" : "Inactive"}
                        </StatusBadge>
                      </td>
                      <td className="px-4 py-3 text-right">
                        <div className="inline-flex items-center gap-1.5">
                          <button
                            type="button"
                            onClick={() => openDetailModal(spec)}
                            className="rounded px-2 py-1 text-xs font-medium text-slate-700 hover:bg-slate-100"
                          >
                            View
                          </button>
                          {isLocal && (
                            <button
                              type="button"
                              onClick={() => openEditLocalModal(spec)}
                              className="rounded px-2 py-1 text-xs font-medium text-indigo-700 hover:bg-indigo-50"
                            >
                              Edit
                            </button>
                          )}
                          <button
                            type="button"
                            onClick={() => openDetailModal(spec)}
                            className="rounded px-2 py-1 text-xs font-medium text-teal-700 hover:bg-teal-50"
                          >
                            Manage Departments
                          </button>
                          <button
                            type="button"
                            onClick={() =>
                              setConfirmToggle({ specialization: spec, nextActive: !spec.is_active })
                            }
                            className={
                              spec.is_active
                                ? "rounded px-2 py-1 text-xs font-medium text-amber-700 hover:bg-amber-50"
                                : "rounded px-2 py-1 text-xs font-medium text-emerald-700 hover:bg-emerald-50"
                            }
                          >
                            {spec.is_active ? "Deactivate" : "Activate"}
                          </button>
                        </div>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>

          <div className="flex items-center justify-between border-t border-slate-200 bg-slate-50 px-4 py-3 text-xs text-slate-600">
            <span>
              Showing {data.items.length} of {data.total} specializations (Page {data.page} of{" "}
              {data.total_pages})
            </span>
            <div className="flex items-center gap-2">
              <button
                type="button"
                disabled={data.page <= 1}
                onClick={() => setPage((p) => Math.max(1, p - 1))}
                className="rounded border border-slate-300 bg-white px-2.5 py-1 font-medium text-slate-700 disabled:opacity-50"
              >
                Previous
              </button>
              <button
                type="button"
                disabled={data.page >= data.total_pages}
                onClick={() => setPage((p) => p + 1)}
                className="rounded border border-slate-300 bg-white px-2.5 py-1 font-medium text-slate-700 disabled:opacity-50"
              >
                Next
              </button>
            </div>
          </div>
        </div>
      )}

      {/* Adopt Global Specialization Modal */}
      {adoptOpen && (
        <div
          role="dialog"
          aria-modal="true"
          aria-labelledby="spec-adopt-title"
          className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/40 p-4"
        >
          <div className="w-full max-w-md rounded-xl bg-white p-6 shadow-xl">
            <h3 id="spec-adopt-title" className="text-lg font-semibold text-slate-900">
              Adopt Global Specialization
            </h3>
            <p className="mt-1 text-xs text-slate-500">
              Select a SuperAdmin-managed global specialization for{" "}
              <span className="font-medium text-slate-700">
                {activeHospital?.hospital_name ?? "this hospital"}
              </span>{" "}
              and associate it with active departments.
            </p>
            {adoptMutation.isError && (
              <div
                role="alert"
                className="mt-3 rounded-lg border border-rose-200 bg-rose-50 px-3 py-2 text-xs text-rose-800"
              >
                {extractApiErrorMessage(adoptMutation.error, "Unable to adopt specialization.")}
              </div>
            )}
            <form
              onSubmit={(e) => {
                e.preventDefault();
                if (typeof selectedCatalogSpecId === "number") {
                  adoptMutation.mutate({
                    specialization_id: selectedCatalogSpecId,
                    department_ids: selectedAddDeptIds,
                  });
                }
              }}
              className="mt-4 space-y-4"
            >
              <div>
                <label
                  htmlFor="global_catalog_spec"
                  className="block text-sm font-medium text-slate-700"
                >
                  Global Specialization Catalog
                </label>
                <select
                  id="global_catalog_spec"
                  name="global_catalog_spec"
                  value={selectedCatalogSpecId}
                  onChange={(e) => {
                    const val = e.target.value ? Number(e.target.value) : "";
                    setSelectedCatalogSpecId(val);
                  }}
                  className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 focus:border-teal-600 focus:outline-none focus:ring-1 focus:ring-teal-600"
                >
                  <option value="">Select from global catalog...</option>
                  {(catalogQuery.data?.items ?? [])
                    .filter((item) => item.is_active && !item.adopted)
                    .map((item) => (
                      <option key={item.specialization_id} value={item.specialization_id}>
                        {item.specialization_name}
                      </option>
                    ))}
                </select>
                {catalogQuery.data &&
                  catalogQuery.data.items.filter((i) => i.is_active && !i.adopted).length === 0 && (
                    <p className="mt-1 text-xs text-slate-500">
                      All active global specializations have already been adopted by this hospital.
                    </p>
                  )}
              </div>
              <div>
                <p className="block text-sm font-medium text-slate-700">Associate Departments</p>
                <div className="mt-1.5 flex max-h-36 flex-wrap gap-2 overflow-y-auto rounded-lg border border-slate-200 bg-slate-50 p-2.5">
                  {departmentsQuery.isLoading ? (
                    <span className="text-xs text-slate-500">Loading active departments...</span>
                  ) : departmentsQuery.isError ? (
                    <div className="flex w-full items-center justify-between gap-2 text-xs text-rose-800">
                      <span>
                        {extractApiErrorMessage(
                          departmentsQuery.error,
                          "Unable to load active departments.",
                        )}
                      </span>
                      <button
                        type="button"
                        onClick={() => void departmentsQuery.refetch()}
                        className="rounded bg-rose-700 px-2.5 py-1 font-medium text-white hover:bg-rose-800"
                      >
                        Retry
                      </button>
                    </div>
                  ) : activeDepartments.length === 0 ? (
                    <div className="flex w-full items-center justify-between gap-2 text-xs text-slate-600">
                      <span>No active departments are available for this hospital.</span>
                      <Link
                        to="/hospital/departments"
                        className="font-semibold text-teal-700 hover:underline"
                      >
                        Manage Departments
                      </Link>
                    </div>
                  ) : (
                    activeDepartments.map((dept) => {
                      const checkboxId = `add-spec-dept-${dept.department_id}`;
                      return (
                        <label
                          key={dept.department_id}
                          htmlFor={checkboxId}
                          className="inline-flex cursor-pointer items-center gap-1.5 rounded border border-slate-200 bg-white px-2.5 py-1 text-xs text-slate-700"
                        >
                          <input
                            id={checkboxId}
                            name={`add_spec_department_${dept.department_id}`}
                            type="checkbox"
                            checked={selectedAddDeptIds.includes(dept.department_id)}
                            onChange={() =>
                              setSelectedAddDeptIds((prev) =>
                                prev.includes(dept.department_id)
                                  ? prev.filter((id) => id !== dept.department_id)
                                  : [...prev, dept.department_id],
                              )
                            }
                          />
                          {dept.department_name}
                        </label>
                      );
                    })
                  )}
                </div>
              </div>
              <div className="flex justify-end gap-2 pt-2">
                <button
                  type="button"
                  onClick={() => setAdoptOpen(false)}
                  className="rounded-lg border border-slate-300 px-4 py-2 text-sm font-medium text-slate-700 hover:bg-slate-50"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={adoptMutation.isPending || typeof selectedCatalogSpecId !== "number"}
                  className="rounded-lg bg-teal-700 px-4 py-2 text-sm font-medium text-white hover:bg-teal-800 disabled:opacity-60"
                >
                  {adoptMutation.isPending ? "Adopting..." : "Adopt Specialization"}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* Create / Edit Hospital-Specific Specialization Modal */}
      {localModalOpen && (
        <div
          role="dialog"
          aria-modal="true"
          aria-labelledby="spec-local-title"
          className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/40 p-4"
        >
          <div className="w-full max-w-md rounded-xl bg-white p-6 shadow-xl">
            <h3 id="spec-local-title" className="text-lg font-semibold text-slate-900">
              {editingLocalSpec
                ? "Edit Hospital Specialization"
                : "Create Hospital Specialization"}
            </h3>
            <p className="mt-1 text-xs text-slate-500">
              Scoped exclusively to{" "}
              <span className="font-medium text-slate-700">
                {activeHospital?.hospital_name ?? "this hospital"}
              </span>
              . Does not modify the global catalog.
            </p>
            {localFormError && (
              <div
                role="alert"
                className="mt-3 rounded-lg border border-rose-200 bg-rose-50 px-3 py-2 text-xs text-rose-800"
              >
                {localFormError}
              </div>
            )}
            <form onSubmit={handleLocalSubmit} className="mt-4 space-y-4">
              <div>
                <label
                  htmlFor="local_specialization_name"
                  className="block text-sm font-medium text-slate-700"
                >
                  Specialization Name <span className="text-rose-600">*</span>
                </label>
                <input
                  id="local_specialization_name"
                  name="specialization_name"
                  type="text"
                  required
                  maxLength={100}
                  value={localName}
                  onChange={(e) => setLocalName(e.target.value)}
                  placeholder="e.g. Pediatric Neuro-Cardiology"
                  className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm text-slate-900 focus:border-teal-600 focus:outline-none focus:ring-1 focus:ring-teal-600"
                />
              </div>

              <div>
                <label
                  htmlFor="local_specialization_description"
                  className="block text-sm font-medium text-slate-700"
                >
                  Description (optional)
                </label>
                <textarea
                  id="local_specialization_description"
                  name="description"
                  rows={2}
                  maxLength={300}
                  value={localDescription}
                  onChange={(e) => setLocalDescription(e.target.value)}
                  placeholder="Clinical scope within this hospital..."
                  className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm text-slate-900 focus:border-teal-600 focus:outline-none focus:ring-1 focus:ring-teal-600"
                />
              </div>

              <div>
                <p className="block text-sm font-medium text-slate-700">Associated Departments</p>
                <div className="mt-1.5 flex max-h-36 flex-wrap gap-2 overflow-y-auto rounded-lg border border-slate-200 bg-slate-50 p-2.5">
                  {departmentsQuery.isLoading ? (
                    <span className="text-xs text-slate-500">Loading active departments...</span>
                  ) : departmentsQuery.isError ? (
                    <div className="flex w-full items-center justify-between gap-2 text-xs text-rose-800">
                      <span>
                        {extractApiErrorMessage(
                          departmentsQuery.error,
                          "Unable to load active departments.",
                        )}
                      </span>
                      <button
                        type="button"
                        onClick={() => void departmentsQuery.refetch()}
                        className="rounded bg-rose-700 px-2.5 py-1 font-medium text-white hover:bg-rose-800"
                      >
                        Retry
                      </button>
                    </div>
                  ) : activeDepartments.length === 0 ? (
                    <div className="flex w-full items-center justify-between gap-2 text-xs text-slate-600">
                      <span>No active departments are available for this hospital.</span>
                      <Link
                        to="/hospital/departments"
                        className="font-semibold text-teal-700 hover:underline"
                      >
                        Manage Departments
                      </Link>
                    </div>
                  ) : (
                    activeDepartments.map((dept) => {
                      const checkboxId = `local-spec-dept-${dept.department_id}`;
                      return (
                        <label
                          key={dept.department_id}
                          htmlFor={checkboxId}
                          className="inline-flex cursor-pointer items-center gap-1.5 rounded border border-slate-200 bg-white px-2.5 py-1 text-xs text-slate-700"
                        >
                          <input
                            id={checkboxId}
                            name={`local_spec_department_${dept.department_id}`}
                            type="checkbox"
                            checked={localDeptIds.includes(dept.department_id)}
                            onChange={() =>
                              setLocalDeptIds((prev) =>
                                prev.includes(dept.department_id)
                                  ? prev.filter((id) => id !== dept.department_id)
                                  : [...prev, dept.department_id],
                              )
                            }
                          />
                          {dept.department_name}
                        </label>
                      );
                    })
                  )}
                </div>
              </div>

              <div>
                <label
                  htmlFor="local_specialization_status"
                  className="inline-flex cursor-pointer items-center gap-2 text-sm font-medium text-slate-700"
                >
                  <input
                    id="local_specialization_status"
                    name="is_active"
                    type="checkbox"
                    checked={localIsActive}
                    onChange={(e) => setLocalIsActive(e.target.checked)}
                    className="rounded border-slate-300 text-teal-700"
                  />
                  Active in this hospital
                </label>
              </div>

              <div className="flex justify-end gap-2 pt-2">
                <button
                  type="button"
                  onClick={() => {
                    setLocalModalOpen(false);
                    setEditingLocalSpec(null);
                  }}
                  className="rounded-lg border border-slate-300 px-4 py-2 text-sm font-medium text-slate-700 hover:bg-slate-50"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={createLocalMutation.isPending || updateLocalMutation.isPending}
                  className="rounded-lg bg-teal-700 px-4 py-2 text-sm font-medium text-white hover:bg-teal-800 disabled:opacity-60"
                >
                  {createLocalMutation.isPending || updateLocalMutation.isPending
                    ? "Saving..."
                    : editingLocalSpec
                      ? "Save Changes"
                      : "Create Specialization"}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* Specialization Details & Department Multi-Select Modal */}
      {detailSpec && (
        <div
          role="dialog"
          aria-modal="true"
          aria-labelledby="spec-detail-title"
          className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/40 p-4"
        >
          <div className="w-full max-w-lg rounded-xl bg-white p-6 shadow-xl">
            <div className="flex items-start justify-between gap-3">
              <div>
                <h3 id="spec-detail-title" className="text-lg font-semibold text-slate-900">
                  Specialization Details
                </h3>
                <p className="mt-0.5 text-xs text-slate-500">
                  Hospital: {activeHospital?.hospital_name ?? `Hospital #${detailSpec.hospital_id}`}
                </p>
              </div>
              <span
                className={
                  detailSpec.source_type === "HospitalLocal"
                    ? "inline-flex items-center rounded-full border border-indigo-200 bg-indigo-50 px-2.5 py-0.5 text-[11px] font-medium text-indigo-800"
                    : "inline-flex items-center rounded-full border border-slate-200 bg-slate-100 px-2.5 py-0.5 text-[11px] font-medium text-slate-700"
                }
              >
                {detailSpec.source_type === "HospitalLocal" ? "Hospital-specific" : "Global"}
              </span>
            </div>

            {detailError && (
              <div
                role="alert"
                className="mt-3 rounded-lg border border-rose-200 bg-rose-50 px-3 py-2 text-xs text-rose-800"
              >
                {detailError}
              </div>
            )}
            {detailNotice && (
              <div
                role="status"
                className="mt-3 rounded-lg border border-emerald-200 bg-emerald-50 px-3 py-2 text-xs text-emerald-800"
              >
                {detailNotice}
              </div>
            )}

            <dl className="mt-4 space-y-3 text-sm">
              <div className="grid grid-cols-2 gap-3">
                <div>
                  <dt className="text-xs font-medium uppercase text-slate-500">Catalog ID</dt>
                  <dd className="text-slate-900">#{detailSpec.specialization_id}</dd>
                </div>
                <div>
                  <dt className="text-xs font-medium uppercase text-slate-500">
                    Hospital Assignment Status
                  </dt>
                  <dd className="mt-0.5">
                    <StatusBadge tone={detailSpec.is_active ? "success" : "neutral"}>
                      {detailSpec.is_active ? "Active" : "Inactive"}
                    </StatusBadge>
                  </dd>
                </div>
              </div>

              <div>
                <dt className="text-xs font-medium uppercase text-slate-500">Name</dt>
                <dd className="font-medium text-slate-900">{detailSpec.specialization_name}</dd>
                {detailSpec.description && (
                  <dd className="mt-0.5 text-xs text-slate-600">{detailSpec.description}</dd>
                )}
              </div>

              <div>
                <dt className="text-xs font-medium uppercase text-slate-500">
                  Associated Departments
                </dt>
                <dd className="mt-2">
                  {departmentsQuery.isLoading ? (
                    <div
                      role="status"
                      className="rounded-lg border border-slate-200 bg-slate-50 p-3 text-xs text-slate-600"
                    >
                      Loading active departments...
                    </div>
                  ) : departmentsQuery.isError ? (
                    <div
                      role="alert"
                      className="flex items-center justify-between rounded-lg border border-rose-200 bg-rose-50 p-3 text-xs text-rose-800"
                    >
                      <span>
                        {extractApiErrorMessage(
                          departmentsQuery.error,
                          "Unable to load active departments.",
                        )}
                      </span>
                      <button
                        type="button"
                        onClick={() => void departmentsQuery.refetch()}
                        className="ml-3 rounded bg-rose-700 px-2.5 py-1 font-medium text-white hover:bg-rose-800"
                      >
                        Retry
                      </button>
                    </div>
                  ) : activeDepartments.length === 0 ? (
                    <div className="rounded-lg border border-slate-200 bg-slate-50 p-3 text-xs text-slate-600">
                      No active departments are configured for this hospital. Create or activate a
                      department first.
                    </div>
                  ) : (
                    <fieldset
                      aria-label="Associated Departments"
                      disabled={!detailSpec.is_active || updateDeptsMutation.isPending}
                      className="max-h-48 space-y-1.5 overflow-y-auto rounded-lg border border-slate-200 bg-slate-50 p-3"
                    >
                      {activeDepartments.map((dept) => {
                        const checkboxId = `detail-spec-dept-${dept.department_id}`;
                        const checked = draftSpecDeptIds.includes(dept.department_id);
                        return (
                          <label
                            key={dept.department_id}
                            htmlFor={checkboxId}
                            className="flex cursor-pointer items-center gap-2 rounded-md border border-slate-200 bg-white px-3 py-1.5 text-xs font-medium text-slate-800 hover:bg-slate-50"
                          >
                            <input
                              id={checkboxId}
                              name={`detail_spec_department_${dept.department_id}`}
                              type="checkbox"
                              checked={checked}
                              onChange={() =>
                                setDraftSpecDeptIds((prev) =>
                                  prev.includes(dept.department_id)
                                    ? prev.filter((id) => id !== dept.department_id)
                                    : [...prev, dept.department_id],
                                )
                              }
                              className="h-4 w-4 rounded border-slate-300 text-teal-700 focus:ring-teal-500"
                            />
                            <span>{dept.department_name}</span>
                          </label>
                        );
                      })}
                    </fieldset>
                  )}
                  {!detailSpec.is_active && (
                    <p className="mt-1.5 text-xs text-amber-700">
                      Activate this specialization to modify its department associations.
                    </p>
                  )}
                </dd>
              </div>
            </dl>

            <div className="mt-6 flex items-center justify-end gap-2 border-t border-slate-100 pt-4">
              <button
                type="button"
                onClick={() => setDetailSpec(null)}
                className="rounded-lg border border-slate-300 px-4 py-2 text-sm font-medium text-slate-700 hover:bg-slate-50"
              >
                Close
              </button>
              <button
                type="button"
                disabled={
                  !detailSpec.is_active ||
                  departmentsQuery.isLoading ||
                  departmentsQuery.isError ||
                  activeDepartments.length === 0 ||
                  updateDeptsMutation.isPending
                }
                onClick={() => {
                  const validatedIds = Array.from(
                    new Set(draftSpecDeptIds.filter((id) => activeDeptIdSet.has(id))),
                  );
                  updateDeptsMutation.mutate({
                    specializationId: detailSpec.specialization_id,
                    departmentIds: validatedIds,
                  });
                }}
                className="rounded-lg bg-teal-700 px-4 py-2 text-sm font-semibold text-white hover:bg-teal-800 disabled:opacity-50"
              >
                {updateDeptsMutation.isPending ? "Saving..." : "Save Links"}
              </button>
            </div>
          </div>
        </div>
      )}

      {confirmToggle && (
        <div
          role="dialog"
          aria-modal="true"
          aria-labelledby="spec-toggle-title"
          className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/40 p-4"
        >
          <div className="w-full max-w-sm rounded-xl bg-white p-6 shadow-xl">
            <h3 id="spec-toggle-title" className="text-lg font-semibold text-slate-900">
              {confirmToggle.nextActive ? "Activate Specialization" : "Deactivate Specialization"}
            </h3>
            <p className="mt-2 text-sm text-slate-600">
              Confirm {confirmToggle.nextActive ? "activating" : "deactivating"}{" "}
              <span className="font-medium text-slate-900">
                {confirmToggle.specialization.specialization_name}
              </span>{" "}
              for this hospital?
            </p>
            <div className="mt-5 flex justify-end gap-2">
              <button
                type="button"
                onClick={() => setConfirmToggle(null)}
                className="rounded-lg border border-slate-300 px-4 py-2 text-sm font-medium text-slate-700 hover:bg-slate-50"
              >
                Cancel
              </button>
              <button
                type="button"
                disabled={toggleMutation.isPending}
                onClick={() =>
                  toggleMutation.mutate({
                    specializationId: confirmToggle.specialization.specialization_id,
                    nextActive: confirmToggle.nextActive,
                  })
                }
                className="rounded-lg bg-teal-700 px-4 py-2 text-sm font-medium text-white hover:bg-teal-800 disabled:opacity-60"
              >
                {toggleMutation.isPending
                  ? "Updating..."
                  : confirmToggle.nextActive
                    ? "Activate"
                    : "Deactivate"}
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
