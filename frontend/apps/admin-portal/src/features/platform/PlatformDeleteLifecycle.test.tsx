import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { PlatformHospitalsPage } from "./PlatformHospitalsPage";
import { PlatformPeopleAccessPage } from "./PlatformPeopleAccessPage";
import { ToastProvider } from "./components/ToastProvider";

vi.mock("../../auth/useAdminAuth", () => ({
  useAdminAuth: () => ({
    principal: {
      user_id: 1,
      subject_id: "sup-001",
      identity_provider: "EntraID",
      roles: ["SuperAdmin"],
      email: "super@mediconnect.local",
      display_name: "MediConnect Admin",
      account_status: "Active",
      mfa_verified: true,
    },
  }),
}));

const mocks = vi.hoisted(() => ({
  listPlatformHospitals: vi.fn(),
  getPlatformHospitalDetail: vi.fn(),
  deletePlatformHospital: vi.fn(),
  listPlatformNameChangeRequests: vi.fn().mockResolvedValue({ items: [], total: 0 }),
  listPlatformUsers: vi.fn(),
  listPlatformHospitalAdmins: vi.fn().mockResolvedValue({ items: [], total: 0, page: 1, page_size: 15, total_pages: 1 }),
  getPlatformUserDetail: vi.fn(),
  getPlatformUserEntraStatus: vi.fn(),
  deletePendingPlatformHospitalAdminInvitation: vi.fn(),
  deletePendingPlatformUserAccount: vi.fn(),
  deprovisionPlatformUser: vi.fn(),
  resendPlatformHospitalAdminInvitation: vi.fn(),
}));

vi.mock("../../lib/api", () => ({
  adminApiClient: mocks,
}));

function renderWithProviders(ui: React.ReactElement) {
  const qc = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  });
  return render(
    <QueryClientProvider client={qc}>
      <MemoryRouter>
        <ToastProvider>{ui}</ToastProvider>
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

describe("PlatformHospitalsPage & PlatformPeopleAccessPage visible delete actions", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("shows visible Delete action on Hospitals page, blocks when dependencies exist, and deletes unused hospital with reason", async () => {
    mocks.listPlatformHospitals.mockResolvedValue({
      items: [
        {
          hospital_id: 1,
          hospital_code: "MC_USED",
          hospital_name: "Used Hospital",
          registration_number: "REG-1",
          hospital_status: "Active",
          created_at: "2026-12-01T00:00:00Z",
          updated_at: "2026-12-01T00:00:00Z",
          active_admin_count: 1,
          department_count: 2,
          doctor_count: 3,
        },
        {
          hospital_id: 2,
          hospital_code: "MC_UNUSED",
          hospital_name: "Unused Hospital",
          registration_number: "REG-2",
          hospital_status: "Inactive",
          created_at: "2026-12-01T00:00:00Z",
          updated_at: "2026-12-01T00:00:00Z",
          active_admin_count: 0,
          department_count: 0,
          doctor_count: 0,
        },
      ],
      total: 2,
      page: 1,
      page_size: 12,
      total_pages: 1,
    });

    mocks.getPlatformHospitalDetail.mockImplementation(async (id: number) => ({
      hospital_id: id,
      hospital_code: id === 1 ? "MC_USED" : "MC_UNUSED",
      hospital_name: id === 1 ? "Used Hospital" : "Unused Hospital",
      registration_number: `REG-${id}`,
      hospital_status: id === 1 ? "Active" : "Inactive",
      created_at: "2026-12-01T00:00:00Z",
      updated_at: "2026-12-01T00:00:00Z",
      active_admin_count: id === 1 ? 1 : 0,
      department_count: id === 1 ? 2 : 0,
      specialization_count: 0,
      doctor_count: id === 1 ? 3 : 0,
      configuration_summary: {},
      administrators: [],
      departments: [],
      doctors: [],
      specializations: [],
      audit_history: [],
      dependencies:
        id === 1
          ? {
              can_delete: false,
              departments: 2,
              doctors: 3,
              memberships: 1,
              patients: 4,
              appointments: 5,
              pending_invitations: 1,
              audit_events: 10,
              reason: "Hospital has dependent records.",
            }
          : {
              can_delete: true,
              departments: 0,
              doctors: 0,
              memberships: 0,
              patients: 0,
              appointments: 0,
              pending_invitations: 0,
              audit_events: 0,
              reason: null,
            },
    }));
    mocks.deletePlatformHospital.mockResolvedValue(undefined);

    renderWithProviders(<PlatformHospitalsPage />);

    const deleteButtons = await screen.findAllByRole("button", { name: "Delete" });
    expect(deleteButtons).toHaveLength(2);

    // 1. Clicking Delete on Used Hospital disables hard deletion and explains why
    fireEvent.click(deleteButtons[0]!);
    const blockedDialog = await screen.findByRole("dialog");
    expect(await within(blockedDialog).findByText("Hard deletion disabled")).toBeInTheDocument();
    expect(
      within(blockedDialog).getByRole("button", { name: "Confirm Delete Hospital" }),
    ).toBeDisabled();
    fireEvent.click(within(blockedDialog).getByRole("button", { name: "Cancel" }));

    // 2. Clicking Delete on Unused Hospital allows deletion with required reason and refreshes list
    fireEvent.click(deleteButtons[1]!);
    const deleteDialog = await screen.findByRole("dialog");
    const reasonInput = await within(deleteDialog).findByLabelText(/Deletion Reason/i);
    fireEvent.change(reasonInput, { target: { value: "Duplicate test hospital" } });
    fireEvent.click(within(deleteDialog).getByRole("button", { name: "Confirm Delete Hospital" }));

    await waitFor(() => {
      expect(mocks.deletePlatformHospital).toHaveBeenCalledWith(2, "Duplicate test hospital");
    });
    expect(mocks.listPlatformHospitals).toHaveBeenCalledTimes(2);
  });

  it("shows lifecycle actions by user state and protects SuperAdmin on People & Access page", async () => {
    mocks.listPlatformUsers.mockResolvedValue({
      items: [
        {
          user_id: 2,
          email: "other.super@mediconnect.local",
          display_name: "Protected SuperAdmin",
          identity_provider: "EntraID",
          external_subject_id: "oid-sup-2",
          account_status: "Active",
          identity_linked: true,
          is_active: true,
          roles: ["SuperAdmin"],
          hospital_count: 0,
          created_at: "2026-12-01T00:00:00Z",
        },
        {
          user_id: 3,
          email: "binil@example.com",
          display_name: "Binil Vincent",
          identity_provider: "EntraID",
          external_subject_id: "oid-binil-1",
          account_status: "Active",
          identity_linked: true,
          is_active: true,
          roles: ["HospitalAdmin"],
          hospital_count: 1,
          primary_membership_id: 10,
          created_at: "2026-12-01T00:00:00Z",
        },
        {
          user_id: 4,
          email: "tiss@example.com",
          display_name: "Tiss",
          identity_provider: "EntraID",
          external_subject_id: "pending-invite:abc",
          account_status: "Pending",
          identity_linked: false,
          is_active: false,
          roles: ["HospitalAdmin"],
          hospital_count: 1,
          primary_membership_id: 2,
          created_at: "2026-12-01T00:00:00Z",
        },
      ],
      total: 3,
      page: 1,
      page_size: 15,
      total_pages: 1,
    });
    mocks.deletePendingPlatformHospitalAdminInvitation.mockResolvedValue({
      deleted: true,
      membership_id: 2,
      hospital_id: 2,
      user_id: 4,
      user_deleted: true,
      invitations_deleted: 1,
      entra_cleanup_status: "not_linked",
    });

    renderWithProviders(<PlatformPeopleAccessPage />);

    const superRow = (await screen.findByText("Protected SuperAdmin")).closest("tr")!;
    expect(within(superRow).queryByRole("button", { name: "Deprovision" })).not.toBeInTheDocument();
    expect(within(superRow).queryByRole("button", { name: "Suspend" })).not.toBeInTheDocument();
    expect(
      within(superRow).queryByRole("button", { name: "Delete User" }),
    ).not.toBeInTheDocument();

    const acceptedRow = screen.getByText("Binil Vincent").closest("tr")!;
    expect(within(acceptedRow).getByRole("button", { name: "Suspend" })).toBeInTheDocument();
    expect(within(acceptedRow).getByRole("button", { name: "Deprovision" })).toBeInTheDocument();

    const pendingRow = screen.getByText("Tiss").closest("tr")!;
    expect(within(pendingRow).getByRole("button", { name: "Resend" })).toBeInTheDocument();
    fireEvent.click(within(pendingRow).getByRole("button", { name: "Delete User" }));

    const dialog = await screen.findByRole("dialog", {
      name: /Delete Pending User — Tiss/i,
    });
    fireEvent.change(within(dialog).getByLabelText(/Audit Reason/i), {
      target: { value: "Cancelled onboarding" },
    });
    fireEvent.click(within(dialog).getByRole("button", { name: "Delete Pending Invitation" }));

    await waitFor(() => {
      expect(mocks.deletePendingPlatformHospitalAdminInvitation).toHaveBeenCalledWith(2, {
        confirm: true,
        reason: "Cancelled onboarding",
        delete_from_entra: false,
      });
    });
  });

  it("shows Delete User (and hides Resend) for orphaned pending Doctor with 0 memberships and no invitation", async () => {
    mocks.listPlatformUsers.mockResolvedValue({
      items: [
        {
          user_id: 5,
          email: "arun.menon@example.com",
          display_name: "Dr. Arun Menon",
          identity_provider: "EntraID",
          external_subject_id: "pending-invite:orphan-doc",
          account_status: "Pending",
          identity_linked: false,
          is_active: false,
          roles: ["Doctor"],
          hospital_count: 0,
          primary_membership_id: null,
          created_at: "2026-12-01T00:00:00Z",
        },
      ],
      total: 1,
      page: 1,
      page_size: 15,
      total_pages: 1,
    });
    mocks.getPlatformUserDetail.mockResolvedValue({
      user_id: 5,
      email: "arun.menon@example.com",
      display_name: "Dr. Arun Menon",
      identity_provider: "EntraID",
      external_subject_id: "pending-invite:orphan-doc",
      account_status: "Pending",
      identity_linked: false,
      is_active: false,
      roles: ["Doctor"],
      hospital_count: 0,
      primary_membership_id: null,
      created_at: "2026-12-01T00:00:00Z",
      memberships: [],
      invitations: [],
      audit_history: [],
    });
    mocks.deletePendingPlatformUserAccount.mockResolvedValue({
      deleted: true,
      user_id: 5,
      user_deleted: true,
      doctor_deleted: true,
      invitations_deleted: 0,
      memberships_deleted: 0,
      entra_cleanup_status: "not_linked",
    });

    renderWithProviders(<PlatformPeopleAccessPage />);

    const docRow = (await screen.findByText("Dr. Arun Menon")).closest("tr")!;
    expect(within(docRow).getByRole("button", { name: "Inspect" })).toBeInTheDocument();
    expect(within(docRow).getByRole("button", { name: "Delete User" })).toBeInTheDocument();
    expect(within(docRow).queryByRole("button", { name: "Resend" })).not.toBeInTheDocument();

    fireEvent.click(within(docRow).getByRole("button", { name: "Inspect" }));
    expect(await screen.findByText(/Identity linking is automatic/i)).toBeInTheDocument();
    expect(screen.getAllByRole("button", { name: "Delete User" }).length).toBeGreaterThanOrEqual(2);

    fireEvent.click(within(docRow).getByRole("button", { name: "Delete User" }));

    const dialog = await screen.findByRole("dialog", {
      name: /Delete User — Dr\. Arun Menon/i,
    });
    expect(
      within(dialog).getByText(
        /This account has not completed Entra verification and has no active hospital membership or invitation record/i,
      ),
    ).toBeInTheDocument();
    fireEvent.change(within(dialog).getByLabelText(/Audit Reason/i), {
      target: { value: "Remove orphaned pending doctor" },
    });
    fireEvent.click(within(dialog).getByRole("button", { name: "Delete User" }));

    await waitFor(() => {
      expect(mocks.deletePendingPlatformUserAccount).toHaveBeenCalledWith(5, {
        confirm: true,
        reason: "Remove orphaned pending doctor",
        delete_from_entra: false,
      });
    });
  });
});
