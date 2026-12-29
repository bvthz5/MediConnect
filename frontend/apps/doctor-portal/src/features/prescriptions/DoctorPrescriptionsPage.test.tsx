import type {
  DoctorPrescriptionDetailResponse,
  DoctorPrescriptionListResponse,
  EligiblePrescriptionConsultationItem,
} from "@mediconnect/shared-types";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { DoctorPrescriptionsPage } from "./DoctorPrescriptionsPage";

const tenantMock = vi.hoisted(() => ({
  selectedHospitalId: 7 as number | null,
}));

const apiMocks = vi.hoisted(() => ({
  listDoctorPrescriptions: vi.fn(),
  listEligiblePrescriptionConsultations: vi.fn(),
  issueDoctorPrescription: vi.fn(),
  getDoctorPrescriptionDetail: vi.fn(),
  amendDoctorPrescription: vi.fn(),
  withdrawDoctorPrescription: vi.fn(),
  downloadDoctorPrescriptionPdf: vi.fn(),
  getPatientAllergies: vi.fn(),
  screenPrescriptionSafety: vi.fn(),
}));

vi.mock("@mediconnect/ui", async () => {
  const actual = await vi.importActual<typeof import("@mediconnect/ui")>("@mediconnect/ui");
  return {
    ...actual,
    useTenantContext: () => ({
      selectedHospitalId: tenantMock.selectedHospitalId,
      selectedHospital: null,
      hospitals: [],
      setSelectedHospitalId: vi.fn(),
    }),
  };
});

vi.mock("../../lib/api", () => ({
  doctorApiClient: apiMocks,
}));

const RX1_SUMMARY = {
  prescription_id: 701,
  prescription_number: "RX-20270201-AAAA1111",
  consultation_id: 401,
  consultation_status: "Open",
  consultation_started_at: "2027-02-01T09:05:00Z",
  appointment_id: 301,
  slot_date: "2027-02-01",
  start_time: "09:00:00",
  end_time: "09:30:00",
  appointment_mode: "Online",
  patient_id: 201,
  patient_name: "Maya Alpha",
  medical_record_number: "MRN-A-100",
  date_of_birth: "1990-05-10",
  doctor_id: 101,
  doctor_name: "Dr. Emerin John",
  hospital_id: 7,
  hospital_name: "Trinity Specialty Hospital",
  prescribed_at: "2027-02-01T09:15:00Z",
  prescription_status: "Issued",
  supersedes_prescription_id: null,
  item_count: 1,
  items: [
    {
      prescription_item_id: 801,
      medication_name: "Amoxicillin",
      dosage: "500 mg",
      frequency: "TID",
      duration: "7 days",
      instructions: "Take after meals",
      display_order: 1,
    },
  ],
};

const RX1_DETAIL: DoctorPrescriptionDetailResponse = {
  ...RX1_SUMMARY,
  supersedes: null,
  superseded_by: null,
  amendment_history: [
    {
      prescription_id: 701,
      prescription_number: "RX-20270201-AAAA1111",
      prescription_status: "Issued",
      prescribed_at: "2027-02-01T09:15:00Z",
      supersedes_prescription_id: null,
    },
  ],
};

const ELIGIBLE_CONSULTATIONS: EligiblePrescriptionConsultationItem[] = [
  {
    consultation_id: 401,
    appointment_id: 301,
    patient_id: 201,
    patient_name: "Maya Alpha",
    medical_record_number: "MRN-A-100",
    date_of_birth: "1990-05-10",
    slot_date: "2027-02-01",
    start_time: "09:00:00",
    end_time: "09:30:00",
    appointment_mode: "Online",
    consultation_status: "Open",
    started_at: "2027-02-01T09:05:00Z",
    completed_at: null,
    existing_prescription_count: 1,
  },
];

function renderPage() {
  const qc = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  return render(
    <QueryClientProvider client={qc}>
      <DoctorPrescriptionsPage />
    </QueryClientProvider>,
  );
}

describe("DoctorPrescriptionsPage", () => {
  beforeEach(() => {
    tenantMock.selectedHospitalId = 7;
    apiMocks.listDoctorPrescriptions.mockReset();
    apiMocks.listEligiblePrescriptionConsultations.mockReset();
    apiMocks.issueDoctorPrescription.mockReset();
    apiMocks.getDoctorPrescriptionDetail.mockReset();
    apiMocks.amendDoctorPrescription.mockReset();
    apiMocks.withdrawDoctorPrescription.mockReset();
    apiMocks.downloadDoctorPrescriptionPdf.mockReset();
  });

  it("renders prescription history, filters, read-only detail, and withdrawal confirmation", async () => {
    const withdrawnDetail: DoctorPrescriptionDetailResponse = {
      ...RX1_DETAIL,
      prescription_status: "Withdrawn",
    };

    let isWithdrawn = false;
    apiMocks.listDoctorPrescriptions.mockImplementation(async () => ({
      items: [isWithdrawn ? { ...RX1_SUMMARY, prescription_status: "Withdrawn" } : RX1_SUMMARY],
      total: 1,
      page: 1,
      page_size: 10,
      total_pages: 1,
      status_counts: isWithdrawn
        ? { issued: 0, amended: 0, withdrawn: 1 }
        : { issued: 1, amended: 0, withdrawn: 0 },
    } satisfies DoctorPrescriptionListResponse));
    apiMocks.listEligiblePrescriptionConsultations.mockResolvedValue(ELIGIBLE_CONSULTATIONS);
    apiMocks.getDoctorPrescriptionDetail.mockImplementation(async () =>
      isWithdrawn ? withdrawnDetail : RX1_DETAIL,
    );
    apiMocks.withdrawDoctorPrescription.mockImplementation(async () => {
      isWithdrawn = true;
      return withdrawnDetail;
    });

    const { container } = renderPage();
    expect(screen.getByLabelText("Loading prescriptions")).toBeInTheDocument();

    await waitFor(() => {
      expect(screen.getByText("Access Audited")).toBeInTheDocument();
    });

    expect(screen.getByText(/Amoxicillin/i)).toBeInTheDocument();
    expect(screen.getByText(/Amendment History \(1\)/i)).toBeInTheDocument();

    // Filter by status
    fireEvent.change(screen.getByLabelText(/Filter by prescription status/i), {
      target: { value: "Issued" },
    });
    await waitFor(() => {
      expect(apiMocks.listDoctorPrescriptions).toHaveBeenLastCalledWith({
        prescription_status: "Issued",
        page: 1,
        page_size: 10,
      });
    });

    // Withdraw flow with confirmation
    await waitFor(() => {
      expect(screen.getByRole("button", { name: "Withdraw Prescription" })).toBeInTheDocument();
    });
    fireEvent.click(screen.getByRole("button", { name: "Withdraw Prescription" }));
    expect(screen.getByRole("dialog", { name: "Confirm prescription withdrawal" })).toBeInTheDocument();
    fireEvent.change(screen.getByLabelText(/Withdrawal Reason/i), {
      target: { value: "Allergy reported" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Confirm Withdrawal" }));

    await waitFor(() => {
      expect(apiMocks.withdrawDoctorPrescription).toHaveBeenCalledWith(701, {
        withdrawal_reason: "Allergy reported",
      });
    });

    const text = (container.textContent ?? "").toLowerCase();
    expect(text).not.toContain("nationalid");
    expect(text).not.toContain("phone");
  });

  it("supports multi-medicine creation, validation, review step, and formal amendment", async () => {
    const newRx2Detail: DoctorPrescriptionDetailResponse = {
      ...RX1_DETAIL,
      prescription_id: 702,
      prescription_number: "RX-20270201-BBBB2222",
      supersedes_prescription_id: 701,
      items: [
        {
          prescription_item_id: 802,
          medication_name: "Amoxicillin",
          dosage: "250 mg",
          frequency: "BID",
          duration: "5 days",
          instructions: null,
          display_order: 1,
        },
        {
          prescription_item_id: 803,
          medication_name: "Cetirizine",
          dosage: "10 mg",
          frequency: "OD",
          duration: "5 days",
          instructions: "At bedtime",
          display_order: 2,
        },
      ],
    };

    apiMocks.listDoctorPrescriptions.mockResolvedValue({
      items: [RX1_SUMMARY],
      total: 1,
      page: 1,
      page_size: 10,
      total_pages: 1,
      status_counts: { issued: 1, amended: 0, withdrawn: 0 },
    });
    apiMocks.listEligiblePrescriptionConsultations.mockResolvedValue(ELIGIBLE_CONSULTATIONS);
    apiMocks.getDoctorPrescriptionDetail.mockResolvedValue(RX1_DETAIL);
    apiMocks.issueDoctorPrescription.mockResolvedValue(newRx2Detail);
    apiMocks.amendDoctorPrescription.mockResolvedValue(newRx2Detail);

    renderPage();

    await waitFor(() => {
      expect(screen.getByRole("button", { name: "New Prescription" })).toBeInTheDocument();
    });

    fireEvent.click(screen.getByRole("button", { name: "New Prescription" }));

    // Empty validation check
    fireEvent.click(screen.getByRole("button", { name: "Review Prescription" }));
    expect(screen.getByText(/requires medicine name, dosage, and frequency/i)).toBeInTheDocument();

    // Fill Medicine #1 and add Medicine #2
    fireEvent.change(screen.getByLabelText("Medicine Name *"), {
      target: { value: "Amoxicillin" },
    });
    fireEvent.change(screen.getByLabelText("Dosage *"), {
      target: { value: "250 mg" },
    });
    fireEvent.change(screen.getByLabelText("Frequency *"), {
      target: { value: "BID" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Add Medicine" }));

    const nameInputs = screen.getAllByLabelText("Medicine Name *");
    const dosageInputs = screen.getAllByLabelText("Dosage *");
    const freqInputs = screen.getAllByLabelText("Frequency *");
    fireEvent.change(nameInputs[1]!, { target: { value: "Cetirizine" } });
    fireEvent.change(dosageInputs[1]!, { target: { value: "10 mg" } });
    fireEvent.change(freqInputs[1]!, { target: { value: "OD" } });

    fireEvent.click(screen.getByRole("button", { name: "Review Prescription" }));
    expect(screen.getByText("Review Prescription Before Issuing")).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Confirm & Issue Prescription" }));
    await waitFor(() => {
      expect(apiMocks.issueDoctorPrescription).toHaveBeenCalledWith({
        consultation_id: 401,
        items: [
          {
            medication_name: "Amoxicillin",
            dosage: "250 mg",
            frequency: "BID",
            duration: null,
            instructions: null,
          },
          {
            medication_name: "Cetirizine",
            dosage: "10 mg",
            frequency: "OD",
            duration: null,
            instructions: null,
          },
        ],
      });
    });

    // Trigger amendment flow on detail panel
    await waitFor(() => {
      expect(screen.getByRole("button", { name: "Amend Prescription" })).toBeInTheDocument();
    });
    fireEvent.click(screen.getByRole("button", { name: "Amend Prescription" }));
    fireEvent.change(screen.getByLabelText(/Amendment Reason/i), {
      target: { value: "Dose adjustment" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Confirm & Issue Amendment" }));

    await waitFor(() => {
      expect(apiMocks.amendDoctorPrescription).toHaveBeenCalled();
    });
  });

  it("handles API errors with retry, empty state, and missing hospital selection", async () => {
    apiMocks.listDoctorPrescriptions
      .mockRejectedValueOnce(new Error("Prescription API unavailable"))
      .mockResolvedValueOnce({
        items: [],
        total: 0,
        page: 1,
        page_size: 10,
        total_pages: 1,
        status_counts: { issued: 0, amended: 0, withdrawn: 0 },
      });
    apiMocks.listEligiblePrescriptionConsultations.mockResolvedValue([]);

    renderPage();

    await waitFor(() => {
      expect(screen.getByText("Unable to Load Prescriptions")).toBeInTheDocument();
    });

    fireEvent.click(screen.getByRole("button", { name: "Retry" }));
    await waitFor(() => {
      expect(screen.getByText("No Prescriptions Issued Yet")).toBeInTheDocument();
    });

    tenantMock.selectedHospitalId = null;
    renderPage();
    expect(screen.getByText("No Active Hospital Selected")).toBeInTheDocument();
  });

  it("shows duplicate medication safety warnings, supports draft discard, PDF export, and print", async () => {
    apiMocks.listDoctorPrescriptions.mockResolvedValue({
      items: [RX1_SUMMARY],
      total: 1,
      page: 1,
      page_size: 10,
      total_pages: 1,
      status_counts: { issued: 1, amended: 0, withdrawn: 0 },
    } satisfies DoctorPrescriptionListResponse);
    apiMocks.listEligiblePrescriptionConsultations.mockResolvedValue(ELIGIBLE_CONSULTATIONS);
    apiMocks.getDoctorPrescriptionDetail.mockResolvedValue(RX1_DETAIL);
    apiMocks.downloadDoctorPrescriptionPdf.mockResolvedValue(
      new Blob(["%PDF-1.4 mock"], { type: "application/pdf" }),
    );

    const printSpy = vi.spyOn(window, "print").mockImplementation(() => {});
    const createObjectUrlSpy = vi
      .spyOn(URL, "createObjectURL")
      .mockReturnValue("blob:mock-rx-pdf");
    const revokeObjectUrlSpy = vi.spyOn(URL, "revokeObjectURL").mockImplementation(() => {});

    try {
      renderPage();

      await waitFor(() => {
        expect(screen.getByRole("button", { name: "Download PDF" })).toBeInTheDocument();
      });

      // Print & PDF export actions
      fireEvent.click(screen.getByRole("button", { name: "Print Prescription" }));
      expect(printSpy).toHaveBeenCalledTimes(1);

      fireEvent.click(screen.getByRole("button", { name: "Download PDF" }));
      await waitFor(() => {
        expect(apiMocks.downloadDoctorPrescriptionPdf).toHaveBeenCalledWith(701);
      });
      expect(screen.getByRole("button", { name: "Copy Rx Reference" })).toBeInTheDocument();

      // Composer: duplicate medication safety warning + honest clinical notice + discard draft
      fireEvent.click(screen.getByRole("button", { name: "New Prescription" }));
      expect(
        screen.getByText(/Automated allergy and drug-drug interaction screening is not active/i),
      ).toBeInTheDocument();

      fireEvent.change(screen.getByLabelText("Medicine Name *"), {
        target: { value: "Amoxicillin" },
      });
      fireEvent.click(screen.getByRole("button", { name: "Add Medicine" }));
      const nameInputs = screen.getAllByLabelText("Medicine Name *");
      fireEvent.change(nameInputs[1]!, { target: { value: "amoxicillin" } });

      expect(screen.getByLabelText("Medication safety warnings")).toBeInTheDocument();
      expect(screen.getByText(/Duplicate medication in draft/i)).toBeInTheDocument();
      expect(screen.getByText(/Active overlap: "Amoxicillin" is already prescribed/i)).toBeInTheDocument();

      fireEvent.click(screen.getByRole("button", { name: "Discard Draft" }));
      expect(screen.getAllByLabelText("Medicine Name *")).toHaveLength(1);
      expect(screen.getByLabelText("Medicine Name *")).toHaveValue("");
    } finally {
      printSpy.mockRestore();
      createObjectUrlSpy.mockRestore();
      revokeObjectUrlSpy.mockRestore();
    }
  });

  it("displays patient allergy status, backend safety warnings, and requires acknowledgement for severe warnings", async () => {
    apiMocks.listDoctorPrescriptions.mockResolvedValue({
      items: [RX1_SUMMARY],
      total: 1,
      page: 1,
      page_size: 10,
      total_pages: 1,
      status_counts: { issued: 1, amended: 0, withdrawn: 0 },
    } satisfies DoctorPrescriptionListResponse);
    apiMocks.listEligiblePrescriptionConsultations.mockResolvedValue(ELIGIBLE_CONSULTATIONS);
    apiMocks.getDoctorPrescriptionDetail.mockResolvedValue(RX1_DETAIL);
    apiMocks.getPatientAllergies.mockResolvedValue({
      patient_id: 201,
      hospital_id: 7,
      allergy_status: "KnownAllergies",
      assessment_notes: null,
      assessed_at: "2027-02-01T09:00:00Z",
      items: [
        {
          allergy_id: 1,
          patient_id: 201,
          hospital_id: 7,
          allergen_name: "SynthAllergen-Alpha",
          normalized_allergen_code: null,
          allergy_category: "Medication",
          reaction: "Anaphylaxis",
          severity: "Severe",
          verification_status: "Confirmed",
          clinical_notes: null,
          recorded_at: "2027-02-01T09:00:00Z",
          created_by_doctor_id: 101,
          updated_at: "2027-02-01T09:00:00Z",
          is_active: true,
        },
      ],
    });
    apiMocks.screenPrescriptionSafety.mockResolvedValue({
      screening_complete: false,
      knowledge_base_status: "UNCONFIGURED",
      knowledge_base_source: null,
      knowledge_base_version: null,
      screened_at: "2027-02-01T09:15:00Z",
      allergy_status: "KnownAllergies",
      screening_notice: "No validated clinical drug knowledge base is configured.",
      warnings: [
        {
          warning_category: "Allergy",
          severity: "Severe",
          affected_medications: ["SynthAllergen-Alpha"],
          explanation: "Patient has recorded Severe allergy to 'SynthAllergen-Alpha'.",
          clinical_source: "MediConnect Patient Allergy Record",
          requires_acknowledgement: true,
        },
      ],
    });
    apiMocks.issueDoctorPrescription.mockResolvedValue(RX1_DETAIL);

    renderPage();

    fireEvent.click(await screen.findByRole("button", { name: "New Prescription" }));
    expect(await screen.findByText("KnownAllergies")).toBeInTheDocument();

    fireEvent.change(screen.getByLabelText("Medicine Name *"), {
      target: { value: "SynthAllergen-Alpha" },
    });
    fireEvent.change(screen.getByLabelText("Dosage *"), { target: { value: "10 mg" } });
    fireEvent.change(screen.getByLabelText("Frequency *"), { target: { value: "OD" } });
    fireEvent.click(screen.getByRole("button", { name: "Review Prescription" }));

    expect(await screen.findByLabelText("Clinical Acknowledgement Required *")).toBeInTheDocument();
    const issueBtn = screen.getByRole("button", { name: "Confirm & Issue Prescription" });
    expect(issueBtn).toBeDisabled();

    fireEvent.change(screen.getByLabelText("Clinical Acknowledgement Required *"), {
      target: { value: "Desensitization protocol approved." },
    });
    expect(issueBtn).not.toBeDisabled();

    fireEvent.click(issueBtn);
    await waitFor(() => {
      expect(apiMocks.issueDoctorPrescription).toHaveBeenCalledWith({
        consultation_id: 401,
        items: [
          {
            medication_name: "SynthAllergen-Alpha",
            dosage: "10 mg",
            frequency: "OD",
            duration: null,
            instructions: null,
          },
        ],
        safety_acknowledgement: "Desensitization protocol approved.",
      });
    });
  });
});
