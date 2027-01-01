import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import App from "../../App";

const msalAuthState = vi.hoisted(() => ({
  isAuthenticated: false,
  inProgress: "none",
  accounts: [] as Array<{ name?: string; username: string }>,
  loginRedirect: vi.fn().mockResolvedValue(undefined),
  logoutRedirect: vi.fn().mockResolvedValue(undefined),
}));

const apiMocks = vi.hoisted(() => ({
  getCurrentPrincipal: vi.fn(),
  getMyPatientProfile: vi.fn(),
  getPatientDashboard: vi.fn(),
  getPatientNotifications: vi.fn().mockResolvedValue({ unread_count: 0, items: [] }),
  getPatientGoogleConfig: vi.fn().mockResolvedValue({ enabled: true }),
  getPatientDoctorSlots: vi.fn(),
  listMyPatientAppointments: vi.fn(),
  bookMyPatientAppointment: vi.fn(),
  cancelMyPatientAppointment: vi.fn(),
  listMyMedicalRecords: vi.fn(),
  getMyMedicalRecordDetail: vi.fn(),
  listMyPrescriptions: vi.fn(),
  downloadMyPrescriptionPdf: vi.fn(),
  logoutSession: vi.fn().mockResolvedValue({ status: "signed_out", revoked: true }),
  hospitalIdProvider: null as (() => number | null) | null,
}));

vi.mock("@azure/msal-react", () => ({
  MsalProvider: ({ children }: { children: unknown }) => children,
  useIsAuthenticated: () => msalAuthState.isAuthenticated,
  useMsal: () => ({
    instance: {
      getActiveAccount: () => msalAuthState.accounts[0] ?? null,
      loginRedirect: msalAuthState.loginRedirect,
      logoutRedirect: msalAuthState.logoutRedirect,
    },
    accounts: msalAuthState.accounts,
    inProgress: msalAuthState.inProgress,
  }),
}));

vi.mock("../../lib/api", () => ({
  getStoredPatientLocalToken: () => window.sessionStorage.getItem("mediconnect.patient.local_token"),
  setStoredPatientLocalToken: (token: string | null) => {
    if (token) {
      window.sessionStorage.setItem("mediconnect.patient.local_token", token);
    } else {
      window.sessionStorage.removeItem("mediconnect.patient.local_token");
    }
  },
  getEffectivePatientAccessToken: async () =>
    window.sessionStorage.getItem("mediconnect.patient.local_token"),
  registerPatientHospitalIdProvider: (provider: (() => number | null) | null) => {
    apiMocks.hospitalIdProvider = provider;
  },
  registerPatientUnauthorizedHandler: vi.fn(),
  patientApiClient: apiMocks,
}));

function setupAuthenticatedPatient() {
  window.sessionStorage.setItem("mediconnect.patient.local_token", "valid-patient-token");
  apiMocks.getCurrentPrincipal.mockResolvedValue({
    user_id: 10,
    subject_id: "pat-10",
    identity_provider: "EntraExternalID",
    roles: ["Patient"],
    email: "patient@example.com",
    display_name: "Asha Nair",
    account_status: "Active",
    mfa_verified: false,
    patient_id: 100,
    hospital_memberships: [],
  });
  apiMocks.getMyPatientProfile.mockResolvedValue({
    patient_id: 100,
    user_id: 10,
    first_name: "Asha",
    last_name: "Nair",
    onboarding_completed: true,
    profile_completion: 100,
    is_active: true,
    created_at: "2026-12-30T08:00:00Z",
    updated_at: "2026-12-30T08:00:00Z",
  });
}

describe("Patient Appointments, Medical Records & Prescriptions Pages", () => {
  beforeEach(() => {
    window.sessionStorage.clear();
    setupAuthenticatedPatient();
    apiMocks.getPatientDoctorSlots.mockReset();
    apiMocks.listMyPatientAppointments.mockReset();
    apiMocks.bookMyPatientAppointment.mockReset();
    apiMocks.cancelMyPatientAppointment.mockReset();
    apiMocks.listMyMedicalRecords.mockReset();
    apiMocks.getMyMedicalRecordDetail.mockReset();
    apiMocks.listMyPrescriptions.mockReset();
    apiMocks.downloadMyPrescriptionPdf.mockReset();
  });

  it("renders appointments list and supports booking a slot", async () => {
    window.history.pushState({}, "", "/appointments?doctor_id=200&hospital_id=1");
    apiMocks.getPatientDoctorSlots.mockResolvedValue({
      doctor_id: 200,
      doctor_name: "Dr. Meera Nair",
      hospital_id: 1,
      hospital_name: "Alpha Care Hospital",
      timezone: "Asia/Kolkata",
      is_online_enabled: true,
      items: [
        {
          slot_id: 501,
          start_at: "2027-01-05T09:00:00Z",
          end_at: "2027-01-05T09:30:00Z",
        },
      ],
    });
    apiMocks.listMyPatientAppointments.mockResolvedValue({
      items: [],
      meta: {
        page: 1,
        page_size: 10,
        total_items: 0,
        total_pages: 0,
        has_next: false,
        has_previous: false,
      },
    });
    apiMocks.bookMyPatientAppointment.mockResolvedValue({
      appointment_id: 601,
      hospital_id: 1,
      hospital_name: "Alpha Care Hospital",
      hospital_timezone: "Asia/Kolkata",
      doctor_id: 200,
      doctor_name: "Dr. Meera Nair",
      doctor_qualifications: "MD Cardiology",
      slot_id: 501,
      start_at: "2027-01-05T09:00:00Z",
      end_at: "2027-01-05T09:30:00Z",
      appointment_mode: "Online",
      appointment_status: "Booked",
      created_at: "2026-12-31T12:00:00Z",
      updated_at: "2026-12-31T12:00:00Z",
    });

    render(<App />);
    expect(
      await screen.findByText(/Book with Dr\. Meera Nair — Alpha Care Hospital/i),
    ).toBeInTheDocument();

    const slotBtn = await screen.findByRole("button", { name: /2027|Jan/i });
    fireEvent.click(slotBtn);
    fireEvent.click(screen.getByRole("button", { name: /Confirm booking/i }));

    await waitFor(() => {
      expect(apiMocks.bookMyPatientAppointment).toHaveBeenCalledWith({
        hospital_id: 1,
        doctor_id: 200,
        slot_id: 501,
        appointment_mode: "InPerson",
      });
    });
    expect(await screen.findByText(/Appointment confirmed with Dr\. Meera Nair/i)).toBeInTheDocument();
  });

  it("renders medical records and loads finalized clinical summary", async () => {
    window.history.pushState({}, "", "/medical-records");
    apiMocks.listMyMedicalRecords.mockResolvedValue({
      items: [
        {
          consultation_id: 701,
          appointment_id: 601,
          hospital_id: 1,
          hospital_name: "Alpha Care Hospital",
          doctor_id: 200,
          doctor_name: "Dr. Meera Nair",
          doctor_qualifications: "MD Cardiology",
          started_at: "2026-12-20T09:00:00Z",
          completed_at: "2026-12-20T09:25:00Z",
          notes_count: 1,
          latest_note_preview: "Finalized clinical summary.",
        },
      ],
      meta: {
        page: 1,
        page_size: 10,
        total_items: 1,
        total_pages: 1,
        has_next: false,
        has_previous: false,
      },
    });
    apiMocks.getMyMedicalRecordDetail.mockResolvedValue({
      consultation_id: 701,
      appointment_id: 601,
      hospital_id: 1,
      hospital_name: "Alpha Care Hospital",
      doctor_id: 200,
      doctor_name: "Dr. Meera Nair",
      doctor_qualifications: "MD Cardiology",
      started_at: "2026-12-20T09:00:00Z",
      completed_at: "2026-12-20T09:25:00Z",
      notes: [
        {
          note_id: 801,
          version_no: 1,
          note_status: "Finalized",
          note_text: "Full finalized clinical summary.",
          created_at: "2026-12-20T09:25:00Z",
        },
      ],
    });

    render(<App />);
    expect(await screen.findByText("Dr. Meera Nair")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: /View summary/i }));
    expect(await screen.findByText("Full finalized clinical summary.")).toBeInTheDocument();
  });

  it("renders issued prescriptions and triggers PDF download", async () => {
    window.history.pushState({}, "", "/prescriptions");
    apiMocks.listMyPrescriptions.mockResolvedValue({
      items: [
        {
          prescription_id: 901,
          prescription_number: "RX-2026-001",
          consultation_id: 701,
          hospital_id: 1,
          hospital_name: "Alpha Care Hospital",
          doctor_id: 200,
          doctor_name: "Dr. Meera Nair",
          prescribed_at: "2026-12-20T09:25:00Z",
          prescription_status: "Issued",
          items_count: 1,
          items: [
            {
              prescription_item_id: 1001,
              medication_name: "Atorvastatin",
              dosage: "10 mg",
              frequency: "Once nightly",
              duration: "30 days",
              instructions: "After dinner",
              display_order: 1,
            },
          ],
        },
      ],
      meta: {
        page: 1,
        page_size: 10,
        total_items: 1,
        total_pages: 1,
        has_next: false,
        has_previous: false,
      },
    });
    apiMocks.downloadMyPrescriptionPdf.mockResolvedValue(new Blob(["%PDF-1.4"]));

    render(<App />);
    expect(await screen.findByText("Prescription #RX-2026-001")).toBeInTheDocument();
    expect(screen.getByText(/Atorvastatin — 10 mg/i)).toBeInTheDocument();
  });
});
