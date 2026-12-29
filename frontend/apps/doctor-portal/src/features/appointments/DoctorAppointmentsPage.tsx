import type {
  DoctorAppointmentItem,
  DoctorAppointmentStatusUpdateRequest,
  DoctorMutableAppointmentStatusValue,
} from "@mediconnect/shared-types";
import { StatePanel, StatusBadge, useTenantContext, type BadgeTone } from "@mediconnect/ui";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";
import { doctorApiClient } from "../../lib/api";

const PAGE_SIZE = 15;

function getStatusTone(status: string): BadgeTone {
  switch (status) {
    case "Booked":
      return "info";
    case "Completed":
      return "success";
    case "Cancelled":
      return "danger";
    case "NoShow":
      return "warning";
    default:
      return "neutral";
  }
}

function formatTimeShort(raw: string): string {
  const parts = raw.split(":");
  const hh = parts[0] ?? "00";
  const mm = parts[1] ?? "00";
  return `${hh.padStart(2, "0")}:${mm.padStart(2, "0")}`;
}

function formatModeLabel(mode: string): string {
  return mode === "Online" ? "Online" : "In-Person";
}

function formatActionLabel(status: DoctorMutableAppointmentStatusValue): string {
  switch (status) {
    case "Completed":
      return "Mark Completed";
    case "NoShow":
      return "Mark No-Show";
    case "Cancelled":
      return "Cancel Appointment";
  }
}

function AppointmentsSkeleton() {
  return (
    <div role="status" aria-label="Loading doctor appointments" className="space-y-6 animate-pulse">
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        {[1, 2, 3, 4].map((card) => (
          <div key={card} className="h-20 rounded-xl border border-[#E5EAF0] bg-white p-4" />
        ))}
      </div>
      <div className="h-24 rounded-xl border border-[#E5EAF0] bg-white p-5" />
      <div className="h-72 rounded-xl border border-[#E5EAF0] bg-white p-5" />
    </div>
  );
}

interface PendingTransitionState {
  appointment: DoctorAppointmentItem;
  nextStatus: DoctorMutableAppointmentStatusValue;
}

export function DoctorAppointmentsPage() {
  const queryClient = useQueryClient();
  const { selectedHospitalId } = useTenantContext();

  const [statusFilter, setStatusFilter] = useState("");
  const [modeFilter, setModeFilter] = useState("");
  const [dateFrom, setDateFrom] = useState("");
  const [dateTo, setDateTo] = useState("");
  const [searchInput, setSearchInput] = useState("");
  const [page, setPage] = useState(1);

  const [selectedAppointmentId, setSelectedAppointmentId] = useState<number | null>(null);
  const [pendingTransition, setPendingTransition] = useState<PendingTransitionState | null>(null);
  const [transitionReason, setTransitionReason] = useState("");
  const [actionNotice, setActionNotice] = useState<string | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);

  const appointmentsQuery = useQuery({
    queryKey: [
      "doctor-appointments",
      selectedHospitalId,
      statusFilter,
      modeFilter,
      dateFrom,
      dateTo,
      searchInput.trim(),
      page,
    ],
    queryFn: () =>
      doctorApiClient.listDoctorAppointments({
        ...(statusFilter ? { appointment_status: statusFilter } : {}),
        ...(modeFilter ? { appointment_mode: modeFilter } : {}),
        ...(dateFrom ? { date_from: dateFrom } : {}),
        ...(dateTo ? { date_to: dateTo } : {}),
        ...(searchInput.trim() ? { search: searchInput.trim() } : {}),
        page,
        page_size: PAGE_SIZE,
      }),
    enabled: selectedHospitalId !== null,
  });

  const detailQuery = useQuery({
    queryKey: ["doctor-appointment-detail", selectedHospitalId, selectedAppointmentId],
    queryFn: () => doctorApiClient.getDoctorAppointmentDetail(selectedAppointmentId!),
    enabled: selectedHospitalId !== null && selectedAppointmentId !== null,
    retry: false,
  });

  const statusMutation = useMutation({
    mutationFn: ({
      appointmentId,
      payload,
    }: {
      appointmentId: number;
      payload: DoctorAppointmentStatusUpdateRequest;
    }) => doctorApiClient.updateDoctorAppointmentStatus(appointmentId, payload),
    onSuccess: async (updated) => {
      setActionError(null);
      setActionNotice(
        updated.appointment_status === "Cancelled"
          ? `Appointment #${updated.appointment_id} cancelled and slot released back to Available.`
          : `Appointment #${updated.appointment_id} updated to ${updated.appointment_status}.`,
      );
      setPendingTransition(null);
      setTransitionReason("");
      queryClient.setQueryData(
        ["doctor-appointment-detail", selectedHospitalId, updated.appointment_id],
        updated,
      );
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: ["doctor-appointments", selectedHospitalId] }),
        queryClient.invalidateQueries({ queryKey: ["doctor-schedule", selectedHospitalId] }),
      ]);
    },
    onError: (err) => {
      setActionNotice(null);
      setActionError(
        err instanceof Error
          ? err.message
          : "Unable to update appointment status. Please try again.",
      );
    },
  });

  if (selectedHospitalId === null) {
    return (
      <StatePanel
        variant="empty"
        title="No active hospital selected"
        description="Select a hospital from the workspace selector to view and manage your appointments."
      />
    );
  }

  if (appointmentsQuery.isPending) {
    return <AppointmentsSkeleton />;
  }

  if (appointmentsQuery.isError) {
    const errorMessage =
      appointmentsQuery.error instanceof Error
        ? appointmentsQuery.error.message
        : "Unable to load your appointments from the server.";
    return (
      <StatePanel
        variant="error"
        title="Could not load appointments"
        description={errorMessage}
        action={
          <button
            type="button"
            onClick={() => void appointmentsQuery.refetch()}
            className="rounded-lg bg-[#14243A] px-3.5 py-1.5 text-xs font-semibold text-white transition hover:bg-[#1E3352]"
          >
            Retry
          </button>
        }
      />
    );
  }

  const data = appointmentsQuery.data;
  if (!data) {
    return (
      <StatePanel
        variant="empty"
        title="Appointments unavailable"
        description="No appointment data was returned for the active hospital."
      />
    );
  }

  const hasActiveFilters = Boolean(
    statusFilter || modeFilter || dateFrom || dateTo || searchInput.trim(),
  );

  const handleResetFilters = () => {
    setStatusFilter("");
    setModeFilter("");
    setDateFrom("");
    setDateTo("");
    setSearchInput("");
    setPage(1);
  };

  const handleOpenTransition = (
    appointment: DoctorAppointmentItem,
    nextStatus: DoctorMutableAppointmentStatusValue,
  ) => {
    setActionError(null);
    setActionNotice(null);
    setTransitionReason("");
    setPendingTransition({ appointment, nextStatus });
  };

  const handleConfirmTransition = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (!pendingTransition || statusMutation.isPending) return;
    const trimmedReason = transitionReason.trim();
    statusMutation.mutate({
      appointmentId: pendingTransition.appointment.appointment_id,
      payload: {
        appointment_status: pendingTransition.nextStatus,
        reason: trimmedReason.length > 0 ? trimmedReason : null,
      },
    });
  };

  return (
    <div className="space-y-6">
      {actionNotice && (
        <StatePanel variant="success" title="Appointment updated" description={actionNotice} />
      )}

      {actionError && (
        <div
          role="alert"
          className="rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-xs font-medium text-rose-900"
        >
          {actionError}
        </div>
      )}

      {/* Status Counts Strip */}
      <section aria-label="Appointment status totals" className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <div className="rounded-xl border border-[#E5EAF0] bg-white p-4 shadow-xs">
          <p className="text-xs font-medium text-[#66758A]">Booked</p>
          <p className="mt-1 text-2xl font-bold text-[#0B6F70]">{data.status_counts.booked}</p>
        </div>
        <div className="rounded-xl border border-[#E5EAF0] bg-white p-4 shadow-xs">
          <p className="text-xs font-medium text-[#66758A]">Completed</p>
          <p className="mt-1 text-2xl font-bold text-[#16866B]">{data.status_counts.completed}</p>
        </div>
        <div className="rounded-xl border border-[#E5EAF0] bg-white p-4 shadow-xs">
          <p className="text-xs font-medium text-[#66758A]">No-Show</p>
          <p className="mt-1 text-2xl font-bold text-[#C4862D]">{data.status_counts.no_show}</p>
        </div>
        <div className="rounded-xl border border-[#E5EAF0] bg-white p-4 shadow-xs">
          <p className="text-xs font-medium text-[#66758A]">Cancelled</p>
          <p className="mt-1 text-2xl font-bold text-[#C24C5A]">{data.status_counts.cancelled}</p>
        </div>
      </section>

      {/* Filters Bar */}
      <section className="rounded-xl border border-[#E5EAF0] bg-white p-5 shadow-xs">
        <div className="grid gap-3 md:grid-cols-5">
          <div>
            <label
              htmlFor="appt-search"
              className="block text-[11px] font-semibold tracking-wide text-[#66758A] uppercase"
            >
              Patient / MRN
            </label>
            <input
              id="appt-search"
              type="search"
              value={searchInput}
              onChange={(event) => {
                setSearchInput(event.target.value);
                setPage(1);
              }}
              placeholder="Search name or MRN..."
              className="mt-1 w-full rounded-lg border border-[#D4DCE6] bg-white px-3 py-1.5 text-xs text-[#14243A]"
            />
          </div>

          <div>
            <label
              htmlFor="appt-status-filter"
              className="block text-[11px] font-semibold tracking-wide text-[#66758A] uppercase"
            >
              Status
            </label>
            <select
              id="appt-status-filter"
              value={statusFilter}
              onChange={(event) => {
                setStatusFilter(event.target.value);
                setPage(1);
              }}
              className="mt-1 w-full rounded-lg border border-[#D4DCE6] bg-white px-2.5 py-1.5 text-xs text-[#14243A]"
            >
              <option value="">All Statuses</option>
              <option value="Booked">Booked</option>
              <option value="Completed">Completed</option>
              <option value="NoShow">NoShow</option>
              <option value="Cancelled">Cancelled</option>
            </select>
          </div>

          <div>
            <label
              htmlFor="appt-mode-filter"
              className="block text-[11px] font-semibold tracking-wide text-[#66758A] uppercase"
            >
              Mode
            </label>
            <select
              id="appt-mode-filter"
              value={modeFilter}
              onChange={(event) => {
                setModeFilter(event.target.value);
                setPage(1);
              }}
              className="mt-1 w-full rounded-lg border border-[#D4DCE6] bg-white px-2.5 py-1.5 text-xs text-[#14243A]"
            >
              <option value="">All Modes</option>
              <option value="InPerson">In-Person</option>
              <option value="Online">Online</option>
            </select>
          </div>

          <div>
            <label
              htmlFor="appt-date-from"
              className="block text-[11px] font-semibold tracking-wide text-[#66758A] uppercase"
            >
              From Date
            </label>
            <input
              id="appt-date-from"
              type="date"
              value={dateFrom}
              onChange={(event) => {
                setDateFrom(event.target.value);
                setPage(1);
              }}
              className="mt-1 w-full rounded-lg border border-[#D4DCE6] bg-white px-2.5 py-1.5 text-xs text-[#14243A]"
            />
          </div>

          <div>
            <label
              htmlFor="appt-date-to"
              className="block text-[11px] font-semibold tracking-wide text-[#66758A] uppercase"
            >
              To Date
            </label>
            <div className="mt-1 flex items-center gap-2">
              <input
                id="appt-date-to"
                type="date"
                value={dateTo}
                onChange={(event) => {
                  setDateTo(event.target.value);
                  setPage(1);
                }}
                className="w-full rounded-lg border border-[#D4DCE6] bg-white px-2.5 py-1.5 text-xs text-[#14243A]"
              />
              {hasActiveFilters && (
                <button
                  type="button"
                  onClick={handleResetFilters}
                  className="shrink-0 rounded-lg border border-[#D4DCE6] bg-white px-2.5 py-1.5 text-xs font-semibold text-[#14243A] hover:bg-slate-50"
                >
                  Clear
                </button>
              )}
            </div>
          </div>
        </div>
      </section>

      {/* Status Transition Confirmation Form */}
      {pendingTransition && (
        <section
          aria-label="Confirm appointment status update"
          className="rounded-xl border border-[#0B6F70]/30 bg-[#EAF7F5]/40 p-5"
        >
          <form onSubmit={handleConfirmTransition} className="space-y-3">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div>
                <h2 className="text-sm font-semibold text-[#14243A]">
                  {formatActionLabel(pendingTransition.nextStatus)} &mdash; #
                  {pendingTransition.appointment.appointment_id}
                </h2>
                <p className="mt-0.5 text-xs text-[#475569]">
                  {pendingTransition.appointment.patient_name} &middot;{" "}
                  {pendingTransition.appointment.slot_date} (
                  {formatTimeShort(pendingTransition.appointment.start_time)} &ndash;{" "}
                  {formatTimeShort(pendingTransition.appointment.end_time)})
                  {pendingTransition.nextStatus === "Cancelled"
                    ? " · Cancelling will release the reserved slot back to Available."
                    : ""}
                </p>
              </div>
            </div>

            <div>
              <label
                htmlFor="transition-reason"
                className="block text-xs font-medium text-[#14243A]"
              >
                Reason / Operational Note (optional)
              </label>
              <input
                id="transition-reason"
                type="text"
                maxLength={250}
                value={transitionReason}
                onChange={(event) => setTransitionReason(event.target.value)}
                disabled={statusMutation.isPending}
                placeholder="Optional note recorded in audit log..."
                className="mt-1 w-full rounded-lg border border-[#D4DCE6] bg-white px-3 py-1.5 text-xs text-[#14243A]"
              />
            </div>

            <div className="flex flex-wrap items-center justify-end gap-2">
              <button
                type="button"
                disabled={statusMutation.isPending}
                onClick={() => {
                  setPendingTransition(null);
                  setTransitionReason("");
                }}
                className="rounded-lg border border-[#D4DCE6] bg-white px-3 py-1.5 text-xs font-semibold text-[#14243A] hover:bg-slate-50"
              >
                Keep Booked
              </button>
              <button
                type="submit"
                disabled={statusMutation.isPending}
                className="rounded-lg bg-[#0B6F70] px-3.5 py-1.5 text-xs font-semibold text-white hover:bg-[#075557] disabled:opacity-60"
              >
                {statusMutation.isPending ? "Updating..." : "Confirm Update"}
              </button>
            </div>
          </form>
        </section>
      )}

      {/* Appointments List + Detail Panel */}
      <div className="grid gap-6 lg:grid-cols-3">
        <section className="rounded-xl border border-[#E5EAF0] bg-white p-6 shadow-xs lg:col-span-2">
          <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[#E5EAF0] pb-4">
            <div>
              <h2 className="text-base font-semibold text-[#14243A]">
                Assigned Patient Appointments
              </h2>
              <p className="mt-0.5 text-xs text-[#66758A]">
                Showing {data.items.length} of {data.total} appointment
                {data.total === 1 ? "" : "s"} in your active hospital roster.
              </p>
            </div>
          </div>

          {data.items.length === 0 ? (
            <StatePanel
              variant="empty"
              title="No appointments found"
              description={
                hasActiveFilters
                  ? "No appointments match your current filter criteria."
                  : "No patient bookings are currently scheduled for your roster in this hospital."
              }
              className="mt-4"
            />
          ) : (
            <ul className="mt-4 space-y-3">
              {data.items.map((appt) => (
                <li
                  key={appt.appointment_id}
                  className={`rounded-xl border p-4 transition ${
                    selectedAppointmentId === appt.appointment_id
                      ? "border-[#0B6F70] bg-[#EAF7F5]/30"
                      : "border-[#E5EAF0] bg-[#F5F7F9]"
                  }`}
                >
                  <div className="flex flex-wrap items-start justify-between gap-3">
                    <div>
                      <div className="flex flex-wrap items-center gap-2">
                        <p className="text-sm font-semibold text-[#14243A]">
                          {appt.patient_name}
                        </p>
                        {appt.medical_record_number && (
                          <span className="rounded bg-white px-2 py-0.5 font-mono text-[11px] font-medium text-[#475569] ring-1 ring-[#E5EAF0]">
                            MRN: {appt.medical_record_number}
                          </span>
                        )}
                      </div>
                      <p className="mt-1 text-xs text-[#66758A]">
                        {appt.slot_date} &middot; {formatTimeShort(appt.start_time)} &ndash;{" "}
                        {formatTimeShort(appt.end_time)}
                        {appt.department_name ? ` · ${appt.department_name}` : ""}
                      </p>
                    </div>

                    <div className="flex flex-wrap items-center gap-2">
                      <StatusBadge tone="neutral">
                        {formatModeLabel(appt.appointment_mode)}
                      </StatusBadge>
                      <StatusBadge tone={getStatusTone(appt.appointment_status)}>
                        {appt.appointment_status}
                      </StatusBadge>
                    </div>
                  </div>

                  <div className="mt-3 flex flex-wrap items-center gap-2">
                    <button
                      type="button"
                      onClick={() => setSelectedAppointmentId(appt.appointment_id)}
                      className="rounded-lg border border-[#D4DCE6] bg-white px-2.5 py-1 text-xs font-semibold text-[#14243A] hover:bg-slate-50"
                    >
                      Details
                    </button>
                    {appt.appointment_status === "Booked" && (
                      <>
                        <button
                          type="button"
                          onClick={() => handleOpenTransition(appt, "Completed")}
                          className="rounded-lg border border-emerald-200 bg-white px-2.5 py-1 text-xs font-semibold text-emerald-800 hover:bg-emerald-50"
                        >
                          Mark Completed
                        </button>
                        <button
                          type="button"
                          onClick={() => handleOpenTransition(appt, "NoShow")}
                          className="rounded-lg border border-amber-200 bg-white px-2.5 py-1 text-xs font-semibold text-amber-800 hover:bg-amber-50"
                        >
                          Mark No-Show
                        </button>
                        <button
                          type="button"
                          onClick={() => handleOpenTransition(appt, "Cancelled")}
                          className="rounded-lg border border-rose-200 bg-white px-2.5 py-1 text-xs font-semibold text-rose-700 hover:bg-rose-50"
                        >
                          Cancel
                        </button>
                      </>
                    )}
                  </div>
                </li>
              ))}
            </ul>
          )}

          {data.total_pages > 1 && (
            <div className="mt-5 flex items-center justify-between border-t border-[#E5EAF0] pt-4 text-xs">
              <span className="text-[#66758A]">
                Page {data.page} of {data.total_pages}
              </span>
              <div className="flex items-center gap-2">
                <button
                  type="button"
                  disabled={page <= 1}
                  onClick={() => setPage((curr) => Math.max(1, curr - 1))}
                  className="rounded-lg border border-[#D4DCE6] bg-white px-3 py-1 font-semibold text-[#14243A] disabled:opacity-50"
                >
                  Previous
                </button>
                <button
                  type="button"
                  disabled={page >= data.total_pages}
                  onClick={() => setPage((curr) => curr + 1)}
                  className="rounded-lg border border-[#D4DCE6] bg-white px-3 py-1 font-semibold text-[#14243A] disabled:opacity-50"
                >
                  Next
                </button>
              </div>
            </div>
          )}
        </section>

        {/* Appointment Details Side Panel */}
        <section className="rounded-xl border border-[#E5EAF0] bg-white p-6 shadow-xs">
          <h2 className="text-base font-semibold text-[#14243A]">Appointment Details</h2>
          <p className="mt-1 text-xs text-[#66758A]">
            Viewing patient appointment details records an audited access log entry.
          </p>

          {selectedAppointmentId === null ? (
            <StatePanel
              variant="empty"
              title="No appointment selected"
              description="Select any appointment row to inspect full slot and enrollment details."
              className="mt-4"
            />
          ) : detailQuery.isPending ? (
            <div role="status" aria-label="Loading appointment details" className="mt-4 animate-pulse space-y-2">
              <div className="h-4 w-40 rounded bg-slate-200" />
              <div className="h-4 w-32 rounded bg-slate-100" />
            </div>
          ) : detailQuery.isError ? (
            <StatePanel
              variant="error"
              title="Unable to load appointment details"
              description={
                detailQuery.error instanceof Error
                  ? detailQuery.error.message
                  : "Appointment details could not be loaded."
              }
              className="mt-4"
            />
          ) : detailQuery.data ? (
            <dl className="mt-4 divide-y divide-slate-100 text-xs">
              <div className="flex justify-between gap-2 py-2.5">
                <dt className="font-medium text-[#66758A]">Appointment ID</dt>
                <dd className="font-semibold text-[#14243A]">
                  #{detailQuery.data.appointment_id}
                </dd>
              </div>
              <div className="flex justify-between gap-2 py-2.5">
                <dt className="font-medium text-[#66758A]">Patient Name</dt>
                <dd className="font-semibold text-[#14243A]">{detailQuery.data.patient_name}</dd>
              </div>
              <div className="flex justify-between gap-2 py-2.5">
                <dt className="font-medium text-[#66758A]">MRN</dt>
                <dd className="font-mono text-[#14243A]">
                  {detailQuery.data.medical_record_number ?? "Not assigned"}
                </dd>
              </div>
              <div className="flex justify-between gap-2 py-2.5">
                <dt className="font-medium text-[#66758A]">Hospital</dt>
                <dd className="text-[#14243A]">{detailQuery.data.hospital_name}</dd>
              </div>
              <div className="flex justify-between gap-2 py-2.5">
                <dt className="font-medium text-[#66758A]">Date &amp; Time</dt>
                <dd className="text-[#14243A]">
                  {detailQuery.data.slot_date} ({formatTimeShort(detailQuery.data.start_time)} &ndash;{" "}
                  {formatTimeShort(detailQuery.data.end_time)})
                </dd>
              </div>
              <div className="flex justify-between gap-2 py-2.5">
                <dt className="font-medium text-[#66758A]">Mode</dt>
                <dd className="text-[#14243A]">
                  {formatModeLabel(detailQuery.data.appointment_mode)}
                </dd>
              </div>
              <div className="flex justify-between gap-2 py-2.5">
                <dt className="font-medium text-[#66758A]">Status</dt>
                <dd>
                  <StatusBadge tone={getStatusTone(detailQuery.data.appointment_status)}>
                    {detailQuery.data.appointment_status}
                  </StatusBadge>
                </dd>
              </div>
            </dl>
          ) : null}
        </section>
      </div>
    </div>
  );
}
