import { zodResolver } from "@hookform/resolvers/zod";
import type { SpecializationResponse } from "@mediconnect/shared-types";
import { StatePanel, StatusBadge, useTenantContext } from "@mediconnect/ui";
import {
  specializationFormSchema,
  type SpecializationFormValues,
} from "@mediconnect/validation";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { useForm } from "react-hook-form";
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
  const [addOpen, setAddOpen] = useState(false);
  const [selectedCatalogSpecId, setSelectedCatalogSpecId] = useState<number | "">("");
  const [selectedAddDeptIds, setSelectedAddDeptIds] = useState<number[]>([]);
  const [detailSpec, setDetailSpec] = useState<SpecializationResponse | null>(null);
  const [editingDeptsSpecId, setEditingDeptsSpecId] = useState<number | null>(null);
  const [draftSpecDeptIds, setDraftSpecDeptIds] = useState<number[]>([]);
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
    enabled: activeHospitalId !== null && addOpen,
  });

  const form = useForm<SpecializationFormValues>({
    resolver: zodResolver(specializationFormSchema),
    defaultValues: { specialization_name: "" },
  });

  const invalidateSpecializations = async () => {
    await queryClient.invalidateQueries({
      queryKey: masterDataKeys.specializationsAll(activeHospitalId),
    });
    await queryClient.invalidateQueries({
      queryKey: masterDataKeys.departmentsAll(activeHospitalId),
    });
  };

  const addMutation = useMutation({
    mutationFn: (payload: {
      specialization_id?: number;
      specialization_name?: string;
      department_ids?: number[];
    }) => addSpecialization(payload),
    onSuccess: async (created) => {
      await invalidateSpecializations();
      setAddOpen(false);
      setSelectedCatalogSpecId("");
      setSelectedAddDeptIds([]);
      form.reset({ specialization_name: "" });
      setBanner({
        kind: "success",
        message: `Specialization "${created.specialization_name}" adopted for hospital.`,
      });
    },
    onError: (err) => {
      setBanner({
        kind: "error",
        message: extractApiErrorMessage(err, "Unable to adopt specialization."),
      });
    },
  });

  const updateDeptsMutation = useMutation({
    mutationFn: (input: { specializationId: number; departmentIds: number[] }) =>
      replaceSpecializationDepartments(input.specializationId, input.departmentIds),
    onSuccess: async (updated) => {
      await invalidateSpecializations();
      setDetailSpec(updated);
      setEditingDeptsSpecId(null);
      setBanner({
        kind: "success",
        message: `Updated department associations for "${updated.specialization_name}".`,
      });
    },
    onError: (err) => {
      setBanner({
        kind: "error",
        message: extractApiErrorMessage(err, "Unable to update department associations."),
      });
    },
  });

  const toggleMutation = useMutation({
    mutationFn: (input: { specializationId: number; nextActive: boolean }) =>
      setSpecializationActive(input.specializationId, input.nextActive),
    onSuccess: async (updated) => {
      await invalidateSpecializations();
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

  const data = specializationsQuery.data;
  const totalCount = (data?.active_count ?? 0) + (data?.inactive_count ?? 0);

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h2 className="text-xl font-semibold text-slate-900">Clinical Specializations</h2>
          <p className="mt-1 text-sm text-slate-600">
            Configure hospital-level specialization availability for{" "}
            <span className="font-medium text-slate-800">
              {activeHospital?.hospital_name ?? "the active hospital"}
            </span>
            .
          </p>
        </div>
        <button
          type="button"
          onClick={() => {
            setBanner(null);
            addMutation.reset();
            form.reset({ specialization_name: "" });
            setAddOpen(true);
          }}
          className="rounded-lg bg-teal-700 px-4 py-2 text-sm font-medium text-white shadow-sm hover:bg-teal-800 focus:outline-none focus:ring-2 focus:ring-teal-500"
        >
          Add Specialization
        </button>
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
            value={departmentFilter ?? ""}
            onChange={(e) => {
              setDepartmentFilter(e.target.value ? Number(e.target.value) : null);
              setPage(1);
            }}
            className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-800 focus:border-teal-600 focus:outline-none focus:ring-1 focus:ring-teal-600"
          >
            <option value="">All departments</option>
            {(departmentsQuery.data?.items ?? []).map((dept) => (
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
            search || statusFilter !== "all"
              ? "No specializations match your current search or filter."
              : "Add clinical specializations from the controlled catalog to enable doctor discovery."
          }
          action={
            <button
              type="button"
              onClick={() => setAddOpen(true)}
              className="rounded-lg bg-teal-700 px-3 py-1.5 text-xs font-medium text-white hover:bg-teal-800"
            >
              Add Specialization
            </button>
          }
        />
      ) : (
        <div className="overflow-hidden rounded-xl border border-slate-200 bg-white shadow-sm">
          <div className="overflow-x-auto">
            <table className="min-w-full divide-y divide-slate-200 text-left text-sm">
              <thead className="bg-slate-50 text-xs font-semibold uppercase tracking-wide text-slate-600">
                <tr>
                  <th className="px-4 py-3">Specialization</th>
                  <th className="px-4 py-3">Associated Departments</th>
                  <th className="px-4 py-3">Catalog ID</th>
                  <th className="px-4 py-3">Hospital Status</th>
                  <th className="px-4 py-3 text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {data.items.map((spec) => (
                  <tr key={spec.specialization_id} className="hover:bg-slate-50/70">
                    <td className="px-4 py-3 font-medium text-slate-900">
                      {spec.specialization_name}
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
                    <td className="px-4 py-3 text-slate-500">#{spec.specialization_id}</td>
                    <td className="px-4 py-3">
                      <StatusBadge tone={spec.is_active ? "success" : "neutral"}>
                        {spec.is_active ? "Active" : "Inactive"}
                      </StatusBadge>
                    </td>
                    <td className="px-4 py-3 text-right">
                      <div className="inline-flex items-center gap-2">
                        <button
                          type="button"
                          onClick={() => setDetailSpec(spec)}
                          className="rounded px-2 py-1 text-xs font-medium text-slate-700 hover:bg-slate-100"
                        >
                          View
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
                ))}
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

      {addOpen && (
        <div
          role="dialog"
          aria-modal="true"
          aria-labelledby="spec-add-title"
          className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/40 p-4"
        >
          <div className="w-full max-w-md rounded-xl bg-white p-6 shadow-xl">
            <h3 id="spec-add-title" className="text-lg font-semibold text-slate-900">
              Add Specialization
            </h3>
            <p className="mt-1 text-xs text-slate-500">
              Select a SuperAdmin-managed global specialization and associate it with hospital
              departments.
            </p>
            {addMutation.isError && (
              <div
                role="alert"
                className="mt-3 rounded-lg border border-rose-200 bg-rose-50 px-3 py-2 text-xs text-rose-800"
              >
                {extractApiErrorMessage(addMutation.error, "Unable to adopt specialization.")}
              </div>
            )}
            <form
              onSubmit={(e) => {
                e.preventDefault();
                if (typeof selectedCatalogSpecId === "number") {
                  addMutation.mutate({
                    specialization_id: selectedCatalogSpecId,
                    department_ids: selectedAddDeptIds,
                  });
                } else {
                  void form.handleSubmit((values) =>
                    addMutation.mutate({
                      specialization_name: values.specialization_name.trim(),
                      department_ids: selectedAddDeptIds,
                    }),
                  )(e);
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
                <p className="block text-sm font-medium text-slate-700">
                  Associate Departments
                </p>
                <div className="mt-1.5 flex max-h-32 flex-wrap gap-2 overflow-y-auto rounded-lg border border-slate-200 bg-slate-50 p-2.5">
                  {(departmentsQuery.data?.items ?? []).length === 0 ? (
                    <span className="text-xs text-slate-500">No active departments available.</span>
                  ) : (
                    (departmentsQuery.data?.items ?? []).map((dept) => (
                      <label
                        key={dept.department_id}
                        className="inline-flex cursor-pointer items-center gap-1.5 rounded border border-slate-200 bg-white px-2.5 py-1 text-xs text-slate-700"
                      >
                        <input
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
                    ))
                  )}
                </div>
              </div>
              <div className="flex justify-end gap-2 pt-2">
                <button
                  type="button"
                  onClick={() => setAddOpen(false)}
                  className="rounded-lg border border-slate-300 px-4 py-2 text-sm font-medium text-slate-700 hover:bg-slate-50"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={addMutation.isPending || typeof selectedCatalogSpecId !== "number"}
                  className="rounded-lg bg-teal-700 px-4 py-2 text-sm font-medium text-white hover:bg-teal-800 disabled:opacity-60"
                >
                  {addMutation.isPending ? "Adopting..." : "Adopt Specialization"}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {detailSpec && (
        <div
          role="dialog"
          aria-modal="true"
          aria-labelledby="spec-detail-title"
          className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/40 p-4"
        >
          <div className="w-full max-w-md rounded-xl bg-white p-6 shadow-xl">
            <h3 id="spec-detail-title" className="text-lg font-semibold text-slate-900">
              Specialization Details
            </h3>
            <dl className="mt-4 space-y-3 text-sm">
              <div>
                <dt className="text-xs font-medium uppercase text-slate-500">Catalog ID</dt>
                <dd className="text-slate-900">#{detailSpec.specialization_id}</dd>
              </div>
              <div>
                <dt className="text-xs font-medium uppercase text-slate-500">Name</dt>
                <dd className="font-medium text-slate-900">{detailSpec.specialization_name}</dd>
              </div>
              <div>
                <div className="flex items-center justify-between">
                  <dt className="text-xs font-medium uppercase text-slate-500">
                    Associated Departments
                  </dt>
                  {editingDeptsSpecId !== detailSpec.specialization_id ? (
                    <button
                      type="button"
                      onClick={() => {
                        setDraftSpecDeptIds(
                          (detailSpec.departments ?? []).map((d) => d.department_id),
                        );
                        setEditingDeptsSpecId(detailSpec.specialization_id);
                      }}
                      className="text-xs font-semibold text-teal-700 hover:underline"
                    >
                      Manage
                    </button>
                  ) : null}
                </div>
                {editingDeptsSpecId === detailSpec.specialization_id ? (
                  <div className="mt-2 space-y-2">
                    <div className="flex max-h-36 flex-wrap gap-2 overflow-y-auto rounded-lg border border-slate-200 bg-slate-50 p-2">
                      {(departmentsQuery.data?.items ?? []).map((dept) => (
                        <label
                          key={dept.department_id}
                          className="inline-flex cursor-pointer items-center gap-1.5 rounded border border-slate-200 bg-white px-2 py-1 text-xs"
                        >
                          <input
                            type="checkbox"
                            checked={draftSpecDeptIds.includes(dept.department_id)}
                            onChange={() =>
                              setDraftSpecDeptIds((prev) =>
                                prev.includes(dept.department_id)
                                  ? prev.filter((id) => id !== dept.department_id)
                                  : [...prev, dept.department_id],
                              )
                            }
                          />
                          {dept.department_name}
                        </label>
                      ))}
                    </div>
                    <div className="flex justify-end gap-2">
                      <button
                        type="button"
                        onClick={() => setEditingDeptsSpecId(null)}
                        className="rounded border border-slate-300 px-2.5 py-1 text-xs text-slate-600"
                      >
                        Cancel
                      </button>
                      <button
                        type="button"
                        disabled={updateDeptsMutation.isPending}
                        onClick={() =>
                          updateDeptsMutation.mutate({
                            specializationId: detailSpec.specialization_id,
                            departmentIds: draftSpecDeptIds,
                          })
                        }
                        className="rounded bg-teal-700 px-2.5 py-1 text-xs font-semibold text-white"
                      >
                        Save Links
                      </button>
                    </div>
                  </div>
                ) : (detailSpec.departments?.length ?? 0) > 0 ? (
                  <dd className="mt-1 flex flex-wrap gap-1.5">
                    {detailSpec.departments!.map((d) => (
                      <span
                        key={d.department_id}
                        className="inline-flex rounded-full bg-slate-100 px-2.5 py-0.5 text-xs font-medium text-slate-700"
                      >
                        {d.department_name}
                      </span>
                    ))}
                  </dd>
                ) : (
                  <dd className="mt-1 text-xs text-slate-500">No departments linked yet.</dd>
                )}
              </div>
              <div>
                <dt className="text-xs font-medium uppercase text-slate-500">
                  Hospital Assignment Status
                </dt>
                <dd className="mt-1">
                  <StatusBadge tone={detailSpec.is_active ? "success" : "neutral"}>
                    {detailSpec.is_active ? "Active" : "Inactive"}
                  </StatusBadge>
                </dd>
              </div>
            </dl>
            <div className="mt-6 flex justify-end">
              <button
                type="button"
                onClick={() => setDetailSpec(null)}
                className="rounded-lg border border-slate-300 px-4 py-2 text-sm font-medium text-slate-700 hover:bg-slate-50"
              >
                Close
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
              for this hospital? Other hospitals using this global catalog entry are unaffected.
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
                className="rounded-lg bg-slate-900 px-4 py-2 text-sm font-medium text-white hover:bg-slate-800 disabled:opacity-60"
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
