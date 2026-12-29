import type {
  DoctorAppointmentItem,
  DoctorAppointmentListResponse,
  DoctorAppointmentStatusUpdateRequest,
} from "@mediconnect/shared-types";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { DoctorAppointmentsPage } from "./DoctorAppointmentsPage";

const tenantMock = vi.hoisted(() => ({
  selectedHospitalId: 7 as number | null,
}));

const apiMocks = vi.hoisted(() => ({
  listDoctorAppointments: vi.fn<() => Promise<DoctorAppointmentListResponse>>(),
  getDoctorAppointmentDetail: vi.fn<(id: number) => Promise<DoctorAppointmentItem>>(),
  updateDoctorAppointmentStatus:
    vi.fn<
      (id: number, payload: DoctorAppointmentStatusUpdateRequest) => Promise<DoctorAppointmentItem>
    >(),
}));

vi.mock("@mediconnect/ui", async () => {
  const actual = await vi.importActual<typeof import("@mediconnect/ui")>("@mediconnect/ui");
  return {
    ...actual,
    useTenantContext: () => ({
      authorizedHospitals: [],
      selectedHospitalId: tenantMock.selectedHospitalId,
      selectedHospital: null,
      hasMembershipContract: true,
      requiresExplicitSelection: false,
      selectHospital: vi.fn(),
      clearTenantContext: vi.fn(),
    }),
  };
});

vi.mock("../../lib/api", () => ({
  doctorApiClient: apiMocks,
}));

function renderAppointmentsPage() {
  const queryClient = new QueryClient({
    defaultOptions: {
      queries: {
        retry: false,
      },
    },
  });
  return render(
    <QueryClientProvider client={queryClient}>
      <DoctorAppointmentsPage />
    </QueryClientProvider>,
  );
}

const SAMPLE_BOOKED: DoctorAppointmentItem = {
  appointment_id: 601,
  slot_id: 501,
  slot_date: "2026-12-29",
  start_time: "10:00:00",
  end_time: "10:30:00",
  start_at: "2026-12-29T10:00:00",
  end_at: "2026-12-29T10:30:00",
  doctor_id: 2,
  hospital_id: 7,
  hospital_name: "Trinity Specialty Hospital",
  department_name: "Cardiology",
  patient_id: 201,
  patient_name: "Maya Alpha",
  medical_record_number: "MRN-TRIN-201",
  appointment_mode: "Online",
  appointment_status: "Booked",
  created_at: "2026-12-28T09:00:00",
  updated_at: "2026-12-28T09:00:00",
};

const SAMPLE_LIST: DoctorAppointmentListResponse = {
  items: [SAMPLE_BOOKED],
  total: 1,
  page: 1,
  page_size: 15,
  total_pages: 1,
  status_counts: {
    booked: 1,
    completed: 0,
    cancelled: 0,
    no_show: 0,
  },
};

describe("DoctorAppointmentsPage", () => {
  beforeEach(() => {
    tenantMock.selectedHospitalId = 7;
    apiMocks.listDoctorAppointments.mockReset();
    apiMocks.getDoctorAppointmentDetail.mockReset();
    apiMocks.updateDoctorAppointmentStatus.mockReset();
  });

  it("renders loading skeleton while appointments query is pending", () => {
    apiMocks.listDoctorAppointments.mockReturnValue(new Promise(() => {}));

    renderAppointmentsPage();

    expect(
      screen.getByRole("status", { name: /Loading doctor appointments/i }),
    ).toBeInTheDocument();
  });

  it("renders appointments list, status counts, details panel, and updates status", async () => {
    const cancelledItem: DoctorAppointmentItem = {
      ...SAMPLE_BOOKED,
      appointment_status: "Cancelled",
    };

    apiMocks.listDoctorAppointments
      .mockResolvedValueOnce(SAMPLE_LIST)
      .mockResolvedValueOnce({
        items: [cancelledItem],
        total: 1,
        page: 1,
        page_size: 15,
        total_pages: 1,
        status_counts: { booked: 0, completed: 0, cancelled: 1, no_show: 0 },
      });
    apiMocks.getDoctorAppointmentDetail.mockResolvedValue(SAMPLE_BOOKED);
    apiMocks.updateDoctorAppointmentStatus.mockResolvedValue(cancelledItem);

    renderAppointmentsPage();

    expect(await screen.findByText("Maya Alpha")).toBeInTheDocument();
    expect(screen.getByText("MRN: MRN-TRIN-201")).toBeInTheDocument();

    // Open details drawer
    fireEvent.click(screen.getByRole("button", { name: "Details" }));
    expect(await screen.findByText("#601")).toBeInTheDocument();
    expect(apiMocks.getDoctorAppointmentDetail).toHaveBeenCalledWith(601);

    // Cancel appointment -> confirm with reason -> slot released message shown
    fireEvent.click(screen.getByRole("button", { name: "Cancel" }));
    fireEvent.change(screen.getByLabelText(/Reason \/ Operational Note/i), {
      target: { value: "Emergency procedure" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Confirm Update" }));

    await waitFor(() => {
      expect(apiMocks.updateDoctorAppointmentStatus).toHaveBeenCalledWith(601, {
        appointment_status: "Cancelled",
        reason: "Emergency procedure",
      });
    });
    expect(
      await screen.findByText(/cancelled and slot released back to Available/i),
    ).toBeInTheDocument();
  });

  it("renders empty state when no appointments exist and error retry state on failure", async () => {
    apiMocks.listDoctorAppointments
      .mockRejectedValueOnce(new Error("Appointments service offline."))
      .mockResolvedValueOnce({
        items: [],
        total: 0,
        page: 1,
        page_size: 15,
        total_pages: 1,
        status_counts: { booked: 0, completed: 0, cancelled: 0, no_show: 0 },
      });

    const { unmount } = renderAppointmentsPage();

    expect(await screen.findByRole("alert")).toHaveTextContent("Appointments service offline.");
    fireEvent.click(screen.getByRole("button", { name: /Retry/i }));

    expect(await screen.findByText("No appointments found")).toBeInTheDocument();
    unmount();

    tenantMock.selectedHospitalId = null;
    apiMocks.listDoctorAppointments.mockReset();
    renderAppointmentsPage();
    expect(screen.getByText("No active hospital selected")).toBeInTheDocument();
    expect(apiMocks.listDoctorAppointments).not.toHaveBeenCalled();
  });
});
