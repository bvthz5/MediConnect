import { TenantProvider, type TenantPrincipal } from "@mediconnect/ui";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { ToastProvider } from "../platform/components/ToastProvider";
import { PlatformNameChangeRequestsPanel } from "../platform/components/PlatformNameChangeRequestsPanel";
import { HospitalConfigurationPage } from "./HospitalConfigurationPage";

const mockApi = vi.hoisted(() => ({
  getHospitalConfiguration: vi.fn(),
  upsertHospitalConfiguration: vi.fn(),
  saveHospitalConfigurationDraft: vi.fn(),
  validateHospitalConfiguration: vi.fn(),
  activateHospitalConfiguration: vi.fn(),
  deactivateHospitalConfiguration: vi.fn(),
  listHospitalNameChangeRequests: vi.fn(),
  createHospitalNameChangeRequest: vi.fn(),
  cancelHospitalNameChangeRequest: vi.fn(),
  listPlatformNameChangeRequests: vi.fn(),
  reviewPlatformNameChangeRequest: vi.fn(),
  approvePlatformNameChangeRequest: vi.fn(),
  rejectPlatformNameChangeRequest: vi.fn(),
}));

vi.mock("../../lib/api", () => ({
  adminApiClient: mockApi,
}));

vi.mock("../../auth/useAdminAuth", () => ({
  useAdminAuth: () => ({
    principal: { subject_id: "adm-1", roles: ["HospitalAdmin"], mfa_verified: true },
  }),
}));

const PRINCIPAL: TenantPrincipal = {
  roles: ["HospitalAdmin"],
  hospital_memberships: [
    {
      hospital_id: 1,
      hospital_code: "MC_APOLLO_KTM",
      hospital_name: "Apollo Medical Centre, Kottayam",
      hospital_status: "Active",
      role: "HospitalAdmin",
      is_active: true,
    },
  ],
};

describe("Hospital Configuration Auto-Population & Name Governance", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("auto-populates hospital identity & partial values, locks name, saves draft, and submits name change", async () => {
    mockApi.getHospitalConfiguration.mockResolvedValue({
      is_configured: false,
      is_active: false,
      is_complete: false,
      completion_percentage: 20,
      missing_required_fields: ["hospital.contact.email", "hospital.contact.phone"],
      hospital_identity: {
        hospital_id: 1,
        hospital_code: "MC_APOLLO_KTM",
        hospital_name: "Apollo Medical Centre, Kottayam",
        registration_number: "HOSP-2026-001",
        hospital_status: "Active",
      },
      profile: {
        name: "Apollo Medical Centre, Kottayam",
        registration_number: "HOSP-2026-001",
      },
      contact: { email: "info@apollo.org", phone: null },
      address: null,
      last_updated_at: "2026-12-20T14:06:29Z",
    });
    mockApi.listHospitalNameChangeRequests.mockResolvedValue({ items: [], total: 0 });
    mockApi.saveHospitalConfigurationDraft.mockResolvedValue({
      is_configured: true,
      is_active: false,
      is_complete: false,
      completion_percentage: 40,
      missing_required_fields: ["hospital.contact.phone"],
      hospital_identity: {
        hospital_id: 1,
        hospital_code: "MC_APOLLO_KTM",
        hospital_name: "Apollo Medical Centre, Kottayam",
        registration_number: "HOSP-2026-001",
        hospital_status: "Active",
      },
      profile: {
        name: "Apollo Medical Centre, Kottayam",
        registration_number: "HOSP-2026-001",
      },
      contact: { email: "info@apollo.org", phone: "+91 481 256 0000" },
      address: null,
      last_updated_at: "2026-12-21T13:30:00Z",
    });
    mockApi.createHospitalNameChangeRequest.mockResolvedValue({
      request_id: 55,
      hospital_id: 1,
      hospital_code: "MC_APOLLO_KTM",
      requested_by_user_id: 12,
      requested_by_name: "Binil Vincent",
      requested_by_email: "binil@example.com",
      current_hospital_name: "Apollo Medical Centre, Kottayam",
      proposed_hospital_name: "Apollo Specialty Hospital, Kottayam",
      reason: "Official state license upgrade to Specialty status.",
      supporting_document_ref: null,
      request_status: "Pending",
      reviewed_by_user_id: null,
      reviewed_by_name: null,
      decision_reason: null,
      reviewed_at: null,
      created_at: "2026-12-21T13:35:00Z",
      updated_at: "2026-12-21T13:35:00Z",
    });

    const qc = new QueryClient({
      defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
    });

    render(
      <QueryClientProvider client={qc}>
        <TenantProvider principal={PRINCIPAL} allowedRoles={["HospitalAdmin"]}>
          <ToastProvider>
            <HospitalConfigurationPage />
          </ToastProvider>
        </TenantProvider>
      </QueryClientProvider>,
    );

    const nameInput = (await screen.findByLabelText(/^Hospital Name \*/i)) as HTMLInputElement;
    await waitFor(() => expect(nameInput.value).toBe("Apollo Medical Centre, Kottayam"));
    expect(nameInput).toHaveAttribute("readonly");
    expect(screen.getByDisplayValue("HOSP-2026-001")).toHaveAttribute("readonly");
    expect(screen.getByDisplayValue("info@apollo.org")).toBeInTheDocument();

    // Save Draft
    fireEvent.click(screen.getByRole("button", { name: "Save Draft" }));
    await waitFor(() => expect(mockApi.saveHospitalConfigurationDraft).toHaveBeenCalledTimes(1));

    // Open Request Name Change form
    const reqBtns = screen.getAllByRole("button", { name: "Request Name Change" });
    fireEvent.click(reqBtns[0]!);

    fireEvent.change(screen.getByLabelText(/Proposed Hospital Name/i), {
      target: { value: "Apollo Specialty Hospital, Kottayam" },
    });
    fireEvent.change(screen.getByLabelText(/Reason for Name Change/i), {
      target: { value: "Official state license upgrade to Specialty status." },
    });
    fireEvent.click(screen.getByRole("button", { name: "Submit for SuperAdmin Approval" }));

    await waitFor(() =>
      expect(mockApi.createHospitalNameChangeRequest).toHaveBeenCalledWith({
        proposed_hospital_name: "Apollo Specialty Hospital, Kottayam",
        reason: "Official state license upgrade to Specialty status.",
        supporting_document_ref: null,
        save_as_draft: false,
      }),
    );
  });

  it("allows SuperAdmin to approve a pending name change request with mandatory reason", async () => {
    mockApi.listPlatformNameChangeRequests.mockResolvedValue({
      items: [
        {
          request_id: 55,
          hospital_id: 1,
          hospital_code: "MC_APOLLO_KTM",
          requested_by_user_id: 12,
          requested_by_name: "Binil Vincent",
          requested_by_email: "binil@example.com",
          current_hospital_name: "Apollo Medical Centre, Kottayam",
          proposed_hospital_name: "Apollo Specialty Hospital, Kottayam",
          reason: "Official state license upgrade.",
          supporting_document_ref: null,
          request_status: "Pending",
          reviewed_by_user_id: null,
          reviewed_by_name: null,
          decision_reason: null,
          reviewed_at: null,
          created_at: "2026-12-21T13:35:00Z",
          updated_at: "2026-12-21T13:35:00Z",
        },
      ],
      total: 1,
      page: 1,
      page_size: 20,
      total_pages: 1,
    });
    mockApi.approvePlatformNameChangeRequest.mockResolvedValue({
      request_id: 55,
      hospital_id: 1,
      hospital_code: "MC_APOLLO_KTM",
      requested_by_user_id: 12,
      requested_by_name: "Binil Vincent",
      requested_by_email: "binil@example.com",
      current_hospital_name: "Apollo Medical Centre, Kottayam",
      proposed_hospital_name: "Apollo Specialty Hospital, Kottayam",
      reason: "Official state license upgrade.",
      supporting_document_ref: null,
      request_status: "Approved",
      reviewed_by_user_id: 1,
      reviewed_by_name: "Platform SuperAdmin",
      decision_reason: "Verified state registration.",
      reviewed_at: "2026-12-21T13:40:00Z",
      created_at: "2026-12-21T13:35:00Z",
      updated_at: "2026-12-21T13:40:00Z",
    });

    const qc = new QueryClient({
      defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
    });

    render(
      <QueryClientProvider client={qc}>
        <ToastProvider>
          <PlatformNameChangeRequestsPanel />
        </ToastProvider>
      </QueryClientProvider>,
    );

    fireEvent.click(await screen.findByRole("button", { name: "Approve" }));
    fireEvent.change(screen.getByPlaceholderText(/Enter justification/i), {
      target: { value: "Verified state registration." },
    });
    fireEvent.click(screen.getByRole("button", { name: "Confirm Approval" }));

    await waitFor(() =>
      expect(mockApi.approvePlatformNameChangeRequest).toHaveBeenCalledWith(55, {
        decision_reason: "Verified state registration.",
      }),
    );
  });
});
