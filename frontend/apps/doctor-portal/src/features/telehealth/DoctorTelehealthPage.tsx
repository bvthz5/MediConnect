import type {
  DoctorTelehealthSessionItem,
  TelehealthSessionStatus,
} from "@mediconnect/shared-types";
import {
  StatePanel,
  StatusBadge,
  TelehealthVideoRoom,
  useTenantContext,
  type BadgeTone,
} from "@mediconnect/ui";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useRef, useState } from "react";
import { useNavigate } from "react-router-dom";
import { doctorApiClient, getEffectiveDoctorAccessToken } from "../../lib/api";

function sessionStatusTone(status: TelehealthSessionStatus | null): BadgeTone {
  switch (status) {
    case "Started":
      return "success";
    case "Scheduled":
      return "info";
    case "Completed":
      return "neutral";
    case "Failed":
      return "danger";
    default:
      return "warning";
  }
}

export function DoctorTelehealthPage() {
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const { selectedHospitalId } = useTenantContext();

  const [statusFilter, setStatusFilter] = useState<string>("All");
  const [selectedApptId, setSelectedApptId] = useState<number | null>(null);
  const [actionMessage, setActionMessage] = useState<string | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);

  // Local media preview & device selection (real browser MediaDevices API, never fabricated video)
  const videoRef = useRef<HTMLVideoElement | null>(null);
  const streamRef = useRef<MediaStream | null>(null);
  const [mediaActive, setMediaActive] = useState(false);
  const [cameraEnabled, setCameraEnabled] = useState(true);
  const [micEnabled, setMicEnabled] = useState(true);
  const [mediaError, setMediaError] = useState<string | null>(null);
  const [videoDevices, setVideoDevices] = useState<MediaDeviceInfo[]>([]);
  const [audioDevices, setAudioDevices] = useState<MediaDeviceInfo[]>([]);
  const [selectedVideoId, setSelectedVideoId] = useState<string>("");
  const [selectedAudioId, setSelectedAudioId] = useState<string>("");
  const [inCallAppointmentId, setInCallAppointmentId] = useState<number | null>(null);

  const sessionsQuery = useQuery({
    queryKey: ["doctor-telehealth-sessions", selectedHospitalId, statusFilter],
    queryFn: () =>
      doctorApiClient.listDoctorTelehealthSessions(
        statusFilter === "All" ? undefined : { session_status: statusFilter },
      ),
    enabled: selectedHospitalId !== null,
    retry: false,
  });

  const stopLocalMedia = () => {
    if (streamRef.current) {
      for (const track of streamRef.current.getTracks()) {
        track.stop();
      }
      streamRef.current = null;
    }
    if (videoRef.current) {
      videoRef.current.srcObject = null;
    }
    setMediaActive(false);
  };

  useEffect(() => {
    return () => {
      stopLocalMedia();
    };
  }, []);

  const startDeviceCheck = async () => {
    setMediaError(null);
    if (!navigator.mediaDevices || typeof navigator.mediaDevices.getUserMedia !== "function") {
      setMediaError("Browser camera/microphone API is unavailable in this environment.");
      return;
    }
    try {
      stopLocalMedia();
      const stream = await navigator.mediaDevices.getUserMedia({
        video: selectedVideoId ? { deviceId: { exact: selectedVideoId } } : true,
        audio: selectedAudioId ? { deviceId: { exact: selectedAudioId } } : true,
      });
      streamRef.current = stream;
      if (videoRef.current) {
        videoRef.current.srcObject = stream;
      }
      setMediaActive(true);
      setCameraEnabled(true);
      setMicEnabled(true);
      if (typeof navigator.mediaDevices.enumerateDevices === "function") {
        const devices = await navigator.mediaDevices.enumerateDevices();
        setVideoDevices(devices.filter((d) => d.kind === "videoinput"));
        setAudioDevices(devices.filter((d) => d.kind === "audioinput"));
      }
    } catch (err) {
      setMediaError(
        err instanceof Error
          ? `Unable to access camera/microphone: ${err.message}`
          : "Camera or microphone permission was denied.",
      );
    }
  };

  const toggleCamera = () => {
    if (!streamRef.current) return;
    const next = !cameraEnabled;
    for (const track of streamRef.current.getVideoTracks()) {
      track.enabled = next;
    }
    setCameraEnabled(next);
  };

  const toggleMic = () => {
    if (!streamRef.current) return;
    const next = !micEnabled;
    for (const track of streamRef.current.getAudioTracks()) {
      track.enabled = next;
    }
    setMicEnabled(next);
  };

  const createSessionMutation = useMutation({
    mutationFn: (appointmentId: number) =>
      doctorApiClient.createDoctorTelehealthSession(appointmentId),
    onSuccess: async (session) => {
      setActionError(null);
      setActionMessage(`Telehealth session initialized (${session.provider_session_ref}).`);
      setSelectedApptId(session.appointment_id);
      await queryClient.invalidateQueries({
        queryKey: ["doctor-telehealth-sessions", selectedHospitalId],
      });
    },
    onError: (err) => {
      setActionMessage(null);
      setActionError(err instanceof Error ? err.message : "Unable to initialize telehealth session.");
    },
  });

  const updateStatusMutation = useMutation({
    mutationFn: ({
      sessionId,
      sessionStatus,
    }: {
      sessionId: number;
      sessionStatus: "Started" | "Completed" | "Failed";
    }) => doctorApiClient.updateDoctorTelehealthSessionStatus(sessionId, sessionStatus),
    onSuccess: async (session) => {
      setActionError(null);
      setActionMessage(`Session marked as ${session.session_status}.`);
      if (session.session_status === "Completed" || session.session_status === "Failed") {
        stopLocalMedia();
      }
      await queryClient.invalidateQueries({
        queryKey: ["doctor-telehealth-sessions", selectedHospitalId],
      });
    },
    onError: (err) => {
      setActionMessage(null);
      setActionError(err instanceof Error ? err.message : "Unable to update session status.");
    },
  });

  const joinTokenMutation = useMutation({
    mutationFn: (sessionId: number) => doctorApiClient.getDoctorTelehealthJoinToken(sessionId),
    onSuccess: (tokenRes) => {
      setActionError(null);
      setActionMessage(
        `Short-lived ACS VoIP token issued for room ${tokenRes.provider_session_ref} (expires ${new Date(tokenRes.expires_on).toLocaleTimeString()}).`,
      );
    },
    onError: (err) => {
      setActionMessage(null);
      setActionError(
        err instanceof Error
          ? err.message
          : "Azure Communication Services is not configured for live video tokens.",
      );
    },
  });

  const callPatientAndJoin = async (session: DoctorTelehealthSessionItem) => {
    setActionError(null);
    stopLocalMedia();
    try {
      let current = session;
      if (!current.telehealth_session_id) {
        current = await createSessionMutation.mutateAsync(current.appointment_id);
      }
      if (current.telehealth_session_id && current.session_status === "Scheduled") {
        current = await updateStatusMutation.mutateAsync({
          sessionId: current.telehealth_session_id,
          sessionStatus: "Started",
        });
      }
      setInCallAppointmentId(current.appointment_id);
      setActionMessage(
        `Calling ${current.patient_name} — in-app video room is live (${current.provider_session_ref ?? ""}).`,
      );
    } catch (err) {
      setActionError(
        err instanceof Error ? err.message : "Unable to start video call with patient.",
      );
    }
  };

  const items = sessionsQuery.data?.items ?? [];
  const selectedSession: DoctorTelehealthSessionItem | null =
    items.find((item) => item.appointment_id === selectedApptId) ?? items[0] ?? null;

  return (
    <div className="space-y-6">
      <section className="rounded-xl border border-[#E5EAF0] bg-white p-5 shadow-xs">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h1 className="text-lg font-bold text-[#14243A]">Telehealth Video Sessions</h1>
            <p className="mt-0.5 text-xs text-[#66758A]">
              Manage eligible Online appointments, verify local camera/microphone devices, and link
              sessions directly to clinical consultations. Recording is disabled by default.
            </p>
          </div>
          {sessionsQuery.data && (
            <StatusBadge tone={sessionsQuery.data.acs_configured ? "success" : "warning"}>
              {sessionsQuery.data.acs_configured
                ? "ACS Video Configured"
                : "ACS Video Not Provisioned"}
            </StatusBadge>
          )}
        </div>

        {sessionsQuery.data && !sessionsQuery.data.acs_configured && (
          <div
            role="status"
            className="mt-4 rounded-lg border border-amber-200 bg-amber-50 px-4 py-3 text-xs text-amber-900"
          >
            {sessionsQuery.data.acs_status_message}
          </div>
        )}

        <div className="mt-4 flex flex-wrap gap-2 border-t border-[#E5EAF0] pt-4">
          {(["All", "Scheduled", "Started", "Completed", "Failed"] as const).map((st) => (
            <button
              key={st}
              type="button"
              onClick={() => setStatusFilter(st)}
              className={`rounded-lg px-3 py-1.5 text-xs font-semibold transition-colors ${
                statusFilter === st
                  ? "bg-[#0B6F70] text-white"
                  : "border border-[#E5EAF0] bg-[#F8FAFC] text-[#475569] hover:text-[#14243A]"
              }`}
            >
              {st}
            </button>
          ))}
        </div>
      </section>

      {actionMessage && (
        <StatePanel variant="success" title="Telehealth Updated" description={actionMessage} />
      )}
      {actionError && (
        <StatePanel variant="error" title="Telehealth Action Notice" description={actionError} />
      )}

      {sessionsQuery.isPending ? (
        <StatePanel
          variant="loading"
          title="Loading Telehealth Sessions"
          description="Fetching your hospital-scoped Online appointments..."
        />
      ) : sessionsQuery.isError ? (
        <StatePanel
          variant="error"
          title="Unable to Load Telehealth Sessions"
          description="Could not retrieve your Online appointments."
          action={
            <button
              type="button"
              onClick={() => void sessionsQuery.refetch()}
              className="rounded-lg bg-[#0B6F70] px-3.5 py-2 text-xs font-semibold text-white"
            >
              Retry
            </button>
          }
        />
      ) : items.length === 0 ? (
        <StatePanel
          variant="empty"
          title="No Online Appointments"
          description="You have no Online appointments matching this filter in the active hospital."
        />
      ) : (
        <div className="grid gap-6 lg:grid-cols-12">
          <section className="lg:col-span-5 rounded-xl border border-[#E5EAF0] bg-white p-4 shadow-xs space-y-2.5">
            <h2 className="text-sm font-semibold text-[#14243A]">
              Eligible Online Appointments ({items.length})
            </h2>
            <ul className="space-y-2">
              {items.map((item) => {
                const isSelected = selectedSession?.appointment_id === item.appointment_id;
                return (
                  <li key={item.appointment_id}>
                    <button
                      type="button"
                      onClick={() => setSelectedApptId(item.appointment_id)}
                      className={`w-full rounded-xl border p-3.5 text-left transition-colors ${
                        isSelected
                          ? "border-[#0B6F70] bg-[#EAF7F5]/60"
                          : "border-[#E5EAF0] bg-[#F8FAFC] hover:bg-white"
                      }`}
                    >
                      <div className="flex items-center justify-between gap-2">
                        <span className="text-sm font-semibold text-[#14243A]">
                          {item.patient_name}
                        </span>
                        <StatusBadge tone={sessionStatusTone(item.session_status)}>
                          {item.session_status ?? "Not Initialized"}
                        </StatusBadge>
                      </div>
                      <p className="mt-1 text-xs text-[#475569]">
                        {item.slot_date} · {item.start_time.slice(0, 5)} –{" "}
                        {item.end_time.slice(0, 5)}
                      </p>
                      {item.medical_record_number && (
                        <p className="mt-0.5 text-[11px] text-[#66758A]">
                          MRN: {item.medical_record_number}
                        </p>
                      )}
                    </button>
                  </li>
                );
              })}
            </ul>
          </section>

          {selectedSession && (
            <section className="lg:col-span-7 rounded-xl border border-[#E5EAF0] bg-white p-6 shadow-xs space-y-5">
              <div className="flex flex-wrap items-start justify-between gap-3 border-b border-[#E5EAF0] pb-4">
                <div>
                  <h2 className="text-base font-bold text-[#14243A]">
                    {selectedSession.patient_name}
                  </h2>
                  <p className="text-xs text-[#66758A]">
                    Appointment #{selectedSession.appointment_id} · {selectedSession.slot_date} ·{" "}
                    {selectedSession.start_time.slice(0, 5)} –{" "}
                    {selectedSession.end_time.slice(0, 5)}
                  </p>
                  {selectedSession.provider_session_ref && (
                    <p className="mt-1 font-mono text-[11px] text-[#475569]">
                      Room Ref: {selectedSession.provider_session_ref}
                    </p>
                  )}
                </div>
                <StatusBadge tone={sessionStatusTone(selectedSession.session_status)}>
                  {selectedSession.session_status ?? "Not Initialized"}
                </StatusBadge>
              </div>

              {/* Session Lifecycle Controls */}
              <div className="flex flex-wrap gap-2.5">
                {selectedSession.appointment_status === "Booked" &&
                  selectedSession.session_status !== "Completed" &&
                  selectedSession.session_status !== "Failed" && (
                    <button
                      type="button"
                      disabled={createSessionMutation.isPending || updateStatusMutation.isPending}
                      onClick={() => void callPatientAndJoin(selectedSession)}
                      className="rounded-lg bg-[#087F75] px-4 py-2 text-xs font-semibold text-white shadow-xs hover:bg-[#066B63] disabled:opacity-60"
                    >
                      Call Patient &amp; Join Video
                    </button>
                  )}
                {!selectedSession.telehealth_session_id ? (
                  <button
                    type="button"
                    disabled={createSessionMutation.isPending}
                    onClick={() => createSessionMutation.mutate(selectedSession.appointment_id)}
                    className="rounded-lg bg-[#0B6F70] px-4 py-2 text-xs font-semibold text-white hover:bg-[#075557] disabled:opacity-60"
                  >
                    {createSessionMutation.isPending
                      ? "Initializing..."
                      : "Initialize Telehealth Session"}
                  </button>
                ) : (
                  <>
                    {selectedSession.session_status === "Scheduled" && (
                      <button
                        type="button"
                        disabled={updateStatusMutation.isPending}
                        onClick={() =>
                          updateStatusMutation.mutate({
                            sessionId: selectedSession.telehealth_session_id!,
                            sessionStatus: "Started",
                          })
                        }
                        className="rounded-lg bg-[#0B6F70] px-4 py-2 text-xs font-semibold text-white hover:bg-[#075557] disabled:opacity-60"
                      >
                        Start Session
                      </button>
                    )}
                    {(selectedSession.session_status === "Scheduled" ||
                      selectedSession.session_status === "Started") && (
                      <button
                        type="button"
                        disabled={joinTokenMutation.isPending}
                        onClick={() =>
                          joinTokenMutation.mutate(selectedSession.telehealth_session_id!)
                        }
                        className="rounded-lg border border-[#0B6F70] bg-white px-4 py-2 text-xs font-semibold text-[#0B6F70] hover:bg-[#EAF7F5] disabled:opacity-60"
                      >
                        {joinTokenMutation.isPending
                          ? "Requesting ACS Token..."
                          : "Request ACS Join Token"}
                      </button>
                    )}
                    {selectedSession.appointment_status === "Booked" && (
                      <button
                        type="button"
                        onClick={() => {
                          stopLocalMedia();
                          setInCallAppointmentId(selectedSession.appointment_id);
                        }}
                        className="rounded-lg bg-[#087F75] px-4 py-2 text-xs font-semibold text-white hover:bg-[#066B63]"
                      >
                        Join In-App Video Call
                      </button>
                    )}
                    {selectedSession.session_status === "Started" && (
                      <button
                        type="button"
                        disabled={updateStatusMutation.isPending}
                        onClick={() =>
                          updateStatusMutation.mutate({
                            sessionId: selectedSession.telehealth_session_id!,
                            sessionStatus: "Completed",
                          })
                        }
                        className="rounded-lg border border-rose-300 bg-rose-50 px-4 py-2 text-xs font-semibold text-rose-800 hover:bg-rose-100 disabled:opacity-60"
                      >
                        End Session
                      </button>
                    )}
                  </>
                )}

                <button
                  type="button"
                  onClick={() => navigate("/consultations")}
                  className="rounded-lg border border-[#CBD5E1] bg-white px-4 py-2 text-xs font-semibold text-[#14243A] hover:bg-slate-50"
                >
                  {selectedSession.consultation_id
                    ? `Open Consultation #${selectedSession.consultation_id}`
                    : "Open Consultations"}
                </button>
              </div>

              {inCallAppointmentId === selectedSession.appointment_id && (
                <TelehealthVideoRoom
                  appointmentId={selectedSession.appointment_id}
                  roomRef={
                    selectedSession.provider_session_ref ||
                    `mc-appt-${selectedSession.appointment_id}`
                  }
                  selfRole="doctor"
                  peerLabel={selectedSession.patient_name}
                  apiBaseUrl={import.meta.env.VITE_API_BASE_URL || "http://127.0.0.1:8000"}
                  getAccessToken={getEffectiveDoctorAccessToken}
                  onLeave={() => setInCallAppointmentId(null)}
                />
              )}

              {/* Pre-Call Device & Media Controls */}
              <div className="rounded-xl border border-[#E5EAF0] bg-[#F8FAFC] p-4 space-y-3">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div>
                    <h3 className="text-xs font-semibold text-[#14243A]">
                      Pre-Call Camera &amp; Microphone Check
                    </h3>
                    <p className="text-[11px] text-[#66758A]">
                      Verify local hardware permissions before joining. Session recording is off.
                    </p>
                  </div>
                  {!mediaActive ? (
                    <button
                      type="button"
                      onClick={() => void startDeviceCheck()}
                      className="rounded-lg border border-[#CBD5E1] bg-white px-3 py-1.5 text-xs font-semibold text-[#14243A] hover:bg-slate-50"
                    >
                      Test Camera &amp; Mic
                    </button>
                  ) : (
                    <div className="flex flex-wrap gap-2">
                      <button
                        type="button"
                        onClick={toggleCamera}
                        className="rounded-lg border border-[#CBD5E1] bg-white px-3 py-1.5 text-xs font-semibold text-[#14243A]"
                      >
                        {cameraEnabled ? "Disable Camera" : "Enable Camera"}
                      </button>
                      <button
                        type="button"
                        onClick={toggleMic}
                        className="rounded-lg border border-[#CBD5E1] bg-white px-3 py-1.5 text-xs font-semibold text-[#14243A]"
                      >
                        {micEnabled ? "Mute Mic" : "Unmute Mic"}
                      </button>
                      <button
                        type="button"
                        onClick={stopLocalMedia}
                        className="rounded-lg border border-rose-200 bg-rose-50 px-3 py-1.5 text-xs font-semibold text-rose-700"
                      >
                        Stop Preview
                      </button>
                    </div>
                  )}
                </div>

                {mediaError && (
                  <p role="alert" className="text-xs font-medium text-rose-700">
                    {mediaError}
                  </p>
                )}

                {mediaActive && (
                  <div className="space-y-3">
                    <video
                      ref={videoRef}
                      autoPlay
                      muted
                      playsInline
                      className="h-48 w-full rounded-lg bg-slate-900 object-cover"
                    />
                    <div className="grid gap-2 sm:grid-cols-2 text-xs">
                      {videoDevices.length > 0 && (
                        <label className="block">
                          <span className="font-medium text-[#475569]">Camera</span>
                          <select
                            value={selectedVideoId}
                            onChange={(e) => setSelectedVideoId(e.target.value)}
                            className="mt-1 w-full rounded-lg border border-[#CBD5E1] bg-white px-2.5 py-1.5"
                          >
                            {videoDevices.map((d) => (
                              <option key={d.deviceId} value={d.deviceId}>
                                {d.label || "Camera"}
                              </option>
                            ))}
                          </select>
                        </label>
                      )}
                      {audioDevices.length > 0 && (
                        <label className="block">
                          <span className="font-medium text-[#475569]">Microphone</span>
                          <select
                            value={selectedAudioId}
                            onChange={(e) => setSelectedAudioId(e.target.value)}
                            className="mt-1 w-full rounded-lg border border-[#CBD5E1] bg-white px-2.5 py-1.5"
                          >
                            {audioDevices.map((d) => (
                              <option key={d.deviceId} value={d.deviceId}>
                                {d.label || "Microphone"}
                              </option>
                            ))}
                          </select>
                        </label>
                      )}
                    </div>
                  </div>
                )}
              </div>
            </section>
          )}
        </div>
      )}
    </div>
  );
}
