import { ApiRequestError } from "@mediconnect/api-client";
import type { WaitingListStatusValue } from "@mediconnect/shared-types";
import { StatePanel, useTenantContext } from "@mediconnect/ui";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";
import { DashboardCard } from "../overview/components/DashboardCard";
import {
  formatDateTime,
  PageHeader,
  SemanticBadge,
} from "../platform/components/PlatformPrimitives";
import { useToast } from "../platform/components/ToastProvider";
import {
  createHospitalWaitingListEntry,
  fetchHospitalDoctors,
  fetchHospitalPatients,
  fetchHospitalWaitingList,
  hospitalKeys,
  updateHospitalWaitingListEntry,
} from "./hospitalApi";

const STATUS_BADGE: Record<WaitingListStatusValue, "warning" | "info" | "success" | "neutral"> = {
  Waiting: "warning",
  Notified: "info",
  Fulfilled: "success",
  Cancelled: "neutral",
};

export function HospitalWaitingListPage() {
  const { selectedHospitalId } = useTenantContext();
  const queryClient = useQueryClient();
  const { pushToast } = useToast();

  const [search, setSearch] = useState("");
  const [statusFilter, setStatusFilter] = useState<string>("");
  const [page, setPage] = useState(1);

  const [addOpen, setAddOpen] = useState(false);
  const [selectedPatientId, setSelectedPatientId] = useState("");
  const [selectedDoctorId, setSelectedDoctorId] = useState("");
  const [preferredDate, setPreferredDate] = useState(() =>
    new Date().toISOString().slice(0, 10),
  );

  const queryParams: Record<string, string> = {
    page: String(page),
    page_size: "20",
    ...(search.trim() ? { search: search.trim() } : {}),
    ...(statusFilter ? { entry_status: statusFilter } : {}),
  };

  const waitingQuery = useQuery({
    queryKey: hospitalKeys.waitingList(selectedHospitalId, queryParams),
    queryFn: () => fetchHospitalWaitingList(queryParams),
    enabled: selectedHospitalId !== null,
  });

  const doctorsQuery = useQuery({
    queryKey: hospitalKeys.doctors(selectedHospitalId, { doctor_status: "Active", page_size: "100" }),
    queryFn: () => fetchHospitalDoctors({ doctor_status: "Active", page_size: "100" }),
    enabled: addOpen && selectedHospitalId !== null,
  });

  const patientsQuery = useQuery({
    queryKey: hospitalKeys.patients(selectedHospitalId, { is_active: "true", page_size: "100" }),
    queryFn: () => fetchHospitalPatients({ is_active: "true", page_size: "100" }),
    enabled: addOpen && selectedHospitalId !== null,
  });

  const invalidateList = () => {
    void queryClient.invalidateQueries({ queryKey: ["hospital", selectedHospitalId, "waiting-list"] });
    void queryClient.invalidateQueries({ queryKey: ["admin-dashboard"] });
  };

  const createMutation = useMutation({
    mutationFn: () =>
      createHospitalWaitingListEntry({
        patient_id: Number(selectedPatientId),
        doctor_id: Number(selectedDoctorId),
        preferred_date: preferredDate,
      }),
    onSuccess: () => {
      setAddOpen(false);
      setSelectedPatientId("");
      setSelectedDoctorId("");
      invalidateList();
      pushToast({ tone: "success", title: "Patient added to hospital waiting list." });
    },
    onError: (err) => {
      pushToast({
        tone: "error",
        title: "Failed to add waiting list entry",
        description: err instanceof ApiRequestError ? err.message : "Unable to add entry.",
      });
    },
  });

  const statusMutation = useMutation({
    mutationFn: ({ id, status }: { id: number; status: WaitingListStatusValue }) =>
      updateHospitalWaitingListEntry(id, { entry_status: status }),
    onSuccess: (updated) => {
      invalidateList();
      pushToast({
        tone: "success",
        title: `Waiting list entry #${updated.waiting_list_id} marked ${updated.entry_status}.`,
      });
    },
    onError: (err) => {
      pushToast({
        tone: "error",
        title: "Failed to update entry",
        description: err instanceof ApiRequestError ? err.message : "Unable to update entry.",
      });
    },
  });

  const handleAddSubmit = (e: FormEvent) => {
    e.preventDefault();
    if (!selectedPatientId || !selectedDoctorId || !preferredDate) {
      pushToast({ tone: "error", title: "Select a patient, doctor, and preferred date." });
      return;
    }
    createMutation.mutate();
  };

  return (
    <div className="space-y-6">
      <PageHeader
        title="Waiting List"
        description="Track hospital-enrolled patients waiting for an appointment slot with a doctor."
        actions={
          <button
            type="button"
            onClick={() => setAddOpen(true)}
            className="rounded-lg bg-[#06272E] px-4 py-2 text-xs font-semibold text-white hover:bg-[#0B3C47]"
          >
            Add Waiting List Entry
          </button>
        }
      />

      <DashboardCard title="Waiting List Queue">
        <div className="mb-4 flex flex-wrap items-center gap-3">
          <input
            type="search"
            value={search}
            onChange={(e) => {
              setSearch(e.target.value);
              setPage(1);
            }}
            placeholder="Search patient or doctor..."
            className="w-full max-w-xs rounded-lg border border-slate-300 px-3 py-2 text-xs focus:border-teal-600 focus:outline-none"
          />
          <select
            value={statusFilter}
            onChange={(e) => {
              setStatusFilter(e.target.value);
              setPage(1);
            }}
            className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-xs focus:border-teal-600 focus:outline-none"
          >
            <option value="">All Statuses</option>
            <option value="Waiting">Waiting</option>
            <option value="Notified">Notified</option>
            <option value="Fulfilled">Fulfilled</option>
            <option value="Cancelled">Cancelled</option>
          </select>
        </div>

        {waitingQuery.isPending ? (
          <StatePanel
            variant="loading"
            title="Loading Waiting List..."
            description="Fetching hospital waiting list entries."
          />
        ) : waitingQuery.isError ? (
          <StatePanel
            variant="error"
            title="Unable to Load Waiting List"
            description={waitingQuery.error.message}
          />
        ) : waitingQuery.data.items.length === 0 ? (
          <StatePanel
            variant="empty"
            title="No Waiting List Entries"
            description="No patients are currently matching your waiting list filters."
          />
        ) : (
          <>
            <div className="overflow-x-auto">
              <table className="min-w-full divide-y divide-slate-200 text-left text-xs">
                <thead className="bg-slate-50 text-[11px] font-semibold uppercase tracking-wider text-slate-500">
                  <tr>
                    <th className="px-3 py-2.5">Patient</th>
                    <th className="px-3 py-2.5">Doctor</th>
                    <th className="px-3 py-2.5">Preferred Date</th>
                    <th className="px-3 py-2.5">Status</th>
                    <th className="px-3 py-2.5">Requested</th>
                    <th className="px-3 py-2.5 text-right">Actions</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100 bg-white">
                  {waitingQuery.data.items.map((item) => (
                    <tr key={item.waiting_list_id} className="hover:bg-slate-50/60">
                      <td className="px-3 py-2.5">
                        <p className="font-semibold text-slate-900">{item.patient_name}</p>
                        {item.medical_record_number && (
                          <p className="font-mono text-[10px] text-slate-500">
                            MRN: {item.medical_record_number}
                          </p>
                        )}
                      </td>
                      <td className="px-3 py-2.5 text-slate-700">{item.doctor_name}</td>
                      <td className="px-3 py-2.5 font-mono text-slate-700">
                        {item.preferred_date}
                      </td>
                      <td className="px-3 py-2.5">
                        <SemanticBadge tone={STATUS_BADGE[item.entry_status] ?? "neutral"}>
                          {item.entry_status}
                        </SemanticBadge>
                      </td>
                      <td className="px-3 py-2.5 text-slate-500">
                        {formatDateTime(item.created_at)}
                      </td>
                      <td className="px-3 py-2.5 text-right">
                        <div className="inline-flex items-center gap-1.5">
                          {item.entry_status === "Waiting" && (
                            <button
                              type="button"
                              disabled={statusMutation.isPending}
                              onClick={() =>
                                statusMutation.mutate({
                                  id: item.waiting_list_id,
                                  status: "Notified",
                                })
                              }
                              className="rounded border border-sky-300 bg-sky-50 px-2 py-1 text-[11px] font-medium text-sky-800 hover:bg-sky-100"
                            >
                              Notify
                            </button>
                          )}
                          {(item.entry_status === "Waiting" || item.entry_status === "Notified") && (
                            <>
                              <button
                                type="button"
                                disabled={statusMutation.isPending}
                                onClick={() =>
                                  statusMutation.mutate({
                                    id: item.waiting_list_id,
                                    status: "Fulfilled",
                                  })
                                }
                                className="rounded border border-emerald-300 bg-emerald-50 px-2 py-1 text-[11px] font-medium text-emerald-800 hover:bg-emerald-100"
                              >
                                Fulfill
                              </button>
                              <button
                                type="button"
                                disabled={statusMutation.isPending}
                                onClick={() =>
                                  statusMutation.mutate({
                                    id: item.waiting_list_id,
                                    status: "Cancelled",
                                  })
                                }
                                className="rounded border border-rose-200 bg-rose-50 px-2 py-1 text-[11px] font-medium text-rose-700 hover:bg-rose-100"
                              >
                                Cancel
                              </button>
                            </>
                          )}
                        </div>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>

            <div className="mt-4 flex items-center justify-between text-xs text-slate-600">
              <span>
                Page {waitingQuery.data.page} of {waitingQuery.data.total_pages} (
                {waitingQuery.data.total} entries)
              </span>
              <div className="flex gap-2">
                <button
                  type="button"
                  disabled={page <= 1}
                  onClick={() => setPage((p) => Math.max(1, p - 1))}
                  className="rounded border border-slate-300 px-3 py-1 disabled:opacity-40"
                >
                  Previous
                </button>
                <button
                  type="button"
                  disabled={page >= waitingQuery.data.total_pages}
                  onClick={() => setPage((p) => p + 1)}
                  className="rounded border border-slate-300 px-3 py-1 disabled:opacity-40"
                >
                  Next
                </button>
              </div>
            </div>
          </>
        )}
      </DashboardCard>

      {addOpen && (
        <div
          role="dialog"
          aria-modal="true"
          aria-label="Add Waiting List Entry"
          className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/40 p-4"
        >
          <form
            onSubmit={handleAddSubmit}
            className="w-full max-w-md rounded-2xl border border-slate-200 bg-white p-6 shadow-xl"
          >
            <h2 className="text-base font-semibold text-slate-900">Add Waiting List Entry</h2>
            <p className="mt-1 text-xs text-slate-500">
              Enroll an active hospital patient onto a doctor&apos;s waiting list.
            </p>

            <div className="mt-4 space-y-3">
              <div>
                <label className="block text-xs font-semibold text-slate-700">Patient</label>
                <select
                  required
                  value={selectedPatientId}
                  onChange={(e) => setSelectedPatientId(e.target.value)}
                  className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-xs"
                >
                  <option value="">Select enrolled patient...</option>
                  {(patientsQuery.data?.items ?? []).map((p) => (
                    <option key={p.patient_id} value={p.patient_id}>
                      {p.full_name} {p.medical_record_number ? `(${p.medical_record_number})` : ""}
                    </option>
                  ))}
                </select>
              </div>

              <div>
                <label className="block text-xs font-semibold text-slate-700">Doctor</label>
                <select
                  required
                  value={selectedDoctorId}
                  onChange={(e) => setSelectedDoctorId(e.target.value)}
                  className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-xs"
                >
                  <option value="">Select active doctor...</option>
                  {(doctorsQuery.data?.items ?? []).map((d) => (
                    <option key={d.doctor_id} value={d.doctor_id}>
                      {d.full_name}
                    </option>
                  ))}
                </select>
              </div>

              <div>
                <label className="block text-xs font-semibold text-slate-700">
                  Preferred Date
                </label>
                <input
                  type="date"
                  required
                  value={preferredDate}
                  onChange={(e) => setPreferredDate(e.target.value)}
                  className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-xs"
                />
              </div>
            </div>

            <div className="mt-5 flex justify-end gap-2">
              <button
                type="button"
                onClick={() => setAddOpen(false)}
                className="rounded-lg border border-slate-300 px-3.5 py-2 text-xs font-medium text-slate-700"
              >
                Cancel
              </button>
              <button
                type="submit"
                disabled={createMutation.isPending}
                className="rounded-lg bg-[#06272E] px-4 py-2 text-xs font-semibold text-white hover:bg-[#0B3C47] disabled:opacity-60"
              >
                {createMutation.isPending ? "Adding..." : "Add Entry"}
              </button>
            </div>
          </form>
        </div>
      )}
    </div>
  );
}
