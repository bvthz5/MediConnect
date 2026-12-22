import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { ApiRequestError } from "@mediconnect/api-client";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";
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
      display_name: "Platform SuperAdmin",
      account_status: "Active",
      mfa_verified: true,
    },
  }),
}));

const mocks = vi.hoisted(() => ({
  listPlatformHospitals: vi.fn().mockResolvedValue({
    items: [
      {
        hospital_id: 2,
        hospital_code: "MC_MERCY",
        hospital_name: "Mercy Medical Center",
        registration_number: "REG-2",
        hospital_status: "Active",
        created_at: "2026-12-20T00:00:00Z",
        updated_at: "2026-12-20T00:00:00Z",
        active_admin_count: 0,
        department_count: 1,
        doctor_count: 0,
      },
    ],
    total: 1,
    page: 1,
    page_size: 100,
    total_pages: 1,
  }),
  listPlatformUsers: vi.fn().mockResolvedValue({
    items: [],
    total: 0,
    page: 1,
    page_size: 15,
    total_pages: 1,
  }),
  listPlatformHospitalAdmins: vi.fn(),
  getPlatformUserDetail: vi.fn(),
  getPlatformUserEntraStatus: vi.fn(),
  resendPlatformHospitalAdminInvitation: vi.fn(),
  resendPlatformHospitalAdminBrandedEmail: vi.fn(),
  checkPlatformHospitalAdminRedemption: vi.fn(),
  getPlatformEmailProviderStatus: vi.fn(),
  previewPlatformEmailTemplate: vi.fn(),
  sendPlatformTestEmail: vi.fn(),
}));

vi.mock("../../lib/api", () => ({
  adminApiClient: mocks,
}));

function renderPage(initialEntry = "/platform/people?tab=admins") {
  const qc = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  });
  return render(
    <QueryClientProvider client={qc}>
      <ToastProvider>
        <MemoryRouter initialEntries={[initialEntry]}>
          <PlatformPeopleAccessPage />
        </MemoryRouter>
      </ToastProvider>
    </QueryClientProvider>,
  );
}

describe("People & Access Entra B2B Diagnostics and Branded Email Templates", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("displays exact Entra tenant-block message, hides Resend Branded Email when no Graph ID exists, and calls Resubmit to Entra", async () => {
    const blockedItem = {
      membership_id: 5,
      invitation_id: 5,
      hospital_id: 2,
      hospital_code: "MC_MERCY",
      hospital_name: "Mercy Medical Center",
      role_name: "HospitalAdmin",
      user_id: 14,
      email: "trexdinotube@gmail.com",
      display_name: "Tiss",
      account_status: "Pending",
      invitation_status: "Failed",
      invitation_record_status: "Failed",
      membership_status: "Inactive",
      entra_identity_status: "PendingVerification",
      lifecycle_stage: "Delivery Failed",
      delivery_status: "delivery_failed",
      delivery_detail:
        "Microsoft Graph rejected the invitation (Forbidden): Invitations are blocked for this directory due to suspicious activity.",
      entra_invitation_status: "SubmissionFailed",
      email_delivery_state: "NotSent",
      redemption_status: "NotApplicable",
      graph_invitation_id: null,
      graph_request_id: "req-403-live",
      graph_correlation_id: "corr-403-live",
      graph_error_code: "Forbidden",
      tenant_invitations_blocked: true,
      can_resubmit_entra: true,
      can_resend_branded_email: false,
      identity_linked: false,
      is_active: false,
      created_at: "2026-12-22T12:35:36Z",
    };

    mocks.listPlatformHospitalAdmins.mockResolvedValue({
      items: [blockedItem],
      total: 1,
      page: 1,
      page_size: 15,
      total_pages: 1,
    });
    mocks.getPlatformUserDetail.mockResolvedValue({
      user_id: 14,
      email: "trexdinotube@gmail.com",
      display_name: "Tiss",
      identity_provider: "EntraID",
      external_subject_id: "pending-invite:5",
      account_status: "Pending",
      identity_linked: false,
      is_active: false,
      roles: ["HospitalAdmin"],
      hospital_count: 1,
      created_at: "2026-12-22T12:35:36Z",
      memberships: [blockedItem],
      all_memberships: [],
      audit_history: [],
    });
    mocks.resendPlatformHospitalAdminInvitation.mockRejectedValue(
      new ApiRequestError({
        message:
          "Microsoft Entra has temporarily blocked guest invitations for this directory. Your invitation has not been submitted. Contact your Entra administrator or Microsoft Support.",
        statusCode: 502,
        errorCode: "tenant_invitations_blocked",
        correlationId: "corr-502-api",
        graphErrorCode: "Forbidden",
        graphHttpStatus: 403,
        graphRequestId: "req-403-live",
        graphCorrelationId: "corr-403-live",
        retryable: false,
        submitted: false,
        invitationId: 5,
        graphInvitationId: null,
      }),
    );

    renderPage("/platform/people?tab=admins");

    expect(
      await screen.findByText(
        "Microsoft Entra has temporarily blocked guest invitations for this directory. Your invitation has not been submitted. Contact your Entra administrator or Microsoft Support.",
      ),
    ).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Resubmit to Entra" })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Resend Branded Email" })).not.toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Resubmit to Entra" }));
    await waitFor(() => {
      expect(mocks.resendPlatformHospitalAdminInvitation).toHaveBeenCalledTimes(1);
      expect(mocks.resendPlatformHospitalAdminInvitation).toHaveBeenCalledWith(5);
    });
    expect(
      await screen.findByText(/Invitation blocked by Microsoft Entra \(Graph HTTP 403\)/i),
    ).toBeInTheDocument();
    expect(screen.queryByText(/Invitation sent/i)).not.toBeInTheDocument();

    // Open drawer and confirm Graph diagnostic IDs appear and Resend Branded Email stays hidden
    fireEvent.click(screen.getByRole("button", { name: "Inspect" }));
    expect(await screen.findByText(/request-id: req-403-live/i)).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Resend Branded Email" })).not.toBeInTheDocument();
  });

  it("shows Resend Branded Email and Check Redemption Status when Graph invitation exists but email delivery failed", async () => {
    const emailFailedItem = {
      membership_id: 9,
      invitation_id: 9,
      hospital_id: 2,
      hospital_code: "MC_MERCY",
      hospital_name: "Mercy Medical Center",
      role_name: "HospitalAdmin",
      user_id: 20,
      email: "kiran@hospital.org",
      display_name: "Kiran Nair",
      account_status: "Pending",
      invitation_status: "PendingInvitation",
      invitation_record_status: "Pending",
      membership_status: "Inactive",
      entra_identity_status: "PendingVerification",
      lifecycle_stage: "Delivery Failed",
      delivery_status: "delivery_failed",
      entra_invitation_status: "Submitted",
      email_delivery_state: "Failed",
      redemption_status: "Pending",
      graph_invitation_id: "graph-inv-real-9",
      email_provider: "resend",
      email_delivery_detail: "Branded email provider timed out.",
      can_resubmit_entra: true,
      can_resend_branded_email: true,
      identity_linked: false,
      is_active: false,
      created_at: "2026-12-22T12:40:00Z",
    };

    mocks.listPlatformHospitalAdmins.mockResolvedValue({
      items: [emailFailedItem],
      total: 1,
      page: 1,
      page_size: 15,
      total_pages: 1,
    });
    mocks.getPlatformUserDetail.mockResolvedValue({
      user_id: 20,
      email: "kiran@hospital.org",
      display_name: "Kiran Nair",
      identity_provider: "EntraID",
      external_subject_id: "pending-invite:9",
      account_status: "Pending",
      identity_linked: false,
      is_active: false,
      roles: ["HospitalAdmin"],
      hospital_count: 1,
      created_at: "2026-12-22T12:40:00Z",
      memberships: [emailFailedItem],
      all_memberships: [],
      audit_history: [],
    });
    mocks.resendPlatformHospitalAdminBrandedEmail.mockResolvedValue({
      membership: { ...emailFailedItem, email_delivery_state: "Sent" },
      email_sent: true,
      email_provider: "resend",
      email_delivery_state: "Sent",
      provider_message_id: "msg-retry-1",
      detail: "Branded HTML invitation email submitted via resend.",
    });
    mocks.checkPlatformHospitalAdminRedemption.mockResolvedValue({
      membership: emailFailedItem,
      directory_status: "exists",
      redemption_status: "Pending",
      detail: "Guest account exists in Entra and awaits redemption.",
    });

    renderPage("/platform/people?tab=admins");

    expect(await screen.findByText("Kiran Nair")).toBeInTheDocument();
    const resendEmailBtn = screen.getByRole("button", { name: "Resend Branded Email" });
    fireEvent.click(resendEmailBtn);
    await waitFor(() => {
      expect(mocks.resendPlatformHospitalAdminBrandedEmail).toHaveBeenCalledWith(9);
    });
    expect(mocks.resendPlatformHospitalAdminInvitation).not.toHaveBeenCalled();

    // Inspect drawer: shows "Invitation created — email delivery failed" and Check Redemption Status
    fireEvent.click(screen.getByRole("button", { name: "Inspect" }));
    expect(
      await screen.findAllByText("Invitation created — email delivery failed"),
    ).not.toHaveLength(0);
    fireEvent.click(screen.getByRole("button", { name: "Check Redemption Status" }));
    await waitFor(() => {
      expect(mocks.checkPlatformHospitalAdminRedemption).toHaveBeenCalledWith(9);
    });
  });

  it("renders SuperAdmin Email Templates & Delivery preview with HTML/Plain Text toggle, provider not configured status, and confirmed test send", async () => {
    mocks.getPlatformEmailProviderStatus.mockResolvedValue({
      provider: "none",
      configured: false,
      branded_html_enabled: true,
      sender_name: "MediConnect",
      sender_address: null,
      connection_status: "not_configured",
      detail: "No transactional email provider configured.",
      available_templates: [
        {
          template_key: "hospital_admin_invitation",
          label: "Hospital Administrator Invitation",
          eyebrow: "Hospital Governance Invitation",
        },
        {
          template_key: "doctor_invitation",
          label: "Doctor Invitation",
          eyebrow: "Clinician Onboarding",
        },
      ],
    });
    mocks.previewPlatformEmailTemplate.mockResolvedValue({
      template_key: "hospital_admin_invitation",
      subject: "MediConnect Invitation: HospitalAdmin at Apollo Medical Centre",
      html_body: "<html><body><h1>MediConnect Sample Preview</h1></body></html>",
      plain_body: "MediConnect Sample Plain Text Body",
      is_sample_preview: true,
      rendering_status: "rendered",
    });
    mocks.sendPlatformTestEmail.mockResolvedValue({
      template_key: "hospital_admin_invitation",
      provider: "none",
      provider_configured: false,
      sender_address: null,
      connection_status: "not_configured",
      rendering_status: "rendered",
      submission_status: "not_configured",
      provider_message_id: null,
      detail: "Branded email provider is not configured.",
    });

    renderPage("/platform/people?tab=templates");

    expect(await screen.findByText("Provider Not Configured")).toBeInTheDocument();
    expect(
      await screen.findByText("MediConnect Invitation: HospitalAdmin at Apollo Medical Centre"),
    ).toBeInTheDocument();
    expect(screen.getByTitle("MediConnect email HTML preview")).toBeInTheDocument();

    // Switch to Plain Text view
    fireEvent.click(screen.getByRole("button", { name: "Plain Text" }));
    expect(await screen.findByText("MediConnect Sample Plain Text Body")).toBeInTheDocument();

    // Test email button stays disabled until recipient AND confirmation checkbox are set
    const sendBtn = screen.getByRole("button", { name: "Send Sample Test Email" });
    expect(sendBtn).toBeDisabled();
    fireEvent.change(screen.getByLabelText("Recipient Email Address"), {
      target: { value: "reviewer@hospital.org" },
    });
    expect(sendBtn).toBeDisabled();
    fireEvent.click(screen.getByRole("checkbox"));
    expect(sendBtn).not.toBeDisabled();

    fireEvent.click(sendBtn);
    await waitFor(() => {
      expect(mocks.sendPlatformTestEmail).toHaveBeenCalledWith({
        template_key: "hospital_admin_invitation",
        recipient_email: "reviewer@hospital.org",
        confirm_send: true,
      });
    });
    expect(await screen.findByText("Last Test Email Result")).toBeInTheDocument();
  });
});
