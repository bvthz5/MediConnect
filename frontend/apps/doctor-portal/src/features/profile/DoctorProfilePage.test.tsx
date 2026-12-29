import type {
  DoctorSelfProfileResponse,
  DoctorSelfProfileUpdateRequest,
} from "@mediconnect/shared-types";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { DoctorProfilePage } from "./DoctorProfilePage";

const tenantMock = vi.hoisted(() => ({
  selectedHospitalId: 7 as number | null,
}));

const apiMocks = vi.hoisted(() => ({
  getDoctorProfile: vi.fn<() => Promise<DoctorSelfProfileResponse>>(),
  updateDoctorProfile:
    vi.fn<(payload: DoctorSelfProfileUpdateRequest) => Promise<DoctorSelfProfileResponse>>(),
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

function renderProfilePage() {
  const queryClient = new QueryClient({
    defaultOptions: {
      queries: {
        retry: false,
      },
    },
  });
  return render(
    <QueryClientProvider client={queryClient}>
      <MemoryRouter>
        <DoctorProfilePage />
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

const SAMPLE_PROFILE: DoctorSelfProfileResponse = {
  doctor_id: 2,
  user_id: 47,
  first_name: "Dr. Emerin",
  last_name: "John",
  full_name: "Dr. Emerin John",
  email: "justinglory350@gmail.com",
  professional_registration_no: "TEST-TRINITY-2026-0001",
  profile_summary: "Senior interventional cardiologist focusing on complex coronary care.",
  account_status: "Active",
  doctor_status: "Active",
  hospital_doctor_status: "Active",
  is_online_enabled: false,
  hospital_id: 7,
  hospital_code: "TRINITY_HOSP",
  hospital_name: "Trinity Specialty Hospital",
  joined_at: "2026-12-20T10:00:00Z",
  activated_at: "2026-12-20T12:00:00Z",
  departments: [
    {
      department_id: 23,
      department_name: "Cardiology",
      is_active: true,
    },
  ],
  specializations: [
    {
      specialization_id: 1,
      specialization_name: "Interventional Cardiology",
      source_type: "Global",
      is_active: true,
    },
  ],
};

describe("DoctorProfilePage", () => {
  beforeEach(() => {
    tenantMock.selectedHospitalId = 7;
    apiMocks.getDoctorProfile.mockReset();
    apiMocks.updateDoctorProfile.mockReset();
  });

  it("renders loading skeleton while profile query is pending", () => {
    apiMocks.getDoctorProfile.mockReturnValue(new Promise(() => {}));

    renderProfilePage();

    expect(screen.getByRole("status", { name: /Loading doctor profile/i })).toBeInTheDocument();
  });

  it("renders all authenticated doctor profile fields from the API response", async () => {
    apiMocks.getDoctorProfile.mockResolvedValue(SAMPLE_PROFILE);

    renderProfilePage();

    expect(
      await screen.findByRole("heading", { name: "Dr. Emerin John" }),
    ).toBeInTheDocument();
    expect(screen.getByText("justinglory350@gmail.com")).toBeInTheDocument();
    expect(screen.getByText("TEST-TRINITY-2026-0001")).toBeInTheDocument();
    expect(screen.getAllByText(/Trinity Specialty Hospital/).length).toBeGreaterThan(0);
    expect(screen.getByText("Cardiology")).toBeInTheDocument();
    expect(screen.getByText("Interventional Cardiology")).toBeInTheDocument();
    expect(screen.getByText("Telehealth Disabled")).toBeInTheDocument();
    expect(screen.getByText("Unavailable")).toBeInTheDocument();
    expect(screen.getByText("Account: Active")).toBeInTheDocument();
    expect(screen.getByText(/Senior interventional cardiologist/i)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Edit Profile" })).toBeInTheDocument();
    expect(screen.queryByText(/Module Boundary Active/i)).not.toBeInTheDocument();
  });

  it("allows editing clinical summary only, validates max length, and refreshes profile on save", async () => {
    const updatedProfile: DoctorSelfProfileResponse = {
      ...SAMPLE_PROFILE,
      profile_summary: "Updated specialist in complex PCI and heart failure management.",
    };
    apiMocks.getDoctorProfile
      .mockResolvedValueOnce(SAMPLE_PROFILE)
      .mockResolvedValueOnce(updatedProfile);

    let resolveUpdate!: (value: DoctorSelfProfileResponse) => void;
    apiMocks.updateDoctorProfile.mockImplementation(
      () =>
        new Promise((resolve) => {
          resolveUpdate = resolve;
        }),
    );

    renderProfilePage();

    fireEvent.click(await screen.findByRole("button", { name: "Edit Profile" }));

    const bioInput = screen.getByLabelText("Clinical Summary");
    expect(bioInput).toHaveValue(SAMPLE_PROFILE.profile_summary);
    // All other fields remain read-only (only the clinical summary textarea exists in edit mode)
    expect(screen.queryByDisplayValue("justinglory350@gmail.com")).not.toBeInTheDocument();
    expect(screen.queryByDisplayValue("TEST-TRINITY-2026-0001")).not.toBeInTheDocument();
    expect(screen.queryByDisplayValue("Trinity Specialty Hospital")).not.toBeInTheDocument();

    // Validation blocks >1000 characters
    fireEvent.change(bioInput, { target: { value: "A".repeat(1001) } });
    fireEvent.click(screen.getByRole("button", { name: "Save Changes" }));
    expect(await screen.findByRole("alert")).toHaveTextContent(
      "Clinical summary must be 1000 characters or fewer.",
    );
    expect(apiMocks.updateDoctorProfile).not.toHaveBeenCalled();

    // Submit valid summary -> shows saving state, refreshes profile, and displays success notice
    fireEvent.change(bioInput, {
      target: { value: "  Updated specialist in complex PCI and heart failure management.  " },
    });
    fireEvent.click(screen.getByRole("button", { name: "Save Changes" }));

    await waitFor(() => {
      expect(apiMocks.updateDoctorProfile).toHaveBeenCalledWith({
        profile_summary: "Updated specialist in complex PCI and heart failure management.",
      });
    });
    expect(screen.getByRole("button", { name: "Saving..." })).toBeDisabled();

    resolveUpdate(updatedProfile);

    expect(
      await screen.findByText("Your clinical summary has been updated."),
    ).toBeInTheDocument();
    expect(
      screen.getByText("Updated specialist in complex PCI and heart failure management."),
    ).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Edit Profile" })).toBeInTheDocument();
    await waitFor(() => {
      expect(apiMocks.getDoctorProfile).toHaveBeenCalledTimes(2);
    });
  });

  it("cancels edit mode without saving and preserves read-only display", async () => {
    apiMocks.getDoctorProfile.mockResolvedValue(SAMPLE_PROFILE);

    renderProfilePage();

    fireEvent.click(await screen.findByRole("button", { name: "Edit Profile" }));
    const bioInput = screen.getByLabelText("Clinical Summary");
    fireEvent.change(bioInput, { target: { value: "Temporary unsaved edit" } });
    fireEvent.click(screen.getByRole("button", { name: "Cancel" }));

    expect(screen.queryByLabelText("Clinical Summary")).not.toBeInTheDocument();
    expect(screen.getByText(SAMPLE_PROFILE.profile_summary ?? "")).toBeInTheDocument();
    expect(apiMocks.updateDoctorProfile).not.toHaveBeenCalled();
  });

  it("keeps edit mode open and displays error message when save fails", async () => {
    apiMocks.getDoctorProfile.mockResolvedValue(SAMPLE_PROFILE);
    apiMocks.updateDoctorProfile.mockRejectedValueOnce(new Error("Hospital authorization expired."));

    renderProfilePage();

    fireEvent.click(await screen.findByRole("button", { name: "Edit Profile" }));
    const bioInput = screen.getByLabelText("Clinical Summary");
    fireEvent.change(bioInput, { target: { value: "Draft bio to preserve" } });
    fireEvent.click(screen.getByRole("button", { name: "Save Changes" }));

    expect(await screen.findByRole("alert")).toHaveTextContent("Hospital authorization expired.");
    expect(screen.getByLabelText("Clinical Summary")).toHaveValue("Draft bio to preserve");
  });

  it("clears clinical summary to null when blank text is saved", async () => {
    const clearedProfile: DoctorSelfProfileResponse = {
      ...SAMPLE_PROFILE,
      profile_summary: null,
    };
    apiMocks.getDoctorProfile
      .mockResolvedValueOnce(SAMPLE_PROFILE)
      .mockResolvedValueOnce(clearedProfile);
    apiMocks.updateDoctorProfile.mockResolvedValue(clearedProfile);

    renderProfilePage();

    fireEvent.click(await screen.findByRole("button", { name: "Edit Profile" }));
    fireEvent.change(screen.getByLabelText("Clinical Summary"), { target: { value: "   " } });
    fireEvent.click(screen.getByRole("button", { name: "Save Changes" }));

    await waitFor(() => {
      expect(apiMocks.updateDoctorProfile).toHaveBeenCalledWith({
        profile_summary: null,
      });
    });
    expect(await screen.findByText("No clinical summary added yet.")).toBeInTheDocument();
  });

  it("renders empty states when departments and specializations are unassigned", async () => {
    apiMocks.getDoctorProfile.mockResolvedValue({
      ...SAMPLE_PROFILE,
      is_online_enabled: true,
      departments: [],
      specializations: [],
    });

    renderProfilePage();

    expect(await screen.findByText("Telehealth Available")).toBeInTheDocument();
    expect(screen.getByText("Available")).toBeInTheDocument();
    expect(screen.getByText("No departments assigned")).toBeInTheDocument();
    expect(screen.getByText("No specializations assigned")).toBeInTheDocument();
  });

  it("renders error state and retries fetching when Retry is clicked", async () => {
    apiMocks.getDoctorProfile
      .mockRejectedValueOnce(new Error("Access denied for current hospital."))
      .mockResolvedValueOnce(SAMPLE_PROFILE);

    renderProfilePage();

    expect(await screen.findByRole("alert")).toHaveTextContent(
      "Access denied for current hospital.",
    );

    fireEvent.click(screen.getByRole("button", { name: /Retry/i }));

    await waitFor(() => {
      expect(screen.getByRole("heading", { name: "Dr. Emerin John" })).toBeInTheDocument();
    });
    expect(apiMocks.getDoctorProfile).toHaveBeenCalledTimes(2);
  });

  it("renders an empty hospital prompt when no active hospital is selected", () => {
    tenantMock.selectedHospitalId = null;

    renderProfilePage();

    expect(screen.getByText("No active hospital selected")).toBeInTheDocument();
    expect(apiMocks.getDoctorProfile).not.toHaveBeenCalled();
  });

  it("supports qualifications, experience, languages spoken, and protected credential notice", async () => {
    apiMocks.getDoctorProfile.mockResolvedValue(SAMPLE_PROFILE);

    renderProfilePage();

    expect(await screen.findByText("Verified: Active")).toBeInTheDocument();
    expect(screen.getByText(/Protected Onboarding & Credential Documents/i)).toBeInTheDocument();

    fireEvent.change(screen.getByLabelText("Professional Qualifications"), {
      target: { value: "MBBS, DM Cardiology" },
    });
    fireEvent.change(screen.getByLabelText("Years of Experience"), {
      target: { value: "14 years" },
    });
    fireEvent.change(screen.getByLabelText("Languages Spoken"), {
      target: { value: "English, Malayalam" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Save Practice Details" }));

    expect(screen.getByLabelText("Professional Qualifications")).toHaveValue("MBBS, DM Cardiology");
    expect(screen.getByLabelText("Years of Experience")).toHaveValue("14 years");
    expect(screen.getByLabelText("Languages Spoken")).toHaveValue("English, Malayalam");
  });
});
