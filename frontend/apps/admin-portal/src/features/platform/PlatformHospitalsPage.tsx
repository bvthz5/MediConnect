import type { HospitalStatus, PlatformHospitalSummary } from "@mediconnect/shared-types";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { AdminIcon } from "../../components/AdminIcon";
import {
  ConfirmDialog,
  EmptyState,
  ErrorState,
  FilterBar,
  formatNumber,
  formatShortDate,
  FormModal,
  PageHeader,
  PaginationBar,
  SemanticBadge,
  SortableHeader,
  TableSkeleton,
} from "./components/PlatformPrimitives";
import { useToast } from "./components/ToastProvider";
import { PlatformNameChangeRequestsPanel } from "./components/PlatformNameChangeRequestsPanel";
import {
  createPlatformHospital,
  deletePlatformHospital,
  extractPlatformError,
  fetchPlatformHospitalDetail,
  fetchPlatformHospitals,
  platformKeys,
  reactivatePlatformHospital,
  setPlatformHospitalActive,
  suspendPlatformHospital,
  updatePlatformHospital,
} from "./platformApi";

type LifecycleAction = "activate" | "reactivate" | "deactivate" | "suspend";

export function PlatformHospitalsPage() {
  const queryClient = useQueryClient();
  const { pushToast } = useToast();
  const [searchParams, setSearchParams] = useSearchParams();

  const [search, setSearch] = useState("");
  const [statusFilter, setStatusFilter] = useState(searchParams.get("status") ?? "");
  const [sortBy, setSortBy] = useState("hospital_name");
  const [sortDir, setSortDir] = useState<"asc" | "desc">("asc");
  const [page, setPage] = useState(1);

  const [formMode, setFormMode] = useState<"create" | "edit" | null>(null);
  const [editing, setEditing] = useState<PlatformHospitalSummary | null>(null);
  const [code, setCode] = useState("");
  const [name, setName] = useState("");
  const [regNo, setRegNo] = useState("");
  const [statusVal, setStatusVal] = useState<HospitalStatus>("Active");

  const [pendingAction, setPendingAction] = useState<{
    hospital: PlatformHospitalSummary;
    action: LifecycleAction;
  } | null>(null);
  const [deleteTarget, setDeleteTarget] = useState<PlatformHospitalSummary | null>(null);
  const [deleteReason, setDeleteReason] = useState("");

  useEffect(() => {
    if (searchParams.get("action") === "create") {
      setEditing(null);
      setCode("");
      setName("");
      setRegNo("");
      setStatusVal("Active");
      setFormMode("create");
      const next = new URLSearchParams(searchParams);
      next.delete("action");
      setSearchParams(next, { replace: true });
    }
  }, [searchParams, setSearchParams]);

  const params: Record<string, string> = {
    page: String(page),
    page_size: "12",
    sort_by: sortBy,
    sort_dir: sortDir,
  };
  if (search.trim()) params.search = search.trim();
  if (statusFilter) params.hospital_status = statusFilter;

  const hospitalsQuery = useQuery({
    queryKey: platformKeys.hospitals(params),
    queryFn: () => fetchPlatformHospitals(params),
  });

  const invalidateAll = async () => {
    await Promise.all([
      queryClient.invalidateQueries({ queryKey: platformKeys.hospitalsAll }),
      queryClient.invalidateQueries({ queryKey: platformKeys.dashboardAll }),
      queryClient.invalidateQueries({ queryKey: platformKeys.notifications }),
    ]);
  };

  const createMutation = useMutation({
    mutationFn: () =>
      createPlatformHospital({
        hospital_code: code.trim(),
        hospital_name: name.trim(),
        registration_number: regNo.trim(),
        hospital_status: statusVal,
      }),
    onSuccess: async (created) => {
      await invalidateAll();
      setFormMode(null);
      pushToast({
        tone: "success",
        title: "Hospital registered",
        description: `${created.hospital_name} (${created.hospital_code}) has been created.`,
      });
    },
  });

  const updateMutation = useMutation({
    mutationFn: (hospitalId: number) =>
      updatePlatformHospital(hospitalId, {
        hospital_name: name.trim(),
        registration_number: regNo.trim(),
        hospital_status: statusVal,
      }),
    onSuccess: async (updated) => {
      await invalidateAll();
      await queryClient.invalidateQueries({
        queryKey: platformKeys.hospitalDetail(updated.hospital_id),
      });
      setFormMode(null);
      setEditing(null);
      pushToast({
        tone: "success",
        title: "Hospital updated",
        description: `Saved changes to ${updated.hospital_name}.`,
      });
    },
  });

  const lifecycleMutation = useMutation({
    mutationFn: ({
      hospitalId,
      action,
      reason,
    }: {
      hospitalId: number;
      action: LifecycleAction;
      reason?: string;
    }) => {
      const payload = reason ? { reason } : undefined;
      if (action === "suspend") return suspendPlatformHospital(hospitalId, payload);
      if (action === "reactivate") return reactivatePlatformHospital(hospitalId, payload);
      return setPlatformHospitalActive(hospitalId, action === "activate", payload);
    },
    onSuccess: async (updated) => {
      await invalidateAll();
      await queryClient.invalidateQueries({
        queryKey: platformKeys.hospitalDetail(updated.hospital_id),
      });
      setPendingAction(null);
      pushToast({
        tone: "success",
        title: "Hospital status updated",
        description: `${updated.hospital_name} is now ${updated.hospital_status}.`,
      });
    },
    onError: (err) => {
      pushToast({
        tone: "error",
        title: "Lifecycle change failed",
        description: extractPlatformError(err, "Unable to update hospital status."),
      });
    },
  });

  const deleteDetailQuery = useQuery({
    queryKey: platformKeys.hospitalDetail(deleteTarget?.hospital_id ?? 0),
    queryFn: () => fetchPlatformHospitalDetail(deleteTarget!.hospital_id),
    enabled: deleteTarget !== null,
  });

  const deleteMutation = useMutation({
    mutationFn: (input: { hospitalId: number; reason: string }) =>
      deletePlatformHospital(input.hospitalId, input.reason),
    onSuccess: async (_data, vars) => {
      const deletedName = deleteTarget?.hospital_name ?? `Hospital #${vars.hospitalId}`;
      setDeleteTarget(null);
      setDeleteReason("");
      await invalidateAll();
      pushToast({
        tone: "success",
        title: "Hospital deleted",
        description: `Permanently removed unused hospital "${deletedName}".`,
      });
    },
    onError: (err) => {
      pushToast({
        tone: "error",
        title: "Hospital deletion blocked",
        description: extractPlatformError(err, "Unable to delete hospital."),
      });
    },
  });

  const openCreate = () => {
    createMutation.reset();
    updateMutation.reset();
    setEditing(null);
    setCode("");
    setName("");
    setRegNo("");
    setStatusVal("Active");
    setFormMode("create");
  };

  const openEdit = (h: PlatformHospitalSummary) => {
    createMutation.reset();
    updateMutation.reset();
    setEditing(h);
    setCode(h.hospital_code);
    setName(h.hospital_name);
    setRegNo(h.registration_number);
    setStatusVal(h.hospital_status);
    setFormMode("edit");
  };

  const toggleSort = (col: string) => {
    if (sortBy === col) {
      setSortDir((d) => (d === "asc" ? "desc" : "asc"));
    } else {
      setSortBy(col);
      setSortDir("asc");
    }
    setPage(1);
  };

  const data = hospitalsQuery.data;
  const hasFilters = Boolean(search.trim() || statusFilter);

  const lifecycleCopy = (item: { hospital: PlatformHospitalSummary; action: LifecycleAction }) => {
    const hName = item.hospital.hospital_name;
    switch (item.action) {
      case "suspend":
        return {
          title: `Suspend ${hName}`,
          description: `Suspend hospital tenant "${hName}" (${item.hospital.hospital_code})?`,
          consequence:
            `Active Admins: ${item.hospital.active_admin_count ?? 0} · Doctors: ${item.hospital.doctor_count ?? 0} · Departments: ${item.hospital.department_count ?? 0}. Hospital operations are paused and HospitalAdmin access to this tenant is restricted until reactivated. Historical clinical and audit data remain intact.`,
          confirmLabel: "Suspend Hospital",
          tone: "danger" as const,
          requireReason: true,
        };
      case "deactivate":
        return {
          title: `Deactivate ${hName}`,
          description: `Mark hospital "${hName}" as Inactive?`,
          consequence:
            `Active Admins: ${item.hospital.active_admin_count ?? 0} · Doctors: ${item.hospital.doctor_count ?? 0} · Departments: ${item.hospital.department_count ?? 0}. The hospital is moved out of active service without deleting dependent records. You can reactivate it at any time.`,
          confirmLabel: "Deactivate Hospital",
          tone: "warning" as const,
          requireReason: true,
        };
      case "reactivate":
        return {
          title: `Reactivate ${hName}`,
          description: `Restore hospital "${hName}" to Active status?`,
          consequence:
            "Hospital tenant status returns to Active and authorized HospitalAdmins regain operational access.",
          confirmLabel: "Reactivate Hospital",
          tone: "primary" as const,
          requireReason: false,
        };
      default:
        return {
          title: `Activate ${hName}`,
          description: `Activate hospital "${hName}" for platform operations?`,
          consequence:
            "The hospital transitions to Active status and becomes available for clinical directory and admin operations.",
          confirmLabel: "Activate Hospital",
          tone: "primary" as const,
          requireReason: false,
        };
    }
  };

  const confirmCopy = pendingAction ? lifecycleCopy(pendingAction) : null;

  return (
    <div className="space-y-5">
      <PageHeader
        eyebrow="Tenant Directory"
        title="Hospitals"
        description="Register hospital tenants, monitor onboarding readiness, and manage operational lifecycle transitions without unsafe deletion."
        meta={
          data ? (
            <span className="rounded-md bg-slate-100 px-2 py-0.5 text-xs font-semibold tabular-nums text-slate-700">
              {formatNumber(data.total)} total
            </span>
          ) : null
        }
        actions={
          <>
            <button
              type="button"
              onClick={() => void hospitalsQuery.refetch()}
              className="inline-flex items-center gap-1.5 rounded-md border border-slate-200 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 transition-colors hover:bg-slate-50"
            >
              <AdminIcon name="refresh" className="h-3.5 w-3.5" />
              Refresh
            </button>
            <button
              type="button"
              onClick={openCreate}
              className="inline-flex items-center gap-1.5 rounded-md bg-indigo-700 px-3.5 py-1.5 text-xs font-semibold text-white shadow-xs transition-colors hover:bg-indigo-800"
            >
              <AdminIcon name="plus" className="h-3.5 w-3.5" />
              Register Hospital
            </button>
          </>
        }
      />

      <FilterBar
        searchValue={search}
        onSearchChange={(val) => {
          setSearch(val);
          setPage(1);
        }}
        searchLabel="Search hospitals"
        searchPlaceholder="Search by hospital name, code, or registration number..."
        hasActiveFilters={hasFilters}
        onReset={() => {
          setSearch("");
          setStatusFilter("");
          setPage(1);
        }}
      >
        <select
          aria-label="Filter hospitals by status"
          value={statusFilter}
          onChange={(e) => {
            setStatusFilter(e.target.value);
            setPage(1);
          }}
          className="rounded-md border border-slate-200 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 focus:border-indigo-500 focus:outline-none focus:ring-2 focus:ring-indigo-500/20"
        >
          <option value="">All statuses</option>
          <option value="Active">Active</option>
          <option value="Pending">Pending</option>
          <option value="Suspended">Suspended</option>
          <option value="Inactive">Inactive</option>
        </select>
      </FilterBar>

      {hospitalsQuery.isLoading ? (
        <TableSkeleton rows={6} cols={6} />
      ) : hospitalsQuery.isError ? (
        <ErrorState
          title="Unable to load hospitals"
          description={extractPlatformError(hospitalsQuery.error, "Failed to load hospital directory.")}
          onRetry={() => void hospitalsQuery.refetch()}
        />
      ) : !data || data.items.length === 0 ? (
        <EmptyState
          icon="building"
          title={hasFilters ? "No matching hospitals" : "No hospitals registered yet"}
          description={
            hasFilters
              ? "Try adjusting your search term or status filter."
              : "Register your first hospital tenant to configure administrators, departments, and doctors."
          }
          action={
            hasFilters ? undefined : (
              <button
                type="button"
                onClick={openCreate}
                className="inline-flex items-center gap-1.5 rounded-md bg-indigo-700 px-3.5 py-2 text-xs font-semibold text-white hover:bg-indigo-800"
              >
                <AdminIcon name="plus" className="h-3.5 w-3.5" />
                Register First Hospital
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
                      label="Hospital"
                      active={sortBy === "hospital_name"}
                      direction={sortDir}
                      onClick={() => toggleSort("hospital_name")}
                    />
                  </th>
                  <th className="px-4 py-3">
                    <SortableHeader
                      label="Code & Reg #"
                      active={sortBy === "hospital_code"}
                      direction={sortDir}
                      onClick={() => toggleSort("hospital_code")}
                    />
                  </th>
                  <th className="px-4 py-3">
                    <SortableHeader
                      label="Status"
                      active={sortBy === "hospital_status"}
                      direction={sortDir}
                      onClick={() => toggleSort("hospital_status")}
                    />
                  </th>
                  <th className="px-4 py-3 text-[11px] font-semibold uppercase tracking-wider text-slate-500">
                    Footprint
                  </th>
                  <th className="px-4 py-3">
                    <SortableHeader
                      label="Created"
                      active={sortBy === "created_at"}
                      direction={sortDir}
                      onClick={() => toggleSort("created_at")}
                    />
                  </th>
                  <th className="px-4 py-3 text-right text-[11px] font-semibold uppercase tracking-wider text-slate-500">
                    Actions
                  </th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {data.items.map((h) => {
                  const isActive = h.hospital_status === "Active";
                  const isSuspendedOrInactive =
                    h.hospital_status === "Suspended" || h.hospital_status === "Inactive";
                  return (
                    <tr key={h.hospital_id} className="transition-colors hover:bg-slate-50/70">
                      <td className="px-4 py-3">
                        <Link
                          to={`/platform/hospitals/${h.hospital_id}`}
                          className="font-semibold text-slate-900 hover:text-indigo-700 hover:underline"
                        >
                          {h.hospital_name}
                        </Link>
                        <p className="mt-0.5 text-[11px] text-slate-500">ID #{h.hospital_id}</p>
                      </td>
                      <td className="px-4 py-3">
                        <p className="font-mono text-xs font-medium text-slate-800">
                          {h.hospital_code}
                        </p>
                        <p className="mt-0.5 text-xs text-slate-500">{h.registration_number}</p>
                      </td>
                      <td className="px-4 py-3">
                        <SemanticBadge>{h.hospital_status}</SemanticBadge>
                      </td>
                      <td className="px-4 py-3">
                        <div className="flex flex-wrap gap-1.5 text-[11px] tabular-nums text-slate-600">
                          <span className="rounded bg-slate-100 px-1.5 py-0.5">
                            {formatNumber(h.active_admin_count ?? 0)} admins
                          </span>
                          <span className="rounded bg-slate-100 px-1.5 py-0.5">
                            {formatNumber(h.department_count ?? 0)} depts
                          </span>
                          <span className="rounded bg-slate-100 px-1.5 py-0.5">
                            {formatNumber(h.doctor_count ?? 0)} doctors
                          </span>
                        </div>
                      </td>
                      <td className="whitespace-nowrap px-4 py-3 text-xs tabular-nums text-slate-500">
                        {formatShortDate(h.created_at)}
                      </td>
                      <td className="whitespace-nowrap px-4 py-3 text-right">
                        <div className="inline-flex items-center gap-1">
                          <Link
                            to={`/platform/hospitals/${h.hospital_id}`}
                            className="rounded-md px-2 py-1 text-xs font-semibold text-indigo-700 transition-colors hover:bg-indigo-50"
                          >
                            Profile
                          </Link>
                          <button
                            type="button"
                            onClick={() => openEdit(h)}
                            className="rounded-md px-2 py-1 text-xs font-medium text-slate-700 transition-colors hover:bg-slate-100"
                          >
                            Edit
                          </button>
                          {isActive ? (
                            <>
                              <button
                                type="button"
                                onClick={() =>
                                  setPendingAction({ hospital: h, action: "deactivate" })
                                }
                                className="rounded-md px-2 py-1 text-xs font-medium text-amber-700 transition-colors hover:bg-amber-50"
                              >
                                Deactivate
                              </button>
                              <button
                                type="button"
                                onClick={() =>
                                  setPendingAction({ hospital: h, action: "suspend" })
                                }
                                className="rounded-md px-2 py-1 text-xs font-medium text-rose-700 transition-colors hover:bg-rose-50"
                              >
                                Suspend
                              </button>
                            </>
                          ) : (
                            <button
                              type="button"
                              onClick={() =>
                                setPendingAction({
                                  hospital: h,
                                  action: isSuspendedOrInactive ? "reactivate" : "activate",
                                })
                              }
                              className="rounded-md px-2 py-1 text-xs font-semibold text-emerald-700 transition-colors hover:bg-emerald-50"
                            >
                              {isSuspendedOrInactive ? "Reactivate" : "Activate"}
                            </button>
                          )}
                          <button
                            type="button"
                            onClick={() => {
                              deleteMutation.reset();
                              setDeleteReason("");
                              setDeleteTarget(h);
                            }}
                            className="rounded-md px-2 py-1 text-xs font-medium text-rose-700 transition-colors hover:bg-rose-50"
                          >
                            Delete
                          </button>
                        </div>
                      </td>
                    </tr>
                  );
                })}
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

      {/* Create / Edit Hospital Modal */}
      <FormModal
        open={formMode !== null}
        title={formMode === "edit" ? "Edit Hospital Information" : "Register Hospital"}
        description={
          formMode === "edit"
            ? "Update tenant profile metadata and lifecycle status. All edits are audit-logged."
            : "Create a new multi-hospital tenant record in MediConnect."
        }
        errorMessage={
          createMutation.isError || updateMutation.isError
            ? extractPlatformError(
                createMutation.error ?? updateMutation.error,
                "Unable to save hospital.",
              )
            : null
        }
        onClose={() => setFormMode(null)}
      >
        <form
          onSubmit={(e) => {
            e.preventDefault();
            if (formMode === "edit" && editing) {
              updateMutation.mutate(editing.hospital_id);
            } else {
              createMutation.mutate();
            }
          }}
          className="space-y-4"
        >
          {formMode === "create" && (
            <div>
              <label htmlFor="hospital_code" className="block text-xs font-semibold text-slate-700">
                Hospital Code <span className="text-rose-600">*</span>
              </label>
              <input
                id="hospital_code"
                required
                minLength={2}
                maxLength={40}
                value={code}
                onChange={(e) => setCode(e.target.value)}
                placeholder="e.g. MC_APOLLO_BLR"
                className="mt-1 w-full rounded-md border border-slate-300 px-3 py-2 font-mono text-sm uppercase text-slate-900 focus:border-indigo-500 focus:outline-none focus:ring-2 focus:ring-indigo-500/20"
              />
              <p className="mt-1 text-[11px] text-slate-500">
                Unique tenant code normalized to uppercase underscores. Immutable after creation.
              </p>
            </div>
          )}
          <div>
            <label htmlFor="hospital_name" className="block text-xs font-semibold text-slate-700">
              Hospital Name <span className="text-rose-600">*</span>
            </label>
            <input
              id="hospital_name"
              required
              minLength={2}
              maxLength={150}
              value={name}
              onChange={(e) => setName(e.target.value)}
              placeholder="e.g. St. Jude Memorial Medical Center"
              className="mt-1 w-full rounded-md border border-slate-300 px-3 py-2 text-sm text-slate-900 focus:border-indigo-500 focus:outline-none focus:ring-2 focus:ring-indigo-500/20"
            />
          </div>
          <div>
            <label
              htmlFor="registration_number"
              className="block text-xs font-semibold text-slate-700"
            >
              Official Registration Number <span className="text-rose-600">*</span>
            </label>
            <input
              id="registration_number"
              required
              minLength={2}
              maxLength={80}
              value={regNo}
              onChange={(e) => setRegNo(e.target.value)}
              placeholder="e.g. HOSP-REG-2026-0042"
              className="mt-1 w-full rounded-md border border-slate-300 px-3 py-2 text-sm text-slate-900 focus:border-indigo-500 focus:outline-none focus:ring-2 focus:ring-indigo-500/20"
            />
          </div>
          <div>
            <label htmlFor="hospital_status" className="block text-xs font-semibold text-slate-700">
              Initial Lifecycle Status
            </label>
            <select
              id="hospital_status"
              value={statusVal}
              onChange={(e) => setStatusVal(e.target.value as HospitalStatus)}
              className="mt-1 w-full rounded-md border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 focus:border-indigo-500 focus:outline-none focus:ring-2 focus:ring-indigo-500/20"
            >
              <option value="Active">Active</option>
              <option value="Pending">Pending (Onboarding)</option>
              <option value="Suspended">Suspended</option>
              <option value="Inactive">Inactive</option>
            </select>
          </div>
          <div className="flex justify-end gap-2 border-t border-slate-100 pt-4">
            <button
              type="button"
              onClick={() => setFormMode(null)}
              className="rounded-md border border-slate-300 bg-white px-4 py-2 text-xs font-semibold text-slate-700 hover:bg-slate-50"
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
                  : "Register Hospital"}
            </button>
          </div>
        </form>
      </FormModal>

      {/* Lifecycle Confirmation Dialog */}
      <ConfirmDialog
        open={pendingAction !== null}
        title={confirmCopy?.title ?? "Confirm status change"}
        description={confirmCopy?.description ?? ""}
        consequence={confirmCopy?.consequence}
        confirmLabel={confirmCopy?.confirmLabel}
        tone={confirmCopy?.tone ?? "primary"}
        requireReason={Boolean(confirmCopy?.requireReason)}
        reasonLabel={confirmCopy?.requireReason ? "Audit Reason (required)" : undefined}
        reasonPlaceholder="e.g., Scheduled maintenance or compliance hold"
        pending={lifecycleMutation.isPending}
        errorMessage={
          lifecycleMutation.isError
            ? extractPlatformError(lifecycleMutation.error, "Status update failed.")
            : null
        }
        onCancel={() => {
          lifecycleMutation.reset();
          setPendingAction(null);
        }}
        onConfirm={(reason) => {
          if (!pendingAction) return;
          lifecycleMutation.mutate({
            hospitalId: pendingAction.hospital.hospital_id,
            action: pendingAction.action,
            reason,
          });
        }}
      />

      <FormModal
        open={deleteTarget !== null}
        title={`Delete Hospital — ${deleteTarget?.hospital_name ?? ""}`}
        description="Permanent deletion is permitted only for unused hospitals with zero operational or audit records."
        errorMessage={
          deleteMutation.isError
            ? extractPlatformError(deleteMutation.error, "Hospital deletion failed.")
            : null
        }
        onClose={() => {
          deleteMutation.reset();
          setDeleteTarget(null);
        }}
      >
        {deleteTarget && (
          <form
            onSubmit={(e) => {
              e.preventDefault();
              if (!deleteDetailQuery.data?.dependencies?.can_delete || deleteReason.trim().length < 3) {
                return;
              }
              deleteMutation.mutate({
                hospitalId: deleteTarget.hospital_id,
                reason: deleteReason.trim(),
              });
            }}
            className="space-y-4"
          >
            <dl className="grid grid-cols-2 gap-3 rounded-lg border border-slate-200 bg-slate-50 p-3 text-xs">
              <div>
                <dt className="text-slate-500">Hospital</dt>
                <dd className="font-semibold text-slate-900">
                  {deleteTarget.hospital_name} (#{deleteTarget.hospital_id})
                </dd>
              </div>
              <div>
                <dt className="text-slate-500">Code &amp; Status</dt>
                <dd className="font-semibold text-slate-900">
                  {deleteTarget.hospital_code} · {deleteTarget.hospital_status}
                </dd>
              </div>
              <div>
                <dt className="text-slate-500">Active Admins</dt>
                <dd className="tabular-nums font-medium text-slate-800">
                  {deleteDetailQuery.data
                    ? deleteDetailQuery.data.active_admin_count
                    : (deleteTarget.active_admin_count ?? 0)}
                </dd>
              </div>
              <div>
                <dt className="text-slate-500">Doctors</dt>
                <dd className="tabular-nums font-medium text-slate-800">
                  {deleteDetailQuery.data?.dependencies?.doctors ?? (deleteTarget.doctor_count ?? 0)}
                </dd>
              </div>
              <div>
                <dt className="text-slate-500">Departments</dt>
                <dd className="tabular-nums font-medium text-slate-800">
                  {deleteDetailQuery.data?.dependencies?.departments ??
                    (deleteTarget.department_count ?? 0)}
                </dd>
              </div>
              <div>
                <dt className="text-slate-500">Patients</dt>
                <dd className="tabular-nums font-medium text-slate-800">
                  {deleteDetailQuery.isPending
                    ? "Checking..."
                    : (deleteDetailQuery.data?.dependencies?.patients ?? 0)}
                </dd>
              </div>
              <div>
                <dt className="text-slate-500">Appointments</dt>
                <dd className="tabular-nums font-medium text-slate-800">
                  {deleteDetailQuery.isPending
                    ? "Checking..."
                    : (deleteDetailQuery.data?.dependencies?.appointments ?? 0)}
                </dd>
              </div>
              <div>
                <dt className="text-slate-500">Pending Invitations</dt>
                <dd className="tabular-nums font-medium text-slate-800">
                  {deleteDetailQuery.isPending
                    ? "Checking..."
                    : (deleteDetailQuery.data?.dependencies?.pending_invitations ?? 0)}
                </dd>
              </div>
            </dl>

            {deleteDetailQuery.isPending ? (
              <p className="text-xs text-slate-500">Checking hospital dependencies...</p>
            ) : deleteDetailQuery.data && !deleteDetailQuery.data.dependencies?.can_delete ? (
              <div className="rounded-md border border-amber-200 bg-amber-50 p-3 text-xs leading-relaxed text-amber-950">
                <p className="font-semibold">Hard deletion disabled</p>
                <p className="mt-1">
                  {deleteDetailQuery.data.dependencies?.reason ||
                    "Hospital has existing operational or audit records."}
                </p>
                <p className="mt-1 text-amber-800">
                  Use <strong>Deactivate</strong> or <strong>Suspend</strong> to preserve patient,
                  clinical, and audit records safely.
                </p>
              </div>
            ) : (
              <div>
                <label
                  htmlFor="delete_hospital_reason"
                  className="block text-xs font-semibold text-slate-700"
                >
                  Deletion Reason <span className="text-rose-600">*</span>
                </label>
                <input
                  id="delete_hospital_reason"
                  name="delete_hospital_reason"
                  type="text"
                  required
                  minLength={3}
                  maxLength={240}
                  value={deleteReason}
                  onChange={(e) => setDeleteReason(e.target.value)}
                  placeholder="e.g., Duplicate unused test tenant"
                  className="mt-1 w-full rounded-md border border-slate-300 px-3 py-2 text-sm text-slate-900 focus:border-indigo-500 focus:outline-none focus:ring-2 focus:ring-indigo-500/20"
                />
              </div>
            )}

            <div className="flex justify-end gap-2 pt-2">
              <button
                type="button"
                onClick={() => {
                  deleteMutation.reset();
                  setDeleteTarget(null);
                }}
                className="rounded-md border border-slate-300 bg-white px-4 py-2 text-xs font-semibold text-slate-700 hover:bg-slate-50"
              >
                Cancel
              </button>
              {deleteDetailQuery.data &&
                !deleteDetailQuery.data.dependencies?.can_delete &&
                deleteTarget.hospital_status === "Active" && (
                  <button
                    type="button"
                    onClick={() => {
                      const target = deleteTarget;
                      setDeleteTarget(null);
                      setPendingAction({ hospital: target, action: "deactivate" });
                    }}
                    className="rounded-md border border-amber-300 bg-amber-50 px-4 py-2 text-xs font-semibold text-amber-800 hover:bg-amber-100"
                  >
                    Deactivate Instead
                  </button>
                )}
              <button
                type="submit"
                disabled={
                  deleteMutation.isPending ||
                  deleteDetailQuery.isPending ||
                  !deleteDetailQuery.data?.dependencies?.can_delete ||
                  deleteReason.trim().length < 3
                }
                className="rounded-md bg-rose-700 px-4 py-2 text-xs font-semibold text-white hover:bg-rose-800 disabled:opacity-50"
              >
                {deleteMutation.isPending ? "Deleting..." : "Confirm Delete Hospital"}
              </button>
            </div>
          </form>
        )}
      </FormModal>

      <PlatformNameChangeRequestsPanel />
    </div>
  );
}
