import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { DoctorSettingsPage } from "./DoctorSettingsPage";

const apiMocks = vi.hoisted(() => ({
  getCurrentPrincipal: vi.fn(),
  getDoctorMfaStatus: vi.fn(),
  getDoctorProfile: vi.fn(),
  regenerateDoctorMfaRecoveryCodes: vi.fn(),
  listDoctorCredentialDocuments: vi.fn(),
  uploadDoctorCredentialDocument: vi.fn(),
  downloadDoctorCredentialDocument: vi.fn(),
  deleteDoctorCredentialDocument: vi.fn(),
}));

vi.mock("@mediconnect/ui", async () => {
  const actual = await vi.importActual<typeof import("@mediconnect/ui")>("@mediconnect/ui");
  return {
    ...actual,
    useTenantContext: () => ({
      selectedHospitalId: 7,
      selectedHospital: null,
      hospitals: [],
      setSelectedHospitalId: vi.fn(),
    }),
  };
});

vi.mock("../../auth/useDoctorAuth", () => ({
  useDoctorAuth: () => ({
    signOut: vi.fn().mockResolvedValue(undefined),
  }),
}));

vi.mock("../../lib/api", () => ({
  doctorApiClient: apiMocks,
}));

function renderSettingsPage() {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={qc}>
      <MemoryRouter>
        <DoctorSettingsPage />
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

describe("DoctorSettingsPage", () => {
  beforeEach(() => {
    apiMocks.getCurrentPrincipal.mockResolvedValue({
      user_id: 11,
      subject_id: "doc-sub-11",
      identity_provider: "EntraID",
      auth_method: "local_password",
      mfa_verified: true,
      mfa_required: true,
      roles: ["Doctor"],
      hospital_memberships: [{ hospital_id: 7, hospital_name: "Trinity Specialty Hospital" }],
    });
    apiMocks.getDoctorMfaStatus.mockResolvedValue({
      mfa_state: "VERIFIED",
      mfa_verified: true,
      totp_enrolled: true,
      recovery_codes_remaining: 8,
    });
    apiMocks.getDoctorProfile.mockResolvedValue({
      doctor_id: 101,
      user_id: 11,
      first_name: "Emerin",
      last_name: "John",
      full_name: "Dr. Emerin John",
      email: "emerin@trinity.org",
      professional_registration_no: "MED-REG-7788",
      profile_summary: null,
      account_status: "Active",
      doctor_status: "Active",
      hospital_doctor_status: "Active",
      is_online_enabled: true,
      hospital_id: 7,
      hospital_code: "TRINITY",
      hospital_name: "Trinity Specialty Hospital",
      departments: [{ department_id: 1, department_name: "Cardiology", is_primary: true }],
      specializations: [
        { specialization_id: 1, specialization_name: "Interventional Cardiology" },
      ],
    });
    apiMocks.regenerateDoctorMfaRecoveryCodes.mockResolvedValue({
      recovery_codes: ["CODE-1111", "CODE-2222"],
    });
    apiMocks.listDoctorCredentialDocuments.mockResolvedValue({
      items: [
        {
          credential_document_id: 50,
          doctor_id: 101,
          hospital_id: 7,
          document_category: "MedicalRegistration",
          title: "State License",
          original_file_name: "license.pdf",
          content_type: "application/pdf",
          verification_status: "Verified",
          uploaded_at: "2026-12-29T10:00:00Z",
          reviewed_at: "2026-12-29T11:00:00Z",
          reviewer_notes: null,
        },
      ],
      total: 1,
    });
  });

  it("renders general affiliations, security/MFA, protected credentials, and support tabs", async () => {
    renderSettingsPage();

    await waitFor(() => {
      expect(screen.getByText("Trinity Specialty Hospital")).toBeInTheDocument();
    });

    fireEvent.click(screen.getByRole("tab", { name: "Security & MFA" }));
    expect(await screen.findByText("Enrolled")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Regenerate Recovery Codes" }));
    expect(await screen.findByText(/CODE-1111/)).toBeInTheDocument();

    fireEvent.click(screen.getByRole("tab", { name: "Qualifications & Credentials" }));
    expect(await screen.findByText("MED-REG-7788")).toBeInTheDocument();
    expect(screen.getByText("Credential Protected")).toBeInTheDocument();

    fireEvent.click(screen.getByRole("tab", { name: "Help & Support" }));
    expect(screen.getByText("MediConnect Clinical Helpdesk")).toBeInTheDocument();
    expect(screen.getByText(/support@mediconnect.health/i)).toBeInTheDocument();
  });
});
