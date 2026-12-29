import type {
  DoctorEntitledPatientDetailResponse,
  DoctorEntitledPatientListResponse,
} from "@mediconnect/shared-types";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { DoctorPatientsPage } from "./DoctorPatientsPage";

const tenantMock = vi.hoisted(() => ({
  selectedHospitalId: 1 as number | null,
}));

const apiMocks = vi.hoisted(() => ({
  listDoctorPatients: vi.fn(),
  getDoctorPatientDetail: vi.fn(),
  getPatientAllergies: vi.fn(),
  addPatientAllergy: vi.fn(),
  updatePatientAllergyStatus: vi.fn(),
  updatePatientAllergy: vi.fn(),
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

const FIRST_PATIENT = {
  patient_id: 201,
  first_name: "Maya",
  last_name: "Alpha",
  full_name: "Maya Alpha",
  medical_record_number: "MRN-A-100",
  date_of_birth: "1990-05-10",
  is_active: true,
  enrolled_at: "2026-12-01T00:00:00Z",
  appointment_count: 2,
  upcoming_appointments_count: 1,
  last_visit_at: "2026-12-20T09:00:00Z",
};

const SAMPLE_LIST: DoctorEntitledPatientListResponse = {
  items: [
    FIRST_PATIENT,
    {
      patient_id: 203,
      first_name: "Liam",
      last_name: "Rivera",
      full_name: "Liam Rivera",
      medical_record_number: "MRN-A-203",
      date_of_birth: "1985-03-14",
      is_active: true,
      enrolled_at: "2026-12-05T00:00:00Z",
      appointment_count: 1,
      upcoming_appointments_count: 1,
      last_visit_at: "2026-12-29T11:00:00Z",
    },
  ],
  total: 2,
  page: 1,
  page_size: 12,
  total_pages: 1,
};

const SAMPLE_DETAIL: DoctorEntitledPatientDetailResponse = {
  ...FIRST_PATIENT,
  hospital_id: 1,
  hospital_name: "Trinity Specialty Hospital",
  appointments: [
    {
      appointment_id: 301,
      slot_id: 501,
      slot_date: "2027-01-15",
      start_time: "10:00:00",
      end_time: "10:30:00",
      start_at: "2027-01-15T10:00:00Z",
      end_at: "2027-01-15T10:30:00Z",
      appointment_mode: "Online",
      appointment_status: "Booked",
      is_upcoming: true,
    },
    {
      appointment_id: 300,
      slot_id: 500,
      slot_date: "2026-12-20",
      start_time: "09:00:00",
      end_time: "09:30:00",
      start_at: "2026-12-20T09:00:00Z",
      end_at: "2026-12-20T09:30:00Z",
      appointment_mode: "InPerson",
      appointment_status: "Completed",
      is_upcoming: false,
    },
  ],
  consultations: [
    {
      consultation_id: 401,
      appointment_id: 300,
      doctor_id: 101,
      doctor_name: "Dr. Emerin John",
      consultation_status: "Completed",
      started_at: "2026-12-20T09:05:00Z",
      completed_at: "2026-12-20T09:25:00Z",
      notes: [
        {
          note_id: 601,
          version_no: 1,
          author_doctor_id: 101,
          author_doctor_name: "Dr. Emerin John",
          note_text: "Initial assessment recorded cleanly.",
          created_at: "2026-12-20T09:20:00Z",
        },
      ],
    },
  ],
  prescriptions: [
    {
      prescription_id: 701,
      prescription_number: "RX-2026-0001",
      consultation_id: 401,
      doctor_id: 101,
      doctor_name: "Dr. Emerin John",
      prescription_status: "Issued",
      prescribed_at: "2026-12-20T09:25:00Z",
      supersedes_prescription_id: null,
      items: [
        {
          prescription_item_id: 801,
          medication_name: "Atorvastatin 20mg",
          dosage: "20 mg",
          frequency: "Once daily",
          duration: "30 days",
          instructions: "Take in the evening",
          display_order: 1,
        },
      ],
    },
  ],
  released_documents: [
    {
      medical_document_id: 901,
      consultation_id: 401,
      document_type: "LabReport",
      original_file_name: "lipid_panel_dec2026.pdf",
      content_type: "application/pdf",
      uploaded_at: "2026-12-20T10:00:00Z",
      is_released: true,
    },
  ],
  clinical_schema_notes:
    "Dedicated allergy, diagnosis, and problem-list tables are not present in the current database schema; patient clinical context is displayed from consultations, notes, prescriptions, and released medical documents.",
};

function renderPage() {
  const qc = new QueryClient({
    defaultOptions: {
      queries: { retry: false },
    },
  });
  return render(
    <QueryClientProvider client={qc}>
      <DoctorPatientsPage />
    </QueryClientProvider>,
  );
}

describe("DoctorPatientsPage", () => {
  beforeEach(() => {
    tenantMock.selectedHospitalId = 1;
    apiMocks.listDoctorPatients.mockReset();
    apiMocks.getDoctorPatientDetail.mockReset();
  });

  it("renders loading skeleton then patient list, chart tabs, schema note, and zero restricted PII", async () => {
    apiMocks.listDoctorPatients.mockResolvedValue(SAMPLE_LIST);
    apiMocks.getDoctorPatientDetail.mockResolvedValue(SAMPLE_DETAIL);

    const { container } = renderPage();
    expect(screen.getByLabelText("Loading entitled patients")).toBeInTheDocument();

    await waitFor(() => {
      expect(screen.getByText("Maya Alpha", { selector: "p" })).toBeInTheDocument();
    });
    expect(screen.getByText(/MRN-A-203/i)).toBeInTheDocument();

    await waitFor(() => {
      expect(screen.getByText("Access Audited")).toBeInTheDocument();
    });

    expect(screen.getByText(/Dedicated allergy, diagnosis/i)).toBeInTheDocument();
    expect(screen.getByText(/Upcoming Visit/i)).toBeInTheDocument();
    expect(screen.getByText(/Previous Visit/i)).toBeInTheDocument();

    // Switch to Consultations & Notes tab
    fireEvent.click(screen.getByRole("tab", { name: /Consultations & Notes/i }));
    expect(screen.getByText(/Initial assessment recorded cleanly./i)).toBeInTheDocument();
    expect(screen.getByText(/Version 1/i)).toBeInTheDocument();

    // Switch to Prescriptions tab
    fireEvent.click(screen.getByRole("tab", { name: /Prescriptions/i }));
    expect(screen.getByText(/RX-2026-0001/i)).toBeInTheDocument();
    expect(screen.getByText(/Atorvastatin 20mg/i)).toBeInTheDocument();

    // Switch to Released Documents tab
    fireEvent.click(screen.getByRole("tab", { name: /Released Documents/i }));
    expect(screen.getByText("lipid_panel_dec2026.pdf")).toBeInTheDocument();

    const text = (container.textContent ?? "").toLowerCase();
    expect(text).not.toContain("phone");
    expect(text).not.toContain("nationalid");
    expect(text).not.toContain("blobobjectkey");
  });

  it("supports patient search by name/MRN and pagination controls", async () => {
    apiMocks.listDoctorPatients.mockResolvedValue({
      ...SAMPLE_LIST,
      total: 15,
      total_pages: 2,
    });
    apiMocks.getDoctorPatientDetail.mockResolvedValue(SAMPLE_DETAIL);

    renderPage();

    await waitFor(() => {
      expect(screen.getByText("Page 1 of 2")).toBeInTheDocument();
    });

    fireEvent.click(screen.getByRole("button", { name: "Next" }));
    await waitFor(() => {
      expect(apiMocks.listDoctorPatients).toHaveBeenLastCalledWith({
        page: 2,
        page_size: 12,
      });
    });

    const searchInput = screen.getByLabelText(/Search patients by name or MRN/i);
    fireEvent.change(searchInput, { target: { value: "MRN-A-203" } });

    await waitFor(() => {
      expect(apiMocks.listDoctorPatients).toHaveBeenLastCalledWith({
        search: "MRN-A-203",
        page: 1,
        page_size: 12,
      });
    });
  });

  it("renders error state with retry and empty state when no entitled patients exist", async () => {
    apiMocks.listDoctorPatients
      .mockRejectedValueOnce(new Error("Network error"))
      .mockResolvedValueOnce({
        items: [],
        total: 0,
        page: 1,
        page_size: 12,
        total_pages: 1,
      });

    renderPage();

    await waitFor(() => {
      expect(screen.getByText("Unable to Load Entitled Patients")).toBeInTheDocument();
    });

    fireEvent.click(screen.getByRole("button", { name: "Retry" }));

    await waitFor(() => {
      expect(screen.getByText("No Entitled Patients Yet")).toBeInTheDocument();
    });
  });

  it("prompts for hospital selection when selectedHospitalId is null", () => {
    tenantMock.selectedHospitalId = null;
    renderPage();
    expect(screen.getByText("No Active Hospital Selected")).toBeInTheDocument();
    expect(apiMocks.listDoctorPatients).not.toHaveBeenCalled();
  });

  it("displays and records patient allergies in the Allergies chart tab", async () => {
    apiMocks.listDoctorPatients.mockResolvedValue({
      items: [
        {
          patient_id: 201,
          first_name: "Maya",
          last_name: "Alpha",
          full_name: "Maya Alpha",
          medical_record_number: "MRN-A-100",
          date_of_birth: "1990-05-10",
          is_active: true,
          enrolled_at: "2026-12-01T10:00:00Z",
          appointment_count: 1,
          upcoming_appointments_count: 0,
          last_visit_at: null,
        },
      ],
      total: 1,
      page: 1,
      page_size: 12,
      total_pages: 1,
    });
    apiMocks.getDoctorPatientDetail.mockResolvedValue({
      patient_id: 201,
      first_name: "Maya",
      last_name: "Alpha",
      full_name: "Maya Alpha",
      medical_record_number: "MRN-A-100",
      date_of_birth: "1990-05-10",
      is_active: true,
      enrolled_at: "2026-12-01T10:00:00Z",
      hospital_id: 1,
      hospital_name: "Green Valley Hospital",
      appointments: [],
      consultations: [],
      prescriptions: [],
      released_documents: [],
    });
    apiMocks.getPatientAllergies.mockResolvedValue({
      patient_id: 201,
      hospital_id: 1,
      allergy_status: "NotAssessed",
      assessment_notes: null,
      assessed_at: null,
      items: [],
    });
    apiMocks.addPatientAllergy.mockResolvedValue({
      allergy_id: 901,
      patient_id: 201,
      hospital_id: 1,
      allergen_name: "SynthAllergen-Alpha",
      normalized_allergen_code: null,
      allergy_category: "Medication",
      reaction: "Rash",
      severity: "Severe",
      verification_status: "Confirmed",
      clinical_notes: null,
      recorded_at: "2026-12-29T10:00:00Z",
      created_by_doctor_id: 101,
      updated_at: "2026-12-29T10:00:00Z",
      is_active: true,
    });

    renderPage();

    fireEvent.click(await screen.findByRole("tab", { name: "Allergies" }));
    expect(await screen.findByText("NotAssessed")).toBeInTheDocument();

    fireEvent.change(screen.getByLabelText("Allergen Name *"), {
      target: { value: "SynthAllergen-Alpha" },
    });
    fireEvent.change(screen.getByLabelText("Severity"), { target: { value: "Severe" } });
    fireEvent.click(screen.getByRole("button", { name: "Add Allergy" }));

    await waitFor(() => {
      expect(apiMocks.addPatientAllergy).toHaveBeenCalledWith(201, {
        allergen_name: "SynthAllergen-Alpha",
        allergy_category: "Medication",
        severity: "Severe",
        verification_status: "Confirmed",
        reaction: null,
        clinical_notes: null,
      });
    });
  });
});
