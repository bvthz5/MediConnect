import type {
  HospitalAppointmentDetailResponse,
  HospitalAvailabilityRequestImpactResponse,
  HospitalAvailabilityRequestListResponse,
  HospitalAvailabilityRequestReviewResponse,
} from "@mediconnect/shared-types";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { ToastProvider } from "../platform/components/ToastProvider";
import { HospitalAvailabilityRequestsPanel } from "./HospitalAvailabilityRequestsPanel";

const apiMocks = vi.hoisted(() => ({
  fetchHospitalAvailabilityRequests:
    vi.fn<() => Promise<HospitalAvailabilityRequestListResponse>>(),
  fetchHospitalAvailabilityRequestImpact:
    vi.fn<(requestId: number) => Promise<HospitalAvailabilityRequestImpactResponse>>(),
  reviewHospitalAvailabilityRequest:
    vi.fn<() => Promise<HospitalAvailabilityRequestReviewResponse>>(),
  rescheduleHospitalAppointment:
    vi.fn<() => Promise<HospitalAppointmentDetailResponse>>(),
}));

vi.mock("./hospitalApi", async () => {
  const actual = await vi.importActual<typeof import("./hospitalApi")>("./hospitalApi");
  return {
    ...actual,
    fetchHospitalAvailabilityRequests: apiMocks.fetchHospitalAvailabilityRequests,
    fetchHospitalAvailabilityRequestImpact: apiMocks.fetchHospitalAvailabilityRequestImpact,
    reviewHospitalAvailabilityRequest: apiMocks.reviewHospitalAvailabilityRequest,
    rescheduleHospitalAppointment: apiMocks.rescheduleHospitalAppointment,
  };
});

function renderPanel() {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  return render(
    <QueryClientProvider client={queryClient}>
      <ToastProvider>
        <HospitalAvailabilityRequestsPanel
          hospitalId={7}
          onSchedulesUpdated={vi.fn()}
        />
      </ToastProvider>
    </QueryClientProvider>,
  );
}

describe("HospitalAvailabilityRequestsPanel", () => {
  beforeEach(() => {
    apiMocks.fetchHospitalAvailabilityRequests.mockReset();
    apiMocks.fetchHospitalAvailabilityRequestImpact.mockReset();
    apiMocks.reviewHospitalAvailabilityRequest.mockReset();
    apiMocks.rescheduleHospitalAppointment.mockReset();
  });

  it("renders requests, approves planned unavailability, inspects impact, and reschedules affected appointments", async () => {
    apiMocks.fetchHospitalAvailabilityRequests.mockResolvedValue({
      hospital_timezone: "Asia/Kolkata",
      summary: {
        pending_count: 1,
        emergency_reported_count: 1,
        approved_count: 0,
        rejected_count: 0,
        resolved_count: 0,
        withdrawn_count: 0,
      },
      items: [
        {
          request_id: 11,
          doctor_id: 2,
          doctor_name: "Dr. Emerin John",
          registration_no: "MED-002",
          hospital_id: 7,
          request_type: "PlannedUnavailability",
          request_date: "2027-01-06",
          start_at: "2027-01-06T10:00:00",
          end_at: "2027-01-06T12:00:00",
          is_full_day: false,
          reason: "Mandatory cardiac workshop",
          request_status: "Pending",
          submitted_at: "2027-01-05T08:00:00",
          reviewed_by_user_id: null,
          reviewed_by_name: null,
          reviewed_at: null,
          admin_comment: null,
          updated_at: "2027-01-05T08:00:00",
          blocked_slots_count: 0,
          affected_booked_appointments_count: 1,
          affected_waiting_list_count: 1,
        },
      ],
    });

    apiMocks.fetchHospitalAvailabilityRequestImpact.mockResolvedValue({
      request: {
        request_id: 11,
        doctor_id: 2,
        doctor_name: "Dr. Emerin John",
        registration_no: "MED-002",
        hospital_id: 7,
        request_type: "PlannedUnavailability",
        request_date: "2027-01-06",
        start_at: "2027-01-06T10:00:00",
        end_at: "2027-01-06T12:00:00",
        is_full_day: false,
        reason: "Mandatory cardiac workshop",
        request_status: "Pending",
        submitted_at: "2027-01-05T08:00:00",
        reviewed_by_user_id: null,
        reviewed_by_name: null,
        reviewed_at: null,
        admin_comment: null,
        updated_at: "2027-01-05T08:00:00",
        blocked_slots_count: 0,
        affected_booked_appointments_count: 1,
        affected_waiting_list_count: 1,
      },
      affected_appointments: [
        {
          appointment_id: 501,
          patient_id: 201,
          patient_name: "Maya Alpha",
          medical_record_number: "MRN-A-100",
          slot_id: 102,
          slot_date: "2027-01-06",
          start_time: "10:30:00",
          end_time: "11:00:00",
          appointment_mode: "InPerson",
          appointment_status: "Booked",
        },
      ],
      affected_waiting_list: [
        {
          waiting_list_id: 301,
          patient_id: 202,
          patient_name: "Noah Beta",
          medical_record_number: "MRN-A-101",
          preferred_date: "2027-01-06",
          entry_status: "Waiting",
          queue_position: 1,
          created_at: "2027-01-04T09:00:00",
        },
      ],
      alternative_slots: [
        {
          slot_id: 777,
          doctor_id: 3,
          doctor_name: "Dr. Peer Rao",
          slot_date: "2027-01-06",
          start_time: "11:00:00",
          end_time: "11:30:00",
          slot_status: "Available",
        },
      ],
    });

    apiMocks.reviewHospitalAvailabilityRequest.mockResolvedValue({
      request: {
        request_id: 11,
        doctor_id: 2,
        doctor_name: "Dr. Emerin John",
        registration_no: "MED-002",
        hospital_id: 7,
        request_type: "PlannedUnavailability",
        request_date: "2027-01-06",
        start_at: "2027-01-06T10:00:00",
        end_at: "2027-01-06T12:00:00",
        is_full_day: false,
        reason: "Mandatory cardiac workshop",
        request_status: "Approved",
        submitted_at: "2027-01-05T08:00:00",
        reviewed_by_user_id: 1,
        reviewed_by_name: "Hospital Admin",
        reviewed_at: "2027-01-05T09:00:00",
        admin_comment: "Approved with backup coverage.",
        updated_at: "2027-01-05T09:00:00",
        blocked_slots_count: 2,
        affected_booked_appointments_count: 1,
        affected_waiting_list_count: 1,
      },
      blocked_slots_created: 2,
      preserved_slots_count: 1,
      affected_booked_appointments_count: 1,
      affected_waiting_list_count: 1,
      message: "Approved PlannedUnavailability request #11.",
    });

    apiMocks.rescheduleHospitalAppointment.mockResolvedValue({
      appointment_id: 501,
      patient_id: 201,
      patient_name: "Maya Alpha",
      medical_record_number: "MRN-A-100",
      doctor_id: 3,
      doctor_name: "Dr. Peer Rao",
      doctor_registration_no: "MED-003",
      patient_email: null,
      department_name: "Cardiology",
      slot_id: 777,
      slot_date: "2027-01-06",
      start_time: "11:00:00",
      end_time: "11:30:00",
      appointment_mode: "InPerson",
      appointment_status: "Booked",
      created_at: "2027-01-01T00:00:00",
      updated_at: "2027-01-05T09:10:00",
    });

    renderPanel();

    expect(await screen.findByText("Dr. Emerin John")).toBeInTheDocument();
    expect(screen.getByText(/Mandatory cardiac workshop/)).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Approve" }));
    fireEvent.change(screen.getByLabelText(/Administrator Comment/i), {
      target: { value: "Approved with backup coverage." },
    });
    fireEvent.click(screen.getByRole("button", { name: "Confirm Approval" }));

    await waitFor(() => {
      expect(apiMocks.reviewHospitalAvailabilityRequest).toHaveBeenCalledWith(11, {
        decision: "approve",
        admin_comment: "Approved with backup coverage.",
      });
    });

    fireEvent.click(screen.getByRole("button", { name: "Inspect Impact" }));
    expect(await screen.findByText(/Maya Alpha \(MRN-A-100\)/)).toBeInTheDocument();
    expect(screen.getByText(/#1 · Noah Beta \(MRN-A-101\)/)).toBeInTheDocument();

    fireEvent.change(screen.getByLabelText(/Alternative slot for appointment 501/i), {
      target: { value: "777" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Reschedule" }));

    await waitFor(() => {
      expect(apiMocks.rescheduleHospitalAppointment).toHaveBeenCalledWith(501, {
        new_slot_id: 777,
        reason: "Rescheduled due to doctor unavailability.",
      });
    });
  });
});
