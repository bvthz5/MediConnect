import type {
  AvailabilityRequestTypeValue,
  DoctorAvailabilityRequestItem,
  DoctorAvailabilityRequestListResponse,
} from "@mediconnect/shared-types";
import { StatePanel, StatusBadge, type BadgeTone } from "@mediconnect/ui";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";
import { doctorApiClient } from "../../lib/api";
import { formatReadableDate, formatTimeShort } from "./scheduleDateUtils";

type RequestFilter =
  | "all"
  | "Pending"
  | "EmergencyReported"
  | "Approved"
  | "Rejected"
  | "Resolved"
  | "Withdrawn";

function getRequestStatusTone(status: string): BadgeTone {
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

function getRequestTypeLabel(type: string): string {
  switch (type) {
    case "PlannedUnavailability":
      return "Planned Unavailability";
    case "EmergencyUnavailability":
      return "Emergency Unavailability";
    case "TemporaryScheduleChange":
      return "Temporary Schedule Change";
    default:
      return type;
  }
}

function extractErrorMessage(err: unknown, fallback: string): string {
  if (err && typeof err === "object" && "message" in err && typeof err.message === "string") {
    return err.message;
  }
  return fallback;
}

interface DoctorAvailabilityManagementSectionProps {
  hospitalId: number;
  anchorDate: string;
  onScheduleAffected: () => void;
}

export function DoctorAvailabilityManagementSection({
  hospitalId,
  anchorDate,
  onScheduleAffected,
}: DoctorAvailabilityManagementSectionProps) {
  const queryClient = useQueryClient();
  const [statusFilter, setStatusFilter] = useState<RequestFilter>("all");
  const [formMode, setFormMode] = useState<"closed" | "planned" | "emergency">("closed");
  const [requestType, setRequestType] =
    useState<AvailabilityRequestTypeValue>("PlannedUnavailability");
  const [requestDate, setRequestDate] = useState<string>(anchorDate);
  const [isFullDay, setIsFullDay] = useState<boolean>(false);
  const [startTime, setStartTime] = useState<string>("10:00");
  const [endTime, setEndTime] = useState<string>("12:00");
  const [reason, setReason] = useState<string>("");
  const [validationError, setValidationError] = useState<string | null>(null);
  const [feedbackMessage, setFeedbackMessage] = useState<string | null>(null);

  const requestsQuery = useQuery<DoctorAvailabilityRequestListResponse>({
    queryKey: ["doctor-availability-requests", hospitalId],
    queryFn: () => doctorApiClient.listDoctorAvailabilityRequests(),
    enabled: hospitalId > 0,
  });

  const createMutation = useMutation({
    mutationFn: () =>
      doctorApiClient.createDoctorAvailabilityRequest({
        request_type: requestType,
        request_date: requestDate,
        is_full_day: isFullDay,
        start_time: isFullDay ? null : `${startTime}:00`.slice(0, 8),
        end_time: isFullDay ? null : `${endTime}:00`.slice(0, 8),
        reason: reason.trim(),
      }),
    onSuccess: (res) => {
      setFeedbackMessage(res.message);
      setValidationError(null);
      setFormMode("closed");
      setReason("");
      void queryClient.invalidateQueries({ queryKey: ["doctor-availability-requests", hospitalId] });
      void queryClient.invalidateQueries({ queryKey: ["doctor-schedule", hospitalId] });
      onScheduleAffected();
    },
    onError: (err) => {
      setValidationError(extractErrorMessage(err, "Unable to submit availability request."));
    },
  });

  const withdrawMutation = useMutation({
    mutationFn: (requestId: number) =>
      doctorApiClient.withdrawDoctorAvailabilityRequest(requestId),
    onSuccess: (updated) => {
      setFeedbackMessage(`Withdrew availability request #${updated.request_id}.`);
      setValidationError(null);
      void queryClient.invalidateQueries({ queryKey: ["doctor-availability-requests", hospitalId] });
      void queryClient.invalidateQueries({ queryKey: ["doctor-schedule", hospitalId] });
      onScheduleAffected();
    },
    onError: (err) => {
      setValidationError(extractErrorMessage(err, "Unable to withdraw availability request."));
    },
  });

  const openForm = (mode: "planned" | "emergency") => {
    setFormMode(mode);
    setRequestDate(anchorDate);
    setValidationError(null);
    setFeedbackMessage(null);
    if (mode === "emergency") {
      setRequestType("EmergencyUnavailability");
      setIsFullDay(false);
    } else {
      setRequestType("PlannedUnavailability");
      setIsFullDay(false);
    }
  };

  const handleSubmit = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    setValidationError(null);

    if (!requestDate) {
      setValidationError("Please choose an unavailability date.");
      return;
    }
    if (!isFullDay) {
      if (!startTime || !endTime) {
        setValidationError("Please provide both start and end times or select Full Day.");
        return;
      }
      if (endTime <= startTime) {
        setValidationError("End time must be strictly after start time.");
        return;
      }
    }
    if (reason.trim().length < 5) {
      setValidationError("Please provide a clinical or operational reason (at least 5 characters).");
      return;
    }

    createMutation.mutate();
  };

  const items: DoctorAvailabilityRequestItem[] = requestsQuery.data?.items ?? [];
  const summary = requestsQuery.data?.summary;
  const visibleItems =
    statusFilter === "all"
      ? items
      : items.filter((item) => item.request_status === statusFilter);

  return (
    <section
      aria-labelledby="daily-availability-heading"
      className="rounded-xl border border-[#E5EAF0] bg-white p-6 shadow-xs"
    >
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <p className="text-xs font-semibold tracking-wider text-[#0B6F70] uppercase">
            Schedule Governance
          </p>
          <h3
            id="daily-availability-heading"
            className="mt-1 text-base font-bold text-[#14243A]"
          >
            Daily Availability Management
          </h3>
          <p className="mt-0.5 text-xs text-[#66758A]">
            Submit planned unavailability or temporary schedule adjustments for administrator review,
            or report immediate emergency unavailability to protect open appointment slots.
            {requestsQuery.data?.hospital_timezone
              ? ` · Hospital Timezone: ${requestsQuery.data.hospital_timezone}`
              : ""}
          </p>
        </div>

        <div className="flex flex-wrap gap-2">
          <button
            type="button"
            onClick={() => openForm("planned")}
            className="rounded-lg bg-[#14243A] px-3.5 py-2 text-xs font-semibold text-white transition hover:bg-[#1E3352]"
          >
            Request Unavailability / Change
          </button>
          <button
            type="button"
            onClick={() => openForm("emergency")}
            className="rounded-lg border border-rose-300 bg-rose-50 px-3.5 py-2 text-xs font-semibold text-rose-800 transition hover:bg-rose-100"
          >
            Report Emergency Unavailability
          </button>
        </div>
      </div>

      {feedbackMessage && (
        <div
          role="status"
          className="mt-4 rounded-lg border border-emerald-200 bg-emerald-50 px-4 py-3 text-xs font-medium text-emerald-900"
        >
          {feedbackMessage}
        </div>
      )}

      {validationError && formMode === "closed" && (
        <div
          role="alert"
          className="mt-4 rounded-lg border border-rose-200 bg-rose-50 px-4 py-3 text-xs font-medium text-rose-900"
        >
          {validationError}
        </div>
      )}

      {formMode !== "closed" && (
        <form
          onSubmit={handleSubmit}
          aria-label="Doctor availability request form"
          className={`mt-4 rounded-xl border p-4 ${
            formMode === "emergency" || requestType === "EmergencyUnavailability"
              ? "border-rose-200 bg-rose-50/40"
              : "border-[#D4DCE6] bg-[#F5F7F9]"
          }`}
        >
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h4 className="text-sm font-bold text-[#14243A]">
              {requestType === "EmergencyUnavailability"
                ? "Report Immediate Emergency Unavailability"
                : "New Availability / Schedule Change Request"}
            </h4>
            <button
              type="button"
              onClick={() => {
                setFormMode("closed");
                setValidationError(null);
              }}
              className="text-xs font-semibold text-[#475569] hover:text-[#14243A]"
            >
              Cancel
            </button>
          </div>

          {requestType === "EmergencyUnavailability" ? (
            <p className="mt-1.5 text-xs text-rose-900">
              Emergency reports immediately block overlapping Available slots to prevent new bookings
              and alert your Hospital Administrator. Existing Booked appointments remain active for
              manual administrator rescheduling.
            </p>
          ) : (
            <p className="mt-1.5 text-xs text-[#475569]">
              Planned unavailability and temporary schedule changes remain Pending until approved by a
              Hospital Administrator. Recurring weekly working hours cannot be modified directly here.
            </p>
          )}

          {validationError && (
            <div
              role="alert"
              className="mt-3 rounded-lg border border-rose-200 bg-rose-50 px-3 py-2 text-xs font-medium text-rose-900"
            >
              {validationError}
            </div>
          )}

          <div className="mt-4 grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
            <label className="block text-xs font-semibold text-[#14243A]">
              Request Type
              <select
                value={requestType}
                onChange={(e) => setRequestType(e.target.value as AvailabilityRequestTypeValue)}
                className="mt-1 w-full rounded-lg border border-[#D4DCE6] bg-white px-3 py-2 text-xs font-normal text-[#14243A]"
              >
                <option value="PlannedUnavailability">Planned Unavailability</option>
                <option value="TemporaryScheduleChange">Temporary Schedule Change</option>
                <option value="EmergencyUnavailability">Emergency Unavailability</option>
              </select>
            </label>

            <label className="block text-xs font-semibold text-[#14243A]">
              Date
              <input
                type="date"
                value={requestDate}
                onChange={(e) => setRequestDate(e.target.value)}
                required
                className="mt-1 w-full rounded-lg border border-[#D4DCE6] bg-white px-3 py-2 text-xs font-normal text-[#14243A]"
              />
            </label>

            {!isFullDay && (
              <>
                <label className="block text-xs font-semibold text-[#14243A]">
                  Start Time
                  <input
                    type="time"
                    value={startTime}
                    onChange={(e) => setStartTime(e.target.value)}
                    required={!isFullDay}
                    className="mt-1 w-full rounded-lg border border-[#D4DCE6] bg-white px-3 py-2 text-xs font-normal text-[#14243A]"
                  />
                </label>

                <label className="block text-xs font-semibold text-[#14243A]">
                  End Time
                  <input
                    type="time"
                    value={endTime}
                    onChange={(e) => setEndTime(e.target.value)}
                    required={!isFullDay}
                    className="mt-1 w-full rounded-lg border border-[#D4DCE6] bg-white px-3 py-2 text-xs font-normal text-[#14243A]"
                  />
                </label>
              </>
            )}
          </div>

          <div className="mt-3">
            <label className="inline-flex items-center gap-2 text-xs font-semibold text-[#14243A]">
              <input
                type="checkbox"
                checked={isFullDay}
                onChange={(e) => setIsFullDay(e.target.checked)}
                className="h-4 w-4 rounded border-[#D4DCE6] text-[#0B6F70]"
              />
              Full Day Unavailability / Change
            </label>
          </div>

          <label className="mt-3 block text-xs font-semibold text-[#14243A]">
            Reason
            <textarea
              rows={2}
              value={reason}
              onChange={(e) => setReason(e.target.value)}
              placeholder="Explain why unavailability or schedule adjustment is needed..."
              minLength={5}
              maxLength={500}
              required
              className="mt-1 w-full rounded-lg border border-[#D4DCE6] bg-white px-3 py-2 text-xs font-normal text-[#14243A]"
            />
          </label>

          <div className="mt-4 flex justify-end gap-2">
            <button
              type="button"
              onClick={() => {
                setFormMode("closed");
                setValidationError(null);
              }}
              className="rounded-lg border border-[#D4DCE6] bg-white px-3.5 py-2 text-xs font-semibold text-[#475569] hover:bg-slate-50"
            >
              Cancel
            </button>
            <button
              type="submit"
              disabled={createMutation.isPending}
              className={`rounded-lg px-4 py-2 text-xs font-semibold text-white transition disabled:opacity-60 ${
                requestType === "EmergencyUnavailability"
                  ? "bg-rose-700 hover:bg-rose-800"
                  : "bg-[#0B6F70] hover:bg-[#095A5B]"
              }`}
            >
              {createMutation.isPending
                ? "Submitting..."
                : requestType === "EmergencyUnavailability"
                  ? "Submit Emergency Report"
                  : "Submit Request"}
            </button>
          </div>
        </form>
      )}

      {/* Status Filter Tabs */}
      <div
        role="tablist"
        aria-label="Availability request status filter"
        className="mt-5 flex flex-wrap gap-1.5"
      >
        {(
          [
            { id: "all", label: `All (${items.length})` },
            { id: "Pending", label: `Pending (${summary?.pending_count ?? 0})` },
            {
              id: "EmergencyReported",
              label: `Emergency (${summary?.emergency_reported_count ?? 0})`,
            },
            { id: "Approved", label: `Approved (${summary?.approved_count ?? 0})` },
            { id: "Rejected", label: `Rejected (${summary?.rejected_count ?? 0})` },
            { id: "Resolved", label: `Resolved (${summary?.resolved_count ?? 0})` },
            { id: "Withdrawn", label: `Withdrawn (${summary?.withdrawn_count ?? 0})` },
          ] as const
        ).map((tab) => (
          <button
            key={tab.id}
            type="button"
            role="tab"
            aria-selected={statusFilter === tab.id}
            onClick={() => setStatusFilter(tab.id)}
            className={`rounded-lg px-3 py-1.5 text-xs font-semibold transition ${
              statusFilter === tab.id
                ? "bg-[#14243A] text-white"
                : "border border-[#E5EAF0] bg-white text-[#475569] hover:bg-slate-50"
            }`}
          >
            {tab.label}
          </button>
        ))}
      </div>

      {requestsQuery.isPending && (
        <p className="mt-4 text-xs text-[#66758A]">Loading availability request history...</p>
      )}

      {requestsQuery.isError && (
        <StatePanel
          variant="error"
          title="Unable to load availability requests"
          description={extractErrorMessage(
            requestsQuery.error,
            "Could not load availability request history.",
          )}
          action={
            <button
              type="button"
              onClick={() => void requestsQuery.refetch()}
              className="rounded-lg bg-[#14243A] px-3 py-1.5 text-xs font-semibold text-white"
            >
              Retry
            </button>
          }
          className="mt-4"
        />
      )}

      {!requestsQuery.isPending && !requestsQuery.isError && visibleItems.length === 0 && (
        <StatePanel
          variant="empty"
          title="No availability requests found"
          description={
            statusFilter === "all"
              ? "You have not submitted any planned unavailability, emergency unavailability, or temporary schedule requests yet."
              : `No requests currently in '${statusFilter}' status.`
          }
          className="mt-4"
        />
      )}

      {visibleItems.length > 0 && (
        <ul className="mt-4 space-y-3">
          {visibleItems.map((req) => (
            <li
              key={req.request_id}
              className="rounded-xl border border-[#E5EAF0] bg-[#F5F7F9] p-4 text-xs"
            >
              <div className="flex flex-wrap items-start justify-between gap-3">
                <div>
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="font-bold text-[#14243A]">
                      {getRequestTypeLabel(req.request_type)}
                    </span>
                    <StatusBadge tone={getRequestStatusTone(req.request_status)}>
                      {req.request_status}
                    </StatusBadge>
                    {req.blocked_slots_count > 0 && (
                      <span className="rounded bg-amber-100 px-2 py-0.5 text-[11px] font-semibold text-amber-900">
                        {req.blocked_slots_count} slot(s) blocked
                      </span>
                    )}
                    {req.affected_booked_appointments_count > 0 && (
                      <span className="rounded bg-rose-100 px-2 py-0.5 text-[11px] font-semibold text-rose-900">
                        {req.affected_booked_appointments_count} booked appointment(s) impacted
                      </span>
                    )}
                  </div>
                  <p className="mt-1 font-medium text-[#14243A]">
                    {formatReadableDate(req.request_date)} &middot;{" "}
                    {req.is_full_day
                      ? "Full Day"
                      : `${formatTimeShort(req.start_at.slice(11, 19))} – ${formatTimeShort(
                          req.end_at.slice(11, 19),
                        )}`}
                  </p>
                  <p className="mt-1 text-[#475569]">{req.reason}</p>
                </div>

                {req.request_status === "Pending" && (
                  <button
                    type="button"
                    disabled={withdrawMutation.isPending}
                    onClick={() => withdrawMutation.mutate(req.request_id)}
                    className="rounded-lg border border-[#D4DCE6] bg-white px-3 py-1.5 text-xs font-semibold text-[#14243A] transition hover:bg-slate-50 disabled:opacity-60"
                  >
                    Withdraw Request
                  </button>
                )}
              </div>

              {req.affected_appointments.length > 0 && (
                <div className="mt-3 rounded-lg border border-rose-200 bg-white p-3">
                  <p className="font-semibold text-rose-900">
                    Booked Appointments Requiring Administrator Follow-Up
                  </p>
                  <ul className="mt-1.5 space-y-1 text-[11px] text-[#475569]">
                    {req.affected_appointments.map((appt) => (
                      <li key={appt.appointment_id}>
                        Appointment #{appt.appointment_id} &middot; {appt.slot_date}{" "}
                        {formatTimeShort(appt.start_time)} – {formatTimeShort(appt.end_time)}{" "}
                        &middot; {appt.appointment_mode} ({appt.appointment_status})
                      </li>
                    ))}
                  </ul>
                </div>
              )}

              {(req.admin_comment || req.reviewed_by_name) && (
                <div className="mt-3 rounded-lg border border-[#D4DCE6] bg-white px-3 py-2 text-[11px] text-[#475569]">
                  <span className="font-semibold text-[#14243A]">Administrator Review: </span>
                  {req.admin_comment ?? "Reviewed"}
                  {req.reviewed_by_name ? ` · By ${req.reviewed_by_name}` : ""}
                </div>
              )}
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
