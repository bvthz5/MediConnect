import type { AdminCredentialDocumentItem } from "@mediconnect/shared-types";
import { StatePanel, StatusBadge, useTenantContext } from "@mediconnect/ui";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { adminApiClient } from "../../lib/api";

export function HospitalCredentialsPage() {
  const queryClient = useQueryClient();
  const { selectedHospitalId } = useTenantContext();
  const [statusFilter, setStatusFilter] = useState<string>("Pending");
  const [notesByDoc, setNotesByDoc] = useState<Record<number, string>>({});
  const [actionError, setActionError] = useState<string | null>(null);
  const [actionMessage, setActionMessage] = useState<string | null>(null);

  const credentialsQuery = useQuery({
    queryKey: ["admin-doctor-credentials", selectedHospitalId, statusFilter],
    queryFn: () =>
      adminApiClient.listAdminDoctorCredentials(
        statusFilter === "All" ? undefined : { verification_status: statusFilter },
      ),
    enabled: selectedHospitalId !== null,
    retry: false,
  });

  const reviewMutation = useMutation({
    mutationFn: ({
      docId,
      decision,
      notes,
    }: {
      docId: number;
      decision: "Verified" | "Rejected";
      notes?: string;
    }) =>
      adminApiClient.reviewAdminDoctorCredential(docId, {
        decision,
        reviewer_notes: notes?.trim() || null,
      }),
    onSuccess: async (updated) => {
      setActionError(null);
      setActionMessage(
        `Credential '${updated.title}' for ${updated.doctor_name} marked as ${updated.verification_status}.`,
      );
      await queryClient.invalidateQueries({
        queryKey: ["admin-doctor-credentials", selectedHospitalId],
      });
    },
    onError: (err) => {
      setActionMessage(null);
      setActionError(err instanceof Error ? err.message : "Unable to submit credential review.");
    },
  });

  const handleDownload = async (item: AdminCredentialDocumentItem) => {
    try {
      const blob = await adminApiClient.downloadAdminDoctorCredential(
        item.credential_document_id,
      );
      const url = URL.createObjectURL(blob);
      const link = document.createElement("a");
      link.href = url;
      link.download = item.original_file_name;
      document.body.appendChild(link);
      link.click();
      link.remove();
      URL.revokeObjectURL(url);
    } catch (err) {
      setActionError(err instanceof Error ? err.message : "Unable to download credential document.");
    }
  };

  const items = credentialsQuery.data?.items ?? [];

  return (
    <div className="space-y-6">
      <section className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h2 className="text-base font-bold text-[#0F242C]">
              Doctor Credential Verification Queue
            </h2>
            <p className="mt-0.5 text-xs text-slate-500">
              Review submitted medical licenses, degrees, and board certificates. All approval and
              rejection decisions are audited and notify the doctor.
            </p>
          </div>
          {credentialsQuery.data && (
            <StatusBadge tone={credentialsQuery.data.pending_count > 0 ? "warning" : "success"}>
              {credentialsQuery.data.pending_count} Pending Review
            </StatusBadge>
          )}
        </div>

        <div className="mt-4 flex flex-wrap gap-2 border-t border-slate-200 pt-4">
          {(["Pending", "Verified", "Rejected", "All"] as const).map((st) => (
            <button
              key={st}
              type="button"
              onClick={() => setStatusFilter(st)}
              className={`rounded-lg px-3 py-1.5 text-xs font-semibold transition-colors ${
                statusFilter === st
                  ? "bg-teal-700 text-white"
                  : "border border-slate-200 bg-slate-50 text-slate-600 hover:text-slate-900"
              }`}
            >
              {st}
            </button>
          ))}
        </div>
      </section>

      {actionMessage && (
        <StatePanel variant="success" title="Review Recorded" description={actionMessage} />
      )}
      {actionError && (
        <StatePanel variant="error" title="Review Action Failed" description={actionError} />
      )}

      {credentialsQuery.isPending ? (
        <StatePanel
          variant="loading"
          title="Loading Credential Submissions"
          description="Retrieving hospital-scoped doctor credential documents..."
        />
      ) : credentialsQuery.isError ? (
        <StatePanel
          variant="error"
          title="Unable to Load Credentials"
          description="Could not fetch submitted doctor credentials."
        />
      ) : items.length === 0 ? (
        <StatePanel
          variant="empty"
          title="No Credential Documents"
          description={`No doctor credentials found with status '${statusFilter}'.`}
        />
      ) : (
        <ul className="space-y-4">
          {items.map((item) => {
            const draftNotes = notesByDoc[item.credential_document_id] ?? "";
            const isVerified = item.verification_status === "Verified";
            return (
              <li
                key={item.credential_document_id}
                className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs space-y-3"
              >
                <div className="flex flex-wrap items-start justify-between gap-3">
                  <div>
                    <div className="flex flex-wrap items-center gap-2">
                      <h3 className="text-sm font-bold text-[#0F242C]">{item.title}</h3>
                      <StatusBadge
                        tone={
                          isVerified
                            ? "success"
                            : item.verification_status === "Rejected"
                              ? "danger"
                              : "warning"
                        }
                      >
                        {item.verification_status}
                      </StatusBadge>
                    </div>
                    <p className="mt-1 text-xs text-slate-600">
                      {item.doctor_name} · Reg No: {item.professional_registration_no} · Category:{" "}
                      {item.document_category}
                    </p>
                    <p className="text-[11px] text-slate-500">
                      File: {item.original_file_name} · Uploaded{" "}
                      {new Date(item.uploaded_at).toLocaleString()}
                    </p>
                    {item.reviewer_notes && (
                      <p className="mt-1.5 rounded bg-slate-50 px-2.5 py-1.5 text-xs text-slate-700">
                        <strong>Reviewer Notes:</strong> {item.reviewer_notes}
                      </p>
                    )}
                  </div>
                  <button
                    type="button"
                    onClick={() => void handleDownload(item)}
                    className="rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-xs font-semibold text-slate-700 hover:bg-slate-50"
                  >
                    Download Document
                  </button>
                </div>

                {!isVerified && (
                  <div className="flex flex-col gap-2 border-t border-slate-100 pt-3 sm:flex-row sm:items-center">
                    <input
                      type="text"
                      value={draftNotes}
                      onChange={(e) =>
                        setNotesByDoc((prev) => ({
                          ...prev,
                          [item.credential_document_id]: e.target.value,
                        }))
                      }
                      placeholder="Reviewer comments (required for rejection, optional for approval)..."
                      className="flex-1 rounded-lg border border-slate-300 px-3 py-1.5 text-xs"
                    />
                    <div className="flex gap-2">
                      <button
                        type="button"
                        disabled={reviewMutation.isPending}
                        onClick={() =>
                          reviewMutation.mutate({
                            docId: item.credential_document_id,
                            decision: "Verified",
                            notes: draftNotes,
                          })
                        }
                        className="rounded-lg bg-teal-700 px-3.5 py-1.5 text-xs font-semibold text-white hover:bg-teal-800 disabled:opacity-60"
                      >
                        Verify &amp; Approve
                      </button>
                      <button
                        type="button"
                        disabled={reviewMutation.isPending || !draftNotes.trim()}
                        onClick={() =>
                          reviewMutation.mutate({
                            docId: item.credential_document_id,
                            decision: "Rejected",
                            notes: draftNotes,
                          })
                        }
                        className="rounded-lg border border-rose-300 bg-rose-50 px-3.5 py-1.5 text-xs font-semibold text-rose-800 hover:bg-rose-100 disabled:opacity-50"
                      >
                        Reject
                      </button>
                    </div>
                  </div>
                )}
              </li>
            );
          })}
        </ul>
      )}
    </div>
  );
}
