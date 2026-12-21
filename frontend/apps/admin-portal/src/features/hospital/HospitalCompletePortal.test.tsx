import { TenantProvider, type TenantPrincipal } from "@mediconnect/ui";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { ToastProvider } from "../platform/components/ToastProvider";
import { HospitalAppointmentsPage } from "./HospitalAppointmentsPage";
import { HospitalDoctorsPage } from "./HospitalDoctorsPage";
import { HospitalProfilePage } from "./HospitalProfilePage";
import { HospitalWaitingListPage } from "./HospitalWaitingListPage";

const mockApi = vi.hoisted(() => ({
  getHospitalProfile: vi.fn(),
  updateHospitalProfile: vi.fn(),
  listHospitalWaitingList: vi.fn(),
  createHospitalWaitingListEntry: vi.fn(),
  updateHospitalWaitingListEntry: vi.fn(),
  listHospitalDoctors: vi.fn(),
  listHospitalPatients: vi.fn(),
  listHospitalAppointments: vi.fn(),
  listAvailableRescheduleSlots: vi.fn(),
  rescheduleHospitalAppointment: vi.fn(),
  createHospitalDoctor: vi.fn(),
  listDepartments: vi.fn(),
  listSpecializations: vi.fn(),
}));

vi.mock("../../lib/api", () => ({
  adminApiClient: mockApi,
}));

const PRINCIPAL: TenantPrincipal = {
  roles: ["HospitalAdmin"],
  hospital_memberships: [
    {
      hospital_id: 1,
      hospital_code: "APOLLO",
      hospital_name: "Apollo Medical Centre",
      hospital_status: "Active",
      role: "HospitalAdmin",
      is_active: true,
    },
  ],
};

function renderWithProviders(ui: React.ReactElement) {
  const qc = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  });
  return render(
    <QueryClientProvider client={qc}>
      <MemoryRouter>
        <TenantProvider principal={PRINCIPAL} allowedRoles={["HospitalAdmin"]}>
          <ToastProvider>{ui}</ToastProvider>
        </TenantProvider>
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

describe("HospitalCompletePortal workflows", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("renders HospitalProfilePage, validates coordinates, and saves profile with confirmation", async () => {
    mockApi.getHospitalProfile.mockResolvedValue({
      hospital_id: 1,
      hospital_code: "APOLLO",
      hospital_name: "Apollo Medical Centre",
      registration_number: "REG-1001",
      hospital_status: "Active",
      hospital_type: "Multi-Specialty",
      description: "Tertiary care center",
      logo_url: null,
      email: "admin@apollo.org",
      phone: "+91 80 1234 5678",
      website: "https://apollo.org",
      emergency_phone: "+91 80 9999 0000",
      emergency_email: "er@apollo.org",
      line1: "154 Bannerghatta Rd",
      line2: null,
      city: "Bengaluru",
      district: "Bengaluru Urban",
      state: "Karnataka",
      country: "India",
      postal_code: "560076",
      latitude: 12.8958,
      longitude: 77.5988,
      timezone: "Asia/Kolkata",
      last_updated_at: "2026-12-20T10:00:00Z",
    });
    mockApi.updateHospitalProfile.mockImplementation(async (payload) => ({
      hospital_id: 1,
      hospital_code: "APOLLO",
      hospital_status: "Active",
      last_updated_at: "2026-12-21T10:00:00Z",
      ...payload,
    }));

    renderWithProviders(<HospitalProfilePage />);

    expect(await screen.findByDisplayValue("Apollo Medical Centre")).toBeInTheDocument();
    expect(screen.getByText("APOLLO")).toBeInTheDocument();
    expect(screen.getByTitle("Hospital Map Location")).toBeInTheDocument();

    // Unlock coordinates and enter invalid latitude
    fireEvent.click(screen.getByRole("button", { name: "Unlock to Edit" }));
    const latInput = screen.getByPlaceholderText("e.g. 12.9716");
    fireEvent.change(latInput, { target: { value: "95.5" } });

    fireEvent.click(screen.getByRole("button", { name: "Save Hospital Profile" }));
    expect(await screen.findByText("Latitude must be between -90 and 90.")).toBeInTheDocument();
    expect(mockApi.updateHospitalProfile).not.toHaveBeenCalled();

    // Fix latitude and confirm save
    fireEvent.change(latInput, { target: { value: "12.9716" } });
    fireEvent.click(screen.getByRole("button", { name: "Save Hospital Profile" }));
    expect(await screen.findByText("Confirm Hospital Profile Update")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Confirm & Save" }));

    await waitFor(() => expect(mockApi.updateHospitalProfile).toHaveBeenCalledTimes(1));
  });

  it("renders HospitalWaitingListPage and updates waiting list status", async () => {
    mockApi.listHospitalWaitingList.mockResolvedValue({
      items: [
        {
          waiting_list_id: 11,
          patient_id: 50,
          patient_name: "Asha Rao",
          medical_record_number: "MRN-500",
          doctor_id: 7,
          doctor_name: "Dr. Ravi Kumar",
          preferred_date: "2026-12-25",
          entry_status: "Waiting",
          created_at: "2026-12-21T08:00:00Z",
        },
      ],
      total: 1,
      page: 1,
      page_size: 20,
      total_pages: 1,
    });
    mockApi.updateHospitalWaitingListEntry.mockResolvedValue({
      waiting_list_id: 11,
      patient_id: 50,
      patient_name: "Asha Rao",
      medical_record_number: "MRN-500",
      doctor_id: 7,
      doctor_name: "Dr. Ravi Kumar",
      preferred_date: "2026-12-25",
      entry_status: "Notified",
      created_at: "2026-12-21T08:00:00Z",
    });

    renderWithProviders(<HospitalWaitingListPage />);

    expect(await screen.findByText("Asha Rao")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Notify" }));

    await waitFor(() =>
      expect(mockApi.updateHospitalWaitingListEntry).toHaveBeenCalledWith(11, {
        entry_status: "Notified",
      }),
    );
  });

  it("supports appointment rescheduling from HospitalAppointmentsPage", async () => {
    mockApi.listHospitalAppointments.mockResolvedValue({
      items: [
        {
          appointment_id: 301,
          slot_id: 10,
          slot_date: "2026-12-24",
          start_time: "09:00:00",
          end_time: "09:30:00",
          doctor_id: 7,
          doctor_name: "Dr. Ravi Kumar",
          department_name: "Cardiology",
          patient_id: 50,
          patient_name: "Asha Rao",
          medical_record_number: "MRN-500",
          appointment_mode: "InPerson",
          appointment_status: "Booked",
          created_at: "2026-12-20T09:00:00Z",
        },
      ],
      total: 1,
      page: 1,
      page_size: 15,
      total_pages: 1,
    });
    mockApi.listHospitalDoctors.mockResolvedValue({
      items: [],
      total: 0,
      page: 1,
      page_size: 100,
      total_pages: 1,
    });
    mockApi.listDepartments.mockResolvedValue({
      items: [],
      total: 0,
      page: 1,
      page_size: 100,
      total_pages: 1,
    });
    mockApi.listAvailableRescheduleSlots.mockResolvedValue({
      items: [
        {
          slot_id: 22,
          doctor_id: 7,
          doctor_name: "Dr. Ravi Kumar",
          slot_date: "2026-12-26",
          start_time: "11:00:00",
          end_time: "11:30:00",
          slot_status: "Available",
        },
      ],
    });
    mockApi.rescheduleHospitalAppointment.mockResolvedValue({
      appointment_id: 301,
      slot_id: 22,
      slot_date: "2026-12-26",
      start_time: "11:00:00",
      end_time: "11:30:00",
      doctor_id: 7,
      doctor_name: "Dr. Ravi Kumar",
      department_name: "Cardiology",
      patient_id: 50,
      patient_name: "Asha Rao",
      medical_record_number: "MRN-500",
      appointment_mode: "InPerson",
      appointment_status: "Booked",
      created_at: "2026-12-20T09:00:00Z",
      doctor_registration_no: "MCI-999",
      patient_email: "asha@example.com",
      updated_at: "2026-12-21T10:00:00Z",
    });

    renderWithProviders(<HospitalAppointmentsPage />);

    expect(await screen.findByText("Asha Rao")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Reschedule" }));

    expect(await screen.findByText("Reschedule Appointment #301")).toBeInTheDocument();
    const slotSelect = await screen.findByDisplayValue("Select an available slot...");
    fireEvent.change(slotSelect, { target: { value: "22" } });
    fireEvent.click(screen.getByRole("button", { name: "Confirm Reschedule" }));

    await waitFor(() =>
      expect(mockApi.rescheduleHospitalAppointment).toHaveBeenCalledWith(301, {
        new_slot_id: 22,
        reason: null,
      }),
    );
  });

  it("invites a doctor with Entra B2B invitation and forces Pending status", async () => {
    mockApi.listHospitalDoctors.mockResolvedValue({
      items: [],
      total: 0,
      page: 1,
      page_size: 15,
      total_pages: 1,
    });
    mockApi.listDepartments.mockResolvedValue({
      items: [],
      total: 0,
      page: 1,
      page_size: 100,
      total_pages: 1,
    });
    mockApi.listSpecializations.mockResolvedValue({
      items: [],
      total: 0,
      page: 1,
      page_size: 100,
      total_pages: 1,
    });
    mockApi.createHospitalDoctor.mockResolvedValue({
      doctor_id: 88,
      user_id: 99,
      hospital_doctor_id: 12,
      first_name: "Priya",
      last_name: "Nair",
      full_name: "Dr. Priya Nair",
      professional_registration_no: "KMC-8881",
      profile_summary: null,
      email: "priya@gmail.com",
      account_status: "Pending",
      identity_linked: false,
      doctor_status: "Pending",
      is_online_enabled: false,
      joined_at: "2026-12-21T10:00:00Z",
      departments: [],
      specializations: [],
      working_hours_count: 0,
      upcoming_appointments_count: 0,
      invitation_status: "Pending",
      delivery_status: "invitation_created",
    });

    renderWithProviders(<HospitalDoctorsPage />);

    const addBtn = await screen.findByRole("button", { name: /add.*doctor/i });
    fireEvent.click(addBtn);

    fireEvent.change(screen.getByLabelText(/First Name/i), { target: { value: "Priya" } });
    fireEvent.change(screen.getByLabelText(/Last Name/i), { target: { value: "Nair" } });
    fireEvent.change(screen.getByLabelText(/Professional Registration No/i), {
      target: { value: "KMC-8881" },
    });
    fireEvent.change(screen.getByLabelText(/Email Address/i), {
      target: { value: "priya@gmail.com" },
    });

    fireEvent.click(screen.getByRole("button", { name: "Save Doctor" }));

    await waitFor(() =>
      expect(mockApi.createHospitalDoctor).toHaveBeenCalledWith(
        expect.objectContaining({
          email: "priya@gmail.com",
          doctor_status: "Pending",
          send_invitation: true,
        }),
      ),
    );
  });
});
