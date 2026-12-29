import type {
  InvestigationCategory,
  InvestigationPriority,
  InvestigationRequestItem,
  InvestigationStatus,
  MedicalDocumentType,
} from "@mediconnect/shared-types";
import { StatePanel, StatusBadge, SurfaceCard, useTenantContext } from "@mediconnect/ui";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useMemo, useState, type FormEvent } from "react";
import { doctorApiClient } from "../../lib/api";

const STATUS_BADGE_TONE: Record<InvestigationStatus, "neutral" | "info" | "success" | "danger"> = {
  Requested: "info",
  InProgress: "info",
  Completed: "success",
  Cancelled: "danger",
};

const STATUS_TABS: Array<{ label: string; value: InvestigationStatus | "All" }> = [
  { label: "All", value: "All" },
  { label: "Requested", value: "Requested" },
  { label: "In Progress", value: "InProgress" },
  { label: "Completed", value: "Completed" },
  { label: "Cancelled", value: "Cancelled" },
];

function formatDateTime(iso: string | null | undefined): string {
  if (!iso) return "—";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso;
  return d.toLocaleString("en-IN", { dateStyle: "medium", timeStyle: "short" });
}

export function DoctorInvestigationsPage() {
  const { selectedHospitalId } = useTenantContext();
  const queryClient = useQueryClient();

  const [statusFilter, setStatusFilter] = useState<InvestigationStatus | "All">("All");
  const [categoryFilter, setCategoryFilter] = useState<InvestigationCategory | "All">("All");
  const [search, setSearch] = useState("");
  const [selectedId, setSelectedId] = useState<number | null>(null);
  const [showCreateForm, setShowCreateForm] = useState(false);

  // Create form state
  const [newPatientId, setNewPatientId] = useState<string>("");
  const [newCategory, setNewCategory] = useState<InvestigationCategory>("Lab");
  const [newTestName, setNewTestName] = useState("");
  const [newPriority, setNewPriority] = useState<InvestigationPriority>("Routine");
  const [newIndication, setNewIndication] = useState("");
  const [newConsultationId, setNewConsultationId] = useState<string>("");
  const [formError, setFormError] = useState<string | null>(null);

  // Detail / interpretation edit state
  const [editStatus, setEditStatus] = useState<InvestigationStatus>("Requested");
  const [editFindings, setEditFindings] = useState("");
  const [editInterpretation, setEditInterpretation] = useState("");
  const [editConsultationId, setEditConsultationId] = useState<string>("");
  const [detailFeedback, setDetailFeedback] = useState<string | null>(null);

  // Upload report state
  const [uploadDocType, setUploadDocType] = useState<MedicalDocumentType>("LabReport");
  const [uploadFile, setUploadFile] = useState<File | null>(null);

  const investigationsQuery = useQuery({
    queryKey: [
      "doctor-investigations",
      selectedHospitalId,
      statusFilter,
      categoryFilter,
      search.trim(),
    ],
    queryFn: () =>
      doctorApiClient.listMyInvestigations({
        investigation_status: statusFilter === "All" ? undefined : statusFilter,
        category: categoryFilter === "All" ? undefined : categoryFilter,
        search: search.trim() || undefined,
        page: 1,
        page_size: 50,
      }),
    enabled: selectedHospitalId !== null,
  });

  const patientsQuery = useQuery({
    queryKey: ["doctor-patients", selectedHospitalId, "for-investigations"],
    queryFn: () => doctorApiClient.listDoctorPatients({ page: 1, page_size: 100 }),
    enabled: selectedHospitalId !== null,
  });

  const consultationsQuery = useQuery({
    queryKey: ["doctor-consultations", selectedHospitalId, "for-investigations"],
    queryFn: () => doctorApiClient.listDoctorConsultations({ page: 1, page_size: 50 }),
    enabled: selectedHospitalId !== null,
  });

  const items = useMemo(
    () => investigationsQuery.data?.items ?? [],
    [investigationsQuery.data?.items],
  );

  useEffect(() => {
    if (items.length === 0) {
      setSelectedId(null);
      return;
    }
    if (selectedId === null || !items.some((i) => i.investigation_request_id === selectedId)) {
      setSelectedId(items[0]!.investigation_request_id);
    }
  }, [items, selectedId]);

  const detailQuery = useQuery({
    queryKey: ["doctor-investigation-detail", selectedHospitalId, selectedId],
    queryFn: () => doctorApiClient.getMyInvestigationDetail(selectedId!),
    enabled: selectedHospitalId !== null && selectedId !== null,
  });

  const selectedInvestigation: InvestigationRequestItem | null =
    detailQuery.data ??
    items.find((i) => i.investigation_request_id === selectedId) ??
    null;

  const patientHistoryQuery = useQuery({
    queryKey: [
      "doctor-patient-investigations",
      selectedHospitalId,
      selectedInvestigation?.patient_id ?? null,
    ],
    queryFn: () =>
      doctorApiClient.listPatientInvestigations(selectedInvestigation!.patient_id),
    enabled: selectedHospitalId !== null && selectedInvestigation !== null,
  });

  useEffect(() => {
    if (!selectedInvestigation) return;
    setEditStatus(selectedInvestigation.investigation_status);
    setEditFindings(selectedInvestigation.findings_summary ?? "");
    setEditInterpretation(selectedInvestigation.clinical_interpretation ?? "");
    setEditConsultationId(
      selectedInvestigation.consultation_id != null
        ? String(selectedInvestigation.consultation_id)
        : "",
    );
    setDetailFeedback(null);
  }, [selectedInvestigation]);

  const createMutation = useMutation({
    mutationFn: () =>
      doctorApiClient.createMyInvestigation({
        patient_id: Number(newPatientId),
        consultation_id: newConsultationId ? Number(newConsultationId) : null,
        investigation_category: newCategory,
        test_name: newTestName.trim(),
        clinical_indication: newIndication.trim() || null,
        priority: newPriority,
      }),
    onSuccess: (created) => {
      setFormError(null);
      setNewTestName("");
      setNewIndication("");
      setNewConsultationId("");
      setShowCreateForm(false);
      setSelectedId(created.investigation_request_id);
      void queryClient.invalidateQueries({ queryKey: ["doctor-investigations"] });
      void queryClient.invalidateQueries({ queryKey: ["doctor-patient-investigations"] });
    },
    onError: (err) => {
      setFormError(
        err instanceof Error ? err.message : "Unable to create investigation request.",
      );
    },
  });

  const updateMutation = useMutation({
    mutationFn: () =>
      doctorApiClient.updateMyInvestigation(selectedInvestigation!.investigation_request_id, {
        investigation_status: editStatus,
        findings_summary: editFindings,
        clinical_interpretation: editInterpretation,
        consultation_id: editConsultationId ? Number(editConsultationId) : null,
      }),
    onSuccess: () => {
      setDetailFeedback("Investigation findings and status saved.");
      void queryClient.invalidateQueries({ queryKey: ["doctor-investigations"] });
      void queryClient.invalidateQueries({ queryKey: ["doctor-investigation-detail"] });
      void queryClient.invalidateQueries({ queryKey: ["doctor-patient-investigations"] });
    },
    onError: (err) => {
      setDetailFeedback(
        err instanceof Error ? err.message : "Unable to update investigation.",
      );
    },
  });

  const uploadMutation = useMutation({
    mutationFn: () =>
      doctorApiClient.uploadDoctorMedicalReport({
        patient_id: selectedInvestigation!.patient_id,
        document_type: uploadDocType,
        consultation_id: selectedInvestigation!.consultation_id,
        investigation_id: selectedInvestigation!.investigation_request_id,
        file: uploadFile!,
      }),
    onSuccess: () => {
      setUploadFile(null);
      setDetailFeedback("Medical report uploaded and linked to investigation.");
      void queryClient.invalidateQueries({ queryKey: ["doctor-investigations"] });
      void queryClient.invalidateQueries({ queryKey: ["doctor-investigation-detail"] });
      void queryClient.invalidateQueries({ queryKey: ["doctor-patient-investigations"] });
    },
    onError: (err) => {
      setDetailFeedback(
        err instanceof Error ? err.message : "Unable to upload medical report.",
      );
    },
  });

  const handleCreateSubmit = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    setFormError(null);
    if (!newPatientId) {
      setFormError("Please select an entitled patient.");
      return;
    }
    if (newTestName.trim().length < 2) {
      setFormError("Please enter a valid laboratory or imaging test name.");
      return;
    }
    createMutation.mutate();
  };

  const handleDownloadDocument = async (documentId: number, filename: string) => {
    try {
      const blob = await doctorApiClient.downloadDoctorMedicalReport(documentId);
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = filename;
      document.body.appendChild(a);
      a.click();
      a.remove();
      URL.revokeObjectURL(url);
    } catch (err) {
      setDetailFeedback(err instanceof Error ? err.message : "Unable to download report.");
    }
  };

  const patientOptions = patientsQuery.data?.items ?? [];
  const consultationOptions = consultationsQuery.data?.items ?? [];

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold text-[#172B4D]">
            Medical Investigations &amp; Reports
          </h1>
          <p className="mt-1 text-sm text-[#64748B]">
            Order laboratory and imaging tests, upload reports, record clinical interpretations, and
            link findings to consultations.
          </p>
        </div>
        <button
          type="button"
          onClick={() => setShowCreateForm((prev) => !prev)}
          className="rounded-lg bg-[#0f4c5c] px-4 py-2 text-sm font-medium text-white hover:bg-[#0c3c49]"
        >
          {showCreateForm ? "Close Order Form" : "New Investigation Request"}
        </button>
      </div>

      {showCreateForm && (
        <SurfaceCard title="Order Laboratory or Imaging Investigation">
          <form onSubmit={handleCreateSubmit} className="grid gap-4 sm:grid-cols-2">
            <div>
              <label
                htmlFor="inv-patient"
                className="block text-xs font-semibold uppercase tracking-wide text-slate-600"
              >
                Entitled Patient
              </label>
              <select
                id="inv-patient"
                value={newPatientId}
                onChange={(e) => setNewPatientId(e.target.value)}
                className="mt-1 h-10 w-full rounded-lg border border-slate-300 bg-white px-3 text-sm"
              >
                <option value="">Select patient...</option>
                {patientOptions.map((p) => (
                  <option key={p.patient_id} value={String(p.patient_id)}>
                    {p.full_name} {p.medical_record_number ? `(${p.medical_record_number})` : ""}
                  </option>
                ))}
              </select>
            </div>

            <div>
              <label
                htmlFor="inv-category"
                className="block text-xs font-semibold uppercase tracking-wide text-slate-600"
              >
                Category
              </label>
              <select
                id="inv-category"
                value={newCategory}
                onChange={(e) => setNewCategory(e.target.value as InvestigationCategory)}
                className="mt-1 h-10 w-full rounded-lg border border-slate-300 bg-white px-3 text-sm"
              >
                <option value="Lab">Laboratory Test</option>
                <option value="Imaging">Radiology / Imaging</option>
              </select>
            </div>

            <div>
              <label
                htmlFor="inv-test-name"
                className="block text-xs font-semibold uppercase tracking-wide text-slate-600"
              >
                Test / Study Name
              </label>
              <input
                id="inv-test-name"
                type="text"
                value={newTestName}
                onChange={(e) => setNewTestName(e.target.value)}
                placeholder="e.g., Complete Blood Count (CBC) or Chest X-Ray PA"
                className="mt-1 h-10 w-full rounded-lg border border-slate-300 px-3 text-sm"
              />
            </div>

            <div className="grid grid-cols-2 gap-3">
              <div>
                <label
                  htmlFor="inv-priority"
                  className="block text-xs font-semibold uppercase tracking-wide text-slate-600"
                >
                  Priority
                </label>
                <select
                  id="inv-priority"
                  value={newPriority}
                  onChange={(e) => setNewPriority(e.target.value as InvestigationPriority)}
                  className="mt-1 h-10 w-full rounded-lg border border-slate-300 bg-white px-3 text-sm"
                >
                  <option value="Routine">Routine</option>
                  <option value="Urgent">Urgent</option>
                  <option value="Stat">Stat</option>
                </select>
              </div>

              <div>
                <label
                  htmlFor="inv-consult"
                  className="block text-xs font-semibold uppercase tracking-wide text-slate-600"
                >
                  Consultation (Optional)
                </label>
                <select
                  id="inv-consult"
                  value={newConsultationId}
                  onChange={(e) => setNewConsultationId(e.target.value)}
                  className="mt-1 h-10 w-full rounded-lg border border-slate-300 bg-white px-3 text-sm"
                >
                  <option value="">None</option>
                  {consultationOptions
                    .filter((c) => !newPatientId || c.patient_id === Number(newPatientId))
                    .map((c) => (
                      <option key={c.consultation_id} value={String(c.consultation_id)}>
                        #{c.consultation_id} — {c.patient_name}
                      </option>
                    ))}
                </select>
              </div>
            </div>

            <div className="sm:col-span-2">
              <label
                htmlFor="inv-indication"
                className="block text-xs font-semibold uppercase tracking-wide text-slate-600"
              >
                Clinical Indication
              </label>
              <textarea
                id="inv-indication"
                rows={2}
                value={newIndication}
                onChange={(e) => setNewIndication(e.target.value)}
                placeholder="Reason for investigation or relevant clinical symptoms..."
                className="mt-1 w-full rounded-lg border border-slate-300 p-2.5 text-sm"
              />
            </div>

            {formError && (
              <p role="alert" className="text-sm text-rose-700 sm:col-span-2">
                {formError}
              </p>
            )}

            <div className="sm:col-span-2 flex justify-end gap-2">
              <button
                type="submit"
                disabled={createMutation.isPending}
                className="rounded-lg bg-[#0f4c5c] px-4 py-2 text-sm font-medium text-white hover:bg-[#0c3c49] disabled:opacity-60"
              >
                {createMutation.isPending ? "Submitting..." : "Submit Investigation Request"}
              </button>
            </div>
          </form>
        </SurfaceCard>
      )}

      {/* Filters */}
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex flex-wrap gap-1.5" role="tablist" aria-label="Investigation status filter">
          {STATUS_TABS.map((tab) => (
            <button
              key={tab.value}
              type="button"
              onClick={() => setStatusFilter(tab.value)}
              className={`rounded-lg px-3 py-1.5 text-xs font-medium transition ${
                statusFilter === tab.value
                  ? "bg-[#10243A] text-white"
                  : "border border-slate-200 bg-white text-slate-700 hover:bg-slate-50"
              }`}
            >
              {tab.label}
            </button>
          ))}
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <select
            aria-label="Filter by category"
            value={categoryFilter}
            onChange={(e) => setCategoryFilter(e.target.value as InvestigationCategory | "All")}
            className="h-9 rounded-lg border border-slate-200 bg-white px-2.5 text-xs text-slate-700"
          >
            <option value="All">All Categories</option>
            <option value="Lab">Lab</option>
            <option value="Imaging">Imaging</option>
          </select>
          <input
            type="search"
            aria-label="Search investigations"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Search test or patient..."
            className="h-9 w-52 rounded-lg border border-slate-200 bg-white px-3 text-xs text-slate-800"
          />
        </div>
      </div>

      {investigationsQuery.isPending ? (
        <StatePanel
          variant="loading"
          title="Loading Investigations..."
          description="Fetching laboratory and imaging requests for your active hospital."
        />
      ) : investigationsQuery.isError ? (
        <StatePanel
          variant="error"
          title="Unable to Load Investigations"
          description={
            investigationsQuery.error instanceof Error
              ? investigationsQuery.error.message
              : "Failed to load investigation requests."
          }
        />
      ) : items.length === 0 ? (
        <StatePanel
          variant="empty"
          title="No Investigation Requests Found"
          description="Create a new laboratory or imaging request using the button above."
        />
      ) : (
        <div className="grid gap-6 lg:grid-cols-12">
          {/* Left: Investigation List */}
          <div className="space-y-2.5 lg:col-span-5">
            {items.map((item) => {
              const active = item.investigation_request_id === selectedInvestigation?.investigation_request_id;
              return (
                <button
                  key={item.investigation_request_id}
                  type="button"
                  onClick={() => setSelectedId(item.investigation_request_id)}
                  className={`w-full rounded-xl border p-4 text-left transition ${
                    active
                      ? "border-[#0f4c5c] bg-teal-50/40 shadow-sm"
                      : "border-slate-200 bg-white hover:border-slate-300"
                  }`}
                >
                  <div className="flex items-start justify-between gap-2">
                    <div>
                      <p className="text-sm font-semibold text-[#172B4D]">{item.test_name}</p>
                      <p className="mt-0.5 text-xs text-[#64748B]">
                        {item.patient_name}
                        {item.medical_record_number ? ` · ${item.medical_record_number}` : ""}
                      </p>
                    </div>
                    <StatusBadge tone={STATUS_BADGE_TONE[item.investigation_status]}>
                      {item.investigation_status}
                    </StatusBadge>
                  </div>
                  <div className="mt-2 flex flex-wrap items-center gap-2 text-[11px] text-slate-500">
                    <span className="rounded bg-slate-100 px-2 py-0.5 font-medium text-slate-700">
                      {item.investigation_category}
                    </span>
                    <span>Priority: {item.priority}</span>
                    <span>· {formatDateTime(item.requested_at)}</span>
                  </div>
                </button>
              );
            })}
          </div>

          {/* Right: Detail, Interpretation, Upload & Patient History */}
          {selectedInvestigation && (
            <div className="space-y-5 lg:col-span-7">
              <SurfaceCard title={`Investigation #${selectedInvestigation.investigation_request_id}`}>
                <div className="space-y-4 text-sm">
                  <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-100 pb-3">
                    <div>
                      <p className="text-base font-semibold text-[#172B4D]">
                        {selectedInvestigation.test_name}
                      </p>
                      <p className="text-xs text-[#64748B]">
                        Patient: {selectedInvestigation.patient_name} · Category:{" "}
                        {selectedInvestigation.investigation_category} · Priority:{" "}
                        {selectedInvestigation.priority}
                      </p>
                    </div>
                    <StatusBadge tone={STATUS_BADGE_TONE[selectedInvestigation.investigation_status]}>
                      {selectedInvestigation.investigation_status}
                    </StatusBadge>
                  </div>

                  {selectedInvestigation.clinical_indication && (
                    <p className="text-xs text-slate-700">
                      <span className="font-semibold">Indication:</span>{" "}
                      {selectedInvestigation.clinical_indication}
                    </p>
                  )}

                  <div className="grid gap-3 sm:grid-cols-2">
                    <div>
                      <label
                        htmlFor="detail-status"
                        className="block text-xs font-semibold text-slate-600"
                      >
                        Status
                      </label>
                      <select
                        id="detail-status"
                        value={editStatus}
                        onChange={(e) => setEditStatus(e.target.value as InvestigationStatus)}
                        className="mt-1 h-9 w-full rounded-lg border border-slate-300 bg-white px-2.5 text-xs"
                      >
                        <option value="Requested">Requested</option>
                        <option value="InProgress">InProgress</option>
                        <option value="Completed">Completed</option>
                        <option value="Cancelled">Cancelled</option>
                      </select>
                    </div>

                    <div>
                      <label
                        htmlFor="detail-consult"
                        className="block text-xs font-semibold text-slate-600"
                      >
                        Linked Consultation
                      </label>
                      <select
                        id="detail-consult"
                        value={editConsultationId}
                        onChange={(e) => setEditConsultationId(e.target.value)}
                        className="mt-1 h-9 w-full rounded-lg border border-slate-300 bg-white px-2.5 text-xs"
                      >
                        <option value="">Not linked</option>
                        {consultationOptions
                          .filter((c) => c.patient_id === selectedInvestigation.patient_id)
                          .map((c) => (
                            <option key={c.consultation_id} value={String(c.consultation_id)}>
                              Consultation #{c.consultation_id} ({c.consultation_status})
                            </option>
                          ))}
                      </select>
                    </div>
                  </div>

                  <div>
                    <label
                      htmlFor="detail-findings"
                      className="block text-xs font-semibold text-slate-600"
                    >
                      Findings Summary
                    </label>
                    <textarea
                      id="detail-findings"
                      rows={2}
                      value={editFindings}
                      onChange={(e) => setEditFindings(e.target.value)}
                      placeholder="Key quantitative values or imaging observations..."
                      className="mt-1 w-full rounded-lg border border-slate-300 p-2 text-xs"
                    />
                  </div>

                  <div>
                    <label
                      htmlFor="detail-interpretation"
                      className="block text-xs font-semibold text-slate-600"
                    >
                      Clinical Interpretation
                    </label>
                    <textarea
                      id="detail-interpretation"
                      rows={2}
                      value={editInterpretation}
                      onChange={(e) => setEditInterpretation(e.target.value)}
                      placeholder="Doctor's clinical interpretation and follow-up plan..."
                      className="mt-1 w-full rounded-lg border border-slate-300 p-2 text-xs"
                    />
                  </div>

                  <div className="flex items-center justify-between gap-2">
                    <button
                      type="button"
                      disabled={updateMutation.isPending}
                      onClick={() => updateMutation.mutate()}
                      className="rounded-lg bg-[#0f4c5c] px-3.5 py-2 text-xs font-medium text-white hover:bg-[#0c3c49] disabled:opacity-60"
                    >
                      {updateMutation.isPending ? "Saving..." : "Save Findings & Link"}
                    </button>

                    {selectedInvestigation.document && (
                      <button
                        type="button"
                        onClick={() =>
                          void handleDownloadDocument(
                            selectedInvestigation.document!.medical_document_id,
                            selectedInvestigation.document!.original_file_name,
                          )
                        }
                        className="rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50"
                      >
                        Download Linked Report ({selectedInvestigation.document.original_file_name})
                      </button>
                    )}
                  </div>

                  {detailFeedback && (
                    <p role="status" className="text-xs font-medium text-[#0f4c5c]">
                      {detailFeedback}
                    </p>
                  )}

                  {/* Upload Medical Report */}
                  <div className="border-t border-slate-100 pt-4">
                    <p className="text-xs font-semibold text-[#172B4D]">
                      Upload &amp; Attach Medical Report (PDF, PNG, JPEG, WEBP, TXT)
                    </p>
                    <div className="mt-2 flex flex-wrap items-center gap-2">
                      <select
                        aria-label="Report document type"
                        value={uploadDocType}
                        onChange={(e) => setUploadDocType(e.target.value as MedicalDocumentType)}
                        className="h-9 rounded-lg border border-slate-300 bg-white px-2.5 text-xs"
                      >
                        <option value="LabReport">Lab Report</option>
                        <option value="ImagingReport">Imaging Report</option>
                        <option value="ClinicalDocument">Clinical Document</option>
                        <option value="DischargeSummary">Discharge Summary</option>
                      </select>
                      <input
                        aria-label="Select medical report file"
                        type="file"
                        accept=".pdf,.png,.jpg,.jpeg,.webp,.txt"
                        onChange={(e) => setUploadFile(e.target.files?.[0] ?? null)}
                        className="text-xs text-slate-600"
                      />
                      <button
                        type="button"
                        disabled={!uploadFile || uploadMutation.isPending}
                        onClick={() => uploadMutation.mutate()}
                        className="rounded-lg bg-[#2563EB] px-3 py-1.5 text-xs font-medium text-white hover:bg-[#1D4ED8] disabled:opacity-50"
                      >
                        {uploadMutation.isPending ? "Uploading..." : "Upload Report"}
                      </button>
                    </div>
                  </div>
                </div>
              </SurfaceCard>

              {/* Patient Investigation & Document History */}
              <SurfaceCard
                title={`Patient History — ${selectedInvestigation.patient_name}`}
              >
                {patientHistoryQuery.isPending ? (
                  <p className="text-xs text-slate-500">Loading patient history...</p>
                ) : patientHistoryQuery.data ? (
                  <div className="space-y-3 text-xs">
                    <p className="text-slate-600">
                      Total investigations: {patientHistoryQuery.data.investigations.length} ·
                      Uploaded documents: {patientHistoryQuery.data.documents.length}
                    </p>
                    {patientHistoryQuery.data.documents.length > 0 && (
                      <ul className="divide-y divide-slate-100 rounded-lg border border-slate-200">
                        {patientHistoryQuery.data.documents.map((doc) => (
                          <li
                            key={doc.medical_document_id}
                            className="flex items-center justify-between gap-2 px-3 py-2"
                          >
                            <div>
                              <p className="font-medium text-slate-800">
                                {doc.original_file_name}
                              </p>
                              <p className="text-[11px] text-slate-500">
                                {doc.document_type} · {formatDateTime(doc.uploaded_at)}
                              </p>
                            </div>
                            <button
                              type="button"
                              onClick={() =>
                                void handleDownloadDocument(
                                  doc.medical_document_id,
                                  doc.original_file_name,
                                )
                              }
                              className="rounded border border-slate-300 px-2.5 py-1 text-[11px] font-medium text-slate-700 hover:bg-slate-50"
                            >
                              Download
                            </button>
                          </li>
                        ))}
                      </ul>
                    )}
                  </div>
                ) : null}
              </SurfaceCard>
            </div>
          )}
        </div>
      )}
    </div>
  );
}
