import type {
  DoctorConsultationDetailResponse,
  DoctorConsultationListResponse,
  EligibleConsultationAppointmentItem,
} from "@mediconnect/shared-types";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { DoctorConsultationsPage } from "./DoctorConsultationsPage";

const tenantMock = vi.hoisted(() => ({
  selectedHospitalId: 7 as number | null,
}));

const apiMocks = vi.hoisted(() => ({
  listDoctorConsultations: vi.fn(),
  listEligibleConsultationAppointments: vi.fn(),
  startDoctorConsultation: vi.fn(),
  getDoctorConsultationDetail: vi.fn(),
  addDoctorConsultationNote: vi.fn(),
  completeDoctorConsultation: vi.fn(),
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

const OPEN_SUMMARY = {
  consultation_id: 401,
  appointment_id: 301,
  patient_id: 201,
  patient_name: "Maya Alpha",
  medical_record_number: "MRN-A-100",
  date_of_birth: "1990-05-10",
  doctor_id: 101,
  doctor_name: "Dr. Emerin John",
  hospital_id: 7,
  hospital_name: "Trinity Specialty Hospital",
  appointment_mode: "Online",
  appointment_status: "Booked",
  slot_date: "2027-01-10",
  start_time: "10:00:00",
  end_time: "10:30:00",
  consultation_status: "Open",
  started_at: "2027-01-10T10:05:00Z",
  completed_at: null,
  note_count: 1,
  latest_note_version: 1,
  latest_note_preview: "Symptoms: Mild chest tightness",
};

const PRIOR_SUMMARY = {
  consultation_id: 390,
  appointment_id: 290,
  patient_id: 201,
  patient_name: "Maya Alpha",
  medical_record_number: "MRN-A-100",
  date_of_birth: "1990-05-10",
  doctor_id: 101,
  doctor_name: "Dr. Emerin John",
  hospital_id: 7,
  hospital_name: "Trinity Specialty Hospital",
  appointment_mode: "InPerson",
  appointment_status: "Completed",
  slot_date: "2026-12-20",
  start_time: "09:00:00",
  end_time: "09:30:00",
  consultation_status: "Completed",
  started_at: "2026-12-20T09:05:00Z",
  completed_at: "2026-12-20T09:25:00Z",
  note_count: 1,
  latest_note_version: 1,
  latest_note_preview: "Routine baseline ECG",
};

const OPEN_DETAIL: DoctorConsultationDetailResponse = {
  ...OPEN_SUMMARY,
  notes: [
    {
      note_id: 601,
      consultation_id: 401,
      version_no: 1,
      author_doctor_id: 101,
      author_doctor_name: "Dr. Emerin John",
      note_text:
        "Symptoms:\nMild chest tightness\n\nClinical Observations:\nBP 120/80\n\nAssessment / Clinical Notes:\nObserve and review ECG",
      symptoms: "Mild chest tightness",
      clinical_observations: "BP 120/80",
      assessment_notes: "Observe and review ECG",
      created_at: "2027-01-10T10:10:00Z",
    },
  ],
  previous_consultations: [PRIOR_SUMMARY],
};

const ELIGIBLE_APPTS: EligibleConsultationAppointmentItem[] = [
  {
    appointment_id: 302,
    slot_id: 502,
    slot_date: "2027-01-11",
    start_time: "11:00:00",
    end_time: "11:30:00",
    start_at: "2027-01-11T11:00:00Z",
    end_at: "2027-01-11T11:30:00Z",
    patient_id: 203,
    patient_name: "Liam Rivera",
    medical_record_number: "MRN-A-203",
    date_of_birth: "1985-03-14",
    appointment_mode: "InPerson",
    appointment_status: "Booked",
  },
];

function renderPage() {
  const qc = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  return render(
    <QueryClientProvider client={qc}>
      <DoctorConsultationsPage />
    </QueryClientProvider>,
  );
}

describe("DoctorConsultationsPage", () => {
  beforeEach(() => {
    tenantMock.selectedHospitalId = 7;
    apiMocks.listDoctorConsultations.mockReset();
    apiMocks.listEligibleConsultationAppointments.mockReset();
    apiMocks.startDoctorConsultation.mockReset();
    apiMocks.getDoctorConsultationDetail.mockReset();
    apiMocks.addDoctorConsultationNote.mockReset();
    apiMocks.completeDoctorConsultation.mockReset();
  });

  it("renders consultations, eligible appointments, versioned note editor, and completion lock", async () => {
    const listResp: DoctorConsultationListResponse = {
      items: [OPEN_SUMMARY, PRIOR_SUMMARY],
      total: 2,
      page: 1,
      page_size: 10,
      total_pages: 1,
      status_counts: { open: 1, completed: 1 },
    };

    const completedDetail: DoctorConsultationDetailResponse = {
      ...OPEN_DETAIL,
      consultation_status: "Completed",
      appointment_status: "Completed",
      completed_at: "2027-01-10T10:25:00Z",
    };

    let isCompleted = false;
    apiMocks.listDoctorConsultations.mockResolvedValue(listResp);
    apiMocks.listEligibleConsultationAppointments.mockResolvedValue(ELIGIBLE_APPTS);
    apiMocks.getDoctorConsultationDetail.mockImplementation(async () =>
      isCompleted ? completedDetail : OPEN_DETAIL,
    );
    apiMocks.addDoctorConsultationNote.mockResolvedValue({
      note_id: 602,
      consultation_id: 401,
      version_no: 2,
      author_doctor_id: 101,
      author_doctor_name: "Dr. Emerin John",
      note_text: "Symptoms:\nMild chest tightness improved\n\nAssessment / Clinical Notes:\nStable",
      symptoms: "Mild chest tightness improved",
      clinical_observations: "BP 118/78",
      assessment_notes: "Stable",
      created_at: "2027-01-10T10:15:00Z",
    });
    apiMocks.completeDoctorConsultation.mockImplementation(async () => {
      isCompleted = true;
      return completedDetail;
    });

    const { container } = renderPage();
    expect(screen.getByLabelText("Loading consultations")).toBeInTheDocument();

    await waitFor(() => {
      expect(screen.getByText("Access Audited")).toBeInTheDocument();
    });

    expect(screen.getByText("Liam Rivera")).toBeInTheDocument();
    expect(screen.getByText(/Version 1/i)).toBeInTheDocument();
    expect(screen.getByText(/Previous Consultation History \(1\)/i)).toBeInTheDocument();
    expect(screen.getByText("Author Clinical Note (Version 2)")).toBeInTheDocument();

    // Update note -> saves v2
    fireEvent.change(screen.getByLabelText("Symptoms"), {
      target: { value: "Mild chest tightness improved" },
    });
    fireEvent.change(screen.getByLabelText("Assessment / Clinical Notes"), {
      target: { value: "Stable" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Save Note (v2)" }));

    await waitFor(() => {
      expect(apiMocks.addDoctorConsultationNote).toHaveBeenCalledWith(401, {
        symptoms: "Mild chest tightness improved",
        clinical_observations: "BP 120/80",
        assessment_notes: "Stable",
      });
    });

    // Complete consultation -> locks note form
    fireEvent.click(screen.getByRole("button", { name: "Complete Consultation" }));
    fireEvent.click(screen.getByRole("button", { name: "Confirm Completion" }));

    await waitFor(() => {
      expect(apiMocks.completeDoctorConsultation).toHaveBeenCalledWith(401, {
        completion_summary: null,
      });
    });

    await waitFor(() => {
      expect(screen.getByText(/All clinical notes are locked/i)).toBeInTheDocument();
    });
    expect(screen.queryByRole("button", { name: /Save Note/i })).not.toBeInTheDocument();

    const text = (container.textContent ?? "").toLowerCase();
    expect(text).not.toContain("nationalid");
    expect(text).not.toContain("phone");
  });

  it("starts a consultation from an eligible booked appointment with initial note sections", async () => {
    apiMocks.listDoctorConsultations.mockResolvedValue({
      items: [],
      total: 0,
      page: 1,
      page_size: 10,
      total_pages: 1,
      status_counts: { open: 0, completed: 0 },
    });
    apiMocks.listEligibleConsultationAppointments.mockResolvedValue(ELIGIBLE_APPTS);
    apiMocks.startDoctorConsultation.mockResolvedValue(OPEN_DETAIL);

    renderPage();

    await waitFor(() => {
      expect(screen.getByText("Liam Rivera")).toBeInTheDocument();
    });

    fireEvent.click(screen.getByRole("button", { name: "Start Consultation" }));
    fireEvent.change(screen.getByLabelText("Initial Symptoms (Optional)"), {
      target: { value: "Persistent cough" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Open Consultation" }));

    await waitFor(() => {
      expect(apiMocks.startDoctorConsultation).toHaveBeenCalledWith({
        appointment_id: 302,
        symptoms: "Persistent cough",
        clinical_observations: null,
        assessment_notes: null,
      });
    });
  });

  it("handles API errors with retry and guards missing active hospital", async () => {
    apiMocks.listDoctorConsultations
      .mockRejectedValueOnce(new Error("Consultation service unreachable"))
      .mockResolvedValueOnce({
        items: [],
        total: 0,
        page: 1,
        page_size: 10,
        total_pages: 1,
        status_counts: { open: 0, completed: 0 },
      });
    apiMocks.listEligibleConsultationAppointments.mockResolvedValue([]);

    renderPage();

    await waitFor(() => {
      expect(screen.getByText("Unable to Load Consultations")).toBeInTheDocument();
    });

    fireEvent.click(screen.getByRole("button", { name: "Retry" }));
    await waitFor(() => {
      expect(screen.getByText("No Consultations Yet")).toBeInTheDocument();
    });

    tenantMock.selectedHospitalId = null;
    renderPage();
    expect(screen.getByText("No Active Hospital Selected")).toBeInTheDocument();
  });
});
