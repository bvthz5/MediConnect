import type {
  DoctorPrescriptionAmendRequest,
  DoctorPrescriptionCreateRequest,
  DoctorPrescriptionDetailResponse,
  DoctorPrescriptionSummary,
  EligiblePrescriptionConsultationItem,
  PrescriptionItemInput,
  PrescriptionSafetyScreenResponse,
} from "@mediconnect/shared-types";
import { StatePanel, StatusBadge, useTenantContext, type BadgeTone } from "@mediconnect/ui";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useState, type FormEvent } from "react";
import { doctorApiClient } from "../../lib/api";

const PAGE_SIZE = 10;

interface MedicineDraftRow {
  rowKey: number;
  medication_name: string;
  dosage: string;
  frequency: string;
  duration: string;
  instructions: string;
}

function createEmptyMedicineRow(rowKey: number): MedicineDraftRow {
  return {
    rowKey,
    medication_name: "",
    dosage: "",
    frequency: "",
    duration: "",
    instructions: "",
  };
}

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

function getPrescriptionTone(status: string): BadgeTone {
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

function validateAndNormalizeMedicines(rows: MedicineDraftRow[]): {
  items: PrescriptionItemInput[] | null;
  error: string | null;
} {
  if (rows.length === 0) {
    return { items: null, error: "Add at least one medicine before continuing." };
  }
  const normalized: PrescriptionItemInput[] = [];
  for (let idx = 0; idx < rows.length; idx += 1) {
    const row = rows[idx]!;
    const name = row.medication_name.trim();
    const dosage = row.dosage.trim();
    const frequency = row.frequency.trim();
    if (!name || !dosage || !frequency) {
      return {
        items: null,
        error: `Medicine #${idx + 1} requires medicine name, dosage, and frequency.`,
      };
    }
    normalized.push({
      medication_name: name,
      dosage,
      frequency,
      duration: row.duration.trim() || null,
      instructions: row.instructions.trim() || null,
    });
  }
  return { items: normalized, error: null };
}

function analyzeMedicationSafety(
  rows: MedicineDraftRow[],
  existingPrescriptions: DoctorPrescriptionSummary[],
  patientId: number | null,
): string[] {
  const warnings: string[] = [];
  const seenInDraft = new Map<string, number>();

  rows.forEach((row, idx) => {
    const normalized = row.medication_name.trim().toLowerCase();
    if (!normalized) return;
    const prevIdx = seenInDraft.get(normalized);
    if (prevIdx !== undefined) {
      warnings.push(
        `Duplicate medication in draft: "${row.medication_name.trim()}" appears in lines #${prevIdx + 1} and #${idx + 1}.`,
      );
    } else {
      seenInDraft.set(normalized, idx);
    }
  });

  if (patientId !== null) {
    const activeRx = existingPrescriptions.filter(
      (rx) => rx.patient_id === patientId && rx.prescription_status === "Issued",
    );
    for (const [medLower] of seenInDraft) {
      const matchingRx = activeRx.find((rx) =>
        rx.items.some((item) => item.medication_name.trim().toLowerCase() === medLower),
      );
      if (matchingRx) {
        const displayName =
          rows.find((r) => r.medication_name.trim().toLowerCase() === medLower)?.medication_name.trim() ??
          medLower;
        warnings.push(
          `Active overlap: "${displayName}" is already prescribed on Issued Rx ${matchingRx.prescription_number}.`,
        );
      }
    }
  }

  return warnings;
}

function MedicationSafetyBanner({ warnings }: { warnings: string[] }) {
  return (
    <div className="space-y-2">
      {warnings.length > 0 && (
        <div
          role="alert"
          aria-label="Medication safety warnings"
          className="rounded-lg border border-amber-300 bg-amber-50 px-3.5 py-2.5 text-xs text-amber-950"
        >
          <p className="font-bold text-amber-900">Duplicate Medication Warning</p>
          <ul className="mt-1 list-disc space-y-0.5 pl-4">
            {warnings.map((w, idx) => (
              <li key={idx}>{w}</li>
            ))}
          </ul>
        </div>
      )}
      <div className="rounded-lg border border-[#E2E8F0] bg-[#F8FAFC] px-3.5 py-2 text-[11px] text-[#475569]">
        <span className="font-semibold text-[#0F172A]">Clinical Safety Notice:</span> Automated
        allergy and drug-drug interaction screening is not active because patient allergy and
        formulary records are not yet configured in MediConnect. Verify patient allergies and
        interactions clinically before issuing.
      </div>
    </div>
  );
}

function PrescriptionsSkeleton() {
  return (
    <div role="status" aria-label="Loading prescriptions" className="space-y-4 animate-pulse">
      <div className="grid gap-4 sm:grid-cols-4">
        {[1, 2, 3, 4].map((item) => (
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

interface MedicineRowsEditorProps {
  idPrefix: string;
  rows: MedicineDraftRow[];
  onChangeRow: (rowKey: number, field: keyof Omit<MedicineDraftRow, "rowKey">, value: string) => void;
  onAddRow: () => void;
  onRemoveRow: (rowKey: number) => void;
}

function MedicineRowsEditor({
  idPrefix,
  rows,
  onChangeRow,
  onAddRow,
  onRemoveRow,
}: MedicineRowsEditorProps) {
  return (
    <div className="space-y-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h3 className="text-xs font-semibold uppercase tracking-wide text-[#475569]">
          Medicines ({rows.length})
        </h3>
        <button
          type="button"
          onClick={onAddRow}
          className="rounded-lg border border-[#0B6F70] bg-white px-3 py-1.5 text-xs font-semibold text-[#0B6F70] hover:bg-[#EAF7F5]"
        >
          Add Medicine
        </button>
      </div>

      {rows.map((row, index) => (
        <div
          key={row.rowKey}
          className="rounded-lg border border-[#CBD5E1] bg-white p-3.5 space-y-3"
        >
          <div className="flex items-center justify-between gap-2">
            <span className="text-xs font-bold text-[#0F172A]">Medicine #{index + 1}</span>
            {rows.length > 1 && (
              <button
                type="button"
                onClick={() => onRemoveRow(row.rowKey)}
                aria-label={`Remove Medicine #${index + 1}`}
                className="rounded border border-rose-200 bg-rose-50 px-2.5 py-1 text-[11px] font-semibold text-rose-700 hover:bg-rose-100"
              >
                Remove
              </button>
            )}
          </div>

          <div className="grid gap-3 sm:grid-cols-3">
            <div>
              <label
                htmlFor={`${idPrefix}-name-${row.rowKey}`}
                className="block text-[11px] font-semibold text-[#334155]"
              >
                Medicine Name *
              </label>
              <input
                id={`${idPrefix}-name-${row.rowKey}`}
                type="text"
                maxLength={200}
                value={row.medication_name}
                onChange={(e) => onChangeRow(row.rowKey, "medication_name", e.target.value)}
                placeholder="e.g., Amoxicillin"
                className="mt-1 w-full rounded-md border border-[#CBD5E1] px-2.5 py-1.5 text-xs text-[#0F172A]"
              />
            </div>

            <div>
              <label
                htmlFor={`${idPrefix}-dosage-${row.rowKey}`}
                className="block text-[11px] font-semibold text-[#334155]"
              >
                Dosage *
              </label>
              <input
                id={`${idPrefix}-dosage-${row.rowKey}`}
                type="text"
                maxLength={100}
                value={row.dosage}
                onChange={(e) => onChangeRow(row.rowKey, "dosage", e.target.value)}
                placeholder="e.g., 500 mg"
                className="mt-1 w-full rounded-md border border-[#CBD5E1] px-2.5 py-1.5 text-xs text-[#0F172A]"
              />
            </div>

            <div>
              <label
                htmlFor={`${idPrefix}-frequency-${row.rowKey}`}
                className="block text-[11px] font-semibold text-[#334155]"
              >
                Frequency *
              </label>
              <input
                id={`${idPrefix}-frequency-${row.rowKey}`}
                type="text"
                maxLength={100}
                value={row.frequency}
                onChange={(e) => onChangeRow(row.rowKey, "frequency", e.target.value)}
                placeholder="e.g., Twice daily (BID)"
                className="mt-1 w-full rounded-md border border-[#CBD5E1] px-2.5 py-1.5 text-xs text-[#0F172A]"
              />
            </div>
          </div>

          <div className="grid gap-3 sm:grid-cols-2">
            <div>
              <label
                htmlFor={`${idPrefix}-duration-${row.rowKey}`}
                className="block text-[11px] font-semibold text-[#334155]"
              >
                Duration (Optional)
              </label>
              <input
                id={`${idPrefix}-duration-${row.rowKey}`}
                type="text"
                maxLength={100}
                value={row.duration}
                onChange={(e) => onChangeRow(row.rowKey, "duration", e.target.value)}
                placeholder="e.g., 7 days"
                className="mt-1 w-full rounded-md border border-[#CBD5E1] px-2.5 py-1.5 text-xs text-[#0F172A]"
              />
            </div>

            <div>
              <label
                htmlFor={`${idPrefix}-instructions-${row.rowKey}`}
                className="block text-[11px] font-semibold text-[#334155]"
              >
                Instructions (Optional)
              </label>
              <input
                id={`${idPrefix}-instructions-${row.rowKey}`}
                type="text"
                maxLength={500}
                value={row.instructions}
                onChange={(e) => onChangeRow(row.rowKey, "instructions", e.target.value)}
                placeholder="e.g., Take after food"
                className="mt-1 w-full rounded-md border border-[#CBD5E1] px-2.5 py-1.5 text-xs text-[#0F172A]"
              />
            </div>
          </div>
        </div>
      ))}
    </div>
  );
}

interface PrescriptionComposerModalProps {
  hospitalId: number;
  eligibleConsultations: EligiblePrescriptionConsultationItem[];
  existingPrescriptions: DoctorPrescriptionSummary[];
  isLoadingConsultations: boolean;
  isSubmitting: boolean;
  submitError: string | null;
  onCancel: () => void;
  onIssue: (payload: DoctorPrescriptionCreateRequest) => void;
}

function getRxDraftKey(hospitalId: number, consultationId: number): string {
  return `mediconnect.doctor.rx_draft.${hospitalId}.${consultationId}`;
}

function readRxDraft(hospitalId: number, consultationId: number | null): MedicineDraftRow[] | null {
  if (consultationId === null) return null;
  try {
    const raw = window.sessionStorage?.getItem(getRxDraftKey(hospitalId, consultationId));
    if (!raw) return null;
    const parsed = JSON.parse(raw) as MedicineDraftRow[];
    if (!Array.isArray(parsed) || parsed.length === 0) return null;
    return parsed.map((row, idx) => ({
      rowKey: typeof row.rowKey === "number" ? row.rowKey : idx + 1,
      medication_name: typeof row.medication_name === "string" ? row.medication_name : "",
      dosage: typeof row.dosage === "string" ? row.dosage : "",
      frequency: typeof row.frequency === "string" ? row.frequency : "",
      duration: typeof row.duration === "string" ? row.duration : "",
      instructions: typeof row.instructions === "string" ? row.instructions : "",
    }));
  } catch {
    return null;
  }
}

function PrescriptionComposerPanel({
  hospitalId,
  eligibleConsultations,
  existingPrescriptions,
  isLoadingConsultations,
  isSubmitting,
  submitError,
  onCancel,
  onIssue,
}: PrescriptionComposerModalProps) {
  const [selectedConsultationId, setSelectedConsultationId] = useState<number | null>(
    eligibleConsultations[0]?.consultation_id ?? null,
  );
  const initialConsultId = selectedConsultationId ?? eligibleConsultations[0]?.consultation_id ?? null;
  const [rows, setRows] = useState<MedicineDraftRow[]>(
    () => readRxDraft(hospitalId, initialConsultId) ?? [createEmptyMedicineRow(1)],
  );
  const [nextRowKey, setNextRowKey] = useState(() => rows.length + 2);
  const [draftSavedAt, setDraftSavedAt] = useState<string | null>(null);
  const [formError, setFormError] = useState<string | null>(null);
  const [reviewItems, setReviewItems] = useState<PrescriptionItemInput[] | null>(null);
  const [safetyReport, setSafetyReport] = useState<PrescriptionSafetyScreenResponse | null>(null);
  const [safetyAck, setSafetyAck] = useState("");

  const selectedConsultation =
    eligibleConsultations.find((c) => c.consultation_id === selectedConsultationId) ??
    eligibleConsultations[0] ??
    null;

  const patientAllergiesQuery = useQuery({
    queryKey: ["doctor-patient-allergies", selectedConsultation?.patient_id ?? null],
    queryFn: () => doctorApiClient.getPatientAllergies(selectedConsultation!.patient_id),
    enabled: selectedConsultation !== null,
    retry: false,
  });

  const screenMutation = useMutation({
    mutationFn: (payload: DoctorPrescriptionCreateRequest) =>
      doctorApiClient.screenPrescriptionSafety(payload),
    onSuccess: (report) => {
      setSafetyReport(report);
    },
    onError: () => {
      setSafetyReport(null);
    },
  });

  useEffect(() => {
    if (!selectedConsultation) return;
    const hasContent = rows.some(
      (r) =>
        r.medication_name.trim() ||
        r.dosage.trim() ||
        r.frequency.trim() ||
        r.duration.trim() ||
        r.instructions.trim(),
    );
    if (!hasContent) return;
    const timer = window.setTimeout(() => {
      try {
        window.sessionStorage?.setItem(
          getRxDraftKey(hospitalId, selectedConsultation.consultation_id),
          JSON.stringify(rows),
        );
        setDraftSavedAt(
          new Date().toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" }),
        );
      } catch {
        // Ignore storage quota errors
      }
    }, 300);
    return () => window.clearTimeout(timer);
  }, [hospitalId, selectedConsultation, rows]);

  const safetyWarnings = analyzeMedicationSafety(
    rows,
    existingPrescriptions,
    selectedConsultation?.patient_id ?? null,
  );

  const handleDiscardDraft = () => {
    if (selectedConsultation) {
      try {
        window.sessionStorage?.removeItem(
          getRxDraftKey(hospitalId, selectedConsultation.consultation_id),
        );
      } catch {
        // Ignore
      }
    }
    setRows([createEmptyMedicineRow(1)]);
    setNextRowKey(2);
    setDraftSavedAt(null);
    setFormError(null);
    setReviewItems(null);
  };

  const handleReviewSubmit = (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    if (!selectedConsultation) {
      setFormError("Select an Open or Completed consultation first.");
      return;
    }
    const check = validateAndNormalizeMedicines(rows);
    if (check.error || !check.items) {
      setFormError(check.error);
      return;
    }
    setFormError(null);
    setSafetyAck("");
    setReviewItems(check.items);
    if (typeof doctorApiClient.screenPrescriptionSafety === "function") {
      screenMutation.mutate({
        consultation_id: selectedConsultation.consultation_id,
        items: check.items,
      });
    }
  };

  return (
    <section className="rounded-xl border border-[#CBD5E1] bg-[#F8FAFC] p-5 shadow-sm space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[#E2E8F0] pb-3">
        <div>
          <h2 className="text-base font-bold text-[#0F172A]">Issue Electronic Prescription</h2>
          <p className="mt-0.5 text-xs text-[#64748B]">
            Select an Open or Completed consultation, add ordered medicines, and review carefully
            before issuing.
          </p>
        </div>
        <button
          type="button"
          onClick={onCancel}
          className="rounded-lg border border-[#CBD5E1] bg-white px-3 py-1.5 text-xs font-semibold text-[#334155] hover:bg-slate-50"
        >
          Close Composer
        </button>
      </div>

      {isLoadingConsultations ? (
        <p className="text-xs text-[#64748B]">Loading eligible consultations...</p>
      ) : eligibleConsultations.length === 0 ? (
        <StatePanel
          variant="empty"
          title="No Eligible Consultations Found"
          description="Start an Open or Completed consultation first before issuing an electronic prescription."
        />
      ) : reviewItems && selectedConsultation ? (
        <div className="space-y-4 rounded-xl border border-[#1E40AF]/30 bg-white p-5">
          <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[#E2E8F0] pb-3">
            <div>
              <h3 className="text-sm font-bold text-[#0F172A]">
                Review Prescription Before Issuing
              </h3>
              <p className="mt-0.5 text-xs text-[#64748B]">
                Once issued, medicine rows cannot be altered directly; future changes create a formal
                superseding amendment.
              </p>
            </div>
            <StatusBadge tone="info">Final Review</StatusBadge>
          </div>

          <div className="rounded-lg border border-[#E2E8F0] bg-[#F8FAFC] p-3.5 text-xs">
            <p className="font-semibold text-[#0F172A]">
              Patient: {selectedConsultation.patient_name} (MRN:{" "}
              {selectedConsultation.medical_record_number ?? "Not assigned"})
            </p>
            <p className="mt-1 text-[#475569]">
              Consultation #{selectedConsultation.consultation_id} &middot;{" "}
              {selectedConsultation.consultation_status} &middot;{" "}
              {formatDate(selectedConsultation.slot_date)}{" "}
              {formatTimeShort(selectedConsultation.start_time)} (
              {selectedConsultation.appointment_mode})
            </p>
          </div>

          <ol className="space-y-2">
            {reviewItems.map((item, idx) => (
              <li
                key={idx}
                className="rounded-lg border border-[#E2E8F0] bg-[#F8FAFC] px-3.5 py-2.5 text-xs"
              >
                <p className="font-semibold text-[#0F172A]">
                  {idx + 1}. {item.medication_name} &mdash; {item.dosage}
                </p>
                <p className="mt-0.5 text-[#475569]">
                  Frequency: {item.frequency}
                  {item.duration ? ` · Duration: ${item.duration}` : ""}
                </p>
                {item.instructions && (
                  <p className="mt-0.5 text-[#64748B]">Instructions: {item.instructions}</p>
                )}
              </li>
            ))}
          </ol>

          {submitError && (
            <StatePanel
              variant="error"
              title="Unable to Issue Prescription"
              description={submitError}
            />
          )}

          <MedicationSafetyBanner warnings={safetyWarnings} />

          {screenMutation.isPending && (
            <p className="text-xs text-[#64748B]">Running backend medication safety screening...</p>
          )}

          {safetyReport && (
            <div className="space-y-2.5 rounded-xl border border-[#CBD5E1] bg-[#F8FAFC] p-4 text-xs">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <span className="font-semibold text-[#0F172A]">
                  Backend Safety Screening ({safetyReport.knowledge_base_status})
                </span>
                <StatusBadge
                  tone={safetyReport.screening_complete ? "success" : "warning"}
                >
                  {safetyReport.screening_complete
                    ? `${safetyReport.knowledge_base_source ?? "KB"} v${safetyReport.knowledge_base_version ?? "1"}`
                    : "Screening Incomplete"}
                </StatusBadge>
              </div>
              {safetyReport.screening_notice && (
                <p className="text-[#475569]">{safetyReport.screening_notice}</p>
              )}
              {safetyReport.warnings.length > 0 && (
                <ul className="space-y-1.5">
                  {safetyReport.warnings.map((w, idx) => (
                    <li
                      key={idx}
                      className={`rounded-lg border p-2.5 ${
                        w.requires_acknowledgement
                          ? "border-rose-300 bg-rose-50 text-rose-950"
                          : "border-amber-200 bg-amber-50 text-amber-950"
                      }`}
                    >
                      <p className="font-semibold">
                        [{w.severity}] {w.warning_category}
                        {w.affected_medications.length > 0
                          ? ` · ${w.affected_medications.join(", ")}`
                          : ""}
                      </p>
                      <p className="mt-0.5">{w.explanation}</p>
                      <p className="mt-0.5 text-[10px] opacity-80">Source: {w.clinical_source}</p>
                    </li>
                  ))}
                </ul>
              )}
              {safetyReport.warnings.some((w) => w.requires_acknowledgement) && (
                <div className="pt-1">
                  <label
                    htmlFor="rx-safety-ack"
                    className="block font-semibold text-rose-900"
                  >
                    Clinical Acknowledgement Required *
                  </label>
                  <input
                    id="rx-safety-ack"
                    type="text"
                    value={safetyAck}
                    onChange={(e) => setSafetyAck(e.target.value)}
                    placeholder="Document clinical rationale before overriding severe warning..."
                    className="mt-1 w-full rounded-lg border border-rose-300 bg-white px-3 py-1.5 text-xs"
                  />
                </div>
              )}
            </div>
          )}

          <div className="flex flex-wrap justify-end gap-2">
            <button
              type="button"
              disabled={isSubmitting}
              onClick={() => setReviewItems(null)}
              className="rounded-lg border border-[#CBD5E1] bg-white px-3.5 py-2 text-xs font-semibold text-[#334155]"
            >
              Back to Edit
            </button>
            <button
              type="button"
              disabled={
                isSubmitting ||
                (Boolean(safetyReport?.warnings.some((w) => w.requires_acknowledgement)) &&
                  !safetyAck.trim())
              }
              onClick={() =>
                onIssue({
                  consultation_id: selectedConsultation.consultation_id,
                  items: reviewItems,
                  ...(safetyAck.trim() ? { safety_acknowledgement: safetyAck.trim() } : {}),
                })
              }
              className="rounded-lg bg-[#0B6F70] px-4 py-2 text-xs font-semibold text-white hover:bg-[#075557] disabled:opacity-60"
            >
              {isSubmitting ? "Issuing Prescription..." : "Confirm & Issue Prescription"}
            </button>
          </div>
        </div>
      ) : (
        <form onSubmit={handleReviewSubmit} className="space-y-4">
          <div>
            <label
              htmlFor="rx-consultation-select"
              className="block text-xs font-semibold text-[#0F172A]"
            >
              Consultation *
            </label>
            <select
              id="rx-consultation-select"
              value={selectedConsultation?.consultation_id ?? ""}
              onChange={(e) => setSelectedConsultationId(Number(e.target.value))}
              className="mt-1.5 w-full rounded-lg border border-[#CBD5E1] bg-white px-3 py-2 text-xs font-medium text-[#0F172A]"
            >
              {eligibleConsultations.map((c) => (
                <option key={c.consultation_id} value={c.consultation_id}>
                  #{c.consultation_id} · {c.patient_name} ({c.medical_record_number ?? "No MRN"}) ·{" "}
                  {c.consultation_status} · {formatDate(c.slot_date)}
                </option>
              ))}
            </select>
          </div>

          {selectedConsultation && (
            <div className="space-y-2">
              <div className="rounded-lg border border-[#E2E8F0] bg-white px-3.5 py-2.5 text-xs text-[#475569]">
                <span className="font-semibold text-[#0F172A]">
                  {selectedConsultation.patient_name}
                </span>{" "}
                &middot; MRN: {selectedConsultation.medical_record_number ?? "Not assigned"} &middot;
                DOB: {formatDate(selectedConsultation.date_of_birth)} &middot; Consultation:{" "}
                {selectedConsultation.consultation_status} (Existing Rx:{" "}
                {selectedConsultation.existing_prescription_count})
              </div>
              {patientAllergiesQuery.data && (
                <div className="space-y-2">
                  <div className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-[#E2E8F0] bg-white px-3.5 py-2 text-xs">
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="font-semibold text-[#0F172A]">Patient Allergy Status:</span>
                      <StatusBadge
                        tone={
                          patientAllergiesQuery.data.allergy_status === "NoKnownAllergies"
                            ? "success"
                            : patientAllergiesQuery.data.allergy_status === "KnownAllergies"
                              ? "danger"
                              : "warning"
                        }
                      >
                        {patientAllergiesQuery.data.allergy_status}
                      </StatusBadge>
                    </div>
                    {patientAllergiesQuery.data.items.filter((a) => a.is_active).length > 0 && (
                      <span className="text-rose-800 font-medium">
                        Active:{" "}
                        {patientAllergiesQuery.data.items
                          .filter((a) => a.is_active)
                          .map((a) => `${a.allergen_name} (${a.severity})`)
                          .join(", ")}
                      </span>
                    )}
                  </div>
                  {patientAllergiesQuery.data.allergy_status === "NotAssessed" && (
                    <div
                      role="status"
                      className="rounded-lg border border-amber-300 bg-amber-50 px-3.5 py-2 text-xs text-amber-900"
                    >
                      <span className="font-semibold">Warning:</span> Patient allergies are{" "}
                      <strong>Not Assessed</strong>. Do not assume an empty allergy list means No
                      Known Allergies.
                    </div>
                  )}
                </div>
              )}
            </div>
          )}

          <MedicineRowsEditor
            idPrefix="create-rx"
            rows={rows}
            onChangeRow={(rowKey, field, val) =>
              setRows((prev) =>
                prev.map((r) => (r.rowKey === rowKey ? { ...r, [field]: val } : r)),
              )
            }
            onAddRow={() => {
              const key = nextRowKey;
              setNextRowKey((k) => k + 1);
              setRows((prev) => [...prev, createEmptyMedicineRow(key)]);
            }}
            onRemoveRow={(rowKey) => setRows((prev) => prev.filter((r) => r.rowKey !== rowKey))}
          />

          {(formError || submitError) && (
            <StatePanel
              variant="error"
              title="Prescription Validation Error"
              description={formError ?? submitError ?? "Please check your medicine entries."}
            />
          )}

          <MedicationSafetyBanner warnings={safetyWarnings} />

          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex items-center gap-2 text-[11px] text-[#64748B]">
              {draftSavedAt && <span>Draft autosaved at {draftSavedAt}</span>}
              <button
                type="button"
                onClick={handleDiscardDraft}
                className="font-semibold text-[#475569] underline hover:text-[#0F172A]"
              >
                Discard Draft
              </button>
            </div>
            <div className="flex justify-end gap-2">
              <button
                type="button"
                onClick={onCancel}
                className="rounded-lg border border-[#CBD5E1] bg-white px-3.5 py-2 text-xs font-semibold text-[#334155]"
              >
                Cancel
              </button>
              <button
                type="submit"
                className="rounded-lg bg-[#1E40AF] px-4 py-2 text-xs font-semibold text-white hover:bg-[#1E3A8A]"
              >
                Review Prescription
              </button>
            </div>
          </div>
        </form>
      )}
    </section>
  );
}

interface PrescriptionDetailPanelProps {
  detail: DoctorPrescriptionDetailResponse;
  onSelectPrescription: (prescriptionId: number) => void;
  onAmend: (prescriptionId: number, payload: DoctorPrescriptionAmendRequest) => void;
  onWithdraw: (prescriptionId: number, withdrawalReason: string | null) => void;
  isAmending: boolean;
  isWithdrawing: boolean;
  actionSuccess: string | null;
  actionError: string | null;
}

function PrescriptionDetailPanel({
  detail,
  onSelectPrescription,
  onAmend,
  onWithdraw,
  isAmending,
  isWithdrawing,
  actionSuccess,
  actionError,
}: PrescriptionDetailPanelProps) {
  const [amendMode, setAmendMode] = useState(false);
  const [amendReason, setAmendReason] = useState("");
  const [amendNextKey, setAmendNextKey] = useState(detail.items.length + 10);
  const [amendRows, setAmendRows] = useState<MedicineDraftRow[]>(() =>
    detail.items.map((item, idx) => ({
      rowKey: idx + 1,
      medication_name: item.medication_name,
      dosage: item.dosage,
      frequency: item.frequency,
      duration: item.duration ?? "",
      instructions: item.instructions ?? "",
    })),
  );
  const [amendError, setAmendError] = useState<string | null>(null);
  const [confirmWithdrawOpen, setConfirmWithdrawOpen] = useState(false);
  const [withdrawReason, setWithdrawReason] = useState("");
  const [isDownloadingPdf, setIsDownloadingPdf] = useState(false);
  const [pdfError, setPdfError] = useState<string | null>(null);
  const [referenceCopied, setReferenceCopied] = useState(false);

  const isIssued = detail.prescription_status === "Issued";

  const handleDownloadPdf = async () => {
    setIsDownloadingPdf(true);
    setPdfError(null);
    try {
      const blob = await doctorApiClient.downloadDoctorPrescriptionPdf(detail.prescription_id);
      const url = URL.createObjectURL(blob);
      const link = document.createElement("a");
      link.href = url;
      link.download = `${detail.prescription_number}.pdf`;
      document.body.appendChild(link);
      link.click();
      link.remove();
      URL.revokeObjectURL(url);
    } catch (err) {
      setPdfError(
        err instanceof Error ? err.message : "Unable to generate prescription PDF. Please retry.",
      );
    } finally {
      setIsDownloadingPdf(false);
    }
  };

  const handleCopyReference = async () => {
    const refText = `${detail.prescription_number} (${detail.hospital_name})`;
    try {
      await navigator.clipboard?.writeText(refText);
      setReferenceCopied(true);
      window.setTimeout(() => setReferenceCopied(false), 2500);
    } catch {
      setReferenceCopied(false);
    }
  };

  const handleSubmitAmend = (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    const check = validateAndNormalizeMedicines(amendRows);
    if (check.error || !check.items) {
      setAmendError(check.error);
      return;
    }
    setAmendError(null);
    onAmend(detail.prescription_id, {
      items: check.items,
      amendment_reason: amendReason.trim() || null,
    });
  };

  return (
    <div className="space-y-5">
      <section className="rounded-xl border border-[#E5EAF0] bg-white p-6 shadow-sm">
        <div className="flex flex-wrap items-start justify-between gap-3 border-b border-[#E5EAF0] pb-4">
          <div>
            <div className="flex flex-wrap items-center gap-2.5">
              <h2 className="text-lg font-bold tracking-tight text-[#0F172A]">
                {detail.prescription_number}
              </h2>
              <StatusBadge tone={getPrescriptionTone(detail.prescription_status)}>
                {detail.prescription_status}
              </StatusBadge>
              {detail.supersedes_prescription_id && (
                <StatusBadge tone="info">
                  Amendment of #{detail.supersedes_prescription_id}
                </StatusBadge>
              )}
            </div>
            <p className="mt-1 text-xs text-[#64748B]">
              Patient: <span className="font-semibold text-[#0F172A]">{detail.patient_name}</span>{" "}
              &middot; MRN: {detail.medical_record_number ?? "Not assigned"} &middot; DOB:{" "}
              {formatDate(detail.date_of_birth)}
            </p>
            <p className="mt-0.5 text-xs text-[#64748B]">
              Consultation #{detail.consultation_id} ({detail.consultation_status}) &middot;{" "}
              {formatDate(detail.slot_date)} {formatTimeShort(detail.start_time)} (
              {detail.appointment_mode})
            </p>
          </div>
          <span className="inline-flex items-center rounded-full border border-[#DBEAFE] bg-[#EFF6FF] px-3 py-1 text-[11px] font-semibold text-[#1E40AF]">
            Access Audited
          </span>
        </div>

        <dl className="mt-4 grid gap-3 rounded-lg border border-[#E2E8F0] bg-[#F8FAFC] p-3.5 text-xs sm:grid-cols-3">
          <div>
            <dt className="font-medium text-[#64748B]">Prescribing Clinician</dt>
            <dd className="mt-0.5 font-semibold text-[#0F172A]">{detail.doctor_name}</dd>
          </div>
          <div>
            <dt className="font-medium text-[#64748B]">Hospital</dt>
            <dd className="mt-0.5 font-semibold text-[#0F172A]">{detail.hospital_name}</dd>
          </div>
          <div>
            <dt className="font-medium text-[#64748B]">Prescribed Date</dt>
            <dd className="mt-0.5 font-semibold text-[#0F172A]">
              {formatDateTime(detail.prescribed_at)}
            </dd>
          </div>
        </dl>

        {actionSuccess && (
          <div className="mt-4">
            <StatePanel
              variant="success"
              title="Prescription Updated"
              description={actionSuccess}
            />
          </div>
        )}
        {actionError && (
          <div className="mt-4">
            <StatePanel
              variant="error"
              title="Prescription Action Failed"
              description={actionError}
            />
          </div>
        )}

        <div className="mt-5 space-y-2.5">
          <h3 className="text-sm font-semibold text-[#0F172A]">
            Prescribed Medicines (Read-Only Record · {detail.items.length})
          </h3>
          {detail.items.map((item) => (
            <div
              key={item.prescription_item_id}
              className="rounded-lg border border-[#E2E8F0] bg-[#F8FAFC] px-4 py-3"
            >
              <p className="text-xs font-bold text-[#0F172A]">
                {item.display_order}. {item.medication_name} &mdash; {item.dosage}
              </p>
              <p className="mt-0.5 text-xs text-[#475569]">
                Frequency: {item.frequency}
                {item.duration ? ` · Duration: ${item.duration}` : ""}
              </p>
              {item.instructions && (
                <p className="mt-0.5 text-[11px] text-[#64748B]">
                  Instructions: {item.instructions}
                </p>
              )}
            </div>
          ))}
        </div>

        <div className="mt-5 flex flex-wrap items-center gap-2.5 border-t border-[#E5EAF0] pt-4 print:hidden">
          <button
            type="button"
            disabled={isDownloadingPdf}
            onClick={() => void handleDownloadPdf()}
            className="rounded-lg border border-[#0B6F70] bg-white px-3.5 py-2 text-xs font-semibold text-[#0B6F70] hover:bg-[#EAF7F5] disabled:opacity-60"
          >
            {isDownloadingPdf ? "Generating PDF..." : "Download PDF"}
          </button>
          <button
            type="button"
            onClick={() => window.print()}
            className="rounded-lg border border-[#CBD5E1] bg-white px-3.5 py-2 text-xs font-semibold text-[#334155] hover:bg-slate-50"
          >
            Print Prescription
          </button>
          <button
            type="button"
            onClick={() => void handleCopyReference()}
            className="rounded-lg border border-[#CBD5E1] bg-white px-3.5 py-2 text-xs font-semibold text-[#334155] hover:bg-slate-50"
          >
            {referenceCopied ? "Reference Copied" : "Copy Rx Reference"}
          </button>
          {isIssued && (
            <>
              <button
                type="button"
                onClick={() => {
                  setAmendMode((prev) => !prev);
                  setConfirmWithdrawOpen(false);
                  setAmendError(null);
                }}
                className="rounded-lg bg-[#1E40AF] px-3.5 py-2 text-xs font-semibold text-white hover:bg-[#1E3A8A]"
              >
                {amendMode ? "Close Amendment Builder" : "Amend Prescription"}
              </button>
              <button
                type="button"
                onClick={() => {
                  setConfirmWithdrawOpen((prev) => !prev);
                  setAmendMode(false);
                }}
                className="rounded-lg border border-rose-300 bg-rose-50 px-3.5 py-2 text-xs font-semibold text-rose-800 hover:bg-rose-100"
              >
                Withdraw Prescription
              </button>
            </>
          )}
        </div>

        {pdfError && (
          <div className="mt-3">
            <StatePanel variant="error" title="PDF Export Failed" description={pdfError} />
          </div>
        )}

        <p className="mt-3 text-[11px] text-[#64748B] print:hidden">
          Secure Sharing: Issued prescriptions are automatically available to the patient in their
          authenticated MediConnect Patient Portal and via audited PDF download.
        </p>

        {confirmWithdrawOpen && isIssued && (
          <div
            role="dialog"
            aria-label="Confirm prescription withdrawal"
            className="mt-4 space-y-3 rounded-xl border border-rose-200 bg-rose-50/70 p-4"
          >
            <h4 className="text-xs font-bold text-rose-900">Confirm Prescription Withdrawal</h4>
            <p className="text-xs text-rose-800">
              {detail.prescription_number} will be marked <strong>Withdrawn</strong>. All existing
              medicine records remain permanently preserved for clinical audit traceability.
            </p>
            <div>
              <label
                htmlFor="withdraw-reason-input"
                className="block text-[11px] font-semibold text-rose-900"
              >
                Withdrawal Reason (Optional)
              </label>
              <input
                id="withdraw-reason-input"
                type="text"
                maxLength={300}
                value={withdrawReason}
                onChange={(e) => setWithdrawReason(e.target.value)}
                placeholder="Reason for withdrawing this prescription..."
                className="mt-1 w-full rounded-md border border-rose-200 bg-white px-3 py-1.5 text-xs text-[#0F172A]"
              />
            </div>
            <div className="flex flex-wrap gap-2">
              <button
                type="button"
                disabled={isWithdrawing}
                onClick={() =>
                  onWithdraw(detail.prescription_id, withdrawReason.trim() || null)
                }
                className="rounded-lg bg-rose-700 px-3.5 py-2 text-xs font-semibold text-white hover:bg-rose-800 disabled:opacity-60"
              >
                {isWithdrawing ? "Withdrawing..." : "Confirm Withdrawal"}
              </button>
              <button
                type="button"
                disabled={isWithdrawing}
                onClick={() => setConfirmWithdrawOpen(false)}
                className="rounded-lg border border-rose-200 bg-white px-3.5 py-2 text-xs font-semibold text-rose-900"
              >
                Cancel
              </button>
            </div>
          </div>
        )}

        {amendMode && isIssued && (
          <form
            onSubmit={handleSubmitAmend}
            className="mt-4 space-y-4 rounded-xl border border-[#1E40AF]/25 bg-[#EFF6FF]/40 p-4"
          >
            <div>
              <h4 className="text-sm font-bold text-[#0F172A]">
                Create Formal Amendment (Supersedes {detail.prescription_number})
              </h4>
              <p className="mt-0.5 text-xs text-[#475569]">
                This creates a new Issued prescription linked to {detail.prescription_number} and
                marks the original record Amended without deleting or overwriting original
                medicines.
              </p>
            </div>

            <div>
              <label
                htmlFor="amend-reason-input"
                className="block text-[11px] font-semibold text-[#0F172A]"
              >
                Amendment Reason (Optional)
              </label>
              <input
                id="amend-reason-input"
                type="text"
                maxLength={300}
                value={amendReason}
                onChange={(e) => setAmendReason(e.target.value)}
                placeholder="Reason for dose/medication change..."
                className="mt-1 w-full rounded-md border border-[#CBD5E1] bg-white px-3 py-1.5 text-xs text-[#0F172A]"
              />
            </div>

            <MedicineRowsEditor
              idPrefix="amend-rx"
              rows={amendRows}
              onChangeRow={(rowKey, field, val) =>
                setAmendRows((prev) =>
                  prev.map((r) => (r.rowKey === rowKey ? { ...r, [field]: val } : r)),
                )
              }
              onAddRow={() => {
                const key = amendNextKey;
                setAmendNextKey((k) => k + 1);
                setAmendRows((prev) => [...prev, createEmptyMedicineRow(key)]);
              }}
              onRemoveRow={(rowKey) =>
                setAmendRows((prev) => prev.filter((r) => r.rowKey !== rowKey))
              }
            />

            {amendError && (
              <StatePanel
                variant="error"
                title="Invalid Amendment"
                description={amendError}
              />
            )}

            <div className="flex flex-wrap justify-end gap-2">
              <button
                type="button"
                onClick={() => setAmendMode(false)}
                className="rounded-lg border border-[#CBD5E1] bg-white px-3.5 py-2 text-xs font-semibold text-[#334155]"
              >
                Cancel
              </button>
              <button
                type="submit"
                disabled={isAmending}
                className="rounded-lg bg-[#1E40AF] px-4 py-2 text-xs font-semibold text-white hover:bg-[#1E3A8A] disabled:opacity-60"
              >
                {isAmending ? "Issuing Amendment..." : "Confirm & Issue Amendment"}
              </button>
            </div>
          </form>
        )}
      </section>

      <section className="rounded-xl border border-[#E5EAF0] bg-white p-6 shadow-sm">
        <h3 className="text-base font-semibold text-[#0F172A]">
          Amendment History ({detail.amendment_history.length})
        </h3>
        <ul className="mt-3 space-y-2">
          {detail.amendment_history.map((link) => {
            const isCurrent = link.prescription_id === detail.prescription_id;
            return (
              <li
                key={link.prescription_id}
                className={`flex flex-wrap items-center justify-between gap-2 rounded-lg border px-3.5 py-2.5 text-xs ${
                  isCurrent
                    ? "border-[#1E40AF] bg-[#EFF6FF]/60"
                    : "border-[#E2E8F0] bg-[#F8FAFC]"
                }`}
              >
                <div>
                  <span className="font-semibold text-[#0F172A]">
                    {link.prescription_number}
                  </span>{" "}
                  {link.supersedes_prescription_id
                    ? `(Supersedes #${link.supersedes_prescription_id})`
                    : "(Original)"}
                  <p className="text-[11px] text-[#64748B]">
                    {formatDateTime(link.prescribed_at)}
                  </p>
                </div>
                <div className="flex items-center gap-2">
                  <StatusBadge tone={getPrescriptionTone(link.prescription_status)}>
                    {link.prescription_status}
                  </StatusBadge>
                  {!isCurrent && (
                    <button
                      type="button"
                      onClick={() => onSelectPrescription(link.prescription_id)}
                      className="rounded border border-[#CBD5E1] bg-white px-2.5 py-1 text-[11px] font-semibold text-[#0F172A]"
                    >
                      View
                    </button>
                  )}
                </div>
              </li>
            );
          })}
        </ul>
      </section>
    </div>
  );
}

export function DoctorPrescriptionsPage() {
  const queryClient = useQueryClient();
  const { selectedHospitalId } = useTenantContext();

  const [statusFilter, setStatusFilter] = useState("");
  const [searchInput, setSearchInput] = useState("");
  const [page, setPage] = useState(1);
  const [composerOpen, setComposerOpen] = useState(false);

  const [selectedState, setSelectedState] = useState<{
    hospitalId: number | null;
    prescriptionId: number | null;
  }>({ hospitalId: selectedHospitalId, prescriptionId: null });

  const [issueError, setIssueError] = useState<string | null>(null);
  const [actionSuccess, setActionSuccess] = useState<string | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);

  const hasActiveHospital =
    selectedHospitalId !== null &&
    Number.isInteger(selectedHospitalId) &&
    selectedHospitalId > 0;

  const trimmedSearch = searchInput.trim();

  const listQuery = useQuery({
    queryKey: ["doctor-prescriptions", selectedHospitalId, statusFilter, trimmedSearch, page],
    queryFn: () =>
      doctorApiClient.listDoctorPrescriptions({
        ...(statusFilter ? { prescription_status: statusFilter } : {}),
        ...(trimmedSearch ? { search: trimmedSearch } : {}),
        page,
        page_size: PAGE_SIZE,
      }),
    enabled: hasActiveHospital,
  });

  const eligibleConsultationsQuery = useQuery({
    queryKey: ["doctor-prescriptions", selectedHospitalId, "eligible-consultations"],
    queryFn: () => doctorApiClient.listEligiblePrescriptionConsultations(),
    enabled: hasActiveHospital,
  });

  const prescriptions: DoctorPrescriptionSummary[] = listQuery.data?.items ?? [];
  const selectedPrescriptionId =
    selectedState.hospitalId === selectedHospitalId ? selectedState.prescriptionId : null;
  const setSelectedPrescriptionId = (prescriptionId: number | null) => {
    setSelectedState({ hospitalId: selectedHospitalId, prescriptionId });
  };
  const activePrescriptionId =
    selectedPrescriptionId ?? (prescriptions[0]?.prescription_id ?? null);

  const detailQuery = useQuery({
    queryKey: ["doctor-prescriptions", selectedHospitalId, "detail", activePrescriptionId],
    queryFn: () => doctorApiClient.getDoctorPrescriptionDetail(activePrescriptionId as number),
    enabled: hasActiveHospital && activePrescriptionId !== null,
    retry: false,
  });

  const invalidateRelated = async (focusId?: number, detailObj?: DoctorPrescriptionDetailResponse) => {
    if (focusId !== undefined && detailObj !== undefined) {
      queryClient.setQueryData(
        ["doctor-prescriptions", selectedHospitalId, "detail", focusId],
        detailObj,
      );
    }
    await Promise.all([
      queryClient.invalidateQueries({ queryKey: ["doctor-prescriptions", selectedHospitalId] }),
      queryClient.invalidateQueries({ queryKey: ["doctor-patients", selectedHospitalId] }),
      queryClient.invalidateQueries({ queryKey: ["doctor-consultations", selectedHospitalId] }),
    ]);
  };

  const issueMutation = useMutation({
    mutationFn: (payload: DoctorPrescriptionCreateRequest) =>
      doctorApiClient.issueDoctorPrescription(payload),
    onSuccess: async (created) => {
      setIssueError(null);
      setActionError(null);
      if (selectedHospitalId !== null) {
        try {
          window.sessionStorage?.removeItem(getRxDraftKey(selectedHospitalId, created.consultation_id));
        } catch {
          // Ignore
        }
      }
      setActionSuccess(
        `Issued prescription ${created.prescription_number} with ${created.items.length} medicine(s).`,
      );
      setComposerOpen(false);
      setSelectedPrescriptionId(created.prescription_id);
      await invalidateRelated(created.prescription_id, created);
    },
    onError: (err) => {
      setIssueError(
        err instanceof Error ? err.message : "Unable to issue prescription. Please retry.",
      );
    },
  });

  const amendMutation = useMutation({
    mutationFn: ({
      prescriptionId,
      payload,
    }: {
      prescriptionId: number;
      payload: DoctorPrescriptionAmendRequest;
    }) => doctorApiClient.amendDoctorPrescription(prescriptionId, payload),
    onSuccess: async (amended) => {
      setActionError(null);
      setActionSuccess(
        `Issued formal amendment ${amended.prescription_number}. Original record marked Amended.`,
      );
      setSelectedPrescriptionId(amended.prescription_id);
      await invalidateRelated(amended.prescription_id, amended);
    },
    onError: (err) => {
      setActionSuccess(null);
      setActionError(
        err instanceof Error ? err.message : "Unable to amend prescription. Please retry.",
      );
    },
  });

  const withdrawMutation = useMutation({
    mutationFn: ({
      prescriptionId,
      withdrawalReason,
    }: {
      prescriptionId: number;
      withdrawalReason: string | null;
    }) =>
      doctorApiClient.withdrawDoctorPrescription(prescriptionId, {
        withdrawal_reason: withdrawalReason,
      }),
    onSuccess: async (updated) => {
      setActionError(null);
      setActionSuccess(
        `Prescription ${updated.prescription_number} withdrawn; medicine history remains preserved.`,
      );
      await invalidateRelated(updated.prescription_id, updated);
    },
    onError: (err) => {
      setActionSuccess(null);
      setActionError(
        err instanceof Error ? err.message : "Unable to withdraw prescription. Please retry.",
      );
    },
  });

  if (!hasActiveHospital) {
    return (
      <StatePanel
        variant="empty"
        title="No Active Hospital Selected"
        description="Select an authorized hospital in the header to issue and review electronic prescriptions."
      />
    );
  }

  if (listQuery.isLoading) {
    return <PrescriptionsSkeleton />;
  }

  if (listQuery.isError) {
    return (
      <StatePanel
        variant="error"
        title="Unable to Load Prescriptions"
        description={
          listQuery.error instanceof Error
            ? listQuery.error.message
            : "Could not retrieve prescriptions from the server."
        }
        action={
          <button
            type="button"
            onClick={() => void listQuery.refetch()}
            className="rounded-lg bg-[#14243A] px-3.5 py-1.5 text-xs font-semibold text-white"
          >
            Retry
          </button>
        }
      />
    );
  }

  const totalPages = listQuery.data?.total_pages ?? 1;
  const counts = listQuery.data?.status_counts ?? { issued: 0, amended: 0, withdrawn: 0 };
  const eligibleConsultations = eligibleConsultationsQuery.data ?? [];

  return (
    <div className="space-y-6">
      <section className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <div className="rounded-xl border border-[#E5EAF0] bg-white p-4 shadow-xs">
          <p className="text-xs font-medium text-[#64748B]">Issued Prescriptions</p>
          <p className="mt-1 text-2xl font-bold text-[#0B6F70]">{counts.issued}</p>
        </div>
        <div className="rounded-xl border border-[#E5EAF0] bg-white p-4 shadow-xs">
          <p className="text-xs font-medium text-[#64748B]">Amended Prescriptions</p>
          <p className="mt-1 text-2xl font-bold text-[#1E40AF]">{counts.amended}</p>
        </div>
        <div className="rounded-xl border border-[#E5EAF0] bg-white p-4 shadow-xs">
          <p className="text-xs font-medium text-[#64748B]">Withdrawn Prescriptions</p>
          <p className="mt-1 text-2xl font-bold text-rose-700">{counts.withdrawn}</p>
        </div>
        <div className="rounded-xl border border-[#E5EAF0] bg-white p-4 shadow-xs">
          <p className="text-xs font-medium text-[#64748B]">Eligible Consultations</p>
          <p className="mt-1 text-2xl font-bold text-[#0F172A]">{eligibleConsultations.length}</p>
        </div>
      </section>

      <section className="rounded-xl border border-[#E5EAF0] bg-white p-5 shadow-sm">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h1 className="text-lg font-bold tracking-tight text-[#0F172A]">
              Electronic Prescriptions
            </h1>
            <p className="mt-0.5 text-xs text-[#64748B]">
              Issue structured multi-medicine prescriptions for Open or Completed consultations, track
              formal amendments, and inspect read-only medication history.
            </p>
          </div>
          <button
            type="button"
            onClick={() => {
              setIssueError(null);
              setComposerOpen((open) => !open);
            }}
            className="rounded-lg bg-[#0B6F70] px-4 py-2 text-xs font-semibold text-white hover:bg-[#075557]"
          >
            {composerOpen ? "Hide Prescription Composer" : "New Prescription"}
          </button>
        </div>

        <div className="mt-4 flex flex-wrap items-center gap-3">
          <div className="flex-1 min-w-[220px]">
            <label htmlFor="rx-search-input" className="sr-only">
              Search prescriptions by number, patient name, or MRN
            </label>
            <input
              id="rx-search-input"
              type="search"
              value={searchInput}
              onChange={(e) => {
                setSearchInput(e.target.value);
                setPage(1);
              }}
              placeholder="Search by Rx number, patient name, or MRN..."
              className="w-full rounded-lg border border-[#CBD5E1] bg-white px-3.5 py-2 text-sm text-[#0F172A] placeholder:text-[#94A3B8] focus:border-[#1E40AF] focus:outline-none"
            />
          </div>
          <div>
            <label htmlFor="rx-status-filter" className="sr-only">
              Filter by prescription status
            </label>
            <select
              id="rx-status-filter"
              value={statusFilter}
              onChange={(e) => {
                setStatusFilter(e.target.value);
                setPage(1);
              }}
              className="rounded-lg border border-[#CBD5E1] bg-white px-3 py-2 text-xs font-semibold text-[#0F172A]"
            >
              <option value="">All Statuses</option>
              <option value="Issued">Issued</option>
              <option value="Amended">Amended</option>
              <option value="Withdrawn">Withdrawn</option>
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
              className="rounded-lg border border-[#CBD5E1] bg-white px-3 py-2 text-xs font-semibold text-[#334155]"
            >
              Clear Filters
            </button>
          )}
        </div>
      </section>

      {composerOpen && selectedHospitalId !== null && (
        <PrescriptionComposerPanel
          hospitalId={selectedHospitalId}
          eligibleConsultations={eligibleConsultations}
          existingPrescriptions={prescriptions}
          isLoadingConsultations={eligibleConsultationsQuery.isLoading}
          isSubmitting={issueMutation.isPending}
          submitError={issueError}
          onCancel={() => setComposerOpen(false)}
          onIssue={(payload) => issueMutation.mutate(payload)}
        />
      )}

      {prescriptions.length === 0 ? (
        <StatePanel
          variant="empty"
          title={
            trimmedSearch || statusFilter ? "No Matching Prescriptions" : "No Prescriptions Issued Yet"
          }
          description={
            trimmedSearch || statusFilter
              ? "No prescriptions match your current search or status filter."
              : "Use New Prescription above to create an electronic prescription for an Open or Completed consultation."
          }
        />
      ) : (
        <div className="grid gap-6 lg:grid-cols-12">
          <div className="lg:col-span-5 space-y-3">
            <ul aria-label="Doctor prescription history" className="space-y-2.5">
              {prescriptions.map((rx) => {
                const isSelected = rx.prescription_id === activePrescriptionId;
                return (
                  <li key={rx.prescription_id}>
                    <button
                      type="button"
                      onClick={() => {
                        setSelectedPrescriptionId(rx.prescription_id);
                        setActionSuccess(null);
                        setActionError(null);
                      }}
                      className={`w-full rounded-xl border p-4 text-left transition-all ${
                        isSelected
                          ? "border-[#1E40AF] bg-[#EFF6FF]/60 shadow-sm ring-1 ring-[#1E40AF]/20"
                          : "border-[#E5EAF0] bg-white hover:border-[#CBD5E1] hover:bg-[#F8FAFC]"
                      }`}
                    >
                      <div className="flex items-start justify-between gap-2">
                        <div>
                          <p className="text-sm font-bold text-[#0F172A]">
                            {rx.prescription_number}
                          </p>
                          <p className="mt-0.5 text-xs font-medium text-[#334155]">
                            {rx.patient_name} &middot; MRN:{" "}
                            {rx.medical_record_number ?? "Not assigned"}
                          </p>
                        </div>
                        <StatusBadge tone={getPrescriptionTone(rx.prescription_status)}>
                          {rx.prescription_status}
                        </StatusBadge>
                      </div>
                      <div className="mt-2.5 flex flex-wrap items-center justify-between gap-2 text-[11px] text-[#475569]">
                        <span>
                          {rx.item_count} medicine{rx.item_count === 1 ? "" : "s"} &middot;
                          Consultation #{rx.consultation_id}
                        </span>
                        <span>{formatDate(rx.prescribed_at)}</span>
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
                aria-label="Loading prescription detail"
                className="h-96 animate-pulse rounded-xl border border-[#E5EAF0] bg-white p-6"
              />
            ) : detailQuery.isError ? (
              <StatePanel
                variant="error"
                title="Unable to Load Prescription Details"
                description={
                  detailQuery.error instanceof Error
                    ? detailQuery.error.message
                    : "Could not retrieve prescription details."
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
              <PrescriptionDetailPanel
                key={`${detailQuery.data.prescription_id}:${detailQuery.data.prescription_status}:${detailQuery.data.items.length}`}
                detail={detailQuery.data}
                onSelectPrescription={(pid) => {
                  setSelectedPrescriptionId(pid);
                  setActionSuccess(null);
                  setActionError(null);
                }}
                onAmend={(prescriptionId, payload) =>
                  amendMutation.mutate({ prescriptionId, payload })
                }
                onWithdraw={(prescriptionId, withdrawalReason) =>
                  withdrawMutation.mutate({ prescriptionId, withdrawalReason })
                }
                isAmending={amendMutation.isPending}
                isWithdrawing={withdrawMutation.isPending}
                actionSuccess={actionSuccess}
                actionError={actionError}
              />
            ) : null}
          </div>
        </div>
      )}
    </div>
  );
}
