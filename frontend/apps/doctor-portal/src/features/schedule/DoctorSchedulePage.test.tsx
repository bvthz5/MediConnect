import type {
  DoctorAvailabilityRequestActionResponse,
  DoctorAvailabilityRequestItem,
  DoctorAvailabilityRequestListResponse,
  DoctorScheduleResponse,
} from "@mediconnect/shared-types";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { DoctorSchedulePage } from "./DoctorSchedulePage";
import { formatIsoDate } from "./scheduleDateUtils";

const tenantMock = vi.hoisted(() => ({
  selectedHospitalId: 7 as number | null,
}));

const apiMocks = vi.hoisted(() => ({
  getDoctorSchedule:
    vi.fn<(params?: { date_from?: string; date_to?: string }) => Promise<DoctorScheduleResponse>>(),
  listDoctorAvailabilityRequests:
    vi.fn<() => Promise<DoctorAvailabilityRequestListResponse>>(),
  createDoctorAvailabilityRequest:
    vi.fn<() => Promise<DoctorAvailabilityRequestActionResponse>>(),
  withdrawDoctorAvailabilityRequest:
    vi.fn<(requestId: number) => Promise<DoctorAvailabilityRequestItem>>(),
  updateDoctorWorkingHours: vi.fn(),
  createDoctorSlot: vi.fn(),
  updateDoctorSlotStatus: vi.fn(),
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

function renderSchedulePage() {
  const queryClient = new QueryClient({
    defaultOptions: {
      queries: {
        retry: false,
      },
    },
  });
  return render(
    <QueryClientProvider client={queryClient}>
      <DoctorSchedulePage />
    </QueryClientProvider>,
  );
}

function makeSampleSchedule(todayIso: string): DoctorScheduleResponse {
  const d = new Date();
  const jsDay = d.getDay();
  const isoDow = jsDay === 0 ? 7 : jsDay;

  return {
    doctor_id: 2,
    hospital_id: 7,
    hospital_name: "Trinity Specialty Hospital",
    date_from: todayIso,
    date_to: todayIso,
    settings: {
      timezone: "Asia/Kolkata",
      slot_duration_minutes: 20,
      buffer_minutes: 5,
    },
    working_hours: [
      {
        working_hour_id: 1,
        day_of_week: isoDow,
        start_time: "09:00:00",
        end_time: "12:00:00",
        is_active: true,
      },
      {
        working_hour_id: 2,
        day_of_week: isoDow,
        start_time: "13:00:00",
        end_time: "17:00:00",
        is_active: true,
      },
    ],
    breaks: [
      {
        day_of_week: isoDow,
        start_time: "12:00:00",
        end_time: "13:00:00",
      },
    ],
    holidays: [
      {
        holiday_id: 10,
        holiday_date: todayIso,
        holiday_name: "Founder's Day",
        is_active: true,
      },
    ],
    leaves: [
      {
        leave_id: 5,
        start_date: todayIso,
        end_date: todayIso,
        leave_reason: "Cardiology Symposium",
        is_active: true,
        approval_status: "Approved",
      },
    ],
    slots: [
      {
        slot_id: 101,
        slot_date: todayIso,
        start_time: "09:00:00",
        end_time: "09:20:00",
        start_at: `${todayIso}T09:00:00`,
        end_at: `${todayIso}T09:20:00`,
        slot_status: "Available",
        appointment_mode: null,
      },
      {
        slot_id: 102,
        slot_date: todayIso,
        start_time: "09:20:00",
        end_time: "09:40:00",
        start_at: `${todayIso}T09:20:00`,
        end_at: `${todayIso}T09:40:00`,
        slot_status: "Booked",
        appointment_mode: "Online",
      },
      {
        slot_id: 103,
        slot_date: todayIso,
        start_time: "09:40:00",
        end_time: "10:00:00",
        start_at: `${todayIso}T09:40:00`,
        end_at: `${todayIso}T10:00:00`,
        slot_status: "Blocked",
        appointment_mode: null,
      },
    ],
    summary: {
      available_slots: 1,
      booked_slots: 1,
      reserved_slots: 0,
      blocked_slots: 1,
      holiday_days: 1,
      leave_periods: 1,
    },
    request_workflow_supported: false,
    request_workflow_message:
      "Self-service request submission requires the schedule-request database migration.",
  };
}

describe("DoctorSchedulePage", () => {
  beforeEach(() => {
    tenantMock.selectedHospitalId = 7;
    apiMocks.getDoctorSchedule.mockReset();
    apiMocks.listDoctorAvailabilityRequests.mockReset();
    apiMocks.createDoctorAvailabilityRequest.mockReset();
    apiMocks.withdrawDoctorAvailabilityRequest.mockReset();
    apiMocks.listDoctorAvailabilityRequests.mockResolvedValue({
      doctor_id: 2,
      hospital_id: 7,
      hospital_timezone: "Asia/Kolkata",
      items: [],
      summary: {
        pending_count: 0,
        approved_count: 0,
        rejected_count: 0,
        emergency_reported_count: 0,
        resolved_count: 0,
        withdrawn_count: 0,
        total_affected_booked_appointments: 0,
      },
    });
  });

  it("renders loading skeleton while schedule query is pending", () => {
    apiMocks.getDoctorSchedule.mockReturnValue(new Promise(() => {}));

    renderSchedulePage();

    expect(screen.getByRole("status", { name: /Loading doctor schedule/i })).toBeInTheDocument();
  });

  it("renders working hours, breaks, available/booked(non-PHI)/blocked slots, holidays, and leaves", async () => {
    const todayIso = formatIsoDate(new Date());
    apiMocks.getDoctorSchedule.mockResolvedValue(makeSampleSchedule(todayIso));

    renderSchedulePage();

    expect(
      await screen.findByText(/Trinity Specialty Hospital/i),
    ).toBeInTheDocument();
    expect(screen.getByText(/Consultation duration: 20 min/i)).toBeInTheDocument();
    expect(screen.getByText(/Buffer: 5 min/i)).toBeInTheDocument();
    expect(screen.getByText(/09:00 – 09:20/)).toBeInTheDocument();
    expect(screen.getByText(/09:20 – 09:40/)).toBeInTheDocument();
    expect(screen.getByText(/09:40 – 10:00/)).toBeInTheDocument();
    expect(screen.getByText("Available")).toBeInTheDocument();
    expect(screen.getByText("Booked")).toBeInTheDocument();
    expect(screen.getByText("Online")).toBeInTheDocument();
    expect(screen.getByText("Blocked")).toBeInTheDocument();
    expect(screen.getAllByText(/Founder's Day/).length).toBeGreaterThan(0);
    expect(screen.getAllByText(/Cardiology Symposium/).length).toBeGreaterThan(0);
    expect(screen.getByText(/Derived Break Periods/)).toBeInTheDocument();
    expect(screen.queryByText(/Module Boundary Active/i)).not.toBeInTheDocument();
  });

  it("switches cleanly between Daily, Weekly, and Monthly schedule views", async () => {
    const todayIso = formatIsoDate(new Date());
    apiMocks.getDoctorSchedule.mockResolvedValue(makeSampleSchedule(todayIso));

    renderSchedulePage();

    await screen.findByText(/Daily Slots & Shifts/i);

    fireEvent.click(screen.getByRole("button", { name: "weekly" }));
    expect(await screen.findByText("Weekly Schedule Overview")).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "monthly" }));
    expect(await screen.findByText("Monthly Calendar Overview")).toBeInTheDocument();
  });

  it("filters leave/request status tabs and displays schema workflow notice", async () => {
    const todayIso = formatIsoDate(new Date());
    apiMocks.getDoctorSchedule.mockResolvedValue(makeSampleSchedule(todayIso));

    renderSchedulePage();

    await screen.findByText("Approved (1)");
    expect(screen.getByText(/Self-service request submission requires/i)).toBeInTheDocument();

    fireEvent.click(screen.getByRole("tab", { name: "Pending (0)" }));
    expect(await screen.findByText("No pending leave records")).toBeInTheDocument();

    fireEvent.click(screen.getByRole("tab", { name: "Rejected (0)" }));
    expect(await screen.findByText("No rejected leave records")).toBeInTheDocument();
  });

  it("renders error state with retry and empty hospital state when unselected", async () => {
    apiMocks.getDoctorSchedule
      .mockRejectedValueOnce(new Error("Schedule API temporarily unavailable."))
      .mockResolvedValueOnce(makeSampleSchedule(formatIsoDate(new Date())));

    const { unmount } = renderSchedulePage();

    expect(await screen.findByRole("alert")).toHaveTextContent(
      "Schedule API temporarily unavailable.",
    );
    fireEvent.click(screen.getByRole("button", { name: /Retry/i }));
    await waitFor(() => {
      expect(screen.getByText(/Trinity Specialty Hospital/i)).toBeInTheDocument();
    });
    unmount();

    tenantMock.selectedHospitalId = null;
    apiMocks.getDoctorSchedule.mockReset();
    renderSchedulePage();
    expect(screen.getByText("No active hospital selected")).toBeInTheDocument();
    expect(apiMocks.getDoctorSchedule).not.toHaveBeenCalled();
  });

  it("submits planned/emergency availability requests, renders affected appointments, and withdraws pending requests", async () => {
    const todayIso = formatIsoDate(new Date());
    const enabledSchedule: DoctorScheduleResponse = {
      ...makeSampleSchedule(todayIso),
      request_workflow_supported: true,
      request_workflow_message: "Availability workflow enabled.",
    };
    apiMocks.getDoctorSchedule.mockResolvedValue(enabledSchedule);
    apiMocks.listDoctorAvailabilityRequests.mockResolvedValue({
      doctor_id: 2,
      hospital_id: 7,
      hospital_timezone: "Asia/Kolkata",
      items: [
        {
          request_id: 91,
          doctor_id: 2,
          hospital_id: 7,
          request_type: "PlannedUnavailability",
          request_date: todayIso,
          start_at: `${todayIso}T10:00:00`,
          end_at: `${todayIso}T12:00:00`,
          is_full_day: false,
          reason: "Morning surgical procedure",
          request_status: "Pending",
          submitted_at: `${todayIso}T08:00:00`,
          reviewed_at: null,
          reviewed_by_name: null,
          admin_comment: null,
          updated_at: `${todayIso}T08:00:00`,
          blocked_slots_count: 0,
          affected_booked_appointments_count: 1,
          affected_appointments: [
            {
              appointment_id: 501,
              slot_id: 102,
              slot_date: todayIso,
              start_time: "10:30:00",
              end_time: "11:00:00",
              appointment_mode: "Online",
              appointment_status: "Booked",
            },
          ],
        },
      ],
      summary: {
        pending_count: 1,
        approved_count: 0,
        rejected_count: 0,
        emergency_reported_count: 0,
        resolved_count: 0,
        withdrawn_count: 0,
        total_affected_booked_appointments: 1,
      },
    });
    apiMocks.createDoctorAvailabilityRequest.mockResolvedValue({
      request: {
        request_id: 92,
        doctor_id: 2,
        hospital_id: 7,
        request_type: "EmergencyUnavailability",
        request_date: todayIso,
        start_at: `${todayIso}T00:00:00`,
        end_at: `${todayIso}T23:59:59`,
        is_full_day: true,
        reason: "Urgent family emergency",
        request_status: "EmergencyReported",
        submitted_at: `${todayIso}T09:00:00`,
        reviewed_at: null,
        reviewed_by_name: null,
        admin_comment: null,
        updated_at: `${todayIso}T09:00:00`,
        blocked_slots_count: 3,
        affected_booked_appointments_count: 1,
        affected_appointments: [],
      },
      blocked_slots_created: 3,
      preserved_slots_count: 1,
      message: "Emergency unavailability reported. Protected 3 available slot(s).",
    });
    apiMocks.withdrawDoctorAvailabilityRequest.mockResolvedValue({
      request_id: 91,
      doctor_id: 2,
      hospital_id: 7,
      request_type: "PlannedUnavailability",
      request_date: todayIso,
      start_at: `${todayIso}T10:00:00`,
      end_at: `${todayIso}T12:00:00`,
      is_full_day: false,
      reason: "Morning surgical procedure",
      request_status: "Withdrawn",
      submitted_at: `${todayIso}T08:00:00`,
      reviewed_at: null,
      reviewed_by_name: null,
      admin_comment: null,
      updated_at: `${todayIso}T09:15:00`,
      blocked_slots_count: 0,
      affected_booked_appointments_count: 0,
      affected_appointments: [],
    });

    renderSchedulePage();

    expect(await screen.findByText("Daily Availability Management")).toBeInTheDocument();
    expect(await screen.findByText(/Morning surgical procedure/i)).toBeInTheDocument();
    expect(screen.getByText(/Appointment #501/)).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Withdraw Request" }));
    await waitFor(() => {
      expect(apiMocks.withdrawDoctorAvailabilityRequest).toHaveBeenCalledWith(91);
    });

    fireEvent.click(screen.getByRole("button", { name: "Report Emergency Unavailability" }));
    fireEvent.change(screen.getByPlaceholderText(/Explain why unavailability/i), {
      target: { value: "Urgent family emergency requiring immediate departure." },
    });
    fireEvent.click(screen.getByRole("button", { name: "Submit Emergency Report" }));

    await waitFor(() => {
      expect(apiMocks.createDoctorAvailabilityRequest).toHaveBeenCalledTimes(1);
    });
    expect(
      await screen.findByText(/Emergency unavailability reported\. Protected 3 available slot\(s\)\./i),
    ).toBeInTheDocument();
  });

  it("supports creating individual slots with overlap prevention, toggling slot status, and updating weekly hours", async () => {
    const todayIso = formatIsoDate(new Date());
    apiMocks.getDoctorSchedule.mockResolvedValue(makeSampleSchedule(todayIso));
    apiMocks.createDoctorSlot.mockResolvedValue({
      slot_id: 99,
      slot_date: todayIso,
      start_time: "14:00:00",
      end_time: "14:30:00",
      start_at: `${todayIso}T14:00:00Z`,
      end_at: `${todayIso}T14:30:00Z`,
      slot_status: "Available",
      appointment_mode: null,
    });
    apiMocks.updateDoctorSlotStatus.mockResolvedValue({
      slot_id: 101,
      slot_date: todayIso,
      start_time: "09:00:00",
      end_time: "09:30:00",
      start_at: `${todayIso}T09:00:00Z`,
      end_at: `${todayIso}T09:30:00Z`,
      slot_status: "Blocked",
      appointment_mode: null,
    });
    apiMocks.updateDoctorWorkingHours.mockResolvedValue([]);

    renderSchedulePage();

    await screen.findByText(/Daily Slots & Shifts/i);

    // Overlap check on existing 09:00-09:30 slot
    fireEvent.click(screen.getByRole("button", { name: "Add Time Slot" }));
    fireEvent.change(screen.getByLabelText("Start Time"), { target: { value: "09:15" } });
    fireEvent.click(screen.getByRole("button", { name: "Create Slot" }));
    expect(await screen.findByRole("alert")).toHaveTextContent(/overlaps with an existing slot/i);
    expect(apiMocks.createDoctorSlot).not.toHaveBeenCalled();

    // Valid non-overlapping slot using configured 20-min duration
    fireEvent.change(screen.getByLabelText("Start Time"), { target: { value: "14:00" } });
    fireEvent.click(screen.getByRole("button", { name: "Create Slot" }));
    await waitFor(() => {
      expect(apiMocks.createDoctorSlot).toHaveBeenCalledWith({
        slot_date: todayIso,
        start_time: "14:00:00",
        end_time: "14:20:00",
      });
    });

    // Block an available slot
    fireEvent.click(screen.getByRole("button", { name: "Block Slot" }));
    await waitFor(() => {
      expect(apiMocks.updateDoctorSlotStatus).toHaveBeenCalledWith(101, {
        slot_status: "Blocked",
      });
    });

    // Edit weekly working hours
    fireEvent.click(screen.getByRole("button", { name: "Edit Weekly Hours" }));
    fireEvent.click(screen.getByRole("button", { name: "Save Weekly Hours" }));
    await waitFor(() => {
      expect(apiMocks.updateDoctorWorkingHours).toHaveBeenCalledTimes(1);
    });
  });
});
