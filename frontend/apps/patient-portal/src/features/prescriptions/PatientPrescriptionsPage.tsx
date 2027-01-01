import { ApiRequestError } from "@mediconnect/api-client";
import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { AnimatedPage, SkeletonLoader } from "../../components/Motion";
import { PillIcon } from "../../components/ui/Icons";
import { Alert, Button, EmptyState, ErrorState, PageHeader } from "../../components/ui/Primitives";
import { patientApiClient } from "../../lib/api";

export function PatientPrescriptionsPage() {
  const [page, setPage] = useState(1);
  const [downloadingId, setDownloadingId] = useState<number | null>(null);
  const [downloadError, setDownloadError] = useState<string | null>(null);

  const rxQuery = useQuery({
    queryKey: ["patient-prescriptions", page],
    queryFn: ({ signal }) =>
      patientApiClient.listMyPrescriptions({ page, page_size: 10 }, { signal }),
    retry: false,
  });

  const handleDownloadPdf = async (prescriptionId: number, rxNumber: string) => {
    setDownloadError(null);
    setDownloadingId(prescriptionId);
    try {
      const blob = await patientApiClient.downloadMyPrescriptionPdf(prescriptionId);
      const url = URL.createObjectURL(blob);
      const anchor = document.createElement("a");
      anchor.href = url;
      anchor.download = `prescription-${rxNumber}.pdf`;
      document.body.appendChild(anchor);
      anchor.click();
      anchor.remove();
      URL.revokeObjectURL(url);
    } catch (err) {
      setDownloadError(
        err instanceof Error ? err.message : "Unable to download prescription PDF.",
      );
    } finally {
      setDownloadingId(null);
    }
  };

  const items = rxQuery.data?.items ?? [];
  const meta = rxQuery.data?.meta;

  return (
    <AnimatedPage className="space-y-6">
      <PageHeader
        eyebrow="Medications"
        title="Prescriptions"
        description="View issued electronic prescriptions and download official PDF copies."
      />

      {downloadError && <Alert tone="error">{downloadError}</Alert>}

      {rxQuery.isPending ? (
        <div className="space-y-3" aria-busy="true" aria-label="Loading prescriptions">
          <SkeletonLoader className="h-32 w-full" />
          <SkeletonLoader className="h-32 w-full" />
        </div>
      ) : rxQuery.isError ? (
        <ErrorState
          title="Unable to load prescriptions"
          description={
            rxQuery.error instanceof ApiRequestError
              ? rxQuery.error.message
              : rxQuery.error instanceof Error
                ? rxQuery.error.message
                : "Please try again."
          }
          onRetry={() => void rxQuery.refetch()}
        />
      ) : items.length === 0 ? (
        <EmptyState
          title="No issued prescriptions yet"
          description="Electronic prescriptions issued by your doctors will appear here."
        />
      ) : (
        <div className="space-y-4">
          {items.map((rx) => (
            <article
              key={rx.prescription_id}
              className="rounded-2xl border border-[#E2E8EB] bg-white p-6 shadow-2xs"
            >
              <div className="flex flex-col justify-between gap-3 border-b border-[#E2E8EB] pb-4 sm:flex-row sm:items-center">
                <div className="space-y-1">
                  <div className="flex flex-wrap items-center gap-2">
                    <PillIcon className="h-4 w-4 text-[#087F75]" />
                    <h2 className="text-base font-bold text-[#12304A]">
                      Prescription #{rx.prescription_number}
                    </h2>
                    <span className="rounded-full bg-[#EAF7F5] px-2.5 py-0.5 text-xs font-semibold text-[#087F75]">
                      {rx.prescription_status}
                    </span>
                  </div>
                  <p className="text-xs text-[#526575]">
                    {rx.doctor_name} &middot; {rx.hospital_name} &middot;{" "}
                    {new Date(rx.prescribed_at).toLocaleDateString()}
                  </p>
                </div>

                <Button
                  variant="secondary"
                  loading={downloadingId === rx.prescription_id}
                  onClick={() => void handleDownloadPdf(rx.prescription_id, rx.prescription_number)}
                  className="min-h-[38px] px-3.5 py-1.5 text-xs"
                >
                  Download PDF
                </Button>
              </div>

              <ul className="mt-4 space-y-2.5">
                {rx.items.map((item) => (
                  <li
                    key={item.prescription_item_id}
                    className="rounded-xl border border-[#E2E8EB] bg-[#F5F8FA] p-3.5"
                  >
                    <p className="text-sm font-semibold text-[#12304A]">
                      {item.medication_name} &mdash; {item.dosage} ({item.frequency})
                    </p>
                    {item.duration && (
                      <p className="mt-0.5 text-xs text-[#526575]">Duration: {item.duration}</p>
                    )}
                    {item.instructions && (
                      <p className="mt-0.5 text-xs text-[#526575]">
                        Instructions: {item.instructions}
                      </p>
                    )}
                  </li>
                ))}
              </ul>
            </article>
          ))}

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
      )}
    </AnimatedPage>
  );
}
