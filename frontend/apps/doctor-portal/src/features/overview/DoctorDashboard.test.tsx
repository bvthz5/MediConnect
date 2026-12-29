import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { DoctorLayout } from "../../layouts/DoctorLayout";
import { PlannedDoctorModulePage } from "../planned/PlannedDoctorModulePage";
import { DoctorOverviewPage } from "./DoctorOverviewPage";

const authMock = vi.hoisted(() => ({
  status: "authorized" as const,
  principal: null as {
    mfa_verified: boolean;
    mfa_required?: boolean;
    auth_method?: string;
  } | null,
  displayName: "Dr. Ananya Rao",
  errorMessage: null as string | null,
  isSigningIn: false,
  signIn: vi.fn().mockResolvedValue(undefined),
  signOut: vi.fn().mockResolvedValue(undefined),
}));

const apiMocks = vi.hoisted(() => ({
  getApiHealth: vi.fn(),
  getCurrentPrincipal: vi.fn(),
}));

vi.mock("@azure/msal-react", () => ({
  useIsAuthenticated: () => true,
  useMsal: () => ({
    instance: {
      getActiveAccount: () => ({
        name: authMock.displayName || undefined,
        username: "ananya@hospital.org",
        homeAccountId: "acct-1",
      }),
    },
    accounts: [],
  }),
}));

vi.mock("@mediconnect/ui", async () => {
  const actual = await vi.importActual<typeof import("@mediconnect/ui")>("@mediconnect/ui");
  return {
    ...actual,
    HospitalSelector: () => <div data-testid="hospital-selector">Hospital Selector</div>,
  };
});

vi.mock("../../auth/useDoctorAuth", () => ({
  useDoctorAuth: () => authMock,
}));

vi.mock("../../lib/api", () => ({
  doctorApiClient: apiMocks,
}));

function renderDashboard(initialEntry = "/") {
  const qc = new QueryClient({
    defaultOptions: {
      queries: { retry: false },
    },
  });
  return render(
    <QueryClientProvider client={qc}>
      <MemoryRouter initialEntries={[initialEntry]}>
        <Routes>
          <Route element={<DoctorLayout />}>
            <Route path="/" element={<DoctorOverviewPage />} />
            <Route
              path="/schedule"
              element={
                <PlannedDoctorModulePage
                  title="Daily Schedule & Availability"
                  phase="Phase 5"
                  summary="View chronological daily appointments."
                />
              }
            />
          </Route>
        </Routes>
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

describe("DoctorLayout & DoctorOverviewPage", () => {
  beforeEach(() => {
    authMock.displayName = "Dr. Ananya Rao";
    authMock.principal = {
      mfa_verified: true,
      mfa_required: true,
      auth_method: "local_password",
    };
    authMock.errorMessage = null;
    authMock.signOut.mockClear();
    apiMocks.getApiHealth.mockResolvedValue({
      status: "ok",
      service: "MediConnect API",
      version: "0.1.0",
      environment: "local",
      api_version: "v1",
      timestamp_utc: "2026-12-24T12:00:00Z",
      registered_modules: ["identity", "hospital", "doctor", "audit"],
    });
    apiMocks.getCurrentPrincipal.mockResolvedValue({
      user_id: 11,
      subject_id: "doc-sub-11",
      identity_provider: "EntraID",
      auth_method: "local_password",
      mfa_verified: true,
      mfa_required: true,
      roles: ["Doctor"],
      hospital_memberships: [{ hospital_id: 1, hospital_name: "Green Valley Hospital" }],
    });
  });

  it("renders sidebar routes, active aria-current, Email & Password label, and verified MFA state", async () => {
    renderDashboard("/");

    expect(screen.getByRole("navigation", { name: "Doctor Portal Navigation" })).toBeInTheDocument();
    expect(screen.getByTestId("hospital-selector")).toBeInTheDocument();

    const overviewBtn = screen.getByRole("button", { name: /^Overview$/i });
    expect(overviewBtn).toHaveAttribute("aria-current", "page");

    expect(screen.getByRole("heading", { level: 1, name: "Overview" })).toBeInTheDocument();
    expect(screen.getByRole("heading", { level: 2, name: "Welcome, Dr. Ananya Rao" })).toBeInTheDocument();
    expect(screen.getByText("Doctor · MFA Verified")).toBeInTheDocument();

    await waitFor(() => {
      expect(screen.getByText("MFA Verified")).toBeInTheDocument();
    });
    expect(screen.getAllByText("Email & Password").length).toBeGreaterThanOrEqual(1);
    expect(screen.getAllByText("Verified").length).toBeGreaterThanOrEqual(1);
    expect(screen.getByText("1 Hospital")).toBeInTheDocument();
    expect(screen.getAllByText("Connected").length).toBeGreaterThanOrEqual(1);
    expect(screen.getByText(/4 modules/)).toBeInTheDocument();
  });

  it("handles missing display name gracefully, shows Google label, and renders MFA Not Required accurately", async () => {
    authMock.displayName = "";
    authMock.principal = {
      mfa_verified: false,
      mfa_required: false,
      auth_method: "google_oauth",
    };
    apiMocks.getCurrentPrincipal.mockResolvedValueOnce({
      user_id: 11,
      subject_id: "doc-sub-11",
      identity_provider: "EntraID",
      auth_method: "google_oauth",
      mfa_verified: false,
      mfa_required: false,
      roles: ["Doctor"],
      hospital_memberships: [],
    });

    renderDashboard("/");

    await waitFor(() => {
      expect(screen.getByText("0 Hospitals")).toBeInTheDocument();
    });
    expect(screen.getByText("Doctor · MFA Not Required")).toBeInTheDocument();
    expect(screen.queryByText(/MFA Protected/)).not.toBeInTheDocument();
    expect(screen.getByText("MFA Not Required")).toBeInTheDocument();
    expect(screen.getAllByText("Google").length).toBeGreaterThanOrEqual(1);
    expect(screen.getAllByText("Not required").length).toBeGreaterThanOrEqual(1);
  });

  it("opens mobile drawer with focus management, closes on Escape, and triggers signOut", () => {
    renderDashboard("/");

    const menuTrigger = screen.getByRole("button", { name: "Open navigation menu" });
    expect(menuTrigger).toHaveAttribute("aria-expanded", "false");
    expect(menuTrigger).toHaveAttribute("aria-controls", "doctor-mobile-drawer");

    fireEvent.click(menuTrigger);
    expect(menuTrigger).toHaveAttribute("aria-expanded", "true");
    expect(screen.getByRole("dialog", { name: "Doctor navigation menu" })).toBeInTheDocument();

    const closeBtn = screen.getByRole("button", { name: "Close navigation menu" });
    expect(document.activeElement).toBe(closeBtn);

    fireEvent.keyDown(window, { key: "Escape" });
    expect(screen.queryByRole("dialog", { name: "Doctor navigation menu" })).not.toBeInTheDocument();
    expect(document.activeElement).toBe(menuTrigger);

    fireEvent.click(screen.getByRole("button", { name: "Sign Out" }));
    expect(authMock.signOut).toHaveBeenCalledTimes(1);
  });

  it("displays safe error messages without leaking raw exceptions and retries API health", async () => {
    apiMocks.getApiHealth.mockRejectedValueOnce(new Error("Internal SQL traceback detail"));
    apiMocks.getCurrentPrincipal.mockRejectedValueOnce(new Error("Raw backend exception"));

    renderDashboard("/");

    await waitFor(() => {
      expect(screen.getByText("Unable to reach clinical API")).toBeInTheDocument();
    });
    expect(screen.getByText("Unable to load workspace identity")).toBeInTheDocument();
    expect(screen.queryByText(/Internal SQL traceback detail/)).not.toBeInTheDocument();
    expect(screen.queryByText(/Raw backend exception/)).not.toBeInTheDocument();

    apiMocks.getApiHealth.mockResolvedValueOnce({
      status: "ok",
      service: "MediConnect API",
      version: "0.1.0",
      environment: "local",
      api_version: "v1",
      timestamp_utc: "2026-12-24T12:00:00Z",
      registered_modules: ["identity"],
    });

    fireEvent.click(screen.getByRole("button", { name: "Retry connection" }));
    await waitFor(() => {
      expect(screen.getAllByText("Connected").length).toBeGreaterThanOrEqual(1);
    });
  });

  it("navigates to planned module routes from module cards", async () => {
    renderDashboard("/");
    const scheduleCard = screen.getByRole("button", { name: /Daily Schedule & Availability/i });
    fireEvent.click(scheduleCard);

    await waitFor(() => {
      expect(screen.getByText("Module Boundary Active")).toBeInTheDocument();
    });
  });

  it("deduplicates repeated Dr. title prefixes in header, sidebar account card, and overview greeting", () => {
    authMock.displayName = "Dr. Dr. Emerin John";

    renderDashboard("/");

    expect(screen.getAllByText("Dr. Emerin John")).toHaveLength(2);
    expect(
      screen.getByRole("heading", { level: 2, name: "Welcome, Dr. Emerin John" }),
    ).toBeInTheDocument();
    expect(screen.queryByText(/Dr\.\s+Dr\./i)).not.toBeInTheDocument();
  });
});
