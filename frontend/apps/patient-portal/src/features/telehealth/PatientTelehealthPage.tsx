import { ApiRequestError } from "@mediconnect/api-client";
import type { PatientTelehealthSessionResponse } from "@mediconnect/shared-types";
import { TelehealthVideoRoom } from "@mediconnect/ui";
import { useQuery } from "@tanstack/react-query";
import { useEffect, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { AnimatedPage, SkeletonLoader } from "../../components/Motion";
import { VideoIcon } from "../../components/ui/Icons";
import { Alert, Button, EmptyState, ErrorState, PageHeader } from "../../components/ui/Primitives";
import { getEffectivePatientAccessToken, patientApiClient } from "../../lib/api";

function formatDateTime(iso: string): string {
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

function SessionStatusPill({ status }: { status: string }) {
  const style =
    status === "Started"
      ? "bg-emerald-100 text-emerald-800"
      : status === "Scheduled"
        ? "bg-[#EAF7F5] text-[#087F75]"
        : status === "Completed"
          ? "bg-slate-100 text-slate-700"
          : "bg-rose-50 text-[#C43C45]";
  const label =
    status === "Started"
      ? "Doctor is Calling / Live"
      : status === "Scheduled"
        ? "Ready to Join"
        : status;
  return (
    <span className={`inline-flex rounded-full px-2.5 py-0.5 text-xs font-semibold ${style}`}>
      {label}
    </span>
  );
}

export function PatientTelehealthPage() {
  const [searchParams, setSearchParams] = useSearchParams();
  const [activeRoom, setActiveRoom] = useState<PatientTelehealthSessionResponse | null>(null);
  const [joinError, setJoinError] = useState<string | null>(null);
  const [joiningId, setJoiningId] = useState<number | null>(null);

  const sessionsQuery = useQuery({
    queryKey: ["patient-telehealth-sessions"],
    queryFn: () => patientApiClient.listPatientTelehealthSessions(),
    refetchInterval: 8000,
    retry: false,
  });

  const autoJoinApptId = searchParams.get("appointment_id");
  const shouldAutoJoin = searchParams.get("auto_join") === "1";

  const handleJoin = async (appointmentId: number) => {
    setJoinError(null);
    setJoiningId(appointmentId);
    try {
      const room = await patientApiClient.getPatientAppointmentTelehealthSession(appointmentId);
      setActiveRoom(room);
    } catch (err) {
      setJoinError(
        err instanceof Error ? err.message : "Unable to connect to this telehealth video room.",
      );
    } finally {
      setJoiningId(null);
    }
  };

  useEffect(() => {
    if (shouldAutoJoin && autoJoinApptId && /^\d+$/.test(autoJoinApptId)) {
      const idNum = Number(autoJoinApptId);
      setSearchParams(new URLSearchParams(), { replace: true });
      void handleJoin(idNum);
    }
  }, [shouldAutoJoin, autoJoinApptId, setSearchParams]);

  const items = sessionsQuery.data?.items ?? [];
  const incomingCall = sessionsQuery.data?.active_incoming_call ?? null;

  return (
    <AnimatedPage className="space-y-6">
      <PageHeader
        eyebrow="Video Visits"
        title="Telehealth Video Consultations"
        description="Join live video calls with your doctors directly inside MediConnect — no extra app or download required."
        action={
          <Link
            to="/doctors?online_only=true"
            className="inline-flex min-h-[42px] items-center justify-center rounded-xl bg-[#087F75] px-4 py-2 text-sm font-semibold text-white hover:bg-[#066B63]"
          >
            Book Online Doctor
          </Link>
        }
      />

      {joinError && <Alert tone="error">{joinError}</Alert>}

      {incomingCall && !activeRoom && (
        <section
          role="alert"
          className="flex flex-col justify-between gap-4 rounded-2xl border-2 border-[#087F75] bg-[#EAF7F5] p-5 shadow-sm sm:flex-row sm:items-center"
        >
          <div className="space-y-1">
            <p className="text-xs font-bold uppercase tracking-wider text-[#087F75]">
              Incoming Video Call
            </p>
            <h2 className="text-lg font-bold text-[#12304A]">
              {incomingCall.doctor_name} is calling you now
            </h2>
            <p className="text-sm text-[#526575]">
              {incomingCall.hospital_name} &middot; {formatDateTime(incomingCall.start_at)}
            </p>
          </div>
          <Button
            loading={joiningId === incomingCall.appointment_id}
            onClick={() => void handleJoin(incomingCall.appointment_id)}
            className="shrink-0"
          >
            Answer &amp; Join Video Call
          </Button>
        </section>
      )}

      {activeRoom && (
        <TelehealthVideoRoom
          appointmentId={activeRoom.appointment_id}
          roomRef={activeRoom.provider_session_ref}
          selfRole="patient"
          peerLabel={activeRoom.doctor_name}
          apiBaseUrl={import.meta.env.VITE_API_BASE_URL || "http://127.0.0.1:8000"}
          getAccessToken={getEffectivePatientAccessToken}
          onLeave={() => setActiveRoom(null)}
        />
      )}

      {sessionsQuery.isPending ? (
        <div className="space-y-3" aria-busy="true" aria-label="Loading telehealth visits">
          <SkeletonLoader className="h-28 w-full" />
          <SkeletonLoader className="h-28 w-full" />
        </div>
      ) : sessionsQuery.isError ? (
        <ErrorState
          title="Unable to load telehealth visits"
          description={
            sessionsQuery.error instanceof ApiRequestError
              ? sessionsQuery.error.message
              : sessionsQuery.error instanceof Error
                ? sessionsQuery.error.message
                : "Please try again."
          }
          onRetry={() => void sessionsQuery.refetch()}
        />
      ) : items.length === 0 ? (
        <EmptyState
          title="No online telehealth visits yet"
          description="Book an appointment with Online Telehealth enabled to consult with your doctor via live video."
          action={
            <Link
              to="/doctors?online_only=true"
              className="inline-flex min-h-[42px] items-center justify-center rounded-xl bg-[#087F75] px-4 py-2 text-sm font-semibold text-white hover:bg-[#066B63]"
            >
              Find Telehealth Doctors
            </Link>
          }
        />
      ) : (
        <div className="space-y-3">
          {items.map((session) => (
            <article
              key={session.appointment_id}
              className="flex flex-col justify-between gap-4 rounded-2xl border border-[#E2E8EB] bg-white p-5 shadow-2xs sm:flex-row sm:items-center"
            >
              <div className="space-y-1.5">
                <div className="flex flex-wrap items-center gap-2">
                  <VideoIcon className="h-4 w-4 text-[#087F75]" />
                  <h2 className="text-base font-bold text-[#12304A]">{session.doctor_name}</h2>
                  <SessionStatusPill status={session.session_status} />
                </div>
                <p className="text-sm text-[#526575]">{session.hospital_name}</p>
                <p className="text-xs font-medium text-[#12304A]">
                  {formatDateTime(session.start_at)} &middot; Room: {session.provider_session_ref}
                </p>
              </div>

              {session.session_status !== "Completed" && session.session_status !== "Failed" && (
                <Button
                  loading={joiningId === session.appointment_id}
                  onClick={() => void handleJoin(session.appointment_id)}
                  className="min-h-[42px] shrink-0 px-4 py-2 text-sm"
                >
                  {session.session_status === "Started" ? "Answer & Join Call" : "Join Video Call"}
                </Button>
              )}
            </article>
          ))}
        </div>
      )}
    </AnimatedPage>
  );
}
