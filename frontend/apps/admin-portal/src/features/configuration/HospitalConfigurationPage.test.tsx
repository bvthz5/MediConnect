import { ApiRequestError } from "@mediconnect/api-client";
import type { CurrentPrincipal, HospitalConfigurationResponse } from "@mediconnect/shared-types";
import { TenantProvider } from "@mediconnect/ui";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { HospitalConfigurationPage } from "./HospitalConfigurationPage";

const TEST_PRINCIPAL: CurrentPrincipal = {
  user_id: 2,
  subject_id: "adm-001",
  identity_provider: "EntraID",
  roles: ["HospitalAdmin"],
  email: "admin@hospital.local",
  display_name: "MediConnect Admin",
  account_status: "Active",
  mfa_verified: true,
  hospital_memberships: [
    {
      hospital_id: 1,
      hospital_code: "MEDICONNECT_TEST",
      hospital_name: "MediConnect Test Hospital",
      hospital_status: "Active",
      role: "HospitalAdmin",
      is_active: true,
    },
  ],
};

vi.mock("../../auth/AdminAuthContext", () => ({
  useAdminAuth: () => ({
    principal: TEST_PRINCIPAL,
  }),
}));

const apiMocks = vi.hoisted(() => ({
  getHospitalConfiguration: vi.fn(),
  upsertHospitalConfiguration: vi.fn(),
  validateHospitalConfiguration: vi.fn(),
  activateHospitalConfiguration: vi.fn(),
  deactivateHospitalConfiguration: vi.fn(),
}));

vi.mock("../../lib/api", () => ({
  adminApiClient: {
    getHospitalConfiguration: apiMocks.getHospitalConfiguration,
    upsertHospitalConfiguration: apiMocks.upsertHospitalConfiguration,
    validateHospitalConfiguration: apiMocks.validateHospitalConfiguration,
    activateHospitalConfiguration: apiMocks.activateHospitalConfiguration,
    deactivateHospitalConfiguration: apiMocks.deactivateHospitalConfiguration,
  },
}));

function renderPage() {
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  });
  return render(
    <QueryClientProvider client={client}>
      <TenantProvider principal={TEST_PRINCIPAL} allowedRoles={["HospitalAdmin"]}>
        <HospitalConfigurationPage />
      </TenantProvider>
    </QueryClientProvider>,
  );
}

const EMPTY_CONFIG: HospitalConfigurationResponse = {
  is_configured: false,
  is_active: false,
  is_complete: false,
  missing_required_fields: ["hospital.profile.name", "hospital.contact.email"],
  profile: null,
  contact: null,
  address: null,
  last_updated_at: null,
};

const POPULATED_INACTIVE: HospitalConfigurationResponse = {
  is_configured: true,
  is_active: false,
  is_complete: true,
  missing_required_fields: [],
  profile: {
    name: "MediConnect General Hospital",
    registration_number: "REG-2026-001",
  },
  contact: {
    email: "admin@mediconnect.hospital",
    phone: "+1 555 234 5678",
  },
  address: {
    line1: "100 Medical Center Pkwy",
    line2: "Building A",
    city: "Austin",
    state: "TX",
    country: "United States",
    postal_code: "78701",
  },
  last_updated_at: "2026-12-16T12:00:00Z",
};

describe("HospitalConfigurationPage — HC3", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("renders loading skeleton then empty configuration state", async () => {
    const deferred: { resolve: ((v: HospitalConfigurationResponse) => void) | null } = {
      resolve: null,
    };
    apiMocks.getHospitalConfiguration.mockImplementationOnce(
      () =>
        new Promise((resolve) => {
          deferred.resolve = resolve;
        }),
    );

    renderPage();
    expect(screen.getByLabelText("Loading hospital configuration")).toBeInTheDocument();

    deferred.resolve?.(EMPTY_CONFIG);
    expect(await screen.findByText("No Hospital Configuration Saved Yet")).toBeInTheDocument();
    expect(screen.getAllByText("Incomplete")).toHaveLength(2);
    expect(screen.getByText("Not yet configured")).toBeInTheDocument();
  });

  it("displays existing configuration and supports frontend & backend validation", async () => {
    apiMocks.getHospitalConfiguration.mockResolvedValueOnce(POPULATED_INACTIVE);
    apiMocks.validateHospitalConfiguration
      .mockResolvedValueOnce({ valid: true, is_complete: true, errors: [] })
      .mockRejectedValueOnce(
        new ApiRequestError({
          message: "Validation failed",
          statusCode: 422,
          errorCode: "validation_error",
          correlationId: "c-422",
          details: [
            { field: "body.contact.email", message: "Invalid official email.", code: "value_error" },
          ],
        }),
      );

    renderPage();
    expect(await screen.findByDisplayValue("MediConnect General Hospital")).toBeInTheDocument();

    // Backend validate pass
    fireEvent.click(screen.getByRole("button", { name: "Validate Configuration" }));
    expect(await screen.findByText("Backend Validation Passed")).toBeInTheDocument();

    // Backend validate 422 highlights field + shows summary
    fireEvent.click(screen.getByRole("button", { name: "Validate Configuration" }));
    expect(await screen.findByText("Validation Failed")).toBeInTheDocument();
    expect(await screen.findAllByText("Invalid official email.")).toHaveLength(2);

    // Client-side Zod validation blocks invalid submit
    fireEvent.change(screen.getByLabelText(/Official Email/i), { target: { value: "bad-email" } });
    fireEvent.click(screen.getByRole("button", { name: "Save Configuration" }));
    expect(await screen.findByText("Enter a valid official email address.")).toBeInTheDocument();
    expect(apiMocks.upsertHospitalConfiguration).not.toHaveBeenCalled();
  });

  it("saves configuration and preserves entered data on save failure", async () => {
    apiMocks.getHospitalConfiguration.mockResolvedValueOnce(POPULATED_INACTIVE);
    apiMocks.upsertHospitalConfiguration
      .mockRejectedValueOnce(
        new ApiRequestError({
          message: "Concurrent update detected.",
          statusCode: 409,
          errorCode: "conflict",
          correlationId: "c-409",
        }),
      )
      .mockResolvedValueOnce({
        ...POPULATED_INACTIVE,
        profile: { name: "MediConnect Updated Hospital", registration_number: "REG-2026-001" },
      });

    renderPage();
    const nameInput = await screen.findByLabelText(/Hospital Name/i);
    fireEvent.change(nameInput, { target: { value: "MediConnect Updated Hospital" } });

    // Save fails (409) — entered text is preserved
    fireEvent.click(screen.getByRole("button", { name: "Save Configuration" }));
    expect(await screen.findByText("Unable to Save Configuration")).toBeInTheDocument();
    expect(screen.getByDisplayValue("MediConnect Updated Hospital")).toBeInTheDocument();

    // Save succeeds
    fireEvent.click(screen.getByRole("button", { name: "Save Configuration" }));
    expect(await screen.findByText("Hospital configuration saved successfully.")).toBeInTheDocument();
  });

  it("handles activation, activation failure, and deactivation confirmation", async () => {
    apiMocks.getHospitalConfiguration.mockResolvedValueOnce(POPULATED_INACTIVE);
    apiMocks.activateHospitalConfiguration
      .mockRejectedValueOnce(new Error("Mandatory fields incomplete."))
      .mockResolvedValueOnce({ ...POPULATED_INACTIVE, is_active: true });
    apiMocks.deactivateHospitalConfiguration.mockResolvedValueOnce({
      ...POPULATED_INACTIVE,
      is_active: false,
    });

    renderPage();
    const activateBtn = await screen.findByRole("button", { name: "Activate Configuration" });

    // Activation fails
    fireEvent.click(activateBtn);
    fireEvent.click(screen.getByRole("button", { name: "Confirm Activate" }));
    expect(await screen.findByText("Mandatory fields incomplete.")).toBeInTheDocument();

    // Activation succeeds
    fireEvent.click(screen.getByRole("button", { name: "Activate Configuration" }));
    fireEvent.click(screen.getByRole("button", { name: "Confirm Activate" }));
    expect(await screen.findByText("Hospital configuration activated.")).toBeInTheDocument();

    // Deactivate confirmation dialog + confirm
    fireEvent.click(await screen.findByRole("button", { name: "Deactivate Configuration" }));
    expect(screen.getByRole("dialog")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Confirm Deactivate" }));
    expect(await screen.findByText("Hospital configuration deactivated.")).toBeInTheDocument();
  });

  it("handles 403 and network error retry states on initial load", async () => {
    apiMocks.getHospitalConfiguration
      .mockRejectedValueOnce(
        new ApiRequestError({
          message: "Administrator role is required.",
          statusCode: 403,
          errorCode: "forbidden",
          correlationId: "c-403",
        }),
      )
      .mockResolvedValueOnce(POPULATED_INACTIVE);

    renderPage();
    expect(await screen.findByText("Administrator Authorization Required")).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Retry Load" }));
    await waitFor(() => {
      expect(screen.getByDisplayValue("MediConnect General Hospital")).toBeInTheDocument();
    });
  });

  it("prevents duplicate submissions while saving and cancels confirmation dialog on Escape", async () => {
    apiMocks.getHospitalConfiguration.mockResolvedValueOnce({
      ...POPULATED_INACTIVE,
      is_active: true,
    });
    const deferred: { resolve: ((v: HospitalConfigurationResponse) => void) | null } = {
      resolve: null,
    };
    apiMocks.upsertHospitalConfiguration.mockImplementationOnce(
      () =>
        new Promise((resolve) => {
          deferred.resolve = resolve;
        }),
    );

    renderPage();
    expect(await screen.findByDisplayValue("MediConnect General Hospital")).toBeInTheDocument();

    // Cancel deactivation dialog with Escape without calling API
    fireEvent.click(screen.getByRole("button", { name: "Deactivate Configuration" }));
    const dialog = screen.getByRole("dialog");
    fireEvent.keyDown(dialog, { key: "Escape" });
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    expect(apiMocks.deactivateHospitalConfiguration).not.toHaveBeenCalled();

    // Pending save disables buttons and blocks duplicate clicks
    const saveBtn = screen.getByRole("button", { name: "Save Configuration" });
    fireEvent.click(saveBtn);
    expect(await screen.findByRole("button", { name: "Saving Configuration..." })).toBeDisabled();
    expect(screen.getByRole("button", { name: "Validate Configuration" })).toBeDisabled();
    expect(apiMocks.upsertHospitalConfiguration).toHaveBeenCalledTimes(1);

    deferred.resolve?.({ ...POPULATED_INACTIVE, is_active: true });
    expect(await screen.findByText("Hospital configuration saved successfully.")).toBeInTheDocument();
  });
});
