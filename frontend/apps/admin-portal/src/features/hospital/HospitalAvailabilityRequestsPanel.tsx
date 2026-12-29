import { ApiRequestError } from "@mediconnect/api-client";
import type {
  HospitalAvailabilityRequestItem,
  HospitalAvailabilityRequestReviewRequest,
} from "@mediconnect/shared-types";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";
import {
  EmptyState,
  ErrorState,
  FormModal,
  SemanticBadge,
  type SemanticTone,
} from "../platform/components/PlatformPrimitives";
import { useToast } from "../platform/components/ToastProvider";
import {
  fetchHospitalAvailabilityRequestImpact,
  fetchHospitalAvailabilityRequests,
  hospitalKeys,
  rescheduleHospitalAppointment,
  reviewHospitalAvailabilityRequest,
} from "./hospitalApi";

function errMsg(err: unknown, fallback: string): string {
  if (err instanceof ApiRequestError) return err.message;
  if (err instanceof Error && err.message) return err.message;
  return fallback;
}

function getStatusTone(status: string): SemanticTone {
  switch (status) {
    case "Approved":
      return "success";
    case "Pending":
      return "warning";
    case "EmergencyReported":
    case "Rejected":
      return "danger";
    case "Resolved":
      return "info";
    default:
      return "neutral";
  }
}

function formatWindow(req: HospitalAvailabilityRequestItem): string {
  if (req.is_full_day) return `${req.request_date} · Full Day`;
  return `${req.request_date} · ${req.start_at.slice(11, 16)} – ${req.end_at.slice(11, 16)}`;
}

function formatRequestType(type: string): string {
  if (type === "PlannedUnavailability") return "Planned Unavailability";
  if (type === "EmergencyUnavailability") return "Emergency Unavailability";
  if (type === "TemporaryScheduleChange") return "Temporary Schedule Change";
  return type;
}

interface HospitalAvailabilityRequestsPanelProps {
  hospitalId: number;
  doctorFilterId?: number;
  onSchedulesUpdated: () => void;
}

export function HospitalAvailabilityRequestsPanel({
  hospitalId,
  doctorFilterId,
  onSchedulesUpdated,
}: HospitalAvailabilityRequestsPanelProps) {
  const queryClient = useQueryClient();
  const { pushToast } = useToast();

  const [statusFilter, setStatusFilter] = useState<string>("");
  const [reviewTarget, setReviewTarget] = useState<{
    item: HospitalAvailabilityRequestItem;
    decision: "approve" | "reject" | "resolve";
  } | null>(null);
  const [adminComment, setAdminComment] = useState("");
  const [blockSlotsOnTemp, setBlockSlotsOnTemp] = useState(false);
  const [modalError, setModalError] = useState<string | null>(null);

  const [impactRequestId, setImpactRequestId] = useState<number | null>(null);
  const [slotSelections, setSlotSelections] = useState<Record<number, string>>({});
  const [rescheduleReason, setRescheduleReason] = useState(
    "Rescheduled due to doctor unavailability.",
  );

  const listParams: { request_status?: string; doctor_id?: number } = {};
  if (statusFilter) listParams.request_status = statusFilter;
  if (doctorFilterId) listParams.doctor_id = doctorFilterId;

  const listQuery = useQuery({
    queryKey: hospitalKeys.availabilityRequests(hospitalId, listParams),
    queryFn: () => fetchHospitalAvailabilityRequests(listParams),
    enabled: hospitalId > 0,
  });

  const impactQuery = useQuery({
    queryKey: hospitalKeys.availabilityRequestImpact(hospitalId, impactRequestId),
    queryFn: () => fetchHospitalAvailabilityRequestImpact(impactRequestId as number),
    enabled: hospitalId > 0 && impactRequestId !== null,
  });

  const invalidateAll = () => {
    void queryClient.invalidateQueries({ queryKey: ["hospital", hospitalId, "availability-requests"] });
    void queryClient.invalidateQueries({
      queryKey: ["hospital", hospitalId, "availability-request-impact"],
    });
    void queryClient.invalidateQueries({ queryKey: ["hospital", hospitalId, "schedules"] });
    void queryClient.invalidateQueries({ queryKey: hospitalKeys.overview(hospitalId) });
    void queryClient.invalidateQueries({ queryKey: hospitalKeys.notifications(hospitalId) });
    void queryClient.invalidateQueries({ queryKey: ["hospital", hospitalId, "appointments"] });
    onSchedulesUpdated();
  };

  const reviewMutation = useMutation({
    mutationFn: ({
      requestId,
      payload,
    }: {
      requestId: number;
      payload: HospitalAvailabilityRequestReviewRequest;
    }) => reviewHospitalAvailabilityRequest(requestId, payload),
    onSuccess: (res) => {
      pushToast({ tone: "success", title: res.message });
      setReviewTarget(null);
      setAdminComment("");
      setModalError(null);
      invalidateAll();
    },
    onError: (err) => setModalError(errMsg(err, "Unable to record decision.")),
  });

  const rescheduleMutation = useMutation({
    mutationFn: ({ appointmentId, newSlotId }: { appointmentId: number; newSlotId: number }) =>
      rescheduleHospitalAppointment(appointmentId, {
        new_slot_id: newSlotId,
        reason: rescheduleReason.trim() || "Rescheduled due to doctor unavailability.",
      }),
    onSuccess: (updated) => {
      pushToast({
        tone: "success",
        title: `Appointment #${updated.appointment_id} rescheduled cleanly without automatic cancellation.`,
      });
      invalidateAll();
    },
    onError: (err) => {
      pushToast({
        tone: "error",
        title: errMsg(err, "Unable to reschedule affected appointment."),
      });
    },
  });

  const openReviewModal = (
    item: HospitalAvailabilityRequestItem,
    decision: "approve" | "reject" | "resolve",
  ) => {
    setModalError(null);
    setAdminComment("");
    setBlockSlotsOnTemp(item.request_type === "PlannedUnavailability");
    setReviewTarget({ item, decision });
  };

  const handleReviewSubmit = (e: FormEvent) => {
    e.preventDefault();
    if (!reviewTarget) return;
    setModalError(null);
    if (reviewTarget.decision === "reject" && !adminComment.trim()) {
      setModalError("Administrator comment is required when rejecting a request.");
      return;
    }
    const payload: HospitalAvailabilityRequestReviewRequest = {
      decision: reviewTarget.decision,
      admin_comment: adminComment.trim() || undefined,
    };
    if (
      reviewTarget.decision === "approve" &&
      reviewTarget.item.request_type === "TemporaryScheduleChange"
    ) {
      payload.block_overlapping_slots = blockSlotsOnTemp;
    }
    reviewMutation.mutate({
      requestId: reviewTarget.item.request_id,
      payload,
    });
  };

  const data = listQuery.data;
  const items = data?.items ?? [];

  if (listQuery.isError) {
    return (
      <ErrorState
        title="Unable to Load Availability Requests"
        description={errMsg(listQuery.error, "Failed to load doctor availability requests.")}
        onRetry={() => void listQuery.refetch()}
      />
    );
  }

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-slate-200/90 bg-white px-4 py-3 shadow-[0_1px_2px_rgba(15,23,42,0.04)]">
        <div className="flex flex-wrap items-center gap-1.5">
          {[
            { value: "", label: "All Requests" },
            {
              value: "EmergencyReported",
              label: `Emergency Alerts (${data?.summary.emergency_reported_count ?? 0})`,
            },
            { value: "Pending", label: `Pending (${data?.summary.pending_count ?? 0})` },
            { value: "Approved", label: `Approved (${data?.summary.approved_count ?? 0})` },
            { value: "Rejected", label: `Rejected (${data?.summary.rejected_count ?? 0})` },
            { value: "Resolved", label: `Resolved (${data?.summary.resolved_count ?? 0})` },
            { value: "Withdrawn", label: `Withdrawn (${data?.summary.withdrawn_count ?? 0})` },
          ].map((opt) => (
            <button
              key={opt.value || "all"}
              type="button"
              onClick={() => setStatusFilter(opt.value)}
              className={`rounded-md px-3 py-1.5 text-xs font-semibold transition ${
                statusFilter === opt.value
                  ? "bg-[#06272E] text-white"
                  : "border border-slate-200 bg-slate-50 text-slate-700 hover:bg-slate-100"
              }`}
            >
              {opt.label}
            </button>
          ))}
        </div>
        {data?.hospital_timezone && (
          <span className="text-[11px] font-medium text-slate-500">
            Hospital Timezone: {data.hospital_timezone}
          </span>
        )}
      </div>

      {listQuery.isLoading ? (
        <div className="rounded-lg border border-slate-200 bg-white p-6 text-xs text-slate-500">
          Loading availability requests...
        </div>
      ) : items.length === 0 ? (
        <EmptyState
          icon="calendar"
          title="No availability requests in this filter"
          description="Planned unavailability requests and emergency reports submitted by hospital doctors appear here for review."
        />
      ) : (
        <div className="space-y-3">
          {items.map((req) => (
            <div
              key={req.request_id}
              className={`rounded-lg border bg-white p-4 shadow-[0_1px_2px_rgba(15,23,42,0.04)] ${
                req.request_status === "EmergencyReported"
                  ? "border-rose-300 ring-1 ring-rose-200"
                  : "border-slate-200/90"
              }`}
            >
              <div className="flex flex-wrap items-start justify-between gap-4">
                <div className="space-y-1">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="text-sm font-semibold text-slate-900">{req.doctor_name}</span>
                    <span className="font-mono text-[11px] text-slate-500">
                      {req.registration_no}
                    </span>
                    <SemanticBadge tone={getStatusTone(req.request_status)}>
                      {req.request_status}
                    </SemanticBadge>
                    <SemanticBadge
                      tone={req.request_type === "EmergencyUnavailability" ? "danger" : "neutral"}
                    >
                      {formatRequestType(req.request_type)}
                    </SemanticBadge>
                  </div>
                  <p className="text-xs font-medium text-slate-700">{formatWindow(req)}</p>
                  <p className="text-xs text-slate-600">{req.reason}</p>
                  <div className="flex flex-wrap gap-2 pt-1 text-[11px]">
                    <span className="rounded bg-slate-100 px-2 py-0.5 font-medium text-slate-700">
                      Blocked Slots: {req.blocked_slots_count}
                    </span>
                    <span
                      className={`rounded px-2 py-0.5 font-medium ${
                        req.affected_booked_appointments_count > 0
                          ? "bg-rose-100 text-rose-800"
                          : "bg-slate-100 text-slate-600"
                      }`}
                    >
                      Affected Booked Appointments: {req.affected_booked_appointments_count}
                    </span>
                    <span
                      className={`rounded px-2 py-0.5 font-medium ${
                        req.affected_waiting_list_count > 0
                          ? "bg-amber-100 text-amber-800"
                          : "bg-slate-100 text-slate-600"
                      }`}
                    >
                      Affected Waiting List: {req.affected_waiting_list_count}
                    </span>
                  </div>
                  {(req.admin_comment || req.reviewed_by_name) && (
                    <p className="pt-1 text-[11px] text-slate-500">
                      Decision note: {req.admin_comment ?? "Reviewed"}
                      {req.reviewed_by_name ? ` · By ${req.reviewed_by_name}` : ""}
                    </p>
                  )}
                </div>

                <div className="flex flex-wrap items-center gap-2">
                  <button
                    type="button"
                    onClick={() => setImpactRequestId(req.request_id)}
                    className="rounded-md border border-slate-300 bg-white px-3 py-1.5 text-xs font-semibold text-slate-700 hover:bg-slate-50"
                  >
                    Inspect Impact
                  </button>
                  {req.request_status === "Pending" && (
                    <>
                      <button
                        type="button"
                        onClick={() => openReviewModal(req, "approve")}
                        className="rounded-md bg-[#0D7377] px-3 py-1.5 text-xs font-semibold text-white hover:bg-[#0A5C60]"
                      >
                        Approve
                      </button>
                      <button
                        type="button"
                        onClick={() => openReviewModal(req, "reject")}
                        className="rounded-md border border-rose-300 bg-rose-50 px-3 py-1.5 text-xs font-semibold text-rose-800 hover:bg-rose-100"
                      >
                        Reject
                      </button>
                    </>
                  )}
                  {req.request_status === "EmergencyReported" && (
                    <button
                      type="button"
                      onClick={() => openReviewModal(req, "resolve")}
                      className="rounded-md bg-amber-600 px-3 py-1.5 text-xs font-semibold text-white hover:bg-amber-700"
                    >
                      Mark Resolved
                    </button>
                  )}
                </div>
              </div>
            </div>
          ))}
        </div>
      )}

      {/* Review / Decision Modal */}
      <FormModal
        open={reviewTarget !== null}
        title={
          reviewTarget?.decision === "approve"
            ? "Approve Doctor Availability Request"
            : reviewTarget?.decision === "reject"
              ? "Reject Doctor Availability Request"
              : "Mark Emergency Unavailability Resolved"
        }
        description={
          reviewTarget
            ? `${reviewTarget.item.doctor_name} · ${formatWindow(reviewTarget.item)}`
            : undefined
        }
        errorMessage={modalError}
        onClose={() => setReviewTarget(null)}
      >
        <form onSubmit={handleReviewSubmit} className="space-y-4">
          {reviewTarget?.decision === "approve" &&
            reviewTarget.item.request_type === "PlannedUnavailability" && (
              <p className="rounded-md border border-teal-200 bg-teal-50 p-3 text-xs text-teal-900">
                Approving immediately blocks overlapping Available appointment slots while preserving
                existing Booked appointments and Reserved slots for manual follow-up.
              </p>
            )}

          {reviewTarget?.decision === "approve" &&
            reviewTarget.item.request_type === "TemporaryScheduleChange" && (
              <label className="flex items-center gap-2 text-xs font-medium text-slate-700">
                <input
                  type="checkbox"
                  checked={blockSlotsOnTemp}
                  onChange={(e) => setBlockSlotsOnTemp(e.target.checked)}
                />
                Block overlapping Available appointment slots in this window
              </label>
            )}

          <div>
            <label htmlFor="admin-review-comment" className="block text-xs font-medium text-slate-700">
              Administrator Comment {reviewTarget?.decision === "reject" ? "*" : "(Optional)"}
            </label>
            <textarea
              id="admin-review-comment"
              rows={3}
              value={adminComment}
              onChange={(e) => setAdminComment(e.target.value)}
              required={reviewTarget?.decision === "reject"}
              maxLength={500}
              placeholder="Record coordination notes, backup doctor assignment, or decision reason..."
              className="mt-1 w-full rounded-md border border-slate-300 px-3 py-2 text-sm"
            />
          </div>

          <div className="flex justify-end gap-2">
            <button
              type="button"
              onClick={() => setReviewTarget(null)}
              className="rounded-md border border-slate-300 px-3 py-1.5 text-xs font-medium text-slate-700"
            >
              Cancel
            </button>
            <button
              type="submit"
              disabled={reviewMutation.isPending}
              className={`rounded-md px-4 py-1.5 text-xs font-semibold text-white disabled:opacity-60 ${
                reviewTarget?.decision === "reject"
                  ? "bg-rose-700 hover:bg-rose-800"
                  : "bg-[#0D7377] hover:bg-[#0A5C60]"
              }`}
            >
              {reviewMutation.isPending
                ? "Saving..."
                : reviewTarget?.decision === "approve"
                  ? "Confirm Approval"
                  : reviewTarget?.decision === "reject"
                    ? "Confirm Rejection"
                    : "Mark Emergency Resolved"}
            </button>
          </div>
        </form>
      </FormModal>

      {/* Impact & Manual Appointment Rescheduling Modal */}
      <FormModal
        open={impactRequestId !== null}
        title="Unavailability Impact & Alternative Scheduling"
        description="Existing booked appointments are never auto-cancelled and waiting-list priority order is preserved."
        onClose={() => setImpactRequestId(null)}
      >
        {impactQuery.isLoading ? (
          <p className="text-xs text-slate-500">Analyzing impacted appointments and waiting list...</p>
        ) : impactQuery.isError ? (
          <ErrorState
            title="Unable to Load Impact Details"
            description={errMsg(impactQuery.error, "Failed to inspect affected appointments.")}
            onRetry={() => void impactQuery.refetch()}
          />
        ) : impactQuery.data ? (
          <div className="space-y-4 text-xs">
            <div className="rounded-md border border-slate-200 bg-slate-50 p-3">
              <p className="font-semibold text-slate-900">
                {impactQuery.data.request.doctor_name} ·{" "}
                {formatWindow(impactQuery.data.request)}
              </p>
              <p className="mt-1 text-slate-600">{impactQuery.data.request.reason}</p>
            </div>

            <div>
              <h4 className="font-semibold text-slate-900">
                Affected Booked Appointments ({impactQuery.data.affected_appointments.length})
              </h4>
              {impactQuery.data.affected_appointments.length === 0 ? (
                <p className="mt-1 text-slate-500">
                  No booked appointments overlap this window.
                </p>
              ) : (
                <div className="mt-2 space-y-2">
                  <label className="block text-[11px] font-medium text-slate-700">
                    Reschedule Reason
                    <input
                      type="text"
                      value={rescheduleReason}
                      onChange={(e) => setRescheduleReason(e.target.value)}
                      className="mt-1 w-full rounded border border-slate-300 px-2.5 py-1.5 text-xs"
                    />
                  </label>
                  {impactQuery.data.affected_appointments.map((appt) => (
                    <div
                      key={appt.appointment_id}
                      className="rounded-md border border-slate-200 bg-white p-3"
                    >
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <div>
                          <p className="font-semibold text-slate-900">
                            {appt.patient_name}{" "}
                            {appt.medical_record_number ? `(${appt.medical_record_number})` : ""}
                          </p>
                          <p className="text-slate-600">
                            Appt #{appt.appointment_id} · {appt.slot_date}{" "}
                            {appt.start_time.slice(0, 5)} – {appt.end_time.slice(0, 5)} ·{" "}
                            {appt.appointment_mode}
                          </p>
                        </div>
                        <SemanticBadge tone="warning">{appt.appointment_status}</SemanticBadge>
                      </div>

                      {impactQuery.data.alternative_slots.length > 0 ? (
                        <div className="mt-2 flex flex-wrap items-center gap-2">
                          <select
                            aria-label={`Alternative slot for appointment ${appt.appointment_id}`}
                            value={slotSelections[appt.appointment_id] ?? ""}
                            onChange={(e) =>
                              setSlotSelections((prev) => ({
                                ...prev,
                                [appt.appointment_id]: e.target.value,
                              }))
                            }
                            className="flex-1 rounded border border-slate-300 bg-white px-2.5 py-1.5 text-xs"
                          >
                            <option value="">Select alternative doctor &amp; slot...</option>
                            {impactQuery.data.alternative_slots.map((slot) => (
                              <option key={slot.slot_id} value={String(slot.slot_id)}>
                                {slot.doctor_name} · {slot.slot_date}{" "}
                                {slot.start_time.slice(0, 5)}–{slot.end_time.slice(0, 5)}
                              </option>
                            ))}
                          </select>
                          <button
                            type="button"
                            disabled={
                              !slotSelections[appt.appointment_id] || rescheduleMutation.isPending
                            }
                            onClick={() =>
                              rescheduleMutation.mutate({
                                appointmentId: appt.appointment_id,
                                newSlotId: Number(slotSelections[appt.appointment_id]),
                              })
                            }
                            className="rounded-md bg-[#0D7377] px-3 py-1.5 text-xs font-semibold text-white hover:bg-[#0A5C60] disabled:opacity-50"
                          >
                            Reschedule
                          </button>
                        </div>
                      ) : (
                        <p className="mt-2 text-[11px] text-amber-800">
                          No open alternative slots available within 7 days; open the Appointments
                          page for custom rescheduling.
                        </p>
                      )}
                    </div>
                  ))}
                </div>
              )}
            </div>

            <div>
              <h4 className="font-semibold text-slate-900">
                Affected Waiting-List Entries ({impactQuery.data.affected_waiting_list.length})
              </h4>
              {impactQuery.data.affected_waiting_list.length === 0 ? (
                <p className="mt-1 text-slate-500">No active waiting-list entries on these dates.</p>
              ) : (
                <ul className="mt-2 divide-y divide-slate-100 rounded-md border border-slate-200 bg-white">
                  {impactQuery.data.affected_waiting_list.map((wl) => (
                    <li
                      key={wl.waiting_list_id}
                      className="flex items-center justify-between gap-2 px-3 py-2"
                    >
                      <div>
                        <p className="font-semibold text-slate-900">
                          #{wl.queue_position} · {wl.patient_name}
                          {wl.medical_record_number ? ` (${wl.medical_record_number})` : ""}
                        </p>
                        <p className="text-slate-500">Preferred Date: {wl.preferred_date}</p>
                      </div>
                      <SemanticBadge tone="info">{wl.entry_status}</SemanticBadge>
                    </li>
                  ))}
                </ul>
              )}
            </div>
          </div>
        ) : null}
      </FormModal>
    </div>
  );
}
