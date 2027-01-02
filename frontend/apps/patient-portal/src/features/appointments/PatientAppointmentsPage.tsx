import { ApiRequestError } from "@mediconnect/api-client";
import type {
  PatientAppointmentItem,
  PatientTelehealthSessionResponse,
} from "@mediconnect/shared-types";
import { TelehealthVideoRoom } from "@mediconnect/ui";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { AnimatedPage, SkeletonLoader } from "../../components/Motion";
import { CalendarIcon } from "../../components/ui/Icons";
import { Alert, Button, EmptyState, ErrorState, PageHeader } from "../../components/ui/Primitives";
import { getEffectivePatientAccessToken, patientApiClient } from "../../lib/api";

function formatSlotTime(iso: string): string {
  const dt = new Date(iso);
  if (Number.isNaN(dt.getTime())) return iso;
  return dt.toLocaleString(undefined, {
    weekday: "short",
    month: "short",
    day: "numeric",
    hour: "numeric",
    minute: "2-digit",
  });
}

function StatusBadge({ status }: { status: string }) {
  const styles =
    status === "Booked"
      ? "bg-[#EAF7F5] text-[#087F75]"
      : status === "Completed"
        ? "bg-emerald-50 text-emerald-800"
        : status === "Cancelled"
          ? "bg-rose-50 text-[#C43C45]"
          : "bg-[#F5F8FA] text-[#526575]";

  return (
    <span className={`inline-flex rounded-full px-2.5 py-0.5 text-xs font-semibold ${styles}`}>
      {status}
    </span>
  );
}

export function PatientAppointmentsPage() {
  const [searchParams, setSearchParams] = useSearchParams();
  const queryClient = useQueryClient();

  const doctorIdParam = searchParams.get("doctor_id") ?? "";
  const hospitalIdParam = searchParams.get("hospital_id") ?? "";
  const hasBookingTarget = /^\d+$/.test(doctorIdParam) && /^\d+$/.test(hospitalIdParam);
  const bookingDoctorId = hasBookingTarget ? Number(doctorIdParam) : 0;
  const bookingHospitalId = hasBookingTarget ? Number(hospitalIdParam) : 0;

  const [timeframe, setTimeframe] = useState<"upcoming" | "past" | "all">("upcoming");
  const [page, setPage] = useState(1);
  const [selectedSlotId, setSelectedSlotId] = useState<number | null>(null);
  const [appointmentMode, setAppointmentMode] = useState<"InPerson" | "Online">("InPerson");
  const [bookingSuccess, setBookingSuccess] = useState<string | null>(null);
  const [bookingError, setBookingError] = useState<string | null>(null);
  const [cancellingId, setCancellingId] = useState<number | null>(null);
  const [cancelReason, setCancelReason] = useState("");
  const [actionError, setActionError] = useState<string | null>(null);
  const [activeTelehealthSession, setActiveTelehealthSession] =
    useState<PatientTelehealthSessionResponse | null>(null);
  const [joiningAppointmentId, setJoiningAppointmentId] = useState<number | null>(null);

  const slotsQuery = useQuery({
    queryKey: ["patient-doctor-slots", bookingDoctorId, bookingHospitalId],
    queryFn: ({ signal }) =>
      patientApiClient.getPatientDoctorSlots(bookingDoctorId, bookingHospitalId, {}, { signal }),
    enabled: hasBookingTarget,
    retry: false,
  });

  const appointmentsQuery = useQuery({
    queryKey: ["patient-appointments", timeframe, page],
    queryFn: ({ signal }) =>
      patientApiClient.listMyPatientAppointments({ timeframe, page, page_size: 10 }, { signal }),
    retry: false,
  });

  const bookMutation = useMutation({
    mutationFn: () => {
      if (!selectedSlotId) {
        throw new Error("Please select an available time slot.");
      }
      return patientApiClient.bookMyPatientAppointment({
        hospital_id: bookingHospitalId,
        doctor_id: bookingDoctorId,
        slot_id: selectedSlotId,
        appointment_mode: appointmentMode,
      });
    },
    onSuccess: (appt) => {
      setBookingError(null);
      setBookingSuccess(
        `Appointment confirmed with ${appt.doctor_name} at ${appt.hospital_name} on ${formatSlotTime(appt.start_at)}.`,
      );
      setSelectedSlotId(null);
      setSearchParams(new URLSearchParams());
      void queryClient.invalidateQueries({ queryKey: ["patient-appointments"] });
      void queryClient.invalidateQueries({ queryKey: ["patient-dashboard"] });
      void queryClient.invalidateQueries({ queryKey: ["patient-notifications"] });
    },
    onError: (err) => {
      setBookingError(err instanceof Error ? err.message : "Unable to book appointment.");
    },
  });

  const cancelMutation = useMutation({
    mutationFn: ({ id, reason }: { id: number; reason?: string }) =>
      patientApiClient.cancelMyPatientAppointment(id, { reason: reason || null }),
    onSuccess: () => {
      setActionError(null);
      setCancellingId(null);
      setCancelReason("");
      void queryClient.invalidateQueries({ queryKey: ["patient-appointments"] });
      void queryClient.invalidateQueries({ queryKey: ["patient-dashboard"] });
      void queryClient.invalidateQueries({ queryKey: ["patient-notifications"] });
    },
    onError: (err) => {
      setActionError(err instanceof Error ? err.message : "Unable to cancel appointment.");
    },
  });

  const handleJoinVideoCall = async (appointmentId: number) => {
    setActionError(null);
    setJoiningAppointmentId(appointmentId);
    try {
      const session = await patientApiClient.getPatientAppointmentTelehealthSession(appointmentId);
      setActiveTelehealthSession(session);
    } catch (err) {
      setActionError(
        err instanceof Error ? err.message : "Unable to join telehealth video call.",
      );
    } finally {
      setJoiningAppointmentId(null);
    }
  };

  const items: PatientAppointmentItem[] = appointmentsQuery.data?.items ?? [];
  const meta = appointmentsQuery.data?.meta;

  return (
    <AnimatedPage className="space-y-6">
      <PageHeader
        eyebrow="Visits"
        title="My Appointments"
        description="Book available outpatient slots and manage your upcoming or past hospital visits."
        action={
          <Link
            to="/doctors"
            className="inline-flex min-h-[42px] items-center justify-center rounded-xl bg-[#087F75] px-4 py-2 text-sm font-semibold text-white hover:bg-[#066B63]"
          >
            Find a doctor
          </Link>
        }
      />

      {bookingSuccess && <Alert tone="success">{bookingSuccess}</Alert>}
      {actionError && <Alert tone="error">{actionError}</Alert>}

      {activeTelehealthSession && (
        <TelehealthVideoRoom
          appointmentId={activeTelehealthSession.appointment_id}
          roomRef={activeTelehealthSession.provider_session_ref}
          selfRole="patient"
          peerLabel={activeTelehealthSession.doctor_name}
          apiBaseUrl={import.meta.env.VITE_API_BASE_URL || "http://127.0.0.1:8000"}
          getAccessToken={getEffectivePatientAccessToken}
          onLeave={() => setActiveTelehealthSession(null)}
        />
      )}

      {/* Slot Booking Flow when navigated from a Doctor */}
      {hasBookingTarget && (
        <section className="rounded-2xl border border-[#087F75]/30 bg-white p-6 shadow-2xs">
          <div className="flex flex-wrap items-start justify-between gap-3">
            <div>
              <p className="text-xs font-semibold uppercase tracking-wider text-[#087F75]">
                New Appointment
              </p>
              <h2 className="mt-1 text-lg font-bold text-[#12304A]">
                {slotsQuery.data
                  ? `Book with ${slotsQuery.data.doctor_name} — ${slotsQuery.data.hospital_name}`
                  : "Select an available time slot"}
              </h2>
              {slotsQuery.data && (
                <p className="text-xs text-[#526575]">
                  Hospital timezone: {slotsQuery.data.timezone}
                </p>
              )}
            </div>
            <Button
              variant="ghost"
              onClick={() => setSearchParams(new URLSearchParams())}
              className="min-h-[36px] px-3 py-1 text-xs"
            >
              Close
            </Button>
          </div>

          {bookingError && (
            <Alert tone="error" className="mt-4">
              {bookingError}
            </Alert>
          )}

          {slotsQuery.isPending ? (
            <div className="mt-4 grid gap-2 sm:grid-cols-3">
              <SkeletonLoader className="h-12 w-full" />
              <SkeletonLoader className="h-12 w-full" />
              <SkeletonLoader className="h-12 w-full" />
            </div>
          ) : slotsQuery.isError ? (
            <div className="mt-4">
              <ErrorState
                title="Unable to load available slots"
                description={
                  slotsQuery.error instanceof Error
                    ? slotsQuery.error.message
                    : "Please try again."
                }
                onRetry={() => void slotsQuery.refetch()}
              />
            </div>
          ) : (slotsQuery.data?.items ?? []).length === 0 ? (
            <div className="mt-4">
              <EmptyState
                title="No available slots"
                description="This doctor has no open appointment slots in the next 14 days."
              />
            </div>
          ) : (
            <div className="mt-5 space-y-4">
              <div className="flex flex-wrap gap-3">
                <label className="inline-flex cursor-pointer items-center gap-2 text-sm font-medium text-[#12304A]">
                  <input
                    type="radio"
                    name="appointment-mode"
                    checked={appointmentMode === "InPerson"}
                    onChange={() => setAppointmentMode("InPerson")}
                    className="h-4 w-4 text-[#087F75]"
                  />
                  In-person visit
                </label>
                {slotsQuery.data?.is_online_enabled && (
                  <label className="inline-flex cursor-pointer items-center gap-2 text-sm font-medium text-[#12304A]">
                    <input
                      type="radio"
                      name="appointment-mode"
                      checked={appointmentMode === "Online"}
                      onChange={() => setAppointmentMode("Online")}
                      className="h-4 w-4 text-[#087F75]"
                    />
                    Online telehealth
                  </label>
                )}
              </div>

              <div className="grid gap-2.5 sm:grid-cols-2 lg:grid-cols-3">
                {slotsQuery.data?.items.map((slot) => {
                  const selected = selectedSlotId === slot.slot_id;
                  return (
                    <button
                      key={slot.slot_id}
                      type="button"
                      onClick={() => setSelectedSlotId(slot.slot_id)}
                      className={`min-h-[44px] rounded-xl border px-3.5 py-2.5 text-left text-xs font-medium transition ${
                        selected
                          ? "border-[#087F75] bg-[#EAF7F5] text-[#087F75] ring-2 ring-[#087F75]/20"
                          : "border-[#D4DFE5] bg-white text-[#12304A] hover:bg-[#F5F8FA]"
                      }`}
                    >
                      {formatSlotTime(slot.start_at)}
                    </button>
                  );
                })}
              </div>

              <div className="flex justify-end">
                <Button
                  loading={bookMutation.isPending}
                  disabled={!selectedSlotId}
                  onClick={() => bookMutation.mutate()}
                >
                  Confirm booking
                </Button>
              </div>
            </div>
          )}
        </section>
      )}

      {/* Timeframe Tabs */}
      <div className="flex flex-wrap gap-2" role="tablist" aria-label="Appointment filter">
        {(
          [
            { key: "upcoming", label: "Upcoming" },
            { key: "past", label: "Past & Cancelled" },
            { key: "all", label: "All visits" },
          ] as const
        ).map((tab) => (
          <button
            key={tab.key}
            type="button"
            role="tab"
            aria-selected={timeframe === tab.key}
            onClick={() => {
              setTimeframe(tab.key);
              setPage(1);
            }}
            className={`min-h-[40px] rounded-xl px-4 py-2 text-sm font-semibold transition ${
              timeframe === tab.key
                ? "bg-[#087F75] text-white"
                : "border border-[#E2E8EB] bg-white text-[#526575] hover:text-[#12304A]"
            }`}
          >
            {tab.label}
          </button>
        ))}
      </div>

      {/* Appointments List */}
      {appointmentsQuery.isPending ? (
        <div className="space-y-3" aria-busy="true" aria-label="Loading appointments">
          <SkeletonLoader className="h-24 w-full" />
          <SkeletonLoader className="h-24 w-full" />
        </div>
      ) : appointmentsQuery.isError ? (
        <ErrorState
          title="Unable to load appointments"
          description={
            appointmentsQuery.error instanceof ApiRequestError
              ? appointmentsQuery.error.message
              : appointmentsQuery.error instanceof Error
                ? appointmentsQuery.error.message
                : "Please try again."
          }
          onRetry={() => void appointmentsQuery.refetch()}
        />
      ) : items.length === 0 ? (
        <EmptyState
          title="No appointments found"
          description={
            timeframe === "upcoming"
              ? "You have no upcoming scheduled visits. Find a doctor to book an available slot."
              : "No appointments match this view."
          }
          action={
            <Link
              to="/doctors"
              className="inline-flex min-h-[42px] items-center justify-center rounded-xl bg-[#087F75] px-4 py-2 text-sm font-semibold text-white hover:bg-[#066B63]"
            >
              Browse doctors
            </Link>
          }
        />
      ) : (
        <div className="space-y-3">
          {items.map((appt) => (
            <article
              key={appt.appointment_id}
              className="rounded-2xl border border-[#E2E8EB] bg-white p-5 shadow-2xs"
            >
              <div className="flex flex-col justify-between gap-4 sm:flex-row sm:items-center">
                <div className="space-y-1.5">
                  <div className="flex flex-wrap items-center gap-2">
                    <CalendarIcon className="h-4 w-4 text-[#087F75]" />
                    <span className="text-base font-semibold text-[#12304A]">
                      {appt.doctor_name}
                    </span>
                    <StatusBadge status={appt.appointment_status} />
                    <span className="rounded-full bg-[#F5F8FA] px-2.5 py-0.5 text-xs font-medium text-[#526575]">
                      {appt.appointment_mode === "Online" ? "Online Telehealth" : "In-person"}
                    </span>
                  </div>
                  <p className="text-sm text-[#526575]">{appt.hospital_name}</p>
                  <p className="text-xs font-medium text-[#12304A]">
                    {formatSlotTime(appt.start_at)} ({appt.hospital_timezone})
                  </p>
                </div>

                {appt.appointment_status === "Booked" && (
                  <div className="flex flex-wrap items-center gap-2">
                    {cancellingId === appt.appointment_id ? (
                      <div className="flex flex-wrap items-center gap-2">
                        <input
                          type="text"
                          value={cancelReason}
                          onChange={(e) => setCancelReason(e.target.value)}
                          placeholder="Reason (optional)"
                          aria-label="Cancellation reason"
                          className="min-h-[38px] rounded-lg border border-[#D4DFE5] px-2.5 py-1 text-xs"
                        />
                        <Button
                          variant="danger"
                          loading={cancelMutation.isPending}
                          onClick={() =>
                            cancelMutation.mutate({
                              id: appt.appointment_id,
                              reason: cancelReason,
                            })
                          }
                          className="min-h-[38px] px-3 py-1 text-xs"
                        >
                          Confirm cancel
                        </Button>
                        <Button
                          variant="ghost"
                          onClick={() => {
                            setCancellingId(null);
                            setCancelReason("");
                          }}
                          className="min-h-[38px] px-2.5 py-1 text-xs"
                        >
                          Keep
                        </Button>
                      </div>
                    ) : (
                      <>
                        {appt.appointment_mode === "Online" && (
                          <Button
                            loading={joiningAppointmentId === appt.appointment_id}
                            onClick={() => void handleJoinVideoCall(appt.appointment_id)}
                            className="min-h-[38px] px-3.5 py-1.5 text-xs"
                          >
                            Join Video Call
                          </Button>
                        )}
                        <Button
                          variant="secondary"
                          onClick={() => setCancellingId(appt.appointment_id)}
                          className="min-h-[38px] px-3.5 py-1.5 text-xs"
                        >
                          Cancel visit
                        </Button>
                      </>
                    )}
                  </div>
                )}
              </div>
            </article>
          ))}

          {meta && meta.total_pages > 1 && (
            <div className="flex items-center justify-between pt-2">
              <p className="text-xs text-[#526575]">
                Page {meta.page} of {meta.total_pages}
              </p>
              <div className="flex gap-2">
                <Button
                  variant="secondary"
                  disabled={!meta.has_previous}
                  onClick={() => setPage((p) => Math.max(1, p - 1))}
                  className="min-h-[38px] px-3 py-1.5 text-xs"
                >
                  Previous
                </Button>
                <Button
                  variant="secondary"
                  disabled={!meta.has_next}
                  onClick={() => setPage((p) => p + 1)}
                  className="min-h-[38px] px-3 py-1.5 text-xs"
                >
                  Next
                </Button>
              </div>
            </div>
          )}
        </div>
      )}
    </AnimatedPage>
  );
}
