import { ApiRequestError } from "@mediconnect/api-client";
import type {
  HospitalNameChangeRequestItem,
  NameChangeRequestStatusValue,
} from "@mediconnect/shared-types";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { adminApiClient } from "../../../lib/api";
import { formatDateTime, SemanticBadge } from "./PlatformPrimitives";
import { useToast } from "./ToastProvider";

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

export function PlatformNameChangeRequestsPanel() {
  const queryClient = useQueryClient();
  const { pushToast } = useToast();

  const hasApiSupport = typeof adminApiClient.listPlatformNameChangeRequests === "function";

  const [statusFilter, setStatusFilter] = useState<string>("");
  const [decisionTarget, setDecisionTarget] = useState<{
    req: HospitalNameChangeRequestItem;
    action: "approve" | "reject";
  } | null>(null);
  const [decisionReason, setDecisionReason] = useState("");
  const [decisionError, setDecisionError] = useState<string | null>(null);

  const queryKey = ["platform", "name-change-requests", statusFilter] as const;

  const requestsQuery = useQuery({
    queryKey,
    queryFn: () =>
      adminApiClient.listPlatformNameChangeRequests(
        statusFilter ? { request_status: statusFilter } : undefined,
      ),
    enabled: hasApiSupport,
  });

  const reviewMutation = useMutation({
    mutationFn: (requestId: number) => adminApiClient.reviewPlatformNameChangeRequest(requestId),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["platform", "name-change-requests"] });
      pushToast({ tone: "info", title: "Request marked Under Review." });
    },
    onError: (err) => {
      pushToast({
        tone: "error",
        title: "Action failed",
        description: err instanceof ApiRequestError ? err.message : "Unable to update request.",
      });
    },
  });

  const decisionMutation = useMutation({
    mutationFn: async (vars: {
      requestId: number;
      action: "approve" | "reject";
      reason: string;
    }) =>
      vars.action === "approve"
        ? adminApiClient.approvePlatformNameChangeRequest(vars.requestId, {
            decision_reason: vars.reason,
          })
        : adminApiClient.rejectPlatformNameChangeRequest(vars.requestId, {
            decision_reason: vars.reason,
          }),
    onSuccess: (updated) => {
      void queryClient.invalidateQueries({ queryKey: ["platform", "name-change-requests"] });
      void queryClient.invalidateQueries({ queryKey: ["platform", "hospitals"] });
      setDecisionTarget(null);
      setDecisionReason("");
      setDecisionError(null);
      pushToast({
        tone: "success",
        title: `Request #${updated.request_id} ${updated.request_status}`,
        description:
          updated.request_status === "Approved"
            ? `Official hospital name updated to '${updated.proposed_hospital_name}'.`
            : `Original hospital name '${updated.current_hospital_name}' preserved.`,
      });
    },
    onError: (err) => {
      setDecisionError(err instanceof ApiRequestError ? err.message : "Decision failed.");
    },
  });

  if (!hasApiSupport) {
    return null;
  }

  const items = requestsQuery.data?.items ?? [];

  return (
    <section
      aria-labelledby="platform-name-requests-heading"
      className="space-y-4 rounded-xl border border-slate-200/90 bg-white p-5 shadow-xs"
    >
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-100 pb-3">
        <div>
          <h3 id="platform-name-requests-heading" className="text-sm font-semibold text-slate-900">
            Hospital Name Change Requests
          </h3>
          <p className="mt-0.5 text-xs text-slate-500">
            Review and approve or reject official hospital rename requests submitted by HospitalAdmins.
          </p>
        </div>
        <select
          value={statusFilter}
          onChange={(e) => setStatusFilter(e.target.value)}
          className="rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-xs"
        >
          <option value="">All Statuses</option>
          <option value="Pending">Pending</option>
          <option value="UnderReview">Under Review</option>
          <option value="Approved">Approved</option>
          <option value="Rejected">Rejected</option>
          <option value="Cancelled">Cancelled</option>
        </select>
      </div>

      {requestsQuery.isPending ? (
        <p className="text-xs text-slate-500">Loading hospital name change requests...</p>
      ) : requestsQuery.isError ? (
        <p className="text-xs text-rose-700">Unable to load name change requests.</p>
      ) : items.length === 0 ? (
        <p className="text-xs text-slate-500">No hospital name change requests found.</p>
      ) : (
        <div className="divide-y divide-slate-100">
          {items.map((req) => (
            <div
              key={req.request_id}
              className="flex flex-wrap items-start justify-between gap-3 py-3 text-xs"
            >
              <div className="space-y-1">
                <div className="flex flex-wrap items-center gap-2">
                  <SemanticBadge tone={STATUS_TONE[req.request_status] ?? "neutral"}>
                    {req.request_status}
                  </SemanticBadge>
                  <span className="rounded bg-slate-100 px-1.5 py-0.5 font-mono text-[11px] text-slate-700">
                    {req.hospital_code}
                  </span>
                  <span className="font-semibold text-slate-900">
                    {req.current_hospital_name} → {req.proposed_hospital_name}
                  </span>
                </div>
                <p className="text-slate-600">{req.reason}</p>
                {req.supporting_document_ref && (
                  <p className="text-[11px] text-slate-500">
                    Evidence: <span className="font-mono">{req.supporting_document_ref}</span>
                  </p>
                )}
                {req.decision_reason && (
                  <p className="text-[11px] font-medium text-slate-700">
                    Decision ({req.reviewed_by_name ?? "SuperAdmin"}): {req.decision_reason}
                  </p>
                )}
                <p className="text-[11px] text-slate-400">
                  Submitted by {req.requested_by_name} ({req.requested_by_email}) ·{" "}
                  {formatDateTime(req.created_at)}
                </p>
              </div>
              <div className="flex items-center gap-2">
                {req.request_status === "Pending" && (
                  <button
                    type="button"
                    disabled={reviewMutation.isPending}
                    onClick={() => reviewMutation.mutate(req.request_id)}
                    className="rounded-md border border-sky-200 bg-sky-50 px-2.5 py-1 font-medium text-sky-800 hover:bg-sky-100"
                  >
                    Mark Under Review
                  </button>
                )}
                {(req.request_status === "Pending" || req.request_status === "UnderReview") && (
                  <>
                    <button
                      type="button"
                      onClick={() => {
                        setDecisionTarget({ req, action: "approve" });
                        setDecisionReason("");
                        setDecisionError(null);
                      }}
                      className="rounded-md bg-emerald-700 px-2.5 py-1 font-semibold text-white hover:bg-emerald-800"
                    >
                      Approve
                    </button>
                    <button
                      type="button"
                      onClick={() => {
                        setDecisionTarget({ req, action: "reject" });
                        setDecisionReason("");
                        setDecisionError(null);
                      }}
                      className="rounded-md border border-rose-300 bg-rose-50 px-2.5 py-1 font-semibold text-rose-800 hover:bg-rose-100"
                    >
                      Reject
                    </button>
                  </>
                )}
              </div>
            </div>
          ))}
        </div>
      )}

      {decisionTarget && (
        <div
          role="dialog"
          aria-modal="true"
          aria-label="Hospital Name Change Decision"
          className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/40 p-4"
        >
          <div className="w-full max-w-md rounded-2xl border border-slate-200 bg-white p-6 shadow-xl">
            <h4 className="text-base font-semibold text-slate-900">
              {decisionTarget.action === "approve"
                ? "Approve Hospital Rename"
                : "Reject Hospital Rename"}
            </h4>
            <p className="mt-1 text-xs text-slate-600">
              {decisionTarget.req.current_hospital_name} →{" "}
              <span className="font-semibold">{decisionTarget.req.proposed_hospital_name}</span> (
              {decisionTarget.req.hospital_code})
            </p>
            <div className="mt-4">
              <label className="block text-xs font-semibold text-slate-700">
                Mandatory Decision Reason <span className="text-rose-600">*</span>
              </label>
              <textarea
                rows={3}
                value={decisionReason}
                onChange={(e) => setDecisionReason(e.target.value)}
                placeholder="Enter justification recorded in the platform audit log..."
                className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-xs"
              />
              {decisionError && <p className="mt-1 text-xs text-rose-600">{decisionError}</p>}
            </div>
            <div className="mt-5 flex justify-end gap-2">
              <button
                type="button"
                onClick={() => setDecisionTarget(null)}
                className="rounded-lg border border-slate-300 px-3.5 py-2 text-xs font-medium text-slate-700"
              >
                Cancel
              </button>
              <button
                type="button"
                disabled={decisionMutation.isPending}
                onClick={() => {
                  if (decisionReason.trim().length < 5) {
                    setDecisionError("Decision reason must be at least 5 characters.");
                    return;
                  }
                  decisionMutation.mutate({
                    requestId: decisionTarget.req.request_id,
                    action: decisionTarget.action,
                    reason: decisionReason.trim(),
                  });
                }}
                className={`rounded-lg px-4 py-2 text-xs font-semibold text-white ${
                  decisionTarget.action === "approve"
                    ? "bg-emerald-700 hover:bg-emerald-800"
                    : "bg-rose-700 hover:bg-rose-800"
                }`}
              >
                {decisionMutation.isPending
                  ? "Submitting..."
                  : decisionTarget.action === "approve"
                    ? "Confirm Approval"
                    : "Confirm Rejection"}
              </button>
            </div>
          </div>
        </div>
      )}
    </section>
  );
}
