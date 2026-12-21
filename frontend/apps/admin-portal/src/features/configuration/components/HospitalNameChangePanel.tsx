import { ApiRequestError } from "@mediconnect/api-client";
import type {
  HospitalNameChangeRequestItem,
  NameChangeRequestStatusValue,
} from "@mediconnect/shared-types";
import { useTenantContext } from "@mediconnect/ui";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";
import { adminApiClient } from "../../../lib/api";
import { formatDateTime, SemanticBadge } from "../../platform/components/PlatformPrimitives";

const STATUS_TONE: Record<
  NameChangeRequestStatusValue,
  "neutral" | "warning" | "info" | "success" | "danger"
> = {
  Draft: "neutral",
  Pending: "warning",
  UnderReview: "info",
  Approved: "success",
  Rejected: "danger",
  Cancelled: "neutral",
};

export interface HospitalNameChangePanelProps {
  currentHospitalName: string;
  openRequestForm: boolean;
  onToggleRequestForm: (open: boolean) => void;
}

export function HospitalNameChangePanel({
  currentHospitalName,
  openRequestForm,
  onToggleRequestForm,
}: HospitalNameChangePanelProps) {
  const { selectedHospitalId } = useTenantContext();
  const queryClient = useQueryClient();

  const hasApiSupport = typeof adminApiClient.listHospitalNameChangeRequests === "function";

  const [proposedName, setProposedName] = useState("");
  const [reason, setReason] = useState("");
  const [docRef, setDocRef] = useState("");
  const [formError, setFormError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const queryKey = ["hospital", selectedHospitalId, "name-change-requests"] as const;

  const requestsQuery = useQuery({
    queryKey,
    queryFn: () => adminApiClient.listHospitalNameChangeRequests(),
    enabled: hasApiSupport && selectedHospitalId !== null,
    retry: false,
  });

  const submitMutation = useMutation({
    mutationFn: (saveAsDraft: boolean) =>
      adminApiClient.createHospitalNameChangeRequest({
        proposed_hospital_name: proposedName.trim(),
        reason: reason.trim(),
        supporting_document_ref: docRef.trim() || null,
        save_as_draft: saveAsDraft,
      }),
    onSuccess: (created: HospitalNameChangeRequestItem) => {
      void queryClient.invalidateQueries({ queryKey });
      setProposedName("");
      setReason("");
      setDocRef("");
      setFormError(null);
      onToggleRequestForm(false);
      setNotice(
        created.request_status === "Draft"
          ? "Name change request saved as draft."
          : "Name change request submitted for SuperAdmin approval.",
      );
    },
    onError: (err) => {
      setFormError(
        err instanceof ApiRequestError ? err.message : "Unable to submit name change request.",
      );
    },
  });

  const cancelMutation = useMutation({
    mutationFn: (requestId: number) => adminApiClient.cancelHospitalNameChangeRequest(requestId),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey });
      setNotice("Name change request cancelled.");
    },
    onError: (err) => {
      setFormError(
        err instanceof ApiRequestError ? err.message : "Unable to cancel name change request.",
      );
    },
  });

  if (!hasApiSupport) {
    return null;
  }

  const items = requestsQuery.data?.items ?? [];
  const hasActiveRequest = items.some(
    (r) => r.request_status === "Pending" || r.request_status === "UnderReview",
  );

  const handleSubmit = (e: FormEvent, saveAsDraft: boolean) => {
    e.preventDefault();
    setFormError(null);
    setNotice(null);
    const cleanedName = proposedName.trim();
    const cleanedReason = reason.trim();
    if (cleanedName.length < 2) {
      setFormError("Proposed hospital name must be at least 2 characters.");
      return;
    }
    if (cleanedName.toLowerCase() === currentHospitalName.trim().toLowerCase()) {
      setFormError("Proposed hospital name must differ from the current official name.");
      return;
    }
    if (cleanedReason.length < 10) {
      setFormError("Please provide a clear reason (at least 10 characters) for SuperAdmin review.");
      return;
    }
    submitMutation.mutate(saveAsDraft);
  };

  return (
    <section
      id="hospital-name-governance"
      aria-labelledby="name-governance-heading"
      className="space-y-4 rounded-2xl border border-[#E5EAF1] bg-white p-6 shadow-xs"
    >
      <div className="flex flex-wrap items-start justify-between gap-3 border-b border-slate-100 pb-4">
        <div>
          <h3 id="name-governance-heading" className="text-base font-semibold text-[#14213D]">
            Hospital Name Governance &amp; Change Requests
          </h3>
          <p className="mt-0.5 text-xs text-[#64748B]">
            Official hospital names are controlled by SuperAdmin. Submit a formal request to rename{" "}
            <span className="font-semibold text-slate-800">{currentHospitalName}</span>.
          </p>
        </div>
        {!openRequestForm && (
          <button
            type="button"
            disabled={hasActiveRequest}
            onClick={() => {
              setFormError(null);
              setNotice(null);
              onToggleRequestForm(true);
            }}
            className="rounded-xl border border-teal-600 bg-teal-50 px-3.5 py-2 text-xs font-semibold text-teal-900 hover:bg-teal-100 disabled:cursor-not-allowed disabled:opacity-50"
          >
            {hasActiveRequest ? "Pending Request Active" : "Request Name Change"}
          </button>
        )}
      </div>

      {notice && (
        <div className="rounded-xl border border-emerald-200 bg-emerald-50 px-4 py-2.5 text-xs font-medium text-emerald-900">
          {notice}
        </div>
      )}
      {formError && (
        <div
          role="alert"
          className="rounded-xl border border-rose-200 bg-rose-50 px-4 py-2.5 text-xs font-medium text-rose-900"
        >
          {formError}
        </div>
      )}

      {openRequestForm && (
        <form
          onSubmit={(e) => handleSubmit(e, false)}
          className="space-y-4 rounded-xl border border-slate-200 bg-slate-50/70 p-4"
        >
          <div className="grid gap-4 sm:grid-cols-2">
            <div>
              <label
                htmlFor="current-hospital-name"
                className="block text-xs font-semibold text-slate-700"
              >
                Current Official Name
              </label>
              <input
                id="current-hospital-name"
                name="current_hospital_name"
                type="text"
                readOnly
                value={currentHospitalName}
                className="mt-1 w-full rounded-lg border border-slate-200 bg-slate-100 px-3 py-2 text-xs text-slate-600"
              />
            </div>
            <div>
              <label
                htmlFor="proposed-hospital-name"
                className="block text-xs font-semibold text-slate-700"
              >
                Proposed Hospital Name <span className="text-rose-600">*</span>
              </label>
              <input
                id="proposed-hospital-name"
                name="proposed_hospital_name"
                type="text"
                maxLength={150}
                value={proposedName}
                onChange={(e) => setProposedName(e.target.value)}
                placeholder="Enter new official hospital name"
                className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-xs focus:border-teal-600 focus:outline-none"
              />
            </div>
          </div>

          <div>
            <label
              htmlFor="name-change-reason"
              className="block text-xs font-semibold text-slate-700"
            >
              Reason for Name Change <span className="text-rose-600">*</span>
            </label>
            <textarea
              id="name-change-reason"
              name="reason"
              rows={2}
              maxLength={500}
              value={reason}
              onChange={(e) => setReason(e.target.value)}
              placeholder="Explain legal rebranding, merger, or regulatory registration update..."
              className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-xs focus:border-teal-600 focus:outline-none"
            />
          </div>

          <div>
            <label
              htmlFor="name-change-doc"
              className="block text-xs font-semibold text-slate-700"
            >
              Supporting Document Reference (optional)
            </label>
            <input
              id="name-change-doc"
              name="supporting_document_ref"
              type="text"
              maxLength={500}
              value={docRef}
              onChange={(e) => setDocRef(e.target.value)}
              placeholder="Document ID or https:// reference to registration certificate"
              className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-xs focus:border-teal-600 focus:outline-none"
            />
          </div>

          <div className="flex flex-wrap justify-end gap-2">
            <button
              type="button"
              onClick={() => onToggleRequestForm(false)}
              className="rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50"
            >
              Cancel
            </button>
            <button
              type="button"
              disabled={submitMutation.isPending}
              onClick={(e) => handleSubmit(e, true)}
              className="rounded-lg border border-slate-300 bg-white px-3.5 py-1.5 text-xs font-semibold text-slate-800 hover:bg-slate-50 disabled:opacity-50"
            >
              Save Draft
            </button>
            <button
              type="submit"
              disabled={submitMutation.isPending}
              className="rounded-lg bg-[#06272E] px-4 py-1.5 text-xs font-semibold text-white hover:bg-[#0B3C47] disabled:opacity-50"
            >
              {submitMutation.isPending ? "Submitting..." : "Submit for SuperAdmin Approval"}
            </button>
          </div>
        </form>
      )}

      {requestsQuery.isPending ? (
        <p className="text-xs text-slate-500">Loading name change request history...</p>
      ) : requestsQuery.isError ? (
        <p className="text-xs text-rose-700">Unable to load name change requests.</p>
      ) : items.length === 0 ? (
        <p className="text-xs text-slate-500">
          No hospital name change requests have been submitted yet.
        </p>
      ) : (
        <div className="divide-y divide-slate-100 rounded-xl border border-slate-200">
          {items.map((req) => (
            <div
              key={req.request_id}
              className="flex flex-wrap items-start justify-between gap-3 p-3.5 text-xs"
            >
              <div className="space-y-1">
                <div className="flex flex-wrap items-center gap-2">
                  <SemanticBadge tone={STATUS_TONE[req.request_status] ?? "neutral"}>
                    {req.request_status}
                  </SemanticBadge>
                  <span className="font-semibold text-slate-900">
                    {req.current_hospital_name} → {req.proposed_hospital_name}
                  </span>
                </div>
                <p className="text-slate-600">{req.reason}</p>
                {req.decision_reason && (
                  <p className="text-[11px] font-medium text-slate-700">
                    SuperAdmin Decision: {req.decision_reason}
                  </p>
                )}
                <p className="text-[11px] text-slate-400">
                  Requested by {req.requested_by_name} on {formatDateTime(req.created_at)}
                </p>
              </div>
              {(req.request_status === "Draft" || req.request_status === "Pending") && (
                <button
                  type="button"
                  disabled={cancelMutation.isPending}
                  onClick={() => cancelMutation.mutate(req.request_id)}
                  className="rounded-lg border border-rose-200 bg-rose-50 px-2.5 py-1 text-[11px] font-semibold text-rose-700 hover:bg-rose-100"
                >
                  Cancel Request
                </button>
              )}
            </div>
          ))}
        </div>
      )}
    </section>
  );
}
