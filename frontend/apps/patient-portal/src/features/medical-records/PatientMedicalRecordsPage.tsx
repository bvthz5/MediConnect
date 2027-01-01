import { ApiRequestError } from "@mediconnect/api-client";
import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { AnimatedPage, SkeletonLoader } from "../../components/Motion";
import { FileTextIcon } from "../../components/ui/Icons";
import { Button, EmptyState, ErrorState, PageHeader } from "../../components/ui/Primitives";
import { patientApiClient } from "../../lib/api";

export function PatientMedicalRecordsPage() {
  const [page, setPage] = useState(1);
  const [selectedConsultId, setSelectedConsultId] = useState<number | null>(null);

  const recordsQuery = useQuery({
    queryKey: ["patient-medical-records", page],
    queryFn: ({ signal }) =>
      patientApiClient.listMyMedicalRecords({ page, page_size: 10 }, { signal }),
    retry: false,
  });

  const detailQuery = useQuery({
    queryKey: ["patient-medical-record-detail", selectedConsultId],
    queryFn: ({ signal }) =>
      patientApiClient.getMyMedicalRecordDetail(selectedConsultId as number, { signal }),
    enabled: selectedConsultId !== null,
    retry: false,
  });

  const items = recordsQuery.data?.items ?? [];
  const meta = recordsQuery.data?.meta;

  return (
    <AnimatedPage className="space-y-6">
      <PageHeader
        eyebrow="Clinical History"
        title="Health Records"
        description="View finalized consultation summaries from your completed MediConnect hospital visits."
      />

      {recordsQuery.isPending ? (
        <div className="space-y-3" aria-busy="true" aria-label="Loading health records">
          <SkeletonLoader className="h-24 w-full" />
          <SkeletonLoader className="h-24 w-full" />
        </div>
      ) : recordsQuery.isError ? (
        <ErrorState
          title="Unable to load health records"
          description={
            recordsQuery.error instanceof ApiRequestError
              ? recordsQuery.error.message
              : recordsQuery.error instanceof Error
                ? recordsQuery.error.message
                : "Please try again."
          }
          onRetry={() => void recordsQuery.refetch()}
        />
      ) : items.length === 0 ? (
        <EmptyState
          title="No completed consultation records yet"
          description="Finalized visit summaries will appear here after your doctor completes a consultation."
        />
      ) : (
        <div className="grid gap-6 lg:grid-cols-12">
          <div className="space-y-3 lg:col-span-6">
            {items.map((rec) => {
              const selected = selectedConsultId === rec.consultation_id;
              return (
                <article
                  key={rec.consultation_id}
                  className={`rounded-2xl border p-5 shadow-2xs transition ${
                    selected
                      ? "border-[#087F75] bg-[#EAF7F5]/40"
                      : "border-[#E2E8EB] bg-white"
                  }`}
                >
                  <div className="flex items-start justify-between gap-3">
                    <div className="space-y-1">
                      <div className="flex items-center gap-2">
                        <FileTextIcon className="h-4 w-4 text-[#087F75]" />
                        <h2 className="text-base font-semibold text-[#12304A]">
                          {rec.doctor_name}
                        </h2>
                      </div>
                      <p className="text-xs font-medium text-[#526575]">{rec.hospital_name}</p>
                      <p className="text-xs text-[#5F7180]">
                        {new Date(rec.completed_at ?? rec.started_at).toLocaleDateString()}
                      </p>
                      {rec.latest_note_preview && (
                        <p className="pt-1 text-xs leading-relaxed text-[#526575]">
                          {rec.latest_note_preview}
                        </p>
                      )}
                    </div>
                    <Button
                      variant="secondary"
                      onClick={() => setSelectedConsultId(rec.consultation_id)}
                      className="min-h-[38px] shrink-0 px-3 py-1.5 text-xs"
                    >
                      View summary
                    </Button>
                  </div>
                </article>
              );
            })}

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

          <div className="lg:col-span-6">
            {selectedConsultId === null ? (
              <EmptyState
                title="Select a consultation"
                description="Choose any completed visit on the left to read the finalized clinical summary."
              />
            ) : detailQuery.isPending ? (
              <SkeletonLoader className="h-56 w-full" />
            ) : detailQuery.isError || !detailQuery.data ? (
              <ErrorState
                title="Unable to load summary"
                description="Please try selecting the consultation again."
                onRetry={() => void detailQuery.refetch()}
              />
            ) : (
              <section className="rounded-2xl border border-[#E2E8EB] bg-white p-6 shadow-2xs">
                <h2 className="text-lg font-bold text-[#12304A]">
                  {detailQuery.data.doctor_name}
                </h2>
                <p className="text-xs font-medium text-[#526575]">
                  {detailQuery.data.hospital_name} &middot;{" "}
                  {new Date(
                    detailQuery.data.completed_at ?? detailQuery.data.started_at,
                  ).toLocaleString()}
                </p>
                <div className="mt-4 space-y-3">
                  {detailQuery.data.notes.length === 0 ? (
                    <p className="text-sm text-[#5F7180]">
                      No finalized clinical notes were attached to this visit.
                    </p>
                  ) : (
                    detailQuery.data.notes.map((note) => (
                      <div
                        key={note.note_id}
                        className="rounded-xl border border-[#E2E8EB] bg-[#F5F8FA] p-4"
                      >
                        <p className="text-xs font-semibold text-[#087F75]">
                          {note.note_status} &middot; Version {note.version_no}
                        </p>
                        <p className="mt-1.5 whitespace-pre-line text-sm leading-relaxed text-[#12304A]">
                          {note.note_text}
                        </p>
                      </div>
                    ))
                  )}
                </div>
              </section>
            )}
          </div>
        </div>
      )}
    </AnimatedPage>
  );
}
