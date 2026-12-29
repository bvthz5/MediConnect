import type {
  AllergyCategory,
  AllergySeverity,
  AllergyVerificationStatus,
} from "@mediconnect/shared-types";
import { StatePanel, StatusBadge, type BadgeTone } from "@mediconnect/ui";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";
import { doctorApiClient } from "../lib/api";

export interface PatientAllergyAssessmentPanelProps {
  patientId: number;
  /** When true, disables status changes and allergy additions (e.g. completed consultation). */
  readOnly?: boolean;
  /** When true, always displays the add-allergy form regardless of selected mode. */
  alwaysShowForm?: boolean;
}

type StatusChoice = "NotAssessed" | "NoKnownAllergies" | "KnownAllergies";

export function PatientAllergyAssessmentPanel({
  patientId,
  readOnly = false,
  alwaysShowForm = false,
}: PatientAllergyAssessmentPanelProps) {
  const queryClient = useQueryClient();
  const [selectedChoice, setSelectedChoice] = useState<StatusChoice | null>(null);
  const [allergenName, setAllergenName] = useState("");
  const [category, setCategory] = useState<AllergyCategory>("Medication");
  const [severity, setSeverity] = useState<AllergySeverity>("Moderate");
  const [verification, setVerification] = useState<AllergyVerificationStatus>("Confirmed");
  const [reaction, setReaction] = useState("");
  const [notes, setNotes] = useState("");
  const [actionError, setActionError] = useState<string | null>(null);

  const allergiesQuery = useQuery({
    queryKey: ["doctor-patient-allergies", patientId],
    queryFn: () => doctorApiClient.getPatientAllergies(patientId),
    retry: false,
  });

  const addMutation = useMutation({
    mutationFn: () =>
      doctorApiClient.addPatientAllergy(patientId, {
        allergen_name: allergenName.trim(),
        allergy_category: category,
        severity,
        verification_status: verification,
        reaction: reaction.trim() || null,
        clinical_notes: notes.trim() || null,
      }),
    onSuccess: async () => {
      setActionError(null);
      setAllergenName("");
      setReaction("");
      setNotes("");
      setSelectedChoice("KnownAllergies");
      await queryClient.invalidateQueries({ queryKey: ["doctor-patient-allergies", patientId] });
    },
    onError: (err) => {
      setActionError(err instanceof Error ? err.message : "Unable to record allergy.");
    },
  });

  const statusMutation = useMutation({
    mutationFn: (nextStatus: "NotAssessed" | "NoKnownAllergies" | "Unknown") =>
      doctorApiClient.updatePatientAllergyStatus(patientId, { allergy_status: nextStatus }),
    onSuccess: async (_, nextStatus) => {
      setActionError(null);
      if (nextStatus === "NotAssessed" || nextStatus === "NoKnownAllergies") {
        setSelectedChoice(nextStatus);
      }
      await queryClient.invalidateQueries({ queryKey: ["doctor-patient-allergies", patientId] });
    },
    onError: (err) => {
      setActionError(err instanceof Error ? err.message : "Unable to update allergy status.");
    },
  });

  const refuteMutation = useMutation({
    mutationFn: (allergyId: number) =>
      doctorApiClient.updatePatientAllergy(patientId, allergyId, {
        verification_status: "Refuted",
        is_active: false,
      }),
    onSuccess: async () => {
      setActionError(null);
      await queryClient.invalidateQueries({ queryKey: ["doctor-patient-allergies", patientId] });
    },
    onError: (err) => {
      setActionError(err instanceof Error ? err.message : "Unable to update allergy record.");
    },
  });

  if (allergiesQuery.isPending) {
    return <p className="text-xs text-[#64748B]">Loading patient allergy history...</p>;
  }
  if (allergiesQuery.isError) {
    return (
      <StatePanel
        variant="error"
        title="Unable to Load Allergies"
        description="Could not retrieve patient allergy records."
      />
    );
  }

  const summary = allergiesQuery.data;
  const activeChoice: StatusChoice | "Unknown" =
    selectedChoice ??
    (summary.allergy_status === "KnownAllergies" ||
    summary.allergy_status === "NoKnownAllergies" ||
    summary.allergy_status === "NotAssessed"
      ? summary.allergy_status
      : "Unknown");

  const statusTone: BadgeTone =
    summary.allergy_status === "NoKnownAllergies"
      ? "success"
      : summary.allergy_status === "KnownAllergies"
        ? "danger"
        : "warning";

  const showAddForm = !readOnly && (alwaysShowForm || activeChoice === "KnownAllergies");

  const handleAdd = (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    if (!allergenName.trim()) {
      setActionError("Enter an allergen name before saving.");
      return;
    }
    addMutation.mutate();
  };

  return (
    <div className="space-y-4 text-xs">
      <div className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-[#E2E8F0] bg-[#F8FAFC] p-3.5">
        <div className="flex items-center gap-2">
          <span className="font-semibold text-[#0F172A]">Allergy Assessment Status:</span>
          <StatusBadge tone={statusTone}>{summary.allergy_status}</StatusBadge>
        </div>
        {!readOnly && (
          <div className="flex flex-wrap gap-2" role="group" aria-label="Allergy status options">
            <button
              type="button"
              disabled={statusMutation.isPending}
              aria-pressed={activeChoice === "NotAssessed"}
              onClick={() => statusMutation.mutate("NotAssessed")}
              className={`rounded-md border px-2.5 py-1 font-semibold ${
                activeChoice === "NotAssessed"
                  ? "border-amber-400 bg-amber-50 text-amber-900"
                  : "border-[#CBD5E1] bg-white text-[#475569] hover:bg-slate-50"
              }`}
            >
              Not Assessed
            </button>
            <button
              type="button"
              disabled={statusMutation.isPending}
              aria-pressed={activeChoice === "NoKnownAllergies"}
              onClick={() => statusMutation.mutate("NoKnownAllergies")}
              className={`rounded-md border px-2.5 py-1 font-semibold ${
                activeChoice === "NoKnownAllergies"
                  ? "border-emerald-400 bg-emerald-50 text-emerald-900"
                  : "border-[#CBD5E1] bg-white text-[#0F172A] hover:bg-slate-50"
              }`}
            >
              Confirm No Known Allergies
            </button>
            <button
              type="button"
              disabled={statusMutation.isPending}
              aria-pressed={activeChoice === "KnownAllergies"}
              onClick={() => {
                setActionError(null);
                setSelectedChoice("KnownAllergies");
              }}
              className={`rounded-md border px-2.5 py-1 font-semibold ${
                activeChoice === "KnownAllergies"
                  ? "border-rose-400 bg-rose-50 text-rose-900"
                  : "border-[#CBD5E1] bg-white text-[#0F172A] hover:bg-slate-50"
              }`}
            >
              Known Allergies
            </button>
          </div>
        )}
      </div>

      {summary.allergy_status === "NotAssessed" && (
        <div
          role="status"
          className="rounded-lg border border-amber-300 bg-amber-50 px-3.5 py-2.5 text-amber-900"
        >
          <p className="font-semibold">Allergy Assessment Pending (Not Assessed)</p>
          <p className="mt-0.5 text-[11px]">
            Do not assume an empty allergy list means No Known Allergies. Confirm the patient&apos;s
            allergy status or record known allergens before prescribing.
          </p>
        </div>
      )}

      {showAddForm && (
        <form onSubmit={handleAdd} className="space-y-3 rounded-lg border border-[#CBD5E1] bg-[#F8FAFC] p-4">
          <h4 className="font-semibold text-[#0F172A]">Record Patient Allergy</h4>
          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
            <div>
              <label htmlFor={`allergy-name-${patientId}`} className="block font-semibold text-[#0F172A]">
                Allergen Name *
              </label>
              <input
                id={`allergy-name-${patientId}`}
                type="text"
                value={allergenName}
                onChange={(e) => setAllergenName(e.target.value)}
                placeholder="e.g., Penicillin"
                className="mt-1 w-full rounded-lg border border-[#CBD5E1] bg-white px-2.5 py-1.5"
              />
            </div>
            <div>
              <label htmlFor={`allergy-category-${patientId}`} className="block font-semibold text-[#0F172A]">
                Category
              </label>
              <select
                id={`allergy-category-${patientId}`}
                value={category}
                onChange={(e) => setCategory(e.target.value as AllergyCategory)}
                className="mt-1 w-full rounded-lg border border-[#CBD5E1] bg-white px-2.5 py-1.5"
              >
                <option value="Medication">Medication</option>
                <option value="Food">Food</option>
                <option value="Environmental">Environmental</option>
                <option value="Biologic">Biologic</option>
                <option value="Other">Other</option>
              </select>
            </div>
            <div>
              <label htmlFor={`allergy-severity-${patientId}`} className="block font-semibold text-[#0F172A]">
                Severity
              </label>
              <select
                id={`allergy-severity-${patientId}`}
                value={severity}
                onChange={(e) => setSeverity(e.target.value as AllergySeverity)}
                className="mt-1 w-full rounded-lg border border-[#CBD5E1] bg-white px-2.5 py-1.5"
              >
                <option value="Mild">Mild</option>
                <option value="Moderate">Moderate</option>
                <option value="Severe">Severe</option>
                <option value="LifeThreatening">Life-Threatening</option>
                <option value="Unknown">Unknown</option>
              </select>
            </div>
            <div>
              <label htmlFor={`allergy-verification-${patientId}`} className="block font-semibold text-[#0F172A]">
                Verification
              </label>
              <select
                id={`allergy-verification-${patientId}`}
                value={verification}
                onChange={(e) => setVerification(e.target.value as AllergyVerificationStatus)}
                className="mt-1 w-full rounded-lg border border-[#CBD5E1] bg-white px-2.5 py-1.5"
              >
                <option value="Confirmed">Confirmed</option>
                <option value="Unconfirmed">Unconfirmed</option>
              </select>
            </div>
          </div>
          <div className="grid gap-3 sm:grid-cols-2">
            <div>
              <label htmlFor={`allergy-reaction-${patientId}`} className="block font-semibold text-[#0F172A]">
                Reaction
              </label>
              <input
                id={`allergy-reaction-${patientId}`}
                type="text"
                value={reaction}
                onChange={(e) => setReaction(e.target.value)}
                placeholder="e.g., Urticaria, Anaphylaxis"
                className="mt-1 w-full rounded-lg border border-[#CBD5E1] bg-white px-2.5 py-1.5"
              />
            </div>
            <div>
              <label htmlFor={`allergy-notes-${patientId}`} className="block font-semibold text-[#0F172A]">
                Clinical Notes
              </label>
              <input
                id={`allergy-notes-${patientId}`}
                type="text"
                value={notes}
                onChange={(e) => setNotes(e.target.value)}
                placeholder="Optional clinical context..."
                className="mt-1 w-full rounded-lg border border-[#CBD5E1] bg-white px-2.5 py-1.5"
              />
            </div>
          </div>
          {actionError && (
            <p role="alert" className="font-medium text-rose-700">
              {actionError}
            </p>
          )}
          <div className="flex justify-end">
            <button
              type="submit"
              disabled={addMutation.isPending}
              className="rounded-lg bg-[#0B6F70] px-3.5 py-1.5 font-semibold text-white hover:bg-[#075557]"
            >
              {addMutation.isPending ? "Saving..." : "Add Allergy"}
            </button>
          </div>
        </form>
      )}

      {!showAddForm && actionError && (
        <p role="alert" className="font-medium text-rose-700">
          {actionError}
        </p>
      )}

      {summary.items.length === 0 ? (
        <p className="text-[#64748B]">No allergy records logged for this patient.</p>
      ) : (
        <ul className="space-y-2">
          {summary.items.map((item) => (
            <li
              key={item.allergy_id}
              className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-[#E2E8F0] bg-[#F8FAFC] px-4 py-3"
            >
              <div>
                <p className="font-semibold text-[#0F172A]">
                  {item.allergen_name} ({item.allergy_category})
                </p>
                <p className="text-[#475569]">
                  Severity: {item.severity} &middot; Verification: {item.verification_status}
                  {item.reaction ? ` · Reaction: ${item.reaction}` : ""}
                </p>
                {item.clinical_notes && (
                  <p className="mt-0.5 text-[11px] text-[#64748B]">Notes: {item.clinical_notes}</p>
                )}
              </div>
              <div className="flex items-center gap-2">
                <StatusBadge tone={item.is_active ? "danger" : "neutral"}>
                  {item.is_active ? "Active" : "Inactive"}
                </StatusBadge>
                {!readOnly && item.is_active && (
                  <button
                    type="button"
                    disabled={refuteMutation.isPending}
                    onClick={() => refuteMutation.mutate(item.allergy_id)}
                    className="rounded border border-[#CBD5E1] bg-white px-2.5 py-1 text-[11px] font-semibold text-[#334155]"
                  >
                    Mark Refuted
                  </button>
                )}
              </div>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
