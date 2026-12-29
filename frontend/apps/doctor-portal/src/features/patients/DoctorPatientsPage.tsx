import type {
  DoctorEntitledPatientDetailResponse,
  DoctorEntitledPatientSummary,
} from "@mediconnect/shared-types";
import { StatePanel, StatusBadge, useTenantContext, type BadgeTone } from "@mediconnect/ui";
import { useQuery } from "@tanstack/react-query";
import { useEffect, useState } from "react";
import { PatientAllergyAssessmentPanel } from "../../components/PatientAllergyAssessmentPanel";
import { doctorApiClient } from "../../lib/api";

const PAGE_SIZE = 12;

type ChartTab = "appointments" | "consultations" | "prescriptions" | "documents" | "allergies";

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

function getAppointmentStatusTone(status: string): BadgeTone {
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

function getPrescriptionStatusTone(status: string): BadgeTone {
  switch (status) {
    case "Issued":
      return "success";
    case "Amended":
      return "info";
    case "Withdrawn":
      return "danger";
    default:
      return "neutral";
  }
}

function getConsultationStatusTone(status: string): BadgeTone {
  switch (status) {
    case "Completed":
      return "success";
    case "Open":
      return "info";
    default:
      return "neutral";
  }
}

function PatientsListSkeleton() {
  return (
    <div role="status" aria-label="Loading entitled patients" className="space-y-4 animate-pulse">
      <div className="h-20 rounded-xl border border-[#E5EAF0] bg-white p-5" />
      <div className="grid gap-6 lg:grid-cols-12">
        <div className="lg:col-span-5 space-y-3">
          {[1, 2, 3].map((item) => (
            <div key={item} className="h-24 rounded-xl border border-[#E5EAF0] bg-white p-4" />
          ))}
        </div>
        <div className="lg:col-span-7 h-96 rounded-xl border border-[#E5EAF0] bg-white p-6" />
      </div>
    </div>
  );
}

interface PatientChartPanelProps {
  detail: DoctorEntitledPatientDetailResponse;
  activeTab: ChartTab;
  onSelectTab: (tab: ChartTab) => void;
}

function PatientAllergiesTab({ patientId }: { patientId: number }) {
  return <PatientAllergyAssessmentPanel patientId={patientId} alwaysShowForm />;
}

function PatientChartPanel({ detail, activeTab, onSelectTab }: PatientChartPanelProps) {
  const upcomingCount = detail.appointments.filter((a) => a.is_upcoming).length;
  const previousCount = detail.appointments.length - upcomingCount;

  const tabs: { id: ChartTab; label: string; count?: number }[] = [
    { id: "appointments", label: "Appointments", count: detail.appointments.length },
    { id: "consultations", label: "Consultations & Notes", count: detail.consultations.length },
    { id: "prescriptions", label: "Prescriptions", count: detail.prescriptions.length },
    { id: "documents", label: "Released Documents", count: detail.released_documents.length },
    { id: "allergies", label: "Allergies" },
  ];

  return (
    <div className="rounded-xl border border-[#E5EAF0] bg-white shadow-sm">
      <div className="border-b border-[#E5EAF0] px-6 py-5">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div>
            <div className="flex flex-wrap items-center gap-2.5">
              <h2 className="text-lg font-bold tracking-tight text-[#0F172A]">
                {detail.full_name}
              </h2>
              <StatusBadge tone={detail.is_active ? "success" : "neutral"}>
                {detail.is_active ? "Active Care" : "Inactive"}
              </StatusBadge>
            </div>
            <p className="mt-1 text-xs font-medium text-[#64748B]">
              MRN:{" "}
              <span className="font-semibold text-[#0F172A]">
                {detail.medical_record_number ?? "Not assigned"}
              </span>{" "}
              &middot; Hospital: <span className="text-[#334155]">{detail.hospital_name}</span>
            </p>
          </div>
          <span className="inline-flex items-center rounded-full border border-[#DBEAFE] bg-[#EFF6FF] px-3 py-1 text-[11px] font-semibold text-[#1E40AF]">
            Access Audited
          </span>
        </div>

        <dl className="mt-4 grid gap-3 rounded-lg border border-[#E2E8F0] bg-[#F8FAFC] p-3.5 text-xs sm:grid-cols-4">
          <div>
            <dt className="font-medium text-[#64748B]">Date of Birth</dt>
            <dd className="mt-0.5 font-semibold text-[#0F172A]">
              {formatDate(detail.date_of_birth)}
            </dd>
          </div>
          <div>
            <dt className="font-medium text-[#64748B]">Enrolled</dt>
            <dd className="mt-0.5 font-semibold text-[#0F172A]">
              {formatDate(detail.enrolled_at)}
            </dd>
          </div>
          <div>
            <dt className="font-medium text-[#64748B]">Appointments</dt>
            <dd className="mt-0.5 font-semibold text-[#0F172A]">
              {upcomingCount} upcoming &middot; {previousCount} previous
            </dd>
          </div>
          <div>
            <dt className="font-medium text-[#64748B]">Last Visit</dt>
            <dd className="mt-0.5 font-semibold text-[#0F172A]">
              {formatDateTime(detail.last_visit_at)}
            </dd>
          </div>
        </dl>

        <div
          role="note"
          className="mt-3 rounded-lg border border-[#E2E8F0] bg-[#F8FAFC] px-3.5 py-2.5 text-xs text-[#475569]"
        >
          <span className="font-semibold text-[#0F172A]">Clinical Schema Scope: </span>
          {detail.clinical_schema_notes}
        </div>
      </div>

      <div className="border-b border-[#E5EAF0] px-6">
        <div role="tablist" aria-label="Patient chart sections" className="flex flex-wrap gap-2 py-2.5">
          {tabs.map((tab) => {
            const active = activeTab === tab.id;
            return (
              <button
                key={tab.id}
                type="button"
                role="tab"
                aria-selected={active}
                onClick={() => onSelectTab(tab.id)}
                className={`inline-flex items-center gap-2 rounded-lg px-3 py-1.5 text-xs font-semibold transition-colors ${
                  active
                    ? "bg-[#1E40AF] text-white"
                    : "bg-[#F1F5F9] text-[#475569] hover:bg-[#E2E8F0] hover:text-[#0F172A]"
                }`}
              >
                <span>{tab.label}</span>
                {tab.count !== undefined && (
                  <span
                    className={`rounded-full px-1.5 py-0.5 text-[10px] ${
                      active ? "bg-white/20 text-white" : "bg-white text-[#334155]"
                    }`}
                  >
                    {tab.count}
                  </span>
                )}
              </button>
            );
          })}
        </div>
      </div>

      <div className="p-6">
        {activeTab === "appointments" && (
          <div className="space-y-3">
            {detail.appointments.length === 0 ? (
              <p className="text-sm text-[#64748B]">
                No appointments found with you in this hospital.
              </p>
            ) : (
              detail.appointments.map((appt) => (
                <div
                  key={appt.appointment_id}
                  className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-[#E2E8F0] bg-[#F8FAFC] px-4 py-3"
                >
                  <div>
                    <p className="text-sm font-semibold text-[#0F172A]">
                      {formatDate(appt.slot_date)} &middot; {formatTimeShort(appt.start_time)}–
                      {formatTimeShort(appt.end_time)}
                    </p>
                    <p className="mt-0.5 text-xs text-[#64748B]">
                      Mode: {appt.appointment_mode === "Online" ? "Online" : "In-Person"} &middot;{" "}
                      {appt.is_upcoming ? "Upcoming Visit" : "Previous Visit"}
                    </p>
                  </div>
                  <div className="flex items-center gap-2">
                    <StatusBadge tone={appt.is_upcoming ? "info" : "neutral"}>
                      {appt.is_upcoming ? "Upcoming" : "Past"}
                    </StatusBadge>
                    <StatusBadge tone={getAppointmentStatusTone(appt.appointment_status)}>
                      {appt.appointment_status}
                    </StatusBadge>
                  </div>
                </div>
              ))
            )}
          </div>
        )}

        {activeTab === "consultations" && (
          <div className="space-y-4">
            {detail.consultations.length === 0 ? (
              <p className="text-sm text-[#64748B]">
                No consultations or clinical notes have been recorded for this patient in the
                active hospital.
              </p>
            ) : (
              detail.consultations.map((consult) => (
                <div
                  key={consult.consultation_id}
                  className="rounded-lg border border-[#E2E8F0] bg-[#F8FAFC] p-4"
                >
                  <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[#E2E8F0] pb-2.5">
                    <div>
                      <p className="text-sm font-semibold text-[#0F172A]">
                        Consultation #{consult.consultation_id} &middot; {consult.doctor_name}
                      </p>
                      <p className="mt-0.5 text-xs text-[#64748B]">
                        Started: {formatDateTime(consult.started_at)}
                        {consult.completed_at
                          ? ` · Completed: ${formatDateTime(consult.completed_at)}`
                          : ""}
                      </p>
                    </div>
                    <StatusBadge tone={getConsultationStatusTone(consult.consultation_status)}>
                      {consult.consultation_status}
                    </StatusBadge>
                  </div>

                  {consult.notes.length === 0 ? (
                    <p className="mt-3 text-xs text-[#64748B]">
                      No clinical notes recorded for this consultation.
                    </p>
                  ) : (
                    <ul className="mt-3 space-y-2.5">
                      {consult.notes.map((note) => (
                        <li
                          key={note.note_id}
                          className="rounded-md border border-[#E5EAF0] bg-white px-3.5 py-2.5"
                        >
                          <div className="flex flex-wrap items-center justify-between gap-2 text-[11px] text-[#64748B]">
                            <span className="font-semibold text-[#1E40AF]">
                              Version {note.version_no} &middot; {note.author_doctor_name}
                            </span>
                            <span>{formatDateTime(note.created_at)}</span>
                          </div>
                          <p className="mt-1.5 whitespace-pre-wrap text-xs leading-relaxed text-[#0F172A]">
                            {note.note_text}
                          </p>
                        </li>
                      ))}
                    </ul>
                  )}
                </div>
              ))
            )}
          </div>
        )}

        {activeTab === "prescriptions" && (
          <div className="space-y-4">
            {detail.prescriptions.length === 0 ? (
              <p className="text-sm text-[#64748B]">
                No prescriptions have been issued for this patient in the active hospital.
              </p>
            ) : (
              detail.prescriptions.map((rx) => (
                <div
                  key={rx.prescription_id}
                  className="rounded-lg border border-[#E2E8F0] bg-[#F8FAFC] p-4"
                >
                  <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[#E2E8F0] pb-2.5">
                    <div>
                      <p className="text-sm font-semibold text-[#0F172A]">
                        {rx.prescription_number} &middot; {rx.doctor_name}
                      </p>
                      <p className="mt-0.5 text-xs text-[#64748B]">
                        Prescribed: {formatDateTime(rx.prescribed_at)}
                        {rx.supersedes_prescription_id
                          ? ` · Supersedes Rx #${rx.supersedes_prescription_id}`
                          : ""}
                      </p>
                    </div>
                    <StatusBadge tone={getPrescriptionStatusTone(rx.prescription_status)}>
                      {rx.prescription_status}
                    </StatusBadge>
                  </div>

                  {rx.items.length === 0 ? (
                    <p className="mt-3 text-xs text-[#64748B]">No medication items listed.</p>
                  ) : (
                    <div className="mt-3 space-y-2">
                      {rx.items.map((item) => (
                        <div
                          key={item.prescription_item_id}
                          className="rounded-md border border-[#E5EAF0] bg-white px-3.5 py-2.5"
                        >
                          <p className="text-xs font-semibold text-[#0F172A]">
                            {item.medication_name} &mdash; {item.dosage}
                          </p>
                          <p className="mt-0.5 text-xs text-[#475569]">
                            Frequency: {item.frequency}
                            {item.duration ? ` · Duration: ${item.duration}` : ""}
                          </p>
                          {item.instructions && (
                            <p className="mt-1 text-[11px] text-[#64748B]">
                              Instructions: {item.instructions}
                            </p>
                          )}
                        </div>
                      ))}
                    </div>
                  )}
                </div>
              ))
            )}
          </div>
        )}

        {activeTab === "documents" && (
          <div className="space-y-3">
            {detail.released_documents.length === 0 ? (
              <p className="text-sm text-[#64748B]">
                No released medical documents are available for this patient in the active hospital.
              </p>
            ) : (
              detail.released_documents.map((doc) => (
                <div
                  key={doc.medical_document_id}
                  className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-[#E2E8F0] bg-[#F8FAFC] px-4 py-3"
                >
                  <div>
                    <p className="text-sm font-semibold text-[#0F172A]">{doc.original_file_name}</p>
                    <p className="mt-0.5 text-xs text-[#64748B]">
                      Type: {doc.document_type} &middot; Format: {doc.content_type} &middot;
                      Uploaded: {formatDateTime(doc.uploaded_at)}
                    </p>
                  </div>
                  <StatusBadge tone="success">Released</StatusBadge>
                </div>
              ))
            )}
          </div>
        )}

        {activeTab === "allergies" && <PatientAllergiesTab patientId={detail.patient_id} />}
      </div>
    </div>
  );
}

export function DoctorPatientsPage() {
  const { selectedHospitalId } = useTenantContext();
  const [searchInput, setSearchInput] = useState("");
  const [page, setPage] = useState(1);
  const [selectedPatientId, setSelectedPatientId] = useState<number | null>(null);
  const [activeTab, setActiveTab] = useState<ChartTab>("appointments");

  const trimmedSearch = searchInput.trim();

  const hasActiveHospital =
    selectedHospitalId !== null &&
    Number.isInteger(selectedHospitalId) &&
    selectedHospitalId > 0;

  const listQuery = useQuery({
    queryKey: ["doctor-patients", selectedHospitalId, trimmedSearch, page],
    queryFn: () =>
      doctorApiClient.listDoctorPatients({
        ...(trimmedSearch ? { search: trimmedSearch } : {}),
        page,
        page_size: PAGE_SIZE,
      }),
    enabled: hasActiveHospital,
  });

  const patients: DoctorEntitledPatientSummary[] = listQuery.data?.items ?? [];
  const total = listQuery.data?.total ?? 0;
  const totalPages = listQuery.data?.total_pages ?? 1;

  const activePatientId =
    selectedPatientId !== null && patients.some((p) => p.patient_id === selectedPatientId)
      ? selectedPatientId
      : (patients[0]?.patient_id ?? null);

  useEffect(() => {
    setSelectedPatientId(null);
    setActiveTab("appointments");
  }, [selectedHospitalId]);

  const detailQuery = useQuery({
    queryKey: ["doctor-patients", selectedHospitalId, "detail", activePatientId],
    queryFn: () => doctorApiClient.getDoctorPatientDetail(activePatientId as number),
    enabled: hasActiveHospital && activePatientId !== null,
  });

  if (!hasActiveHospital) {
    return (
      <StatePanel
        variant="empty"
        title="No Active Hospital Selected"
        description="Select an authorized hospital in the header to view entitled patient records."
      />
    );
  }

  return (
    <div className="space-y-6">
      <section className="rounded-xl border border-[#E5EAF0] bg-white p-5 shadow-sm">
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div>
            <h1 className="text-xl font-bold tracking-tight text-[#0F172A]">
              Entitled Patient Records
            </h1>
            <p className="mt-1 text-sm text-[#475569]">
              Patients with an authorized clinical care relationship in your active hospital.
              Viewing a chart records an entry in the access audit log.
            </p>
          </div>
          <span className="rounded-lg border border-[#E2E8F0] bg-[#F8FAFC] px-3 py-1.5 text-xs font-semibold text-[#334155]">
            Total Entitled: {total}
          </span>
        </div>

        <div className="mt-4 flex flex-wrap items-center gap-3">
          <div className="relative flex-1 min-w-[240px]">
            <label htmlFor="patient-search-input" className="sr-only">
              Search patients by name or MRN
            </label>
            <input
              id="patient-search-input"
              type="search"
              value={searchInput}
              onChange={(e) => {
                setSearchInput(e.target.value);
                setPage(1);
              }}
              placeholder="Search by patient name or MRN..."
              className="w-full rounded-lg border border-[#CBD5E1] bg-white px-3.5 py-2 text-sm text-[#0F172A] placeholder:text-[#94A3B8] focus:border-[#1E40AF] focus:outline-none focus:ring-2 focus:ring-[#1E40AF]/15"
            />
          </div>
          {searchInput && (
            <button
              type="button"
              onClick={() => {
                setSearchInput("");
                setPage(1);
              }}
              className="rounded-lg border border-[#CBD5E1] bg-white px-3.5 py-2 text-xs font-semibold text-[#334155] hover:bg-[#F8FAFC]"
            >
              Clear Search
            </button>
          )}
        </div>
      </section>

      {listQuery.isLoading ? (
        <PatientsListSkeleton />
      ) : listQuery.isError ? (
        <StatePanel
          variant="error"
          title="Unable to Load Entitled Patients"
          description={
            listQuery.error instanceof Error
              ? listQuery.error.message
              : "Could not load your entitled patients from the server."
          }
          action={
            <button
              type="button"
              onClick={() => {
                void listQuery.refetch();
              }}
              className="rounded-lg bg-[#14243A] px-3.5 py-1.5 text-xs font-semibold text-white transition hover:bg-[#1E3352]"
            >
              Retry
            </button>
          }
        />
      ) : patients.length === 0 ? (
        <StatePanel
          variant="empty"
          title={trimmedSearch ? "No Matching Entitled Patients" : "No Entitled Patients Yet"}
          description={
            trimmedSearch
              ? "No entitled patients match your name or MRN search in this hospital."
              : "Patients appear here once they hold an active, completed, or no-show care relationship with you."
          }
          action={
            trimmedSearch ? (
              <button
                type="button"
                onClick={() => {
                  setSearchInput("");
                  setPage(1);
                }}
                className="rounded-lg bg-[#14243A] px-3.5 py-1.5 text-xs font-semibold text-white transition hover:bg-[#1E3352]"
              >
                Clear Search
              </button>
            ) : undefined
          }
        />
      ) : (
        <div className="grid gap-6 lg:grid-cols-12">
          <div className="lg:col-span-5 space-y-3">
            <ul aria-label="Entitled patient list" className="space-y-2.5">
              {patients.map((patient) => {
                const isSelected = patient.patient_id === activePatientId;
                return (
                  <li key={patient.patient_id}>
                    <button
                      type="button"
                      onClick={() => {
                        setSelectedPatientId(patient.patient_id);
                        setActiveTab("appointments");
                      }}
                      className={`w-full rounded-xl border p-4 text-left transition-all ${
                        isSelected
                          ? "border-[#1E40AF] bg-[#EFF6FF]/60 shadow-sm ring-1 ring-[#1E40AF]/20"
                          : "border-[#E5EAF0] bg-white hover:border-[#CBD5E1] hover:bg-[#F8FAFC]"
                      }`}
                    >
                      <div className="flex items-start justify-between gap-2">
                        <div>
                          <p className="text-sm font-bold text-[#0F172A]">{patient.full_name}</p>
                          <p className="mt-0.5 text-xs font-medium text-[#64748B]">
                            MRN: {patient.medical_record_number ?? "Not assigned"}
                          </p>
                        </div>
                        <StatusBadge tone={patient.is_active ? "success" : "neutral"}>
                          {patient.is_active ? "Active" : "Inactive"}
                        </StatusBadge>
                      </div>
                      <div className="mt-3 flex flex-wrap items-center justify-between gap-2 text-[11px] text-[#475569]">
                        <span>
                          {patient.appointment_count} appointment
                          {patient.appointment_count === 1 ? "" : "s"}
                          {patient.upcoming_appointments_count > 0
                            ? ` (${patient.upcoming_appointments_count} upcoming)`
                            : ""}
                        </span>
                        <span>Last visit: {formatDate(patient.last_visit_at)}</span>
                      </div>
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
                    className="rounded-md border border-[#CBD5E1] px-3 py-1.5 font-semibold text-[#334155] hover:bg-[#F8FAFC] disabled:cursor-not-allowed disabled:opacity-50"
                  >
                    Previous
                  </button>
                  <button
                    type="button"
                    disabled={page >= totalPages}
                    onClick={() => setPage((p) => Math.min(totalPages, p + 1))}
                    className="rounded-md border border-[#CBD5E1] px-3 py-1.5 font-semibold text-[#334155] hover:bg-[#F8FAFC] disabled:cursor-not-allowed disabled:opacity-50"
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
                aria-label="Loading patient clinical chart"
                className="h-96 animate-pulse rounded-xl border border-[#E5EAF0] bg-white p-6"
              />
            ) : detailQuery.isError ? (
              <StatePanel
                variant="error"
                title="Unable to Load Patient Chart"
                description={
                  detailQuery.error instanceof Error
                    ? detailQuery.error.message
                    : "Failed to retrieve clinical history for this patient."
                }
                action={
                  <button
                    type="button"
                    onClick={() => {
                      void detailQuery.refetch();
                    }}
                    className="rounded-lg bg-[#14243A] px-3.5 py-1.5 text-xs font-semibold text-white transition hover:bg-[#1E3352]"
                  >
                    Retry
                  </button>
                }
              />
            ) : detailQuery.data ? (
              <PatientChartPanel
                detail={detailQuery.data}
                activeTab={activeTab}
                onSelectTab={setActiveTab}
              />
            ) : null}
          </div>
        </div>
      )}
    </div>
  );
}
