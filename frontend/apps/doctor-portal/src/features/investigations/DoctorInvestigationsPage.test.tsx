import { TenantProvider } from "@mediconnect/ui";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { DoctorInvestigationsPage } from "./DoctorInvestigationsPage";

const apiMocks = vi.hoisted(() => ({
  listMyInvestigations: vi.fn(),
  createMyInvestigation: vi.fn(),
  getMyInvestigationDetail: vi.fn(),
  updateMyInvestigation: vi.fn(),
  listPatientInvestigations: vi.fn(),
  uploadDoctorMedicalReport: vi.fn(),
  downloadDoctorMedicalReport: vi.fn(),
  listDoctorPatients: vi.fn(),
  listDoctorConsultations: vi.fn(),
}));

vi.mock("../../lib/api", () => ({
  doctorApiClient: apiMocks,
}));

function renderPage() {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  const principal = {
    user_id: 1,
    subject_id: "doc-001",
    identity_provider: "EntraID" as const,
    email: "doc@hospital.org",
    display_name: "Dr. Test",
    account_status: "Active",
    roles: ["Doctor" as const],
    mfa_verified: true,
    hospital_memberships: [
      {
        hospital_id: 1,
        hospital_code: "H1",
        hospital_name: "Hospital One",
        hospital_status: "Active" as const,
        role: "Doctor" as const,
        is_active: true,
      },
    ],
  };

  return render(
    <QueryClientProvider client={qc}>
      <TenantProvider principal={principal} allowedRoles={["Doctor"]}>
        <DoctorInvestigationsPage />
      </TenantProvider>
    </QueryClientProvider>,
  );
}

describe("DoctorInvestigationsPage", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    const baseItem = {
      investigation_request_id: 10,
      hospital_id: 1,
      patient_id: 201,
      patient_name: "Aarav Menon",
      medical_record_number: "MRN-001",
      doctor_id: 5,
      consultation_id: 401,
      medical_document_id: null,
      document: null,
      investigation_category: "Lab" as const,
      test_name: "Complete Blood Count (CBC)",
      clinical_indication: "Fatigue",
      priority: "Urgent" as const,
      investigation_status: "Requested" as const,
      findings_summary: null,
      clinical_interpretation: null,
      requested_at: "2026-12-29T10:00:00Z",
      completed_at: null,
      updated_at: "2026-12-29T10:00:00Z",
    };
    apiMocks.listMyInvestigations.mockResolvedValue({
      items: [baseItem],
      total: 1,
      page: 1,
      page_size: 50,
    });
    apiMocks.getMyInvestigationDetail.mockResolvedValue(baseItem);
    apiMocks.listPatientInvestigations.mockResolvedValue({
      patient_id: 201,
      patient_name: "Aarav Menon",
      medical_record_number: "MRN-001",
      investigations: [baseItem],
      documents: [],
    });
    apiMocks.listDoctorPatients.mockResolvedValue({
      items: [{ patient_id: 201, full_name: "Aarav Menon", medical_record_number: "MRN-001" }],
      total: 1,
    });
    apiMocks.listDoctorConsultations.mockResolvedValue({
      items: [{ consultation_id: 401, patient_id: 201, patient_name: "Aarav Menon", consultation_status: "InProgress" }],
      total: 1,
    });
    apiMocks.createMyInvestigation.mockResolvedValue({
      ...baseItem,
      investigation_request_id: 11,
      test_name: "Chest X-Ray PA",
      investigation_category: "Imaging",
    });
    apiMocks.updateMyInvestigation.mockResolvedValue({
      ...baseItem,
      investigation_status: "Completed",
      clinical_interpretation: "Normal study",
    });
  });

  it("renders investigation list, detail panel, and creates a new investigation request", async () => {
    renderPage();

    expect(await screen.findByText("Complete Blood Count (CBC)")).toBeInTheDocument();
    expect(screen.getByText("Investigation #10")).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "New Investigation Request" }));
    fireEvent.change(screen.getByLabelText("Entitled Patient"), { target: { value: "201" } });
    fireEvent.change(screen.getByLabelText("Category"), { target: { value: "Imaging" } });
    fireEvent.change(screen.getByLabelText("Test / Study Name"), {
      target: { value: "Chest X-Ray PA" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Submit Investigation Request" }));

    await waitFor(() => {
      expect(apiMocks.createMyInvestigation).toHaveBeenCalledWith(
        expect.objectContaining({
          patient_id: 201,
          investigation_category: "Imaging",
          test_name: "Chest X-Ray PA",
        }),
      );
    });
  });

  it("updates findings and clinical interpretation on an investigation", async () => {
    renderPage();
    await screen.findByText("Investigation #10");

    fireEvent.change(screen.getByLabelText("Status"), { target: { value: "Completed" } });
    fireEvent.change(screen.getByLabelText("Clinical Interpretation"), {
      target: { value: "Normal study" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Save Findings & Link" }));

    await waitFor(() => {
      expect(apiMocks.updateMyInvestigation).toHaveBeenCalledWith(
        10,
        expect.objectContaining({
          investigation_status: "Completed",
          clinical_interpretation: "Normal study",
        }),
      );
    });
  });
});
