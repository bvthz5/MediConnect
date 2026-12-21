import { ApiRequestError } from "@mediconnect/api-client";
import type { HospitalUpcomingAppointmentItem } from "@mediconnect/shared-types";
import { useTenantContext } from "@mediconnect/ui";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { AdminIcon } from "../../components/AdminIcon";
import { fetchDepartments, masterDataKeys } from "../master-data/masterDataApi";
import {
  CardGridSkeleton,
  ConfirmDialog,
  DetailDrawer,
  EmptyState,
  ErrorState,
  FilterBar,
  formatDateTime,
  KpiCard,
  PageHeader,
  PaginationBar,
  SemanticBadge,
  TableSkeleton,
} from "../platform/components/PlatformPrimitives";
import { useToast } from "../platform/components/ToastProvider";
import {
  fetchAvailableRescheduleSlots,
  fetchHospitalAppointmentDetail,
  fetchHospitalAppointments,
  fetchHospitalDoctors,
  hospitalKeys,
  rescheduleHospitalAppointment,
  updateHospitalAppointmentStatus,
} from "./hospitalApi";

const PAGE_SIZE = 15;

function errMsg(err: unknown, fallback: string): string {
  if (err instanceof ApiRequestError) return err.message;
  if (err instanceof Error && err.message) return err.message;
  return fallback;
}

function apptTone(status: string): "info" | "success" | "danger" | "warning" | "neutral" {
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

export function HospitalAppointmentsPage() {
  const queryClient = useQueryClient();
  const { selectedHospitalId, selectedHospital } = useTenantContext();
  const { pushToast } = useToast();

  const [search, setSearch] = useState("");
  const [statusFilter, setStatusFilter] = useState("");
  const [modeFilter, setModeFilter] = useState("");
  const [doctorFilter, setDoctorFilter] = useState("");
  const [departmentFilter, setDepartmentFilter] = useState("");
  const [dateFrom, setDateFrom] = useState("");
  const [dateTo, setDateTo] = useState("");
  const [page, setPage] = useState(1);

  const [detailId, setDetailId] = useState<number | null>(null);
  const [rescheduleTarget, setRescheduleTarget] =
    useState<HospitalUpcomingAppointmentItem | null>(null);
  const [rescheduleSlotId, setRescheduleSlotId] = useState("");
  const [rescheduleReason, setRescheduleReason] = useState("");
  const [statusConfirm, setStatusConfirm] = useState<{
    appointment: HospitalUpcomingAppointmentItem;
    nextStatus: "Completed" | "Cancelled" | "NoShow";
  } | null>(null);

  const params: Record<string, string> = {
    page: String(page),
    page_size: String(PAGE_SIZE),
  };
  if (search.trim()) params.search = search.trim();
  if (statusFilter) params.appointment_status = statusFilter;
  if (modeFilter) params.appointment_mode = modeFilter;
  if (doctorFilter) params.doctor_id = doctorFilter;
  if (departmentFilter) params.department_id = departmentFilter;
  if (dateFrom) params.date_from = dateFrom;
  if (dateTo) params.date_to = dateTo;

  const apptsQuery = useQuery({
    queryKey: hospitalKeys.appointments(selectedHospitalId, params),
    queryFn: () => fetchHospitalAppointments(params),
    enabled: selectedHospitalId !== null,
  });

  const doctorsQuery = useQuery({
    queryKey: hospitalKeys.doctors(selectedHospitalId, { page: "1", page_size: "100" }),
    queryFn: () => fetchHospitalDoctors({ page: "1", page_size: "100" }),
    enabled: selectedHospitalId !== null,
  });

  const departmentsQuery = useQuery({
    queryKey: masterDataKeys.departments(selectedHospitalId, {
      search: "",
      status: "all",
      sortBy: "department_name",
      sortDir: "asc",
      page: 1,
      pageSize: 100,
    }),
    queryFn: () =>
      fetchDepartments({
        search: "",
        status: "all",
        sortBy: "department_name",
        sortDir: "asc",
        page: 1,
        pageSize: 100,
      }),
    enabled: selectedHospitalId !== null,
  });

  const detailQuery = useQuery({
    queryKey: hospitalKeys.appointmentDetail(selectedHospitalId, detailId),
    queryFn: () => fetchHospitalAppointmentDetail(detailId!),
    enabled: selectedHospitalId !== null && detailId !== null,
  });

  const rescheduleSlotsQuery = useQuery({
    queryKey: hospitalKeys.rescheduleSlots(
      selectedHospitalId,
      rescheduleTarget ? { doctor_id: String(rescheduleTarget.doctor_id) } : {},
    ),
    queryFn: () =>
      fetchAvailableRescheduleSlots(
        rescheduleTarget ? { doctor_id: String(rescheduleTarget.doctor_id) } : undefined,
      ),
    enabled: selectedHospitalId !== null && rescheduleTarget !== null,
  });

  const rescheduleMutation = useMutation({
    mutationFn: (vars: { appointmentId: number; newSlotId: number; reason?: string }) =>
      rescheduleHospitalAppointment(vars.appointmentId, {
        new_slot_id: vars.newSlotId,
        reason: vars.reason?.trim() || null,
      }),
    onSuccess: async (updated) => {
      await queryClient.invalidateQueries({ queryKey: ["hospital", selectedHospitalId] });
      await queryClient.invalidateQueries({ queryKey: ["admin-dashboard", selectedHospitalId] });
      setRescheduleTarget(null);
      setRescheduleSlotId("");
      setRescheduleReason("");
      pushToast({
        tone: "success",
        title: `Appointment #${updated.appointment_id} rescheduled`,
        description: `Moved to ${updated.slot_date} at ${updated.start_time.slice(0, 5)} UTC.`,
      });
    },
    onError: (err) =>
      pushToast({
        tone: "error",
        title: "Reschedule failed",
        description: errMsg(err, "Unable to reschedule appointment."),
      }),
  });

  const statusMutation = useMutation({
    mutationFn: (vars: {
      appointmentId: number;
      status: "Completed" | "Cancelled" | "NoShow";
      reason?: string;
    }) =>
      updateHospitalAppointmentStatus(vars.appointmentId, {
        appointment_status: vars.status,
        reason: vars.reason ?? null,
      }),
    onSuccess: async (updated) => {
      await queryClient.invalidateQueries({ queryKey: ["hospital", selectedHospitalId] });
      await queryClient.invalidateQueries({ queryKey: ["admin-dashboard", selectedHospitalId] });
      setStatusConfirm(null);
      pushToast({
        tone: "success",
        title: `Appointment #${updated.appointment_id} marked ${updated.appointment_status}`,
      });
    },
    onError: (err) =>
      pushToast({
        tone: "error",
        title: "Status update failed",
        description: errMsg(err, "Unable to update appointment status."),
      }),
  });

  const items = apptsQuery.data?.items ?? [];
  const total = apptsQuery.data?.total ?? 0;
  const bookedOnPage = items.filter((a) => a.appointment_status === "Booked").length;
  const completedOnPage = items.filter((a) => a.appointment_status === "Completed").length;
  const onlineOnPage = items.filter((a) => a.appointment_mode === "Online").length;
  const doctors = doctorsQuery.data?.items ?? [];
  const departments = departmentsQuery.data?.items ?? [];
  const hasFilters = Boolean(
    search || statusFilter || modeFilter || doctorFilter || departmentFilter || dateFrom || dateTo,
  );

  return (
    <div className="space-y-6">
      <PageHeader
        eyebrow="Clinical Queue"
        title="Appointments"
        description={`Monitor and manage hospital appointment bookings across doctors and departments for ${selectedHospital?.hospital_name ?? "this hospital"}.`}
        actions={
          <button
            type="button"
            onClick={() => void apptsQuery.refetch()}
            className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-3 py-2 text-xs font-semibold text-slate-700 hover:bg-slate-50"
          >
            <AdminIcon name="refresh" className="h-3.5 w-3.5" />
            Refresh
          </button>
        }
      />

      {apptsQuery.isLoading ? (
        <CardGridSkeleton count={4} />
      ) : (
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
          <KpiCard label="Matched Bookings" value={total} subtext="Hospital-scoped" icon="calendarCheck" tone="teal" />
          <KpiCard label="Booked (Page)" value={bookedOnPage} subtext="Active scheduled visits" icon="clock" tone="teal" />
          <KpiCard label="Completed (Page)" value={completedOnPage} subtext="Concluded consultations" icon="checkCircle" tone="success" />
          <KpiCard label="Online Telehealth" value={onlineOnPage} subtext="Remote visits on page" icon="activity" tone="neutral" />
        </div>
      )}

      <FilterBar
        searchValue={search}
        onSearchChange={(val) => {
          setSearch(val);
          setPage(1);
        }}
        searchPlaceholder="Search by patient name, MRN, or doctor..."
        searchLabel="Search appointments"
        hasActiveFilters={hasFilters}
        onReset={() => {
          setSearch("");
          setStatusFilter("");
          setModeFilter("");
          setDoctorFilter("");
          setDepartmentFilter("");
          setDateFrom("");
          setDateTo("");
          setPage(1);
        }}
      >
        <select
          id="appt-status-filter"
          name="appointment_status_filter"
          aria-label="Filter by appointment status"
          value={statusFilter}
          onChange={(e) => {
            setStatusFilter(e.target.value);
            setPage(1);
          }}
          className="rounded-md border border-slate-200 bg-white px-2.5 py-1.5 text-xs text-slate-700"
        >
          <option value="">All statuses</option>
          <option value="Booked">Booked</option>
          <option value="Completed">Completed</option>
          <option value="Cancelled">Cancelled</option>
          <option value="NoShow">No-Show</option>
        </select>

        <select
          id="appt-mode-filter"
          name="appointment_mode_filter"
          aria-label="Filter by mode"
          value={modeFilter}
          onChange={(e) => {
            setModeFilter(e.target.value);
            setPage(1);
          }}
          className="rounded-md border border-slate-200 bg-white px-2.5 py-1.5 text-xs text-slate-700"
        >
          <option value="">All modes</option>
          <option value="InPerson">In-Person</option>
          <option value="Online">Online</option>
        </select>

        <select
          id="appt-doctor-filter"
          name="appointment_doctor_filter"
          aria-label="Filter by doctor"
          value={doctorFilter}
          onChange={(e) => {
            setDoctorFilter(e.target.value);
            setPage(1);
          }}
          className="rounded-md border border-slate-200 bg-white px-2.5 py-1.5 text-xs text-slate-700"
        >
          <option value="">All doctors</option>
          {doctors.map((d) => (
            <option key={d.doctor_id} value={String(d.doctor_id)}>
              {d.full_name}
            </option>
          ))}
        </select>

        <select
          id="appt-department-filter"
          name="appointment_department_filter"
          aria-label="Filter by department"
          value={departmentFilter}
          onChange={(e) => {
            setDepartmentFilter(e.target.value);
            setPage(1);
          }}
          className="rounded-md border border-slate-200 bg-white px-2.5 py-1.5 text-xs text-slate-700"
        >
          <option value="">All departments</option>
          {departments.map((d) => (
            <option key={d.department_id} value={String(d.department_id)}>
              {d.department_name}
            </option>
          ))}
        </select>

        <input
          id="appt-date-from"
          name="date_from"
          type="date"
          aria-label="From date"
          value={dateFrom}
          onChange={(e) => {
            setDateFrom(e.target.value);
            setPage(1);
          }}
          className="rounded-md border border-slate-200 bg-white px-2 py-1.5 text-xs text-slate-700"
        />
        <input
          id="appt-date-to"
          name="date_to"
          type="date"
          aria-label="To date"
          value={dateTo}
          onChange={(e) => {
            setDateTo(e.target.value);
            setPage(1);
          }}
          className="rounded-md border border-slate-200 bg-white px-2 py-1.5 text-xs text-slate-700"
        />
      </FilterBar>

      {apptsQuery.isLoading ? (
        <TableSkeleton rows={6} cols={6} />
      ) : apptsQuery.isError ? (
        <ErrorState
          title="Unable to Load Appointments"
          description={errMsg(apptsQuery.error, "Failed to retrieve hospital appointments.")}
          onRetry={() => void apptsQuery.refetch()}
        />
      ) : items.length === 0 ? (
        <EmptyState
          icon="calendarCheck"
          title={hasFilters ? "No appointments match your filters" : "No appointments scheduled"}
          description={
            hasFilters
              ? "Try adjusting the date range, doctor, department, or status filters."
              : "Booked patient visits for this hospital will appear here once slots are reserved."
          }
        />
      ) : (
        <div className="overflow-hidden rounded-lg border border-slate-200/90 bg-white shadow-[0_1px_2px_rgba(15,23,42,0.04)]">
          <div className="overflow-x-auto">
            <table className="min-w-full divide-y divide-slate-200 text-left text-sm">
              <thead className="bg-slate-50/80 text-[11px] font-semibold uppercase tracking-wider text-slate-500">
                <tr>
                  <th className="px-4 py-3">Date &amp; Time (UTC)</th>
                  <th className="px-4 py-3">Patient</th>
                  <th className="px-4 py-3">Doctor &amp; Department</th>
                  <th className="px-4 py-3">Mode</th>
                  <th className="px-4 py-3">Status</th>
                  <th className="px-4 py-3 text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {items.map((appt) => (
                  <tr key={appt.appointment_id} className="hover:bg-teal-50/25">
                    <td className="whitespace-nowrap px-4 py-3">
                      <p className="font-semibold tabular-nums text-slate-900">{appt.slot_date}</p>
                      <p className="font-mono text-xs text-slate-500">
                        {appt.start_time.slice(0, 5)} – {appt.end_time.slice(0, 5)}
                      </p>
                    </td>
                    <td className="px-4 py-3">
                      <p className="font-medium text-slate-900">{appt.patient_name}</p>
                      <p className="font-mono text-[11px] text-slate-500">
                        {appt.medical_record_number ? `MRN: ${appt.medical_record_number}` : `Patient #${appt.patient_id}`}
                      </p>
                    </td>
                    <td className="px-4 py-3">
                      <p className="font-medium text-slate-800">{appt.doctor_name}</p>
                      <p className="text-xs text-slate-500">
                        {appt.department_name ?? "General"}
                      </p>
                    </td>
                    <td className="px-4 py-3">
                      <SemanticBadge tone={appt.appointment_mode === "Online" ? "info" : "neutral"} showDot={false}>
                        {appt.appointment_mode === "InPerson" ? "In-Person" : appt.appointment_mode}
                      </SemanticBadge>
                    </td>
                    <td className="px-4 py-3">
                      <SemanticBadge tone={apptTone(appt.appointment_status)}>
                        {appt.appointment_status}
                      </SemanticBadge>
                    </td>
                    <td className="px-4 py-3 text-right">
                      <div className="inline-flex flex-wrap items-center justify-end gap-1.5">
                        <button
                          type="button"
                          onClick={() => setDetailId(appt.appointment_id)}
                          className="rounded-md border border-slate-200 bg-white px-2.5 py-1 text-xs font-medium text-slate-700 hover:bg-slate-50"
                        >
                          Details
                        </button>
                        {appt.appointment_status === "Booked" && (
                          <>
                            <button
                              type="button"
                              onClick={() =>
                                setStatusConfirm({ appointment: appt, nextStatus: "Completed" })
                              }
                              className="rounded-md border border-emerald-200 bg-emerald-50 px-2 py-1 text-xs font-medium text-emerald-800 hover:bg-emerald-100"
                            >
                              Complete
                            </button>
                            <button
                              type="button"
                              onClick={() => {
                                setRescheduleTarget(appt);
                                setRescheduleSlotId("");
                                setRescheduleReason("");
                              }}
                              className="rounded-md border border-sky-200 bg-sky-50 px-2 py-1 text-xs font-medium text-sky-800 hover:bg-sky-100"
                            >
                              Reschedule
                            </button>
                            <button
                              type="button"
                              onClick={() =>
                                setStatusConfirm({ appointment: appt, nextStatus: "Cancelled" })
                              }
                              className="rounded-md border border-rose-200 bg-rose-50 px-2 py-1 text-xs font-medium text-rose-800 hover:bg-rose-100"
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
          <PaginationBar
            page={apptsQuery.data?.page ?? 1}
            totalPages={apptsQuery.data?.total_pages ?? 1}
            total={total}
            pageSize={PAGE_SIZE}
            onPageChange={setPage}
          />
        </div>
      )}

      {/* Appointment Detail Drawer */}
      <DetailDrawer
        open={detailId !== null}
        title={detailQuery.data ? `Appointment #${detailQuery.data.appointment_id}` : "Appointment Details"}
        subtitle={
          detailQuery.data
            ? `${detailQuery.data.slot_date} · ${detailQuery.data.start_time.slice(0, 5)} – ${detailQuery.data.end_time.slice(0, 5)} UTC`
            : undefined
        }
        badge={
          detailQuery.data ? (
            <SemanticBadge tone={apptTone(detailQuery.data.appointment_status)}>
              {detailQuery.data.appointment_status}
            </SemanticBadge>
          ) : null
        }
        onClose={() => setDetailId(null)}
        footer={
          detailQuery.data?.appointment_status === "Booked" ? (
            <>
              <button
                type="button"
                onClick={() => {
                  setRescheduleTarget(detailQuery.data!);
                  setRescheduleSlotId("");
                  setRescheduleReason("");
                }}
                className="rounded-md border border-sky-300 bg-sky-50 px-3 py-1.5 text-xs font-semibold text-sky-800 hover:bg-sky-100"
              >
                Reschedule
              </button>
              <button
                type="button"
                onClick={() =>
                  setStatusConfirm({ appointment: detailQuery.data!, nextStatus: "NoShow" })
                }
                className="rounded-md border border-amber-300 bg-amber-50 px-3 py-1.5 text-xs font-semibold text-amber-800 hover:bg-amber-100"
              >
                Mark No-Show
              </button>
              <button
                type="button"
                onClick={() =>
                  setStatusConfirm({ appointment: detailQuery.data!, nextStatus: "Cancelled" })
                }
                className="rounded-md border border-rose-300 bg-rose-50 px-3 py-1.5 text-xs font-semibold text-rose-800 hover:bg-rose-100"
              >
                Cancel Booking
              </button>
              <button
                type="button"
                onClick={() =>
                  setStatusConfirm({ appointment: detailQuery.data!, nextStatus: "Completed" })
                }
                className="rounded-md bg-[#0D7377] px-3 py-1.5 text-xs font-semibold text-white hover:bg-[#0A5C60]"
              >
                Mark Completed
              </button>
            </>
          ) : null
        }
      >
        {detailQuery.isLoading ? (
          <CardGridSkeleton count={2} />
        ) : detailQuery.isError ? (
          <ErrorState
            title="Unable to Load Appointment"
            description={errMsg(detailQuery.error, "Could not fetch appointment details.")}
            onRetry={() => void detailQuery.refetch()}
          />
        ) : detailQuery.data ? (
          <div className="space-y-4">
            <div className="rounded-lg border border-slate-200 bg-white p-4">
              <h4 className="text-xs font-semibold uppercase tracking-wider text-slate-500">
                Patient &amp; Clinician
              </h4>
              <dl className="mt-3 grid grid-cols-1 gap-3 text-xs sm:grid-cols-2">
                <div>
                  <dt className="text-slate-500">Patient</dt>
                  <dd className="mt-0.5 font-semibold text-slate-900">{detailQuery.data.patient_name}</dd>
                  {detailQuery.data.patient_email && (
                    <dd className="text-slate-500">{detailQuery.data.patient_email}</dd>
                  )}
                </div>
                <div>
                  <dt className="text-slate-500">Medical Record No (MRN)</dt>
                  <dd className="mt-0.5 font-mono font-semibold text-slate-900">
                    {detailQuery.data.medical_record_number ?? "Not assigned"}
                  </dd>
                </div>
                <div>
                  <dt className="text-slate-500">Assigned Doctor</dt>
                  <dd className="mt-0.5 font-semibold text-slate-900">{detailQuery.data.doctor_name}</dd>
                  <dd className="font-mono text-[11px] text-slate-500">
                    Reg: {detailQuery.data.doctor_registration_no}
                  </dd>
                </div>
                <div>
                  <dt className="text-slate-500">Department &amp; Mode</dt>
                  <dd className="mt-0.5 font-semibold text-slate-900">
                    {detailQuery.data.department_name ?? "General"} · {detailQuery.data.appointment_mode}
                  </dd>
                </div>
              </dl>
            </div>

            <div className="rounded-lg border border-slate-200 bg-slate-50/70 p-4 text-xs text-slate-600">
              <div className="flex items-center justify-between">
                <span>Booked At</span>
                <span className="font-medium text-slate-900">
                  {formatDateTime(detailQuery.data.created_at)}
                </span>
              </div>
              <div className="mt-2 flex items-center justify-between">
                <span>Last Updated</span>
                <span className="font-medium text-slate-900">
                  {formatDateTime(detailQuery.data.updated_at)}
                </span>
              </div>
            </div>

            <div className="flex items-start gap-2.5 rounded-lg border border-teal-200/80 bg-teal-50/50 p-3 text-xs text-teal-900">
              <AdminIcon name="lock" className="mt-0.5 h-4 w-4 shrink-0 text-teal-700" />
              <span>
                Clinical notes, prescriptions, and medical attachments remain restricted to
                authorized treating clinicians and are not displayed in administrative queues.
              </span>
            </div>
          </div>
        ) : null}
      </DetailDrawer>

      {/* Reschedule Modal */}
      {rescheduleTarget && (
        <div
          role="dialog"
          aria-modal="true"
          aria-label="Reschedule Appointment"
          className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/40 p-4"
        >
          <div className="w-full max-w-md rounded-2xl border border-slate-200 bg-white p-6 shadow-xl">
            <h2 className="text-base font-semibold text-slate-900">
              Reschedule Appointment #{rescheduleTarget.appointment_id}
            </h2>
            <p className="mt-1 text-xs text-slate-600">
              {rescheduleTarget.patient_name} with {rescheduleTarget.doctor_name} (currently{" "}
              {rescheduleTarget.slot_date} {rescheduleTarget.start_time.slice(0, 5)} UTC).
            </p>

            <div className="mt-4 space-y-3">
              <div>
                <label htmlFor="reschedule-slot-id" className="block text-xs font-semibold text-slate-700">
                  Available Replacement Slot
                </label>
                {rescheduleSlotsQuery.isPending ? (
                  <p className="mt-1 text-xs text-slate-500">Loading available slots...</p>
                ) : (rescheduleSlotsQuery.data?.items ?? []).length === 0 ? (
                  <p className="mt-1 rounded-lg border border-amber-200 bg-amber-50 p-2.5 text-xs text-amber-800">
                    No open slots found in the next 14 days for this doctor. Generate slots in
                    Doctor Schedules first.
                  </p>
                ) : (
                  <select
                    id="reschedule-slot-id"
                    name="replacement_slot_id"
                    value={rescheduleSlotId}
                    onChange={(e) => setRescheduleSlotId(e.target.value)}
                    className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-xs"
                  >
                    <option value="">Select an available slot...</option>
                    {(rescheduleSlotsQuery.data?.items ?? []).map((slot) => (
                      <option key={slot.slot_id} value={slot.slot_id}>
                        {slot.slot_date} · {slot.start_time.slice(0, 5)}–{slot.end_time.slice(0, 5)}{" "}
                        UTC
                      </option>
                    ))}
                  </select>
                )}
              </div>

              <div>
                <label htmlFor="reschedule-reason" className="block text-xs font-semibold text-slate-700">
                  Reason (optional)
                </label>
                <input
                  id="reschedule-reason"
                  name="reschedule_reason"
                  type="text"
                  value={rescheduleReason}
                  onChange={(e) => setRescheduleReason(e.target.value)}
                  placeholder="e.g. Patient requested morning slot"
                  className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-xs"
                />
              </div>
            </div>

            <div className="mt-5 flex justify-end gap-2">
              <button
                type="button"
                onClick={() => setRescheduleTarget(null)}
                className="rounded-lg border border-slate-300 px-3.5 py-2 text-xs font-medium text-slate-700"
              >
                Cancel
              </button>
              <button
                type="button"
                disabled={!rescheduleSlotId || rescheduleMutation.isPending}
                onClick={() => {
                  if (rescheduleSlotId) {
                    rescheduleMutation.mutate({
                      appointmentId: rescheduleTarget.appointment_id,
                      newSlotId: Number(rescheduleSlotId),
                      reason: rescheduleReason,
                    });
                  }
                }}
                className="rounded-lg bg-[#06272E] px-4 py-2 text-xs font-semibold text-white hover:bg-[#0B3C47] disabled:opacity-50"
              >
                {rescheduleMutation.isPending ? "Rescheduling..." : "Confirm Reschedule"}
              </button>
            </div>
          </div>
        </div>
      )}

      {/* Status Confirmation Dialog */}
      <ConfirmDialog
        open={statusConfirm !== null}
        title={`Update Appointment #${statusConfirm?.appointment.appointment_id ?? ""} to ${statusConfirm?.nextStatus ?? ""}?`}
        description={`Patient: ${statusConfirm?.appointment.patient_name ?? ""} with ${statusConfirm?.appointment.doctor_name ?? ""}.`}
        consequence={
          statusConfirm?.nextStatus === "Cancelled"
            ? "Cancelling this appointment releases the reserved slot back to Available status and records an audit event."
            : "This operational status update is written to the hospital audit log."
        }
        confirmLabel={`Mark ${statusConfirm?.nextStatus ?? "Updated"}`}
        tone={
          statusConfirm?.nextStatus === "Cancelled"
            ? "danger"
            : statusConfirm?.nextStatus === "NoShow"
              ? "warning"
              : "primary"
        }
        reasonLabel="Operational note (optional)"
        reasonPlaceholder="e.g. Patient requested cancellation by phone..."
        pending={statusMutation.isPending}
        onCancel={() => setStatusConfirm(null)}
        onConfirm={(reason) => {
          if (statusConfirm) {
            statusMutation.mutate({
              appointmentId: statusConfirm.appointment.appointment_id,
              status: statusConfirm.nextStatus,
              reason,
            });
          }
        }}
      />
    </div>
  );
}
