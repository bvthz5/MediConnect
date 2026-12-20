import type {
  PlatformDepartmentItem,
  PlatformHospitalSummary,
} from "@mediconnect/shared-types";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { AdminIcon } from "../../../components/AdminIcon";
import {
  ConfirmDialog,
  DetailDrawer,
  EmptyState,
  ErrorState,
  FilterBar,
  formatDateTime,
  formatNumber,
  FormModal,
  PaginationBar,
  SemanticBadge,
  SortableHeader,
  TableSkeleton,
} from "../components/PlatformPrimitives";
import { useToast } from "../components/ToastProvider";
import {
  activateClinicalDepartment,
  archiveClinicalDepartment,
  createClinicalDepartment,
  deactivateClinicalDepartment,
  deleteClinicalDepartment,
  extractPlatformError,
  fetchClinicalDepartmentDetail,
  fetchClinicalDepartments,
  platformKeys,
  updateClinicalDepartment,
} from "../platformApi";

export function ClinicalDepartmentsTab({
  selectedHospitalId,
  selectedHospital,
  hospitals,
}: {
  selectedHospitalId: number | null;
  selectedHospital: PlatformHospitalSummary | null;
  hospitals: PlatformHospitalSummary[];
}) {
  const queryClient = useQueryClient();
  const { pushToast } = useToast();

  const [search, setSearch] = useState("");
  const [activeFilter, setActiveFilter] = useState("");
  const [sortBy, setSortBy] = useState<"department_name" | "is_active" | "hospital_name">(
    "department_name",
  );
  const [sortDir, setSortDir] = useState<"asc" | "desc">("asc");
  const [page, setPage] = useState(1);

  const [formMode, setFormMode] = useState<"create" | "edit" | null>(null);
  const [editing, setEditing] = useState<PlatformDepartmentItem | null>(null);
  const [formHospitalId, setFormHospitalId] = useState("");
  const [formName, setFormName] = useState("");
  const [formDesc, setFormDesc] = useState("");

  const [detailId, setDetailId] = useState<number | null>(null);
  const [confirmAction, setConfirmAction] = useState<{
    dept: PlatformDepartmentItem;
    mode: "activate" | "deactivate" | "archive" | "delete";
  } | null>(null);

  const params: Record<string, string> = {
    page: String(page),
    page_size: "15",
    sort_by: sortBy,
    sort_dir: sortDir,
  };
  if (selectedHospitalId !== null) params.hospital_id = String(selectedHospitalId);
  if (search.trim()) params.search = search.trim();
  if (activeFilter) params.is_active = activeFilter;

  const listQuery = useQuery({
    queryKey: platformKeys.clinicalDepartments(params),
    queryFn: () => fetchClinicalDepartments(params),
  });

  const detailQuery = useQuery({
    queryKey: platformKeys.clinicalDepartmentDetail(detailId ?? 0),
    queryFn: () => fetchClinicalDepartmentDetail(detailId ?? 0),
    enabled: detailId !== null,
  });

  const invalidate = async (deptId?: number) => {
    await Promise.all([
      queryClient.invalidateQueries({ queryKey: platformKeys.clinicalDepartmentsAll }),
      queryClient.invalidateQueries({ queryKey: platformKeys.hospitalsAll }),
      queryClient.invalidateQueries({ queryKey: platformKeys.dashboardAll }),
      ...(selectedHospitalId
        ? [
            queryClient.invalidateQueries({
              queryKey: platformKeys.hospitalDetail(selectedHospitalId),
            }),
          ]
        : []),
      ...(deptId
        ? [
            queryClient.invalidateQueries({
              queryKey: platformKeys.clinicalDepartmentDetail(deptId),
            }),
          ]
        : []),
    ]);
  };

  const createMutation = useMutation({
    mutationFn: () =>
      createClinicalDepartment({
        hospital_id: selectedHospitalId ?? Number(formHospitalId),
        department_name: formName.trim(),
        description: formDesc.trim() || null,
      }),
    onSuccess: async (created) => {
      await invalidate();
      setFormMode(null);
      pushToast({
        tone: "success",
        title: "Department created",
        description: `${created.department_name} added to ${created.hospital_name}.`,
      });
    },
  });

  const updateMutation = useMutation({
    mutationFn: (departmentId: number) =>
      updateClinicalDepartment(departmentId, {
        department_name: formName.trim(),
        description: formDesc.trim() || null,
      }),
    onSuccess: async (updated) => {
      await invalidate(updated.department_id);
      setFormMode(null);
      setEditing(null);
      pushToast({
        tone: "success",
        title: "Department updated",
        description: `Saved changes to ${updated.department_name}.`,
      });
    },
  });

  const actionMutation = useMutation({
    mutationFn: async ({
      departmentId,
      mode,
    }: {
      departmentId: number;
      mode: "activate" | "deactivate" | "archive" | "delete";
    }) => {
      if (mode === "delete") {
        await deleteClinicalDepartment(departmentId);
        return null;
      }
      if (mode === "archive") return archiveClinicalDepartment(departmentId);
      if (mode === "activate") return activateClinicalDepartment(departmentId);
      return deactivateClinicalDepartment(departmentId);
    },
    onSuccess: async (_res, vars) => {
      await invalidate(vars.departmentId);
      if (vars.mode === "delete" && detailId === vars.departmentId) {
        setDetailId(null);
      }
      setConfirmAction(null);
      pushToast({
        tone: "success",
        title:
          vars.mode === "delete"
            ? "Department deleted"
            : vars.mode === "archive"
              ? "Department archived"
              : vars.mode === "activate"
                ? "Department activated"
                : "Department deactivated",
      });
    },
  });

  const openCreate = () => {
    createMutation.reset();
    updateMutation.reset();
    setEditing(null);
    setFormHospitalId(selectedHospitalId ? String(selectedHospitalId) : "");
    setFormName("");
    setFormDesc("");
    setFormMode("create");
  };

  const openEdit = (dept: PlatformDepartmentItem) => {
    createMutation.reset();
    updateMutation.reset();
    setEditing(dept);
    setFormHospitalId(String(dept.hospital_id));
    setFormName(dept.department_name);
    setFormDesc(dept.description ?? "");
    setFormMode("edit");
  };

  const toggleSort = (col: "department_name" | "is_active" | "hospital_name") => {
    if (sortBy === col) setSortDir((d) => (d === "asc" ? "desc" : "asc"));
    else {
      setSortBy(col);
      setSortDir("asc");
    }
    setPage(1);
  };

  const data = listQuery.data;
  const hasFilters = Boolean(search.trim() || activeFilter);
  const detail = detailQuery.data;

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex flex-wrap items-center gap-2 text-xs text-slate-600">
          <span>
            Showing departments for{" "}
            <strong className="text-slate-900">
              {selectedHospital ? selectedHospital.hospital_name : "All Hospitals"}
            </strong>
          </span>
          {data && (
            <span className="rounded-md bg-slate-100 px-2 py-0.5 font-medium tabular-nums text-slate-700">
              {formatNumber(data.active_count)} active · {formatNumber(data.inactive_count)} inactive
            </span>
          )}
        </div>
        <button
          type="button"
          onClick={openCreate}
          disabled={hospitals.length === 0}
          className="inline-flex items-center gap-1.5 rounded-md bg-indigo-700 px-3.5 py-1.5 text-xs font-semibold text-white shadow-xs hover:bg-indigo-800 disabled:opacity-50"
        >
          <AdminIcon name="plus" className="h-3.5 w-3.5" />
          Create Department
        </button>
      </div>

      <FilterBar
        searchValue={search}
        onSearchChange={(val) => {
          setSearch(val);
          setPage(1);
        }}
        searchLabel="Search departments"
        searchPlaceholder="Search by department name, description, or hospital..."
        hasActiveFilters={hasFilters}
        onReset={() => {
          setSearch("");
          setActiveFilter("");
          setPage(1);
        }}
      >
        <select
          aria-label="Filter departments by status"
          value={activeFilter}
          onChange={(e) => {
            setActiveFilter(e.target.value);
            setPage(1);
          }}
          className="rounded-md border border-slate-200 bg-white px-2.5 py-1.5 text-xs font-medium text-slate-700"
        >
          <option value="">All statuses</option>
          <option value="true">Active</option>
          <option value="false">Inactive / Archived</option>
        </select>
      </FilterBar>

      {listQuery.isLoading ? (
        <TableSkeleton rows={6} cols={5} />
      ) : listQuery.isError ? (
        <ErrorState
          title="Unable to load departments"
          description={extractPlatformError(listQuery.error, "Failed to load departments.")}
          onRetry={() => void listQuery.refetch()}
        />
      ) : !data || data.items.length === 0 ? (
        <EmptyState
          icon="layers"
          title={hasFilters ? "No matching departments" : "No departments configured"}
          description={
            selectedHospital
              ? `No departments have been created for ${selectedHospital.hospital_name} yet.`
              : "Create a department under any registered hospital to organize clinical teams."
          }
          action={
            hasFilters || hospitals.length === 0 ? undefined : (
              <button
                type="button"
                onClick={openCreate}
                className="inline-flex items-center gap-1.5 rounded-md bg-indigo-700 px-3.5 py-2 text-xs font-semibold text-white hover:bg-indigo-800"
              >
                <AdminIcon name="plus" className="h-3.5 w-3.5" />
                Create Department
              </button>
            )
          }
        />
      ) : (
        <div className="overflow-hidden rounded-lg border border-slate-200/90 bg-white shadow-[0_1px_2px_rgba(15,23,42,0.04)]">
          <div className="overflow-x-auto">
            <table className="min-w-full divide-y divide-slate-200 text-left text-sm">
              <thead className="bg-slate-50/90">
                <tr>
                  <th className="px-4 py-3">
                    <SortableHeader
                      label="Department"
                      active={sortBy === "department_name"}
                      direction={sortDir}
                      onClick={() => toggleSort("department_name")}
                    />
                  </th>
                  {!selectedHospital && (
                    <th className="px-4 py-3">
                      <SortableHeader
                        label="Hospital"
                        active={sortBy === "hospital_name"}
                        direction={sortDir}
                        onClick={() => toggleSort("hospital_name")}
                      />
                    </th>
                  )}
                  <th className="px-4 py-3 text-[11px] font-semibold uppercase tracking-wider text-slate-500">
                    Assigned Doctors
                  </th>
                  <th className="px-4 py-3">
                    <SortableHeader
                      label="Status"
                      active={sortBy === "is_active"}
                      direction={sortDir}
                      onClick={() => toggleSort("is_active")}
                    />
                  </th>
                  <th className="px-4 py-3 text-right text-[11px] font-semibold uppercase tracking-wider text-slate-500">
                    Actions
                  </th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {data.items.map((dept) => (
                  <tr key={dept.department_id} className="transition-colors hover:bg-slate-50/70">
                    <td className="px-4 py-3">
                      <button
                        type="button"
                        onClick={() => setDetailId(dept.department_id)}
                        className="text-left font-semibold text-slate-900 hover:text-indigo-700 hover:underline"
                      >
                        {dept.department_name}
                      </button>
                      {dept.description && (
                        <p className="mt-0.5 max-w-md truncate text-xs text-slate-500">
                          {dept.description}
                        </p>
                      )}
                    </td>
                    {!selectedHospital && (
                      <td className="px-4 py-3">
                        <p className="text-xs font-medium text-slate-900">{dept.hospital_name}</p>
                        <p className="font-mono text-[11px] text-slate-500">{dept.hospital_code}</p>
                      </td>
                    )}
                    <td className="px-4 py-3 text-xs tabular-nums text-slate-700">
                      <span className="font-semibold text-slate-900">
                        {formatNumber(dept.doctor_count)}
                      </span>{" "}
                      <span className="text-slate-500">
                        ({formatNumber(dept.active_doctor_count)} active)
                      </span>
                    </td>
                    <td className="px-4 py-3">
                      <SemanticBadge>{dept.is_active ? "Active" : "Inactive"}</SemanticBadge>
                    </td>
                    <td className="whitespace-nowrap px-4 py-3 text-right">
                      <div className="inline-flex items-center gap-1">
                        <button
                          type="button"
                          onClick={() => setDetailId(dept.department_id)}
                          className="rounded-md px-2 py-1 text-xs font-semibold text-indigo-700 hover:bg-indigo-50"
                        >
                          Details
                        </button>
                        <button
                          type="button"
                          onClick={() => openEdit(dept)}
                          className="rounded-md px-2 py-1 text-xs font-medium text-slate-700 hover:bg-slate-100"
                        >
                          Edit
                        </button>
                        {dept.is_active ? (
                          <button
                            type="button"
                            onClick={() => {
                              actionMutation.reset();
                              setConfirmAction({ dept, mode: "archive" });
                            }}
                            className="rounded-md px-2 py-1 text-xs font-medium text-amber-700 hover:bg-amber-50"
                          >
                            Archive
                          </button>
                        ) : (
                          <button
                            type="button"
                            onClick={() => {
                              actionMutation.reset();
                              setConfirmAction({ dept, mode: "activate" });
                            }}
                            className="rounded-md px-2 py-1 text-xs font-semibold text-emerald-700 hover:bg-emerald-50"
                          >
                            Activate
                          </button>
                        )}
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <PaginationBar
            page={data.page}
            totalPages={data.total_pages}
            total={data.total}
            pageSize={data.page_size}
            onPageChange={setPage}
          />
        </div>
      )}

      {/* Create / Edit Department Modal */}
      <FormModal
        open={formMode !== null}
        title={formMode === "edit" ? "Edit Department" : "Create Department"}
        description={
          formMode === "edit"
            ? `Updating department in ${editing?.hospital_name}.`
            : selectedHospital
              ? `Adding department directly under ${selectedHospital.hospital_name}.`
              : "Select the hospital tenant that owns this clinical department."
        }
        errorMessage={
          createMutation.isError || updateMutation.isError
            ? extractPlatformError(
                createMutation.error ?? updateMutation.error,
                "Unable to save department.",
              )
            : null
        }
        onClose={() => setFormMode(null)}
      >
        <form
          onSubmit={(e) => {
            e.preventDefault();
            if (formMode === "edit" && editing) {
              updateMutation.mutate(editing.department_id);
            } else {
              createMutation.mutate();
            }
          }}
          className="space-y-4"
        >
          {formMode === "create" && !selectedHospital && (
            <div>
              <label htmlFor="dept_hospital" className="block text-xs font-semibold text-slate-700">
                Hospital <span className="text-rose-600">*</span>
              </label>
              <select
                id="dept_hospital"
                required
                value={formHospitalId}
                onChange={(e) => setFormHospitalId(e.target.value)}
                className="mt-1 w-full rounded-md border border-slate-300 bg-white px-3 py-2 text-sm"
              >
                <option value="">Select hospital...</option>
                {hospitals.map((h) => (
                  <option key={h.hospital_id} value={h.hospital_id}>
                    {h.hospital_name} ({h.hospital_code})
                  </option>
                ))}
              </select>
            </div>
          )}
          <div>
            <label htmlFor="dept_name" className="block text-xs font-semibold text-slate-700">
              Department Name <span className="text-rose-600">*</span>
            </label>
            <input
              id="dept_name"
              required
              minLength={2}
              maxLength={100}
              value={formName}
              onChange={(e) => setFormName(e.target.value)}
              placeholder="e.g. Cardiology, Orthopedics, Internal Medicine"
              className="mt-1 w-full rounded-md border border-slate-300 px-3 py-2 text-sm"
            />
          </div>
          <div>
            <label htmlFor="dept_desc" className="block text-xs font-semibold text-slate-700">
              Clinical Scope / Description
            </label>
            <textarea
              id="dept_desc"
              rows={3}
              maxLength={300}
              value={formDesc}
              onChange={(e) => setFormDesc(e.target.value)}
              placeholder="Optional summary of clinical services offered by this department"
              className="mt-1 w-full rounded-md border border-slate-300 px-3 py-2 text-sm"
            />
          </div>
          <div className="flex justify-end gap-2 border-t border-slate-100 pt-4">
            <button
              type="button"
              onClick={() => setFormMode(null)}
              className="rounded-md border border-slate-300 px-4 py-2 text-xs font-semibold text-slate-700"
            >
              Cancel
            </button>
            <button
              type="submit"
              disabled={createMutation.isPending || updateMutation.isPending}
              className="rounded-md bg-indigo-700 px-4 py-2 text-xs font-semibold text-white hover:bg-indigo-800 disabled:opacity-50"
            >
              {createMutation.isPending || updateMutation.isPending
                ? "Saving..."
                : formMode === "edit"
                  ? "Save Changes"
                  : "Create Department"}
            </button>
          </div>
        </form>
      </FormModal>

      {/* Department Detail Drawer */}
      <DetailDrawer
        open={detailId !== null}
        title={detail?.department_name ?? `Department #${detailId}`}
        subtitle={detail ? `${detail.hospital_name} (${detail.hospital_code})` : undefined}
        badge={
          detail ? (
            <SemanticBadge>{detail.is_active ? "Active" : "Inactive"}</SemanticBadge>
          ) : undefined
        }
        onClose={() => setDetailId(null)}
        width="xl"
        footer={
          detail ? (
            <>
              <button
                type="button"
                onClick={() => openEdit(detail)}
                className="rounded-md border border-slate-300 bg-white px-3 py-1.5 text-xs font-semibold text-slate-700 hover:bg-slate-50"
              >
                Edit
              </button>
              {detail.is_active ? (
                <>
                  <button
                    type="button"
                    onClick={() => {
                      actionMutation.reset();
                      setConfirmAction({ dept: detail, mode: "deactivate" });
                    }}
                    className="rounded-md border border-amber-300 bg-amber-50 px-3 py-1.5 text-xs font-semibold text-amber-800 hover:bg-amber-100"
                  >
                    Deactivate
                  </button>
                  <button
                    type="button"
                    onClick={() => {
                      actionMutation.reset();
                      setConfirmAction({ dept: detail, mode: "archive" });
                    }}
                    className="rounded-md border border-slate-300 bg-white px-3 py-1.5 text-xs font-semibold text-slate-700 hover:bg-slate-100"
                  >
                    Archive
                  </button>
                </>
              ) : (
                <button
                  type="button"
                  onClick={() => {
                    actionMutation.reset();
                    setConfirmAction({ dept: detail, mode: "activate" });
                  }}
                  className="rounded-md bg-emerald-700 px-3 py-1.5 text-xs font-semibold text-white hover:bg-emerald-800"
                >
                  Activate
                </button>
              )}
              <button
                type="button"
                disabled={!detail.can_delete}
                title={detail.delete_block_reason ?? "Delete unassigned department"}
                onClick={() => {
                  actionMutation.reset();
                  setConfirmAction({ dept: detail, mode: "delete" });
                }}
                className="rounded-md border border-rose-300 bg-white px-3 py-1.5 text-xs font-semibold text-rose-700 hover:bg-rose-50 disabled:cursor-not-allowed disabled:opacity-45"
              >
                Delete
              </button>
            </>
          ) : undefined
        }
      >
        {detailQuery.isLoading ? (
          <TableSkeleton rows={4} cols={2} />
        ) : detailQuery.isError ? (
          <ErrorState
            title="Unable to load department detail"
            description={extractPlatformError(detailQuery.error, "Failed to load department.")}
            onRetry={() => void detailQuery.refetch()}
          />
        ) : detail ? (
          <div className="space-y-5">
            <section className="rounded-lg border border-slate-200 bg-slate-50/70 p-4 text-xs">
              <dl className="grid grid-cols-2 gap-3">
                <div>
                  <dt className="text-slate-500">Hospital Tenant</dt>
                  <dd className="mt-0.5 font-semibold text-slate-900">
                    {detail.hospital_name} ({detail.hospital_code})
                  </dd>
                </div>
                <div>
                  <dt className="text-slate-500">Department ID</dt>
                  <dd className="mt-0.5 font-mono text-slate-800">#{detail.department_id}</dd>
                </div>
                <div className="col-span-2">
                  <dt className="text-slate-500">Description</dt>
                  <dd className="mt-0.5 text-slate-800">
                    {detail.description || "No description recorded."}
                  </dd>
                </div>
              </dl>
              {!detail.department_head_supported && (
                <p className="mt-3 rounded border border-slate-200 bg-white px-2.5 py-2 text-[11px] text-slate-600">
                  Schema note: <code className="rounded bg-slate-100 px-1">dbo.Department</code>{" "}
                  currently stores Name, Description, Status, and HospitalID. Department Head and
                  Department Code fields are not part of the active database schema.
                </p>
              )}
            </section>

            {!detail.can_delete && detail.delete_block_reason && (
              <div className="rounded-lg border border-amber-200 bg-amber-50/70 px-3.5 py-2.5 text-xs text-amber-900">
                <span className="font-semibold">Dependency protection: </span>
                {detail.delete_block_reason}
              </div>
            )}

            <section className="rounded-lg border border-slate-200 bg-white p-4">
              <h4 className="text-xs font-semibold uppercase tracking-wider text-slate-600">
                Assigned Doctors ({detail.assigned_doctors.length})
              </h4>
              {detail.assigned_doctors.length === 0 ? (
                <p className="mt-2 text-xs text-slate-500">
                  No doctors are currently assigned to this department.
                </p>
              ) : (
                <ul className="mt-3 divide-y divide-slate-100">
                  {detail.assigned_doctors.map((doc) => (
                    <li
                      key={doc.doctor_id}
                      className="flex items-center justify-between gap-3 py-2.5 text-xs"
                    >
                      <div>
                        <p className="font-semibold text-slate-900">{doc.display_name}</p>
                        <p className="text-slate-500">
                          {doc.professional_registration_no} · {doc.email}
                        </p>
                        {doc.specializations.length > 0 && (
                          <p className="mt-0.5 text-[11px] text-teal-700">
                            {doc.specializations.join(", ")}
                          </p>
                        )}
                      </div>
                      <SemanticBadge>{doc.hospital_doctor_status}</SemanticBadge>
                    </li>
                  ))}
                </ul>
              )}
            </section>

            <section className="rounded-lg border border-slate-200 bg-white p-4">
              <h4 className="text-xs font-semibold uppercase tracking-wider text-slate-600">
                Administrative History ({detail.audit_history.length})
              </h4>
              {detail.audit_history.length === 0 ? (
                <p className="mt-2 text-xs text-slate-500">No audit history for this department.</p>
              ) : (
                <ul className="mt-3 divide-y divide-slate-100">
                  {detail.audit_history.map((ev) => (
                    <li key={ev.audit_event_id} className="py-2 text-xs">
                      <div className="flex justify-between gap-2">
                        <span className="font-semibold text-slate-900">{ev.event_type}</span>
                        <span className="tabular-nums text-[11px] text-slate-400">
                          {formatDateTime(ev.occurred_at)}
                        </span>
                      </div>
                      <p className="mt-0.5 text-slate-600">{ev.event_summary}</p>
                    </li>
                  ))}
                </ul>
              )}
            </section>
          </div>
        ) : null}
      </DetailDrawer>

      {/* Lifecycle / Deletion Confirmation */}
      <ConfirmDialog
        open={confirmAction !== null}
        title={
          confirmAction?.mode === "delete"
            ? `Delete ${confirmAction.dept.department_name}`
            : confirmAction?.mode === "archive"
              ? `Archive ${confirmAction.dept.department_name}`
              : confirmAction?.mode === "deactivate"
                ? `Deactivate ${confirmAction.dept.department_name}`
                : `Activate ${confirmAction?.dept.department_name ?? ""}`
        }
        description={
          confirmAction
            ? `Confirm ${confirmAction.mode} action for "${confirmAction.dept.department_name}" in ${confirmAction.dept.hospital_name}?`
            : ""
        }
        consequence={
          confirmAction?.mode === "delete"
            ? "Permanently deletes this department record. Blocked automatically if any doctors are assigned."
            : confirmAction?.mode === "archive" || confirmAction?.mode === "deactivate"
              ? "Hides this department from active patient search and booking while retaining historical doctor links and audit logs."
              : "Makes this department active for scheduling and clinical assignments."
        }
        tone={
          confirmAction?.mode === "delete"
            ? "danger"
            : confirmAction?.mode === "archive" || confirmAction?.mode === "deactivate"
              ? "warning"
              : "primary"
        }
        confirmLabel={
          confirmAction?.mode === "delete"
            ? "Delete Department"
            : confirmAction?.mode === "archive"
              ? "Archive Department"
              : confirmAction?.mode === "deactivate"
                ? "Deactivate"
                : "Activate"
        }
        pending={actionMutation.isPending}
        errorMessage={
          actionMutation.isError
            ? extractPlatformError(actionMutation.error, "Department action failed.")
            : null
        }
        onCancel={() => {
          actionMutation.reset();
          setConfirmAction(null);
        }}
        onConfirm={() => {
          if (!confirmAction) return;
          actionMutation.mutate({
            departmentId: confirmAction.dept.department_id,
            mode: confirmAction.mode,
          });
        }}
      />
    </div>
  );
}
