import { zodResolver } from "@hookform/resolvers/zod";
import type { DepartmentResponse } from "@mediconnect/shared-types";
import { StatePanel, StatusBadge, useTenantContext } from "@mediconnect/ui";
import { departmentFormSchema, type DepartmentFormValues } from "@mediconnect/validation";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { useForm } from "react-hook-form";
import {
  createDepartment,
  type DepartmentSortBy,
  extractApiErrorMessage,
  fetchDepartments,
  fetchSpecializations,
  masterDataKeys,
  type MasterDataStatusFilter,
  replaceDepartmentSpecializations,
  setDepartmentActive,
  type SortDirection,
  updateDepartment,
} from "./masterDataApi";

const PAGE_SIZE = 10;

export function DepartmentsPage() {
  const queryClient = useQueryClient();
  const { selectedHospitalId: activeHospitalId, selectedHospital: activeHospital } =
    useTenantContext();

  const [search, setSearch] = useState("");
  const [statusFilter, setStatusFilter] = useState<MasterDataStatusFilter>("all");
  const [sortOption, setSortOption] = useState<"name_asc" | "name_desc" | "status_desc">(
    "name_asc",
  );
  const [page, setPage] = useState(1);

  const [banner, setBanner] = useState<{ kind: "success" | "error"; message: string } | null>(null);
  const [formMode, setFormMode] = useState<"create" | "edit" | null>(null);
  const [selectedDepartment, setSelectedDepartment] = useState<DepartmentResponse | null>(null);
  const [detailDepartment, setDetailDepartment] = useState<DepartmentResponse | null>(null);
  const [editingSpecsDeptId, setEditingSpecsDeptId] = useState<number | null>(null);
  const [draftDeptSpecIds, setDraftDeptSpecIds] = useState<number[]>([]);
  const [confirmToggle, setConfirmToggle] = useState<{
    department: DepartmentResponse;
    nextActive: boolean;
  } | null>(null);

  const sortBy: DepartmentSortBy = sortOption === "status_desc" ? "is_active" : "department_name";
  const sortDir: SortDirection = sortOption === "name_asc" ? "asc" : "desc";

  const queryParams = {
    search,
    status: statusFilter,
    sortBy,
    sortDir,
    page,
    pageSize: PAGE_SIZE,
  };

  const departmentsQuery = useQuery({
    queryKey: masterDataKeys.departments(activeHospitalId, queryParams),
    queryFn: () => fetchDepartments(queryParams),
    enabled: activeHospitalId !== null,
  });

  const allSpecializationsQuery = useQuery({
    queryKey: masterDataKeys.specializations(activeHospitalId, {
      search: "",
      status: "active",
      sortBy: "specialization_name",
      sortDir: "asc",
      page: 1,
      pageSize: 100,
    }),
    queryFn: () =>
      fetchSpecializations({
        search: "",
        status: "active",
        sortBy: "specialization_name",
        sortDir: "asc",
        page: 1,
        pageSize: 100,
      }),
    enabled: activeHospitalId !== null,
  });

  const updateDeptSpecsMutation = useMutation({
    mutationFn: (input: { departmentId: number; specializationIds: number[] }) =>
      replaceDepartmentSpecializations(input.departmentId, input.specializationIds),
    onSuccess: async (updated) => {
      await invalidateDepartments();
      await queryClient.invalidateQueries({
        queryKey: masterDataKeys.specializationsAll(activeHospitalId),
      });
      setDetailDepartment(updated);
      setEditingSpecsDeptId(null);
      setBanner({
        kind: "success",
        message: `Updated specialization associations for "${updated.department_name}".`,
      });
    },
    onError: (err) => {
      setBanner({
        kind: "error",
        message: extractApiErrorMessage(err, "Unable to update department specializations."),
      });
    },
  });

  const form = useForm<DepartmentFormValues>({
    resolver: zodResolver(departmentFormSchema),
    defaultValues: { department_name: "", description: "" },
  });

  const invalidateDepartments = async () => {
    await queryClient.invalidateQueries({
      queryKey: masterDataKeys.departmentsAll(activeHospitalId),
    });
  };

  const createMutation = useMutation({
    mutationFn: (values: DepartmentFormValues) =>
      createDepartment({
        department_name: values.department_name.trim(),
        description: values.description?.trim() ? values.description.trim() : null,
      }),
    onSuccess: async (created) => {
      await invalidateDepartments();
      setFormMode(null);
      form.reset({ department_name: "", description: "" });
      setBanner({
        kind: "success",
        message: `Department "${created.department_name}" created.`,
      });
    },
    onError: (err) => {
      setBanner({
        kind: "error",
        message: extractApiErrorMessage(err, "Unable to create department."),
      });
    },
  });

  const updateMutation = useMutation({
    mutationFn: (input: { departmentId: number; values: DepartmentFormValues }) =>
      updateDepartment(input.departmentId, {
        department_name: input.values.department_name.trim(),
        description: input.values.description?.trim() ? input.values.description.trim() : null,
      }),
    onSuccess: async (updated) => {
      await invalidateDepartments();
      setFormMode(null);
      setSelectedDepartment(null);
      setBanner({
        kind: "success",
        message: `Department "${updated.department_name}" updated.`,
      });
    },
    onError: (err) => {
      setBanner({
        kind: "error",
        message: extractApiErrorMessage(err, "Unable to update department."),
      });
    },
  });

  const toggleMutation = useMutation({
    mutationFn: (input: { departmentId: number; nextActive: boolean }) =>
      setDepartmentActive(input.departmentId, input.nextActive),
    onSuccess: async (updated) => {
      await invalidateDepartments();
      setConfirmToggle(null);
      setBanner({
        kind: "success",
        message: `Department "${updated.department_name}" ${updated.is_active ? "activated" : "deactivated"}.`,
      });
    },
    onError: (err) => {
      setConfirmToggle(null);
      setBanner({
        kind: "error",
        message: extractApiErrorMessage(err, "Unable to update department status."),
      });
    },
  });

  const openCreateDialog = () => {
    setBanner(null);
    createMutation.reset();
    updateMutation.reset();
    setSelectedDepartment(null);
    form.reset({ department_name: "", description: "" });
    setFormMode("create");
  };

  const openEditDialog = (dept: DepartmentResponse) => {
    setBanner(null);
    createMutation.reset();
    updateMutation.reset();
    setSelectedDepartment(dept);
    form.reset({
      department_name: dept.department_name,
      description: dept.description ?? "",
    });
    setFormMode("edit");
  };

  const onSubmit = form.handleSubmit((values) => {
    if (formMode === "edit" && selectedDepartment) {
      updateMutation.mutate({ departmentId: selectedDepartment.department_id, values });
    } else {
      createMutation.mutate(values);
    }
  });

  const data = departmentsQuery.data;
  const totalCount = (data?.active_count ?? 0) + (data?.inactive_count ?? 0);

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h2 className="text-xl font-semibold text-slate-900">Hospital Departments</h2>
          <p className="mt-1 text-sm text-slate-600">
            Manage clinical and operational departments for{" "}
            <span className="font-medium text-slate-800">
              {activeHospital?.hospital_name ?? "the active hospital"}
            </span>
            .
          </p>
        </div>
        <button
          type="button"
          onClick={openCreateDialog}
          className="rounded-lg bg-teal-700 px-4 py-2 text-sm font-medium text-white shadow-sm hover:bg-teal-800 focus:outline-none focus:ring-2 focus:ring-teal-500"
        >
          New Department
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
            Total Departments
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
          <label htmlFor="dept-search" className="sr-only">
            Search departments
          </label>
          <input
            id="dept-search"
            name="department_search"
            type="search"
            value={search}
            onChange={(e) => {
              setSearch(e.target.value);
              setPage(1);
            }}
            placeholder="Search by department name or description..."
            className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm text-slate-900 placeholder:text-slate-400 focus:border-teal-600 focus:outline-none focus:ring-1 focus:ring-teal-600"
          />
        </div>
        <div>
          <label htmlFor="dept-status-filter" className="sr-only">
            Filter by status
          </label>
          <select
            id="dept-status-filter"
            name="department_status_filter"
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
          <label htmlFor="dept-sort" className="sr-only">
            Sort departments
          </label>
          <select
            id="dept-sort"
            name="department_sort"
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

      {departmentsQuery.isLoading ? (
        <StatePanel
          variant="loading"
          title="Loading departments"
          description="Fetching hospital departments..."
        />
      ) : departmentsQuery.isError ? (
        <StatePanel
          variant="error"
          title="Unable to load departments"
          description={extractApiErrorMessage(
            departmentsQuery.error,
            "Failed to fetch hospital departments.",
          )}
          action={
            <button
              type="button"
              onClick={() => void departmentsQuery.refetch()}
              className="rounded-lg bg-slate-900 px-3 py-1.5 text-xs font-medium text-white hover:bg-slate-800"
            >
              Retry
            </button>
          }
        />
      ) : !data || data.items.length === 0 ? (
        <StatePanel
          variant="empty"
          title="No departments found"
          description={
            search || statusFilter !== "all"
              ? "No departments match your current search or filter."
              : "Create your first hospital department to begin organizing clinicians."
          }
          action={
            <button
              type="button"
              onClick={openCreateDialog}
              className="rounded-lg bg-teal-700 px-3 py-1.5 text-xs font-medium text-white hover:bg-teal-800"
            >
              New Department
            </button>
          }
        />
      ) : (
        <div className="overflow-hidden rounded-xl border border-slate-200 bg-white shadow-sm">
          <div className="overflow-x-auto">
            <table className="min-w-full divide-y divide-slate-200 text-left text-sm">
              <thead className="bg-slate-50 text-xs font-semibold uppercase tracking-wide text-slate-600">
                <tr>
                  <th className="px-4 py-3">Department</th>
                  <th className="px-4 py-3">Specializations</th>
                  <th className="px-4 py-3">Doctors</th>
                  <th className="px-4 py-3">Status</th>
                  <th className="px-4 py-3 text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {data.items.map((dept) => (
                  <tr key={dept.department_id} className="hover:bg-slate-50/70">
                    <td className="px-4 py-3">
                      <div className="font-medium text-slate-900">{dept.department_name}</div>
                      {dept.description && (
                        <div className="mt-0.5 text-xs text-slate-500">{dept.description}</div>
                      )}
                    </td>
                    <td className="px-4 py-3">
                      {(dept.associated_specializations?.length ?? 0) > 0 ? (
                        <div className="flex flex-wrap gap-1">
                          {dept.associated_specializations!.map((s) => (
                            <span
                              key={s.specialization_id}
                              className="inline-flex rounded-full bg-teal-50 px-2 py-0.5 text-[11px] font-medium text-teal-800"
                            >
                              {s.specialization_name}
                            </span>
                          ))}
                        </div>
                      ) : (
                        <span className="text-xs text-slate-400">None linked</span>
                      )}
                    </td>
                    <td className="px-4 py-3 text-slate-700">{dept.doctor_count ?? 0}</td>
                    <td className="px-4 py-3">
                      <StatusBadge tone={dept.is_active ? "success" : "neutral"}>
                        {dept.is_active ? "Active" : "Inactive"}
                      </StatusBadge>
                    </td>
                    <td className="px-4 py-3 text-right">
                      <div className="inline-flex items-center gap-2">
                        <button
                          type="button"
                          onClick={() => setDetailDepartment(dept)}
                          className="rounded px-2 py-1 text-xs font-medium text-slate-700 hover:bg-slate-100"
                        >
                          View
                        </button>
                        <button
                          type="button"
                          onClick={() => openEditDialog(dept)}
                          className="rounded px-2 py-1 text-xs font-medium text-teal-700 hover:bg-teal-50"
                        >
                          Edit
                        </button>
                        <button
                          type="button"
                          onClick={() =>
                            setConfirmToggle({ department: dept, nextActive: !dept.is_active })
                          }
                          className={
                            dept.is_active
                              ? "rounded px-2 py-1 text-xs font-medium text-amber-700 hover:bg-amber-50"
                              : "rounded px-2 py-1 text-xs font-medium text-emerald-700 hover:bg-emerald-50"
                          }
                        >
                          {dept.is_active ? "Deactivate" : "Activate"}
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
              Showing {data.items.length} of {data.total} departments (Page {data.page} of{" "}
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

      {formMode !== null && (
        <div
          role="dialog"
          aria-modal="true"
          aria-labelledby="dept-form-title"
          className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/40 p-4"
        >
          <div className="w-full max-w-md rounded-xl bg-white p-6 shadow-xl">
            <h3 id="dept-form-title" className="text-lg font-semibold text-slate-900">
              {formMode === "edit" ? "Edit Department" : "Create Department"}
            </h3>
            {(createMutation.isError || updateMutation.isError) && (
              <div
                role="alert"
                className="mt-3 rounded-lg border border-rose-200 bg-rose-50 px-3 py-2 text-xs text-rose-800"
              >
                {extractApiErrorMessage(
                  createMutation.error ?? updateMutation.error,
                  "Unable to save department.",
                )}
              </div>
            )}
            <form onSubmit={onSubmit} className="mt-4 space-y-4">
              <div>
                <label
                  htmlFor="department_name"
                  className="block text-sm font-medium text-slate-700"
                >
                  Department Name
                </label>
                <input
                  id="department_name"
                  type="text"
                  {...form.register("department_name")}
                  name="department_name"
                  className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm text-slate-900 focus:border-teal-600 focus:outline-none focus:ring-1 focus:ring-teal-600"
                />
                {form.formState.errors.department_name && (
                  <p className="mt-1 text-xs text-rose-600">
                    {form.formState.errors.department_name.message}
                  </p>
                )}
              </div>
              <div>
                <label htmlFor="description" className="block text-sm font-medium text-slate-700">
                  Description (optional)
                </label>
                <textarea
                  id="description"
                  rows={3}
                  {...form.register("description")}
                  name="description"
                  className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm text-slate-900 focus:border-teal-600 focus:outline-none focus:ring-1 focus:ring-teal-600"
                />
                {form.formState.errors.description && (
                  <p className="mt-1 text-xs text-rose-600">
                    {form.formState.errors.description.message}
                  </p>
                )}
              </div>
              <div className="flex justify-end gap-2 pt-2">
                <button
                  type="button"
                  onClick={() => {
                    setFormMode(null);
                    setSelectedDepartment(null);
                  }}
                  className="rounded-lg border border-slate-300 px-4 py-2 text-sm font-medium text-slate-700 hover:bg-slate-50"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={createMutation.isPending || updateMutation.isPending}
                  className="rounded-lg bg-teal-700 px-4 py-2 text-sm font-medium text-white hover:bg-teal-800 disabled:opacity-60"
                >
                  {createMutation.isPending || updateMutation.isPending
                    ? "Saving..."
                    : formMode === "edit"
                      ? "Save Changes"
                      : "Create"}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {detailDepartment && (
        <div
          role="dialog"
          aria-modal="true"
          aria-labelledby="dept-detail-title"
          className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/40 p-4"
        >
          <div className="w-full max-w-md rounded-xl bg-white p-6 shadow-xl">
            <h3 id="dept-detail-title" className="text-lg font-semibold text-slate-900">
              Department Details
            </h3>
            <dl className="mt-4 space-y-3 text-sm">
              <div>
                <dt className="text-xs font-medium uppercase text-slate-500">Department ID</dt>
                <dd className="text-slate-900">{detailDepartment.department_id}</dd>
              </div>
              <div>
                <dt className="text-xs font-medium uppercase text-slate-500">Name</dt>
                <dd className="font-medium text-slate-900">{detailDepartment.department_name}</dd>
              </div>
              <div>
                <dt className="text-xs font-medium uppercase text-slate-500">Description</dt>
                <dd className="text-slate-700">
                  {detailDepartment.description ?? "No description provided."}
                </dd>
              </div>
              <div>
                <dt className="text-xs font-medium uppercase text-slate-500">Doctors Assigned</dt>
                <dd className="text-slate-900">{detailDepartment.doctor_count ?? 0}</dd>
              </div>
              <div>
                <div className="flex items-center justify-between">
                  <dt className="text-xs font-medium uppercase text-slate-500">
                    Associated Specializations
                  </dt>
                  {editingSpecsDeptId !== detailDepartment.department_id ? (
                    <button
                      type="button"
                      onClick={() => {
                        setDraftDeptSpecIds(
                          (detailDepartment.associated_specializations ?? []).map(
                            (s) => s.specialization_id,
                          ),
                        );
                        setEditingSpecsDeptId(detailDepartment.department_id);
                      }}
                      className="text-xs font-semibold text-teal-700 hover:underline"
                    >
                      Manage
                    </button>
                  ) : null}
                </div>
                {editingSpecsDeptId === detailDepartment.department_id ? (
                  <div className="mt-2 space-y-2">
                    <div className="flex max-h-36 flex-wrap gap-2 overflow-y-auto rounded-lg border border-slate-200 bg-slate-50 p-2">
                      {(allSpecializationsQuery.data?.items ?? []).map((spec) => {
                        const checkboxId = `dept-spec-assoc-${spec.specialization_id}`;
                        return (
                          <label
                            key={spec.specialization_id}
                            htmlFor={checkboxId}
                            className="inline-flex cursor-pointer items-center gap-1.5 rounded border border-slate-200 bg-white px-2 py-1 text-xs"
                          >
                            <input
                              id={checkboxId}
                              name={`dept_specialization_${spec.specialization_id}`}
                              type="checkbox"
                              checked={draftDeptSpecIds.includes(spec.specialization_id)}
                              onChange={() =>
                                setDraftDeptSpecIds((prev) =>
                                  prev.includes(spec.specialization_id)
                                    ? prev.filter((id) => id !== spec.specialization_id)
                                    : [...prev, spec.specialization_id],
                                )
                              }
                            />
                            {spec.specialization_name}
                          </label>
                        );
                      })}
                    </div>
                    <div className="flex justify-end gap-2">
                      <button
                        type="button"
                        onClick={() => setEditingSpecsDeptId(null)}
                        className="rounded border border-slate-300 px-2.5 py-1 text-xs text-slate-600"
                      >
                        Cancel
                      </button>
                      <button
                        type="button"
                        disabled={updateDeptSpecsMutation.isPending}
                        onClick={() =>
                          updateDeptSpecsMutation.mutate({
                            departmentId: detailDepartment.department_id,
                            specializationIds: draftDeptSpecIds,
                          })
                        }
                        className="rounded bg-teal-700 px-2.5 py-1 text-xs font-semibold text-white"
                      >
                        Save Links
                      </button>
                    </div>
                  </div>
                ) : (detailDepartment.associated_specializations?.length ?? 0) > 0 ? (
                  <dd className="mt-1 flex flex-wrap gap-1.5">
                    {detailDepartment.associated_specializations!.map((s) => (
                      <span
                        key={s.specialization_id}
                        className="inline-flex rounded-full bg-teal-50 px-2.5 py-0.5 text-xs font-medium text-teal-800"
                      >
                        {s.specialization_name}
                      </span>
                    ))}
                  </dd>
                ) : (
                  <dd className="mt-1 text-xs text-slate-500">No specializations linked yet.</dd>
                )}
              </div>
              <div>
                <dt className="text-xs font-medium uppercase text-slate-500">Status</dt>
                <dd className="mt-1">
                  <StatusBadge tone={detailDepartment.is_active ? "success" : "neutral"}>
                    {detailDepartment.is_active ? "Active" : "Inactive"}
                  </StatusBadge>
                </dd>
              </div>
            </dl>
            <div className="mt-6 flex justify-end">
              <button
                type="button"
                onClick={() => setDetailDepartment(null)}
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
          aria-labelledby="dept-toggle-title"
          className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/40 p-4"
        >
          <div className="w-full max-w-sm rounded-xl bg-white p-6 shadow-xl">
            <h3 id="dept-toggle-title" className="text-lg font-semibold text-slate-900">
              {confirmToggle.nextActive ? "Activate Department" : "Deactivate Department"}
            </h3>
            <p className="mt-2 text-sm text-slate-600">
              Confirm {confirmToggle.nextActive ? "activating" : "deactivating"}{" "}
              <span className="font-medium text-slate-900">
                {confirmToggle.department.department_name}
              </span>
              ? Historical appointments and clinician assignments are preserved.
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
                    departmentId: confirmToggle.department.department_id,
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
