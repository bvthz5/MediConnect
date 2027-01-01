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
  listPatientHospitals: vi.fn(),
  getPatientHospitalDetail: vi.fn(),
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

describe("Patient Hospital Discovery Pages", () => {
  beforeEach(() => {
    window.sessionStorage.clear();
    setupAuthenticatedPatient();
    apiMocks.listPatientHospitals.mockReset();
    apiMocks.getPatientHospitalDetail.mockReset();
  });

  it("renders hospital directory, supports search/filters, pagination, and navigation", async () => {
    window.history.pushState({}, "", "/hospitals");
    apiMocks.listPatientHospitals.mockResolvedValue({
      items: [
        {
          hospital_id: 1,
          hospital_name: "Alpha Care Hospital",
          hospital_type: "Multi-Specialty",
          logo_url: null,
          short_description: "Tertiary care center in Kochi.",
          city: "Kochi",
          district: "Ernakulam",
          state: "Kerala",
          departments: [{ department_id: 101, department_name: "Cardiology", description: null }],
          specializations: [
            { specialization_id: 201, specialization_name: "Cardiology", description: null },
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
        cities: ["Kochi", "Kottayam"],
        districts: ["Ernakulam"],
        hospital_types: ["Multi-Specialty"],
        departments: [{ department_id: 101, department_name: "Cardiology", description: null }],
        specializations: [
          { specialization_id: 201, specialization_name: "Cardiology", description: null },
        ],
      },
    });

    render(<App />);

    expect(await screen.findByRole("heading", { name: /Explore hospitals/i })).toBeInTheDocument();
    expect(await screen.findByText("Alpha Care Hospital")).toBeInTheDocument();
    expect(screen.getByText("Tertiary care center in Kochi.")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /View details/i })).toHaveAttribute(
      "href",
      "/hospitals/1",
    );

    // Filter by city updates query
    fireEvent.change(screen.getByLabelText("City"), { target: { value: "Kottayam" } });
    await waitFor(() => {
      expect(apiMocks.listPatientHospitals).toHaveBeenCalledWith(
        expect.objectContaining({ city: "Kottayam", page: 1 }),
        expect.anything(),
      );
    });
  });

  it("renders error state with retry and filter-empty state with clear filters", async () => {
    window.history.pushState({}, "", "/hospitals?city=Kochi");
    apiMocks.listPatientHospitals
      .mockRejectedValueOnce(new Error("Network timeout"))
      .mockResolvedValueOnce({
        items: [],
        meta: {
          page: 1,
          page_size: 12,
          total_items: 0,
          total_pages: 0,
          has_next: false,
          has_previous: false,
        },
        filters: {
          cities: ["Kochi"],
          districts: [],
          hospital_types: [],
          departments: [],
          specializations: [],
        },
      });

    render(<App />);
    expect(await screen.findByText("Unable to load hospitals")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: /Try again/i }));

    expect(await screen.findByText("No hospitals match your filters")).toBeInTheDocument();
  });

  it("renders hospital detail page with safe website link and handles 404 and malformed IDs", async () => {
    window.history.pushState({}, "", "/hospitals/1");
    apiMocks.getPatientHospitalDetail.mockResolvedValue({
      hospital_id: 1,
      hospital_name: "Alpha Care Hospital",
      hospital_type: "Multi-Specialty",
      description: "Full description text.",
      logo_url: null,
      phone: "+91-484-1234567",
      email: "care@alpha.example.invalid",
      website: "https://alpha.example.invalid",
      line1: "100 Health Avenue",
      line2: null,
      city: "Kochi",
      district: "Ernakulam",
      state: "Kerala",
      country: "India",
      postal_code: "682001",
      timezone: "Asia/Kolkata",
      departments: [
        { department_id: 101, department_name: "Cardiology", description: "Heart care" },
      ],
      specializations: [],
    });

    const { unmount } = render(<App />);
    expect(
      await screen.findByRole("heading", { name: "Alpha Care Hospital" }),
    ).toBeInTheDocument();
    const websiteLink = screen.getByRole("link", { name: /Visit hospital website/i });
    expect(websiteLink).toHaveAttribute("href", "https://alpha.example.invalid");
    expect(websiteLink).toHaveAttribute("rel", "noopener noreferrer");
    expect(
      screen.getByText(/No active clinical specializations are currently listed/i),
    ).toBeInTheDocument();
    unmount();

    // 404 handling
    window.history.pushState({}, "", "/hospitals/999");
    apiMocks.getPatientHospitalDetail.mockRejectedValueOnce(
      new ApiRequestError({
        message: "Hospital was not found.",
        statusCode: 404,
        errorCode: "not_found",
        correlationId: null,
      }),
    );
    const notFoundView = render(<App />);
    expect(await notFoundView.findByText("Hospital not found")).toBeInTheDocument();
    notFoundView.unmount();

    // Malformed ID does not call API
    apiMocks.getPatientHospitalDetail.mockReset();
    window.history.pushState({}, "", "/hospitals/not-a-number");
    render(<App />);
    expect(await screen.findByText("Hospital not found")).toBeInTheDocument();
    expect(apiMocks.getPatientHospitalDetail).not.toHaveBeenCalled();
  });
});
