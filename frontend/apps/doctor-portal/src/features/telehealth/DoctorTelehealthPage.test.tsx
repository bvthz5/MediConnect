import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { DoctorTelehealthPage } from "./DoctorTelehealthPage";

const { mockApi } = vi.hoisted(() => ({
  mockApi: {
    listDoctorTelehealthSessions: vi.fn(),
    createDoctorTelehealthSession: vi.fn(),
    updateDoctorTelehealthSessionStatus: vi.fn(),
    getDoctorTelehealthJoinToken: vi.fn(),
  },
}));

vi.mock("@mediconnect/ui", async () => {
  const actual = await vi.importActual<typeof import("@mediconnect/ui")>("@mediconnect/ui");
  return {
    ...actual,
    useTenantContext: () => ({
      selectedHospitalId: 1,
      selectedHospital: null,
      hospitals: [],
      setSelectedHospitalId: vi.fn(),
    }),
  };
});

vi.mock("../../lib/api", () => ({
  doctorApiClient: mockApi,
}));

function renderPage() {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={qc}>
      <MemoryRouter>
        <DoctorTelehealthPage />
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

describe("DoctorTelehealthPage", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("renders eligible online appointments, honest ACS status, and initializes a session", async () => {
    const user = userEvent.setup();
    mockApi.listDoctorTelehealthSessions.mockResolvedValue({
      hospital_id: 1,
      acs_configured: false,
      acs_status_message: "Azure Communication Services is not configured in this environment.",
      total: 1,
      items: [
        {
          appointment_id: 501,
          telehealth_session_id: null,
          consultation_id: null,
          patient_id: 201,
          patient_name: "Maya Alpha",
          medical_record_number: "MRN-201",
          slot_date: "2027-03-10",
          start_time: "09:00:00",
          end_time: "09:30:00",
          start_at: "2027-03-10T09:00:00Z",
          end_at: "2027-03-10T09:30:00Z",
          appointment_status: "Booked",
          session_status: null,
          provider_session_ref: null,
          scheduled_start_at: null,
          started_at: null,
          ended_at: null,
          recording_enabled: false,
        },
      ],
    });
    mockApi.createDoctorTelehealthSession.mockResolvedValue({
      appointment_id: 501,
      telehealth_session_id: 77,
      consultation_id: null,
      patient_id: 201,
      patient_name: "Maya Alpha",
      medical_record_number: "MRN-201",
      slot_date: "2027-03-10",
      start_time: "09:00:00",
      end_time: "09:30:00",
      start_at: "2027-03-10T09:00:00Z",
      end_at: "2027-03-10T09:30:00Z",
      appointment_status: "Booked",
      session_status: "Scheduled",
      provider_session_ref: "mc-h1-a501-abc123",
      scheduled_start_at: "2027-03-10T09:00:00Z",
      started_at: null,
      ended_at: null,
      recording_enabled: false,
    });

    renderPage();

    expect(await screen.findByText("Telehealth Video Sessions")).toBeInTheDocument();
    expect(await screen.findByText("ACS Video Not Provisioned")).toBeInTheDocument();
    expect(
      await screen.findByRole("button", { name: "Initialize Telehealth Session" }),
    ).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Initialize Telehealth Session" }));

    await waitFor(() => {
      expect(mockApi.createDoctorTelehealthSession).toHaveBeenCalledWith(501);
    });
    expect(await screen.findByText(/Telehealth session initialized/i)).toBeInTheDocument();
  });
});
