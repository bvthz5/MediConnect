import { ApiRequestError } from "@mediconnect/api-client";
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
  listPatientDoctors: vi.fn(),
  getPatientDoctorDetail: vi.fn(),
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

describe("Patient Doctor Discovery Pages", () => {
  beforeEach(() => {
    window.sessionStorage.clear();
    setupAuthenticatedPatient();
    apiMocks.listPatientDoctors.mockReset();
    apiMocks.getPatientDoctorDetail.mockReset();
  });

  it("renders doctor directory, supports hospital/online filters, and links to detail", async () => {
    window.history.pushState({}, "", "/doctors");
    apiMocks.listPatientDoctors.mockResolvedValue({
      items: [
        {
          doctor_id: 200,
          full_name: "Dr. Meera Nair",
          qualifications: "MD Cardiology",
          experience_years: 12,
          languages_spoken: ["English", "Malayalam"],
          profile_summary: "Senior interventional cardiologist.",
          is_online_enabled: true,
          hospitals: [
            { hospital_id: 1, hospital_name: "Alpha Care Hospital", is_online_enabled: true },
          ],
          departments: [{ department_id: 101, department_name: "Cardiology", description: null }],
          specializations: [
            { specialization_id: 301, specialization_name: "Cardiology", description: null },
          ],
        },
      ],
      meta: {
        page: 1,
        page_size: 12,
        total_items: 1,
        total_pages: 1,
        has_next: false,
        has_previous: false,
      },
      filters: {
        hospitals: [
          { hospital_id: 1, hospital_name: "Alpha Care Hospital", is_online_enabled: true },
        ],
        departments: [{ department_id: 101, department_name: "Cardiology", description: null }],
        specializations: [
          { specialization_id: 301, specialization_name: "Cardiology", description: null },
        ],
      },
    });

    render(<App />);
    expect(await screen.findByRole("heading", { name: /Find a doctor/i })).toBeInTheDocument();
    expect(await screen.findByText("Dr. Meera Nair")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /View profile/i })).toHaveAttribute(
      "href",
      "/doctors/200",
    );

    fireEvent.click(screen.getByLabelText(/Online telehealth available/i));
    await waitFor(() => {
      expect(apiMocks.listPatientDoctors).toHaveBeenCalledWith(
        expect.objectContaining({ online_only: true, page: 1 }),
        expect.anything(),
      );
    });
  });

  it("renders doctor detail and handles 404 safely", async () => {
    window.history.pushState({}, "", "/doctors/200");
    apiMocks.getPatientDoctorDetail.mockResolvedValue({
      doctor_id: 200,
      full_name: "Dr. Meera Nair",
      qualifications: "MD Cardiology",
      experience_years: 12,
      languages_spoken: ["English"],
      profile_summary: "Senior cardiologist.",
      is_online_enabled: true,
      hospitals: [
        { hospital_id: 1, hospital_name: "Alpha Care Hospital", is_online_enabled: true },
      ],
      departments: [],
      specializations: [],
    });

    const { unmount } = render(<App />);
    expect(await screen.findByRole("heading", { name: "Dr. Meera Nair" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Alpha Care Hospital" })).toHaveAttribute(
      "href",
      "/hospitals/1",
    );
    unmount();

    window.history.pushState({}, "", "/doctors/999");
    apiMocks.getPatientDoctorDetail.mockRejectedValueOnce(
      new ApiRequestError({
        message: "Doctor was not found.",
        statusCode: 404,
        errorCode: "not_found",
        correlationId: null,
      }),
    );
    render(<App />);
    expect(await screen.findByText("Doctor not found")).toBeInTheDocument();
  });
});
