import type {
  DoctorConsultationDetailResponse,
  DoctorConsultationNoteCreateRequest,
  DoctorConsultationStartRequest,
  EligibleConsultationAppointmentItem,
} from "@mediconnect/shared-types";
import { StatePanel, StatusBadge, useTenantContext, type BadgeTone } from "@mediconnect/ui";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";
import { doctorApiClient } from "../../lib/api";

const PAGE_SIZE = 10;

function formatDate(raw: string | null | undefined): string {
  if (!raw) return "Not recorded";
  const parsed = new Date(raw);
  if (Number.isNaN(parsed.getTime())) return raw;
  return parsed.toLocaleDateString(undefined, {
    year: "numeric",
    month: "short",
    day: "numeric",
  });
}

function formatDateTime(raw: string | null | undefined): string {
  if (!raw) return "Not recorded";
  const parsed = new Date(raw);
  if (Number.isNaN(parsed.getTime())) return raw;
  return parsed.toLocaleString(undefined, {
    year: "numeric",
    month: "short",
    day: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  });
}

function formatTimeShort(raw: string): string {
  const parts = raw.split(":");
  const hh = parts[0] ?? "00";
  const mm = parts[1] ?? "00";
  return `${hh.padStart(2, "0")}:${mm.padStart(2, "0")}`;
}

function getConsultationTone(status: string): BadgeTone {
  switch (status) {
    case "Open":
      return "info";
    case "Completed":
      return "success";
    default:
      return "neutral";
  }
}

function ConsultationsSkeleton() {
  return (
    <div role="status" aria-label="Loading consultations" className="space-y-4 animate-pulse">
      <div className="grid gap-4 sm:grid-cols-3">
        {[1, 2, 3].map((item) => (
          <div key={item} className="h-20 rounded-xl border border-[#E5EAF0] bg-white p-4" />
        ))}
      </div>
      <div className="grid gap-6 lg:grid-cols-12">
        <div className="lg:col-span-5 h-80 rounded-xl border border-[#E5EAF0] bg-white p-4" />
        <div className="lg:col-span-7 h-96 rounded-xl border border-[#E5EAF0] bg-white p-6" />
      </div>
    </div>
  );
}

interface ConsultationDetailPanelProps {
  detail: DoctorConsultationDetailResponse;
  onSelectConsultation: (consultationId: number) => void;
  onSaveNote: (payload: DoctorConsultationNoteCreateRequest) => void;
  onCompleteConsultation: (completionSummary: string | null) => void;
  isSavingNote: boolean;
  isCompleting: boolean;
  noteSuccess: string | null;
  noteError: string | null;
  completeError: string | null;
}

function ConsultationDetailPanel({
  detail,
  onSelectConsultation,
  onSaveNote,
  onCompleteConsultation,
  isSavingNote,
  isCompleting,
  noteSuccess,
  noteError,
  completeError,
}: ConsultationDetailPanelProps) {
  const latestNote = detail.notes[detail.notes.length - 1] ?? null;

  const [symptoms, setSymptoms] = useState(latestNote?.symptoms ?? "");
  const [observations, setObservations] = useState(latestNote?.clinical_observations ?? "");
  const [assessmentNotes, setAssessmentNotes] = useState(latestNote?.assessment_notes ?? "");
  const [validationError, setValidationError] = useState<string | null>(null);
  const [completionSummary, setCompletionSummary] = useState("");
  const [confirmingComplete, setConfirmingComplete] = useState(false);

  const handleSubmitNote = (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    const s = symptoms.trim();
    const o = observations.trim();
    const a = assessmentNotes.trim();
    if (!s && !o && !a) {
      setValidationError(
        "Enter symptoms, clinical observations, or clinical notes before saving a note version.",
      );
      return;
    }
    setValidationError(null);
    onSaveNote({
      symptoms: s || null,
      clinical_observations: o || null,
      assessment_notes: a || null,
    });
  };

  const nextVersionNumber = (detail.latest_note_version ?? 0) + 1;
  const isOpen = detail.consultation_status === "Open";

  return (
    <div className="space-y-6">
      <section className="rounded-xl border border-[#E5EAF0] bg-white p-6 shadow-sm">
        <div className="flex flex-wrap items-start justify-between gap-3 border-b border-[#E5EAF0] pb-4">
          <div>
            <div className="flex flex-wrap items-center gap-2.5">
              <h2 className="text-lg font-bold tracking-tight text-[#0F172A]">
                {detail.patient_name}
              </h2>
              <StatusBadge tone={getConsultationTone(detail.consultation_status)}>
                {detail.consultation_status}
              </StatusBadge>
            </div>
            <p className="mt-1 text-xs text-[#64748B]">
              Consultation #{detail.consultation_id} &middot; MRN:{" "}
              <span className="font-semibold text-[#0F172A]">
                {detail.medical_record_number ?? "Not assigned"}
              </span>{" "}
              &middot; DOB: {formatDate(detail.date_of_birth)}
            </p>
            <p className="mt-0.5 text-xs text-[#64748B]">
              Appointment: {formatDate(detail.slot_date)} &middot;{" "}
              {formatTimeShort(detail.start_time)}–{formatTimeShort(detail.end_time)} (
              {detail.appointment_mode === "Online" ? "Online" : "In-Person"}) &middot; Status:{" "}
              <span className="font-semibold text-[#334155]">{detail.appointment_status}</span>
            </p>
          </div>
          <span className="inline-flex items-center rounded-full border border-[#DBEAFE] bg-[#EFF6FF] px-3 py-1 text-[11px] font-semibold text-[#1E40AF]">
            Access Audited
          </span>
        </div>

        <dl className="mt-4 grid gap-3 rounded-lg border border-[#E2E8F0] bg-[#F8FAFC] p-3.5 text-xs sm:grid-cols-3">
          <div>
            <dt className="font-medium text-[#64748B]">Clinician</dt>
            <dd className="mt-0.5 font-semibold text-[#0F172A]">{detail.doctor_name}</dd>
          </div>
          <div>
            <dt className="font-medium text-[#64748B]">Started</dt>
            <dd className="mt-0.5 font-semibold text-[#0F172A]">
              {formatDateTime(detail.started_at)}
            </dd>
          </div>
          <div>
            <dt className="font-medium text-[#64748B]">Completed</dt>
            <dd className="mt-0.5 font-semibold text-[#0F172A]">
              {detail.completed_at ? formatDateTime(detail.completed_at) : "In progress"}
            </dd>
          </div>
        </dl>

        {completeError && (
          <div className="mt-4">
            <StatePanel variant="error" title="Could not complete consultation" description={completeError} />
          </div>
        )}

        {isOpen ? (
          <div className="mt-4 rounded-lg border border-[#E2E8F0] bg-[#F8FAFC] p-4">
            {!confirmingComplete ? (
              <div className="flex flex-wrap items-center justify-between gap-3">
                <p className="text-xs text-[#475569]">
                  Completing this consultation locks clinical notes against further edits and marks
                  its linked Booked appointment as Completed.
                </p>
                <button
                  type="button"
                  onClick={() => setConfirmingComplete(true)}
                  className="rounded-lg bg-[#0B6F70] px-3.5 py-2 text-xs font-semibold text-white hover:bg-[#075557]"
                >
                  Complete Consultation
                </button>
              </div>
            ) : (
              <div className="space-y-3">
                <label
                  htmlFor="completion-summary-input"
                  className="block text-xs font-semibold text-[#0F172A]"
                >
                  Completion Summary (Optional)
                </label>
                <input
                  id="completion-summary-input"
                  type="text"
                  maxLength={300}
                  value={completionSummary}
                  onChange={(e) => setCompletionSummary(e.target.value)}
                  placeholder="Optional summary note for audit log (e.g., Follow-up in 2 weeks)"
                  className="w-full rounded-lg border border-[#CBD5E1] bg-white px-3 py-2 text-xs text-[#0F172A] focus:border-[#0B6F70] focus:outline-none"
                />
                <div className="flex flex-wrap items-center gap-2">
                  <button
                    type="button"
                    disabled={isCompleting}
                    onClick={() =>
                      onCompleteConsultation(completionSummary.trim() || null)
                    }
                    className="rounded-lg bg-[#0B6F70] px-3.5 py-2 text-xs font-semibold text-white hover:bg-[#075557] disabled:opacity-60"
                  >
                    {isCompleting ? "Completing..." : "Confirm Completion"}
                  </button>
                  <button
                    type="button"
                    disabled={isCompleting}
                    onClick={() => setConfirmingComplete(false)}
                    className="rounded-lg border border-[#CBD5E1] bg-white px-3.5 py-2 text-xs font-semibold text-[#334155] hover:bg-slate-50"
                  >
                    Cancel
                  </button>
                </div>
              </div>
            )}
          </div>
        ) : (
          <div
            role="note"
            className="mt-4 rounded-lg border border-emerald-200 bg-emerald-50/70 px-4 py-3 text-xs text-emerald-900"
          >
            This consultation is <strong>Completed</strong>. All clinical notes are locked and
            preserved as immutable version history.
          </div>
        )}
      </section>

      {isOpen && (
        <section className="rounded-xl border border-[#E5EAF0] bg-white p-6 shadow-sm">
          <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[#E5EAF0] pb-3">
            <div>
              <h3 className="text-base font-semibold text-[#0F172A]">
                Author Clinical Note (Version {nextVersionNumber})
              </h3>
              <p className="mt-0.5 text-xs text-[#64748B]">
                Saving creates a new immutable note version; previous versions are never modified
                or deleted.
              </p>
            </div>
            {(symptoms || observations || assessmentNotes) && (
              <button
                type="button"
                onClick={() => {
                  setSymptoms("");
                  setObservations("");
                  setAssessmentNotes("");
                  setValidationError(null);
                }}
                className="rounded-lg border border-[#CBD5E1] bg-white px-2.5 py-1 text-xs font-semibold text-[#334155] hover:bg-slate-50"
              >
                Clear Fields
              </button>
            )}
          </div>

          {noteSuccess && (
            <div className="mt-4">
              <StatePanel variant="success" title="Clinical note saved" description={noteSuccess} />
            </div>
          )}
          {(validationError || noteError) && (
            <div className="mt-4">
              <StatePanel
                variant="error"
                title="Unable to save clinical note"
                description={validationError ?? noteError ?? "Check your note inputs and retry."}
              />
            </div>
          )}

          <form onSubmit={handleSubmitNote} className="mt-4 space-y-4">
            <div>
              <label
                htmlFor="note-symptoms"
                className="block text-xs font-semibold text-[#0F172A]"
              >
                Symptoms
              </label>
              <textarea
                id="note-symptoms"
                rows={2}
                maxLength={3000}
                value={symptoms}
                onChange={(e) => setSymptoms(e.target.value)}
                placeholder="Patient-reported symptoms, onset, severity, duration..."
                className="mt-1.5 w-full rounded-lg border border-[#CBD5E1] bg-white px-3 py-2 text-xs text-[#0F172A] focus:border-[#1E40AF] focus:outline-none focus:ring-2 focus:ring-[#1E40AF]/15"
              />
            </div>

            <div>
              <label
                htmlFor="note-observations"
                className="block text-xs font-semibold text-[#0F172A]"
              >
                Clinical Observations
              </label>
              <textarea
                id="note-observations"
                rows={2}
                maxLength={3000}
                value={observations}
                onChange={(e) => setObservations(e.target.value)}
                placeholder="Physical findings, vitals observed during consultation..."
                className="mt-1.5 w-full rounded-lg border border-[#CBD5E1] bg-white px-3 py-2 text-xs text-[#0F172A] focus:border-[#1E40AF] focus:outline-none focus:ring-2 focus:ring-[#1E40AF]/15"
              />
            </div>

            <div>
              <label
                htmlFor="note-assessment"
                className="block text-xs font-semibold text-[#0F172A]"
              >
                Assessment / Clinical Notes
              </label>
              <textarea
                id="note-assessment"
                rows={3}
                maxLength={3000}
                value={assessmentNotes}
                onChange={(e) => setAssessmentNotes(e.target.value)}
                placeholder="Clinical impression, differential, treatment plan, follow-up advice..."
                className="mt-1.5 w-full rounded-lg border border-[#CBD5E1] bg-white px-3 py-2 text-xs text-[#0F172A] focus:border-[#1E40AF] focus:outline-none focus:ring-2 focus:ring-[#1E40AF]/15"
              />
            </div>

            <div className="flex justify-end">
              <button
                type="submit"
                disabled={isSavingNote}
                className="rounded-lg bg-[#1E40AF] px-4 py-2 text-xs font-semibold text-white hover:bg-[#1E3A8A] disabled:opacity-60"
              >
                {isSavingNote ? "Saving Note..." : `Save Note (v${nextVersionNumber})`}
              </button>
            </div>
          </form>
        </section>
      )}

      <section className="rounded-xl border border-[#E5EAF0] bg-white p-6 shadow-sm">
        <h3 className="text-base font-semibold text-[#0F172A]">
          Immutable Clinical Note Versions ({detail.notes.length})
        </h3>
        {detail.notes.length === 0 ? (
          <p className="mt-3 text-xs text-[#64748B]">
            No clinical notes have been saved for this consultation yet.
          </p>
        ) : (
          <ul className="mt-3 space-y-3">
            {[...detail.notes].reverse().map((note) => (
              <li
                key={note.note_id}
                className="rounded-lg border border-[#E2E8F0] bg-[#F8FAFC] p-4"
              >
                <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[#E2E8F0] pb-2 text-[11px] text-[#64748B]">
                  <span className="font-semibold text-[#1E40AF]">
                    Version {note.version_no} &middot; {note.author_doctor_name}
                  </span>
                  <span>{formatDateTime(note.created_at)}</span>
                </div>
                <pre className="mt-2.5 whitespace-pre-wrap font-sans text-xs leading-relaxed text-[#0F172A]">
                  {note.note_text}
                </pre>
              </li>
            ))}
          </ul>
        )}
      </section>

      <section className="rounded-xl border border-[#E5EAF0] bg-white p-6 shadow-sm">
        <h3 className="text-base font-semibold text-[#0F172A]">
          Previous Consultation History ({detail.previous_consultations.length})
        </h3>
        {detail.previous_consultations.length === 0 ? (
          <p className="mt-2 text-xs text-[#64748B]">
            No earlier consultations recorded for this patient with you in this hospital.
          </p>
        ) : (
          <ul className="mt-3 space-y-2.5">
            {detail.previous_consultations.map((prev) => (
              <li
                key={prev.consultation_id}
                className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-[#E2E8F0] bg-[#F8FAFC] px-4 py-3"
              >
                <div>
                  <p className="text-xs font-semibold text-[#0F172A]">
                    Consultation #{prev.consultation_id} &middot; {formatDate(prev.slot_date)} (
                    {prev.note_count} note{prev.note_count === 1 ? "" : "s"})
                  </p>
                  {prev.latest_note_preview && (
                    <p className="mt-1 text-[11px] text-[#64748B]">{prev.latest_note_preview}</p>
                  )}
                </div>
                <div className="flex items-center gap-2">
                  <StatusBadge tone={getConsultationTone(prev.consultation_status)}>
                    {prev.consultation_status}
                  </StatusBadge>
                  <button
                    type="button"
                    onClick={() => onSelectConsultation(prev.consultation_id)}
                    className="rounded-md border border-[#CBD5E1] bg-white px-2.5 py-1 text-[11px] font-semibold text-[#0F172A] hover:bg-slate-50"
                  >
                    Open Record
                  </button>
                </div>
              </li>
            ))}
          </ul>
        )}
      </section>
    </div>
  );
}

export function DoctorConsultationsPage() {
  const queryClient = useQueryClient();
  const { selectedHospitalId } = useTenantContext();

  const [statusFilter, setStatusFilter] = useState("");
  const [searchInput, setSearchInput] = useState("");
  const [page, setPage] = useState(1);
  const [selectedState, setSelectedState] = useState<{
    hospitalId: number | null;
    consultationId: number | null;
  }>({ hospitalId: selectedHospitalId, consultationId: null });

  const [starterAppt, setStarterAppt] = useState<EligibleConsultationAppointmentItem | null>(null);
  const [startSymptoms, setStartSymptoms] = useState("");
  const [startObservations, setStartObservations] = useState("");
  const [startAssessment, setStartAssessment] = useState("");
  const [startError, setStartError] = useState<string | null>(null);

  const [noteSuccess, setNoteSuccess] = useState<string | null>(null);
  const [noteError, setNoteError] = useState<string | null>(null);
  const [completeError, setCompleteError] = useState<string | null>(null);

  const hasActiveHospital =
    selectedHospitalId !== null &&
    Number.isInteger(selectedHospitalId) &&
    selectedHospitalId > 0;

  const trimmedSearch = searchInput.trim();

  const listQuery = useQuery({
    queryKey: ["doctor-consultations", selectedHospitalId, statusFilter, trimmedSearch, page],
    queryFn: () =>
      doctorApiClient.listDoctorConsultations({
        ...(statusFilter ? { consultation_status: statusFilter } : {}),
        ...(trimmedSearch ? { search: trimmedSearch } : {}),
        page,
        page_size: PAGE_SIZE,
      }),
    enabled: hasActiveHospital,
  });

  const eligibleQuery = useQuery({
    queryKey: ["doctor-consultations", selectedHospitalId, "eligible-appointments"],
    queryFn: () => doctorApiClient.listEligibleConsultationAppointments(),
    enabled: hasActiveHospital,
  });

  const consultations = listQuery.data?.items ?? [];
  const selectedConsultationId =
    selectedState.hospitalId === selectedHospitalId ? selectedState.consultationId : null;
  const setSelectedConsultationId = (consultationId: number | null) => {
    setSelectedState({ hospitalId: selectedHospitalId, consultationId });
  };
  const activeConsultationId =
    selectedConsultationId ?? (consultations[0]?.consultation_id ?? null);

  const detailQuery = useQuery({
    queryKey: ["doctor-consultations", selectedHospitalId, "detail", activeConsultationId],
    queryFn: () => doctorApiClient.getDoctorConsultationDetail(activeConsultationId as number),
    enabled: hasActiveHospital && activeConsultationId !== null,
    retry: false,
  });

  const startMutation = useMutation({
    mutationFn: (payload: DoctorConsultationStartRequest) =>
      doctorApiClient.startDoctorConsultation(payload),
    onSuccess: async (created) => {
      setStartError(null);
      setStarterAppt(null);
      setStartSymptoms("");
      setStartObservations("");
      setStartAssessment("");
      setNoteSuccess(
        created.notes.length > 0
          ? "Consultation started with initial clinical note v1."
          : "Consultation started cleanly.",
      );
      setSelectedConsultationId(created.consultation_id);
      queryClient.setQueryData(
        ["doctor-consultations", selectedHospitalId, "detail", created.consultation_id],
        created,
      );
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: ["doctor-consultations", selectedHospitalId] }),
        queryClient.invalidateQueries({ queryKey: ["doctor-appointments", selectedHospitalId] }),
        queryClient.invalidateQueries({ queryKey: ["doctor-patients", selectedHospitalId] }),
      ]);
    },
    onError: (err) => {
      setStartError(
        err instanceof Error ? err.message : "Unable to start consultation. Please retry.",
      );
    },
  });

  const addNoteMutation = useMutation({
    mutationFn: ({
      consultationId,
      payload,
    }: {
      consultationId: number;
      payload: DoctorConsultationNoteCreateRequest;
    }) => doctorApiClient.addDoctorConsultationNote(consultationId, payload),
    onSuccess: async (savedNote) => {
      setNoteError(null);
      setNoteSuccess(`Saved clinical note Version ${savedNote.version_no}.`);
      await Promise.all([
        queryClient.invalidateQueries({
          queryKey: [
            "doctor-consultations",
            selectedHospitalId,
            "detail",
            savedNote.consultation_id,
          ],
        }),
        queryClient.invalidateQueries({ queryKey: ["doctor-consultations", selectedHospitalId] }),
        queryClient.invalidateQueries({ queryKey: ["doctor-patients", selectedHospitalId] }),
      ]);
    },
    onError: (err) => {
      setNoteSuccess(null);
      setNoteError(
        err instanceof Error ? err.message : "Unable to save clinical note. Please retry.",
      );
    },
  });

  const completeMutation = useMutation({
    mutationFn: ({
      consultationId,
      completionSummary,
    }: {
      consultationId: number;
      completionSummary: string | null;
    }) =>
      doctorApiClient.completeDoctorConsultation(consultationId, {
        completion_summary: completionSummary,
      }),
    onSuccess: async (updated) => {
      setCompleteError(null);
      setNoteSuccess(null);
      setNoteError(null);
      queryClient.setQueryData(
        ["doctor-consultations", selectedHospitalId, "detail", updated.consultation_id],
        updated,
      );
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: ["doctor-consultations", selectedHospitalId] }),
        queryClient.invalidateQueries({ queryKey: ["doctor-appointments", selectedHospitalId] }),
        queryClient.invalidateQueries({ queryKey: ["doctor-patients", selectedHospitalId] }),
      ]);
    },
    onError: (err) => {
      setCompleteError(
        err instanceof Error ? err.message : "Unable to complete consultation. Please retry.",
      );
    },
  });

  if (!hasActiveHospital) {
    return (
      <StatePanel
        variant="empty"
        title="No Active Hospital Selected"
        description="Select an authorized hospital in the header to manage consultations and clinical notes."
      />
    );
  }

  if (listQuery.isLoading) {
    return <ConsultationsSkeleton />;
  }

  if (listQuery.isError) {
    return (
      <StatePanel
        variant="error"
        title="Unable to Load Consultations"
        description={
          listQuery.error instanceof Error
            ? listQuery.error.message
            : "Could not retrieve your consultations from the server."
        }
        action={
          <button
            type="button"
            onClick={() => void listQuery.refetch()}
            className="rounded-lg bg-[#14243A] px-3.5 py-1.5 text-xs font-semibold text-white hover:bg-[#1E3352]"
          >
            Retry
          </button>
        }
      />
    );
  }

  const totalPages = listQuery.data?.total_pages ?? 1;
  const statusCounts = listQuery.data?.status_counts ?? { open: 0, completed: 0 };
  const eligibleAppointments = eligibleQuery.data ?? [];

  return (
    <div className="space-y-6">
      <section className="grid gap-4 sm:grid-cols-3">
        <div className="rounded-xl border border-[#E5EAF0] bg-white p-4 shadow-xs">
          <p className="text-xs font-medium text-[#64748B]">Open Consultations</p>
          <p className="mt-1 text-2xl font-bold text-[#1E40AF]">{statusCounts.open}</p>
        </div>
        <div className="rounded-xl border border-[#E5EAF0] bg-white p-4 shadow-xs">
          <p className="text-xs font-medium text-[#64748B]">Completed Consultations</p>
          <p className="mt-1 text-2xl font-bold text-[#0B6F70]">{statusCounts.completed}</p>
        </div>
        <div className="rounded-xl border border-[#E5EAF0] bg-white p-4 shadow-xs">
          <p className="text-xs font-medium text-[#64748B]">Eligible Booked Appointments</p>
          <p className="mt-1 text-2xl font-bold text-[#0F172A]">{eligibleAppointments.length}</p>
        </div>
      </section>

      <section className="rounded-xl border border-[#E5EAF0] bg-white p-5 shadow-sm">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <h1 className="text-base font-bold text-[#0F172A]">
              Start Consultation from Eligible Booked Appointments
            </h1>
            <p className="mt-0.5 text-xs text-[#64748B]">
              Only Booked appointments assigned to you in the active hospital without an existing
              consultation appear here.
            </p>
          </div>
        </div>

        {eligibleAppointments.length === 0 ? (
          <p className="mt-3 text-xs text-[#64748B]">
            No remaining Booked appointments are waiting to start a consultation.
          </p>
        ) : (
          <div className="mt-4 grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
            {eligibleAppointments.map((appt) => (
              <div
                key={appt.appointment_id}
                className="flex flex-col justify-between rounded-lg border border-[#E2E8F0] bg-[#F8FAFC] p-3.5"
              >
                <div>
                  <p className="text-sm font-semibold text-[#0F172A]">{appt.patient_name}</p>
                  <p className="mt-0.5 text-xs text-[#64748B]">
                    MRN: {appt.medical_record_number ?? "Not assigned"}
                  </p>
                  <p className="mt-1 text-xs text-[#475569]">
                    {formatDate(appt.slot_date)} &middot; {formatTimeShort(appt.start_time)}–
                    {formatTimeShort(appt.end_time)} ({appt.appointment_mode})
                  </p>
                </div>
                <button
                  type="button"
                  onClick={() => {
                    setStartError(null);
                    setStarterAppt(appt);
                  }}
                  className="mt-3 w-full rounded-lg bg-[#0B6F70] px-3 py-1.5 text-xs font-semibold text-white hover:bg-[#075557]"
                >
                  Start Consultation
                </button>
              </div>
            ))}
          </div>
        )}

        {starterAppt && (
          <form
            onSubmit={(e) => {
              e.preventDefault();
              if (startMutation.isPending) return;
              startMutation.mutate({
                appointment_id: starterAppt.appointment_id,
                symptoms: startSymptoms.trim() || null,
                clinical_observations: startObservations.trim() || null,
                assessment_notes: startAssessment.trim() || null,
              });
            }}
            className="mt-4 space-y-3 rounded-xl border border-[#CBD5E1] bg-[#F8FAFC] p-4"
          >
            <div className="flex flex-wrap items-center justify-between gap-2">
              <h2 className="text-sm font-semibold text-[#0F172A]">
                New Consultation for {starterAppt.patient_name} (Appointment #
                {starterAppt.appointment_id})
              </h2>
              <button
                type="button"
                onClick={() => setStarterAppt(null)}
                className="text-xs font-semibold text-[#64748B] hover:text-[#0F172A]"
              >
                Close
              </button>
            </div>

            {startError && (
              <StatePanel
                variant="error"
                title="Could not start consultation"
                description={startError}
              />
            )}

            <div className="grid gap-3 md:grid-cols-3">
              <div>
                <label
                  htmlFor="start-symptoms"
                  className="block text-xs font-semibold text-[#0F172A]"
                >
                  Initial Symptoms (Optional)
                </label>
                <textarea
                  id="start-symptoms"
                  rows={2}
                  value={startSymptoms}
                  onChange={(e) => setStartSymptoms(e.target.value)}
                  placeholder="Presenting complaints..."
                  className="mt-1 w-full rounded-lg border border-[#CBD5E1] bg-white px-3 py-2 text-xs text-[#0F172A]"
                />
              </div>
              <div>
                <label
                  htmlFor="start-observations"
                  className="block text-xs font-semibold text-[#0F172A]"
                >
                  Initial Observations (Optional)
                </label>
                <textarea
                  id="start-observations"
                  rows={2}
                  value={startObservations}
                  onChange={(e) => setStartObservations(e.target.value)}
                  placeholder="Vitals & exam findings..."
                  className="mt-1 w-full rounded-lg border border-[#CBD5E1] bg-white px-3 py-2 text-xs text-[#0F172A]"
                />
              </div>
              <div>
                <label
                  htmlFor="start-assessment"
                  className="block text-xs font-semibold text-[#0F172A]"
                >
                  Initial Assessment / Notes (Optional)
                </label>
                <textarea
                  id="start-assessment"
                  rows={2}
                  value={startAssessment}
                  onChange={(e) => setStartAssessment(e.target.value)}
                  placeholder="Initial working assessment..."
                  className="mt-1 w-full rounded-lg border border-[#CBD5E1] bg-white px-3 py-2 text-xs text-[#0F172A]"
                />
              </div>
            </div>

            <div className="flex justify-end gap-2">
              <button
                type="button"
                onClick={() => setStarterAppt(null)}
                className="rounded-lg border border-[#CBD5E1] bg-white px-3.5 py-2 text-xs font-semibold text-[#334155]"
              >
                Cancel
              </button>
              <button
                type="submit"
                disabled={startMutation.isPending}
                className="rounded-lg bg-[#0B6F70] px-4 py-2 text-xs font-semibold text-white hover:bg-[#075557] disabled:opacity-60"
              >
                {startMutation.isPending ? "Opening Consultation..." : "Open Consultation"}
              </button>
            </div>
          </form>
        )}
      </section>

      <section className="rounded-xl border border-[#E5EAF0] bg-white p-5 shadow-sm">
        <div className="flex flex-wrap items-center gap-3">
          <div className="flex-1 min-w-[220px]">
            <label htmlFor="consultation-search-input" className="sr-only">
              Search consultations by patient name or MRN
            </label>
            <input
              id="consultation-search-input"
              type="search"
              value={searchInput}
              onChange={(e) => {
                setSearchInput(e.target.value);
                setPage(1);
              }}
              placeholder="Search consultations by patient name or MRN..."
              className="w-full rounded-lg border border-[#CBD5E1] bg-white px-3.5 py-2 text-sm text-[#0F172A] placeholder:text-[#94A3B8] focus:border-[#1E40AF] focus:outline-none"
            />
          </div>
          <div>
            <label htmlFor="consultation-status-filter" className="sr-only">
              Filter by consultation status
            </label>
            <select
              id="consultation-status-filter"
              value={statusFilter}
              onChange={(e) => {
                setStatusFilter(e.target.value);
                setPage(1);
              }}
              className="rounded-lg border border-[#CBD5E1] bg-white px-3 py-2 text-xs font-semibold text-[#0F172A]"
            >
              <option value="">All Statuses</option>
              <option value="Open">Open</option>
              <option value="Completed">Completed</option>
            </select>
          </div>
          {(searchInput || statusFilter) && (
            <button
              type="button"
              onClick={() => {
                setSearchInput("");
                setStatusFilter("");
                setPage(1);
              }}
              className="rounded-lg border border-[#CBD5E1] bg-white px-3 py-2 text-xs font-semibold text-[#334155] hover:bg-slate-50"
            >
              Clear Filters
            </button>
          )}
        </div>
      </section>

      {consultations.length === 0 ? (
        <StatePanel
          variant="empty"
          title={trimmedSearch || statusFilter ? "No Matching Consultations" : "No Consultations Yet"}
          description={
            trimmedSearch || statusFilter
              ? "No consultations match your current search or status filter."
              : "Start a consultation from an eligible Booked appointment above to record clinical notes."
          }
        />
      ) : (
        <div className="grid gap-6 lg:grid-cols-12">
          <div className="lg:col-span-5 space-y-3">
            <ul aria-label="Doctor consultations list" className="space-y-2.5">
              {consultations.map((c) => {
                const isSelected = c.consultation_id === activeConsultationId;
                return (
                  <li key={c.consultation_id}>
                    <button
                      type="button"
                      onClick={() => {
                        setSelectedConsultationId(c.consultation_id);
                        setNoteSuccess(null);
                        setNoteError(null);
                        setCompleteError(null);
                      }}
                      className={`w-full rounded-xl border p-4 text-left transition-all ${
                        isSelected
                          ? "border-[#1E40AF] bg-[#EFF6FF]/60 shadow-sm ring-1 ring-[#1E40AF]/20"
                          : "border-[#E5EAF0] bg-white hover:border-[#CBD5E1] hover:bg-[#F8FAFC]"
                      }`}
                    >
                      <div className="flex items-start justify-between gap-2">
                        <div>
                          <p className="text-sm font-bold text-[#0F172A]">{c.patient_name}</p>
                          <p className="mt-0.5 text-xs text-[#64748B]">
                            MRN: {c.medical_record_number ?? "Not assigned"} &middot;{" "}
                            {formatDate(c.slot_date)} {formatTimeShort(c.start_time)}
                          </p>
                        </div>
                        <StatusBadge tone={getConsultationTone(c.consultation_status)}>
                          {c.consultation_status}
                        </StatusBadge>
                      </div>
                      <div className="mt-2.5 flex flex-wrap items-center justify-between gap-2 text-[11px] text-[#475569]">
                        <span>
                          {c.note_count} versioned note{c.note_count === 1 ? "" : "s"}
                          {c.latest_note_version ? ` (latest v${c.latest_note_version})` : ""}
                        </span>
                        <span>{c.appointment_mode}</span>
                      </div>
                      {c.latest_note_preview && (
                        <p className="mt-1.5 line-clamp-2 text-[11px] text-[#64748B]">
                          {c.latest_note_preview}
                        </p>
                      )}
                    </button>
                  </li>
                );
              })}
            </ul>

            {totalPages > 1 && (
              <div className="flex items-center justify-between rounded-xl border border-[#E5EAF0] bg-white px-4 py-3 text-xs">
                <span className="font-medium text-[#64748B]">
                  Page {page} of {totalPages}
                </span>
                <div className="flex items-center gap-2">
                  <button
                    type="button"
                    disabled={page <= 1}
                    onClick={() => setPage((p) => Math.max(1, p - 1))}
                    className="rounded-md border border-[#CBD5E1] px-3 py-1.5 font-semibold text-[#334155] disabled:opacity-50"
                  >
                    Previous
                  </button>
                  <button
                    type="button"
                    disabled={page >= totalPages}
                    onClick={() => setPage((p) => Math.min(totalPages, p + 1))}
                    className="rounded-md border border-[#CBD5E1] px-3 py-1.5 font-semibold text-[#334155] disabled:opacity-50"
                  >
                    Next
                  </button>
                </div>
              </div>
            )}
          </div>

          <div className="lg:col-span-7">
            {detailQuery.isLoading ? (
              <div
                role="status"
                aria-label="Loading consultation detail"
                className="h-96 animate-pulse rounded-xl border border-[#E5EAF0] bg-white p-6"
              />
            ) : detailQuery.isError ? (
              <StatePanel
                variant="error"
                title="Unable to Load Consultation"
                description={
                  detailQuery.error instanceof Error
                    ? detailQuery.error.message
                    : "Could not retrieve consultation details."
                }
                action={
                  <button
                    type="button"
                    onClick={() => void detailQuery.refetch()}
                    className="rounded-lg bg-[#14243A] px-3.5 py-1.5 text-xs font-semibold text-white"
                  >
                    Retry
                  </button>
                }
              />
            ) : detailQuery.data ? (
              <ConsultationDetailPanel
                key={`${detailQuery.data.consultation_id}:${detailQuery.data.notes.length}:${detailQuery.data.consultation_status}`}
                detail={detailQuery.data}
                onSelectConsultation={(cid) => {
                  setSelectedConsultationId(cid);
                  setNoteSuccess(null);
                  setNoteError(null);
                  setCompleteError(null);
                }}
                onSaveNote={(payload) => {
                  addNoteMutation.mutate({
                    consultationId: detailQuery.data.consultation_id,
                    payload,
                  });
                }}
                onCompleteConsultation={(completionSummary) => {
                  completeMutation.mutate({
                    consultationId: detailQuery.data.consultation_id,
                    completionSummary,
                  });
                }}
                isSavingNote={addNoteMutation.isPending}
                isCompleting={completeMutation.isPending}
                noteSuccess={noteSuccess}
                noteError={noteError}
                completeError={completeError}
              />
            ) : null}
          </div>
        </div>
      )}
    </div>
  );
}
