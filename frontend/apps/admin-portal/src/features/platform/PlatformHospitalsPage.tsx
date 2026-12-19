import type { HospitalStatus, PlatformHospitalSummary } from "@mediconnect/shared-types";
import { StatePanel, StatusBadge } from "@mediconnect/ui";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { Link } from "react-router-dom";
import {
  createPlatformHospital,
  extractPlatformError,
  fetchPlatformHospitals,
  platformKeys,
  setPlatformHospitalActive,
  suspendPlatformHospital,
  updatePlatformHospital,
} from "./platformApi";

export function PlatformHospitalsPage() {
  const queryClient = useQueryClient();
  const [search, setSearch] = useState("");
  const [statusFilter, setStatusFilter] = useState("");
  const [sortBy, setSortBy] = useState("hospital_name");
  const [sortDir, setSortDir] = useState<"asc" | "desc">("asc");
  const [page, setPage] = useState(1);
  const [banner, setBanner] = useState<{ kind: "success" | "error"; message: string } | null>(null);

  const [formMode, setFormMode] = useState<"create" | "edit" | null>(null);
  const [editing, setEditing] = useState<PlatformHospitalSummary | null>(null);
  const [code, setCode] = useState("");
  const [name, setName] = useState("");
  const [regNo, setRegNo] = useState("");
  const [statusVal, setStatusVal] = useState<HospitalStatus>("Active");
  const [confirmToggle, setConfirmToggle] = useState<{
    hospital: PlatformHospitalSummary;
    nextActive: boolean;
  } | null>(null);

  const params: Record<string, string> = {
    page: String(page),
    page_size: "10",
    sort_by: sortBy,
    sort_dir: sortDir,
  };
  if (search.trim()) params.search = search.trim();
  if (statusFilter) params.hospital_status = statusFilter;

  const hospitalsQuery = useQuery({
    queryKey: platformKeys.hospitals(params),
    queryFn: () => fetchPlatformHospitals(params),
  });

  const createMutation = useMutation({
    mutationFn: () =>
      createPlatformHospital({
        hospital_code: code.trim(),
        hospital_name: name.trim(),
        registration_number: regNo.trim(),
        hospital_status: statusVal,
      }),
    onSuccess: async (created) => {
      await queryClient.invalidateQueries({ queryKey: platformKeys.hospitalsAll });
      await queryClient.invalidateQueries({ queryKey: platformKeys.dashboardAll });
      setFormMode(null);
      setBanner({
        kind: "success",
        message: `Hospital "${created.hospital_name}" (${created.hospital_code}) created.`,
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
      await queryClient.invalidateQueries({ queryKey: platformKeys.hospitalsAll });
      setFormMode(null);
      setEditing(null);
      setBanner({
        kind: "success",
        message: `Hospital "${updated.hospital_name}" updated.`,
      });
    },
  });

  const toggleMutation = useMutation({
    mutationFn: (input: { hospitalId: number; nextActive: boolean }) =>
      setPlatformHospitalActive(input.hospitalId, input.nextActive),
    onSuccess: async (updated) => {
      await queryClient.invalidateQueries({ queryKey: platformKeys.hospitalsAll });
      await queryClient.invalidateQueries({ queryKey: platformKeys.dashboardAll });
      setConfirmToggle(null);
      setBanner({
        kind: "success",
        message: `Hospital "${updated.hospital_name}" is now ${updated.hospital_status}.`,
      });
    },
    onError: (err) => {
      setConfirmToggle(null);
      setBanner({
        kind: "error",
        message: extractPlatformError(err, "Unable to update hospital status."),
      });
    },
  });

  const suspendMutation = useMutation({
    mutationFn: (hospitalId: number) => suspendPlatformHospital(hospitalId),
    onSuccess: async (updated) => {
      await queryClient.invalidateQueries({ queryKey: platformKeys.hospitalsAll });
      await queryClient.invalidateQueries({ queryKey: platformKeys.dashboardAll });
      setBanner({
        kind: "success",
        message: `Hospital "${updated.hospital_name}" suspended.`,
      });
    },
    onError: (err) => {
      setBanner({
        kind: "error",
        message: extractPlatformError(err, "Unable to suspend hospital."),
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

  const data = hospitalsQuery.data;

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h2 className="text-xl font-semibold text-slate-900">Registered Hospitals</h2>
          <p className="mt-1 text-sm text-slate-600">
            Create, update, activate, and deactivate hospital tenants across MediConnect.
          </p>
        </div>
        <button
          type="button"
          onClick={openCreate}
          className="rounded-lg bg-indigo-700 px-4 py-2 text-sm font-medium text-white shadow-sm hover:bg-indigo-800"
        >
          Register Hospital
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
          <button type="button" onClick={() => setBanner(null)} className="text-xs underline">
            Dismiss
          </button>
        </div>
      )}

      <div className="flex flex-wrap items-center gap-3 rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
        <input
          type="search"
          aria-label="Search hospitals"
          value={search}
          onChange={(e) => {
            setSearch(e.target.value);
            setPage(1);
          }}
          placeholder="Search by code, name, or registration number..."
          className="min-w-[220px] flex-1 rounded-lg border border-slate-300 px-3 py-2 text-sm"
        />
        <select
          aria-label="Filter hospitals by status"
          value={statusFilter}
          onChange={(e) => {
            setStatusFilter(e.target.value);
            setPage(1);
          }}
          className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm"
        >
          <option value="">All statuses</option>
          <option value="Active">Active</option>
          <option value="Inactive">Inactive</option>
          <option value="Pending">Pending</option>
          <option value="Suspended">Suspended</option>
        </select>
        <select
          aria-label="Sort hospitals by"
          value={sortBy}
          onChange={(e) => {
            setSortBy(e.target.value);
            setPage(1);
          }}
          className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm"
        >
          <option value="hospital_name">Sort: Name</option>
          <option value="hospital_code">Sort: Code</option>
          <option value="hospital_status">Sort: Status</option>
          <option value="created_at">Sort: Created Date</option>
        </select>
        <button
          type="button"
          onClick={() => setSortDir((d) => (d === "asc" ? "desc" : "asc"))}
          className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-xs font-medium text-slate-700 hover:bg-slate-50"
        >
          {sortDir === "asc" ? "↑ Asc" : "↓ Desc"}
        </button>
      </div>

      {hospitalsQuery.isLoading ? (
        <StatePanel variant="loading" title="Loading hospitals" description="Fetching tenants..." />
      ) : hospitalsQuery.isError ? (
        <StatePanel
          variant="error"
          title="Unable to load hospitals"
          description={extractPlatformError(hospitalsQuery.error, "Failed to load hospitals.")}
        />
      ) : !data || data.items.length === 0 ? (
        <StatePanel
          variant="empty"
          title="No hospitals found"
          description="Register a hospital or adjust your filters."
        />
      ) : (
        <div className="overflow-hidden rounded-xl border border-slate-200 bg-white shadow-sm">
          <div className="overflow-x-auto">
            <table className="min-w-full divide-y divide-slate-200 text-left text-sm">
              <thead className="bg-slate-50 text-xs font-semibold uppercase text-slate-600">
                <tr>
                  <th className="px-4 py-3">Code</th>
                  <th className="px-4 py-3">Hospital Name</th>
                  <th className="px-4 py-3">Registration #</th>
                  <th className="px-4 py-3">Status</th>
                  <th className="px-4 py-3 text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {data.items.map((h) => {
                  const isActive = h.hospital_status === "Active";
                  return (
                    <tr key={h.hospital_id} className="hover:bg-slate-50/70">
                      <td className="px-4 py-3 font-mono text-xs text-slate-700">
                        {h.hospital_code}
                      </td>
                      <td className="px-4 py-3 font-medium text-slate-900">
                        <Link
                          to={`/platform/hospitals/${h.hospital_id}`}
                          className="text-indigo-700 hover:underline"
                        >
                          {h.hospital_name}
                        </Link>
                      </td>
                      <td className="px-4 py-3 text-slate-600">{h.registration_number}</td>
                      <td className="px-4 py-3">
                        <StatusBadge tone={isActive ? "success" : "neutral"}>
                          {h.hospital_status}
                        </StatusBadge>
                      </td>
                      <td className="px-4 py-3 text-right">
                        <div className="inline-flex gap-2">
                          <button
                            type="button"
                            onClick={() => openEdit(h)}
                            className="rounded px-2 py-1 text-xs font-medium text-indigo-700 hover:bg-indigo-50"
                          >
                            Edit
                          </button>
                          <button
                            type="button"
                            onClick={() =>
                              setConfirmToggle({ hospital: h, nextActive: !isActive })
                            }
                            className="rounded px-2 py-1 text-xs font-medium text-amber-700 hover:bg-amber-50"
                          >
                            {isActive ? "Deactivate" : "Activate"}
                          </button>
                          {h.hospital_status !== "Suspended" && (
                            <button
                              type="button"
                              onClick={() => suspendMutation.mutate(h.hospital_id)}
                              className="rounded px-2 py-1 text-xs font-medium text-rose-700 hover:bg-rose-50"
                            >
                              Suspend
                            </button>
                          )}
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
              Page {data.page} of {data.total_pages} ({data.total} total)
            </span>
            <div className="flex gap-2">
              <button
                type="button"
                disabled={data.page <= 1}
                onClick={() => setPage((p) => Math.max(1, p - 1))}
                className="rounded border border-slate-300 bg-white px-2.5 py-1 disabled:opacity-50"
              >
                Previous
              </button>
              <button
                type="button"
                disabled={data.page >= data.total_pages}
                onClick={() => setPage((p) => p + 1)}
                className="rounded border border-slate-300 bg-white px-2.5 py-1 disabled:opacity-50"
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
          className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/40 p-4"
        >
          <div className="w-full max-w-md rounded-xl bg-white p-6 shadow-xl">
            <h3 className="text-lg font-semibold text-slate-900">
              {formMode === "edit" ? "Edit Hospital" : "Register Hospital"}
            </h3>
            {(createMutation.isError || updateMutation.isError) && (
              <div
                role="alert"
                className="mt-3 rounded-lg border border-rose-200 bg-rose-50 px-3 py-2 text-xs text-rose-800"
              >
                {extractPlatformError(
                  createMutation.error ?? updateMutation.error,
                  "Unable to save hospital.",
                )}
              </div>
            )}
            <form
              onSubmit={(e) => {
                e.preventDefault();
                if (formMode === "edit" && editing) {
                  updateMutation.mutate(editing.hospital_id);
                } else {
                  createMutation.mutate();
                }
              }}
              className="mt-4 space-y-4"
            >
              {formMode === "create" && (
                <div>
                  <label htmlFor="hospital_code" className="block text-sm font-medium text-slate-700">
                    Hospital Code
                  </label>
                  <input
                    id="hospital_code"
                    required
                    minLength={2}
                    value={code}
                    onChange={(e) => setCode(e.target.value)}
                    className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
                  />
                </div>
              )}
              <div>
                <label htmlFor="hospital_name" className="block text-sm font-medium text-slate-700">
                  Hospital Name
                </label>
                <input
                  id="hospital_name"
                  required
                  minLength={2}
                  value={name}
                  onChange={(e) => setName(e.target.value)}
                  className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
                />
              </div>
              <div>
                <label
                  htmlFor="registration_number"
                  className="block text-sm font-medium text-slate-700"
                >
                  Registration Number
                </label>
                <input
                  id="registration_number"
                  required
                  minLength={2}
                  value={regNo}
                  onChange={(e) => setRegNo(e.target.value)}
                  className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
                />
              </div>
              <div>
                <label htmlFor="hospital_status" className="block text-sm font-medium text-slate-700">
                  Status
                </label>
                <select
                  id="hospital_status"
                  value={statusVal}
                  onChange={(e) => setStatusVal(e.target.value as HospitalStatus)}
                  className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm"
                >
                  <option value="Active">Active</option>
                  <option value="Pending">Pending</option>
                  <option value="Suspended">Suspended</option>
                  <option value="Inactive">Inactive</option>
                </select>
              </div>
              <div className="flex justify-end gap-2 pt-2">
                <button
                  type="button"
                  onClick={() => setFormMode(null)}
                  className="rounded-lg border border-slate-300 px-4 py-2 text-sm"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={createMutation.isPending || updateMutation.isPending}
                  className="rounded-lg bg-indigo-700 px-4 py-2 text-sm font-medium text-white hover:bg-indigo-800"
                >
                  {createMutation.isPending || updateMutation.isPending ? "Saving..." : "Save"}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {confirmToggle && (
        <div
          role="dialog"
          aria-modal="true"
          className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/40 p-4"
        >
          <div className="w-full max-w-sm rounded-xl bg-white p-6 shadow-xl">
            <h3 className="text-lg font-semibold text-slate-900">
              {confirmToggle.nextActive ? "Activate Hospital" : "Deactivate Hospital"}
            </h3>
            <p className="mt-2 text-sm text-slate-600">
              Confirm changing status of{" "}
              <span className="font-medium text-slate-900">
                {confirmToggle.hospital.hospital_name}
              </span>{" "}
              to {confirmToggle.nextActive ? "Active" : "Inactive"}?
            </p>
            <div className="mt-5 flex justify-end gap-2">
              <button
                type="button"
                onClick={() => setConfirmToggle(null)}
                className="rounded-lg border border-slate-300 px-4 py-2 text-sm"
              >
                Cancel
              </button>
              <button
                type="button"
                disabled={toggleMutation.isPending}
                onClick={() =>
                  toggleMutation.mutate({
                    hospitalId: confirmToggle.hospital.hospital_id,
                    nextActive: confirmToggle.nextActive,
                  })
                }
                className="rounded-lg bg-slate-900 px-4 py-2 text-sm font-medium text-white"
              >
                Confirm
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
