import { ApiRequestError } from "@mediconnect/api-client";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import App from "../../App";
import { PatientProfilePage } from "./PatientProfilePage";

const msalAuthState = vi.hoisted(() => ({
  isAuthenticated: true,
  inProgress: "none",
  accounts: [{ name: "Asha Nair", username: "asha@example.com" }],
}));

const apiMocks = vi.hoisted(() => ({
  getApiHealth: vi.fn().mockResolvedValue({
    status: "ok",
    service: "MediConnect API",
    version: "0.1.0",
    environment: "local",
    api_version: "v1",
    timestamp_utc: "2026-12-16T00:00:00Z",
    registered_modules: [],
  }),
  getCurrentPrincipal: vi.fn(),
  registerPatient: vi.fn(),
  getMyPatientProfile: vi.fn(),
  updateMyPatientProfile: vi.fn(),
  getMyPatientConsents: vi.fn(),
  updateMyPatientConsents: vi.fn(),
  getPatientGoogleConfig: vi.fn().mockResolvedValue({ enabled: false }),
}));

vi.mock("@azure/msal-react", () => ({
  MsalProvider: ({ children }: { children: unknown }) => children,
  useIsAuthenticated: () => msalAuthState.isAuthenticated,
  useMsal: () => ({
    instance: {
      getActiveAccount: () => msalAuthState.accounts[0] ?? null,
      loginRedirect: vi.fn(),
      logoutRedirect: vi.fn(),
    },
    accounts: msalAuthState.accounts,
    inProgress: msalAuthState.inProgress,
  }),
}));

vi.mock("../../lib/api", () => ({
  getStoredPatientLocalToken: () => null,
  setStoredPatientLocalToken: vi.fn(),
  getEffectivePatientAccessToken: async () => null,
  registerPatientHospitalIdProvider: vi.fn(),
  registerPatientUnauthorizedHandler: vi.fn(),
  patientApiClient: apiMocks,
}));

function renderProfilePage() {
  const queryClient = new QueryClient({
    defaultOptions: {
      queries: { retry: false },
    },
  });
  return render(
    <QueryClientProvider client={queryClient}>
      <PatientProfilePage />
    </QueryClientProvider>,
  );
}

const SAMPLE_PROFILE = {
  patient_id: 201,
  user_id: 2,
  first_name: "Asha",
  last_name: "Nair",
  date_of_birth: "1994-08-15",
  phone: "+91 98765 43210",
  is_active: true,
  created_at: "2026-12-16T08:00:00Z",
  updated_at: "2026-12-16T08:00:00Z",
};

const SAMPLE_CONSENTS = {
  patient_id: 201,
  current_preferences: {
    PrivacyNotice: true,
    SmsReminders: false,
    EmailReminders: true,
  },
  history: [
    {
      consent_id: 3,
      patient_id: 201,
      consent_type: "SmsReminders" as const,
      policy_version: "1.0",
      is_granted: false,
      recorded_at: "2026-12-16T09:00:00Z",
    },
    {
      consent_id: 2,
      patient_id: 201,
      consent_type: "EmailReminders" as const,
      policy_version: "1.0",
      is_granted: true,
      recorded_at: "2026-12-16T08:30:00Z",
    },
    {
      consent_id: 1,
      patient_id: 201,
      consent_type: "PrivacyNotice" as const,
      policy_version: "1.0",
      is_granted: true,
      recorded_at: "2026-12-16T08:00:00Z",
    },
  ],
};

describe("PatientProfilePage & /profile route", () => {
  beforeEach(() => {
    msalAuthState.isAuthenticated = true;
    apiMocks.getMyPatientProfile.mockReset();
    apiMocks.updateMyPatientProfile.mockReset();
    apiMocks.getMyPatientConsents.mockReset();
    apiMocks.updateMyPatientConsents.mockReset();
    window.history.pushState({}, "", "/profile");
  });

  it("requires authentication on /profile when unauthenticated", async () => {
    msalAuthState.isAuthenticated = false;
    render(<App />);
    expect(await screen.findByRole("heading", { name: "Welcome back" })).toBeInTheDocument();
  });

  it("shows loading skeleton, loads profile and consent history, and saves profile edits", async () => {
    apiMocks.getMyPatientProfile.mockResolvedValue(SAMPLE_PROFILE);
    apiMocks.getMyPatientConsents.mockResolvedValue(SAMPLE_CONSENTS);
    apiMocks.updateMyPatientProfile.mockResolvedValue({
      ...SAMPLE_PROFILE,
      first_name: "Asha Updated",
    });

    renderProfilePage();
    expect(screen.getByLabelText("Loading patient profile")).toBeInTheDocument();

    const firstNameInput = await screen.findByLabelText(/First name/i);
    await waitFor(() => expect(firstNameInput).toHaveValue("Asha"));
    expect(screen.getByLabelText(/Last name/i)).toHaveValue("Nair");
    expect(screen.getByLabelText(/Date of birth/i)).toHaveValue("1994-08-15");
    expect(screen.getByLabelText(/Phone number/i)).toHaveValue("+91 98765 43210");
    expect(screen.queryByText(/NationalID/i)).not.toBeInTheDocument();

    // Consent history table
    expect(await screen.findByText("Consent History")).toBeInTheDocument();
    expect(screen.getByText("Withdrawn")).toBeInTheDocument();

    // Edit and save profile
    fireEvent.change(firstNameInput, { target: { value: "Asha Updated" } });
    fireEvent.click(screen.getByRole("button", { name: "Save Profile" }));

    await waitFor(() => {
      expect(apiMocks.updateMyPatientProfile).toHaveBeenCalledWith({
        first_name: "Asha Updated",
        last_name: "Nair",
        date_of_birth: "1994-08-15",
        phone: "+91 98765 43210",
      });
    });

    expect(await screen.findByText("Profile Saved")).toBeInTheDocument();
  });

  it("validates invalid date_of_birth and phone without calling API", async () => {
    apiMocks.getMyPatientProfile.mockResolvedValue(SAMPLE_PROFILE);
    apiMocks.getMyPatientConsents.mockResolvedValue(SAMPLE_CONSENTS);

    renderProfilePage();
    const dobInput = await screen.findByLabelText(/Date of birth/i);
    const phoneInput = screen.getByLabelText(/Phone number/i);

    fireEvent.change(dobInput, { target: { value: "2099-01-01" } });
    fireEvent.change(phoneInput, { target: { value: "bad-phone" } });
    fireEvent.click(screen.getByRole("button", { name: "Save Profile" }));

    expect(
      await screen.findByText(/Date of birth must be YYYY-MM-DD and cannot be in the future/i),
    ).toBeInTheDocument();
    expect(screen.getByText(/Enter a valid phone number/i)).toBeInTheDocument();
    expect(apiMocks.updateMyPatientProfile).not.toHaveBeenCalled();
  });

  it("handles API failures cleanly for profile and consent requests", async () => {
    apiMocks.getMyPatientProfile.mockRejectedValue(
      new ApiRequestError({
        message: "Profile service unavailable.",
        statusCode: 503,
        errorCode: "service_unavailable",
        correlationId: "corr-1",
      }),
    );
    apiMocks.getMyPatientConsents.mockRejectedValue(
      new ApiRequestError({
        message: "Consent service unavailable.",
        statusCode: 503,
        errorCode: "service_unavailable",
        correlationId: "corr-2",
      }),
    );

    renderProfilePage();
    expect(await screen.findByText("Unable to Load Patient Profile")).toBeInTheDocument();
    expect(screen.getByText("Unable to Load Consent Preferences")).toBeInTheDocument();
  });

  it("confirms and saves updated consent preferences", async () => {
    apiMocks.getMyPatientProfile.mockResolvedValue(SAMPLE_PROFILE);
    apiMocks.getMyPatientConsents.mockResolvedValue(SAMPLE_CONSENTS);
    apiMocks.updateMyPatientConsents.mockResolvedValue({
      ...SAMPLE_CONSENTS,
      current_preferences: {
        PrivacyNotice: true,
        SmsReminders: true,
        EmailReminders: true,
      },
    });

    renderProfilePage();

    const smsCheckbox = await screen.findByLabelText(/SMS appointment reminders/i);
    expect(smsCheckbox).not.toBeChecked();
    fireEvent.click(smsCheckbox);

    fireEvent.click(screen.getByRole("button", { name: "Save Consent Preferences" }));
    expect(await screen.findByRole("region", { name: "Confirm consent update" })).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Confirm & Save" }));

    await waitFor(() => {
      expect(apiMocks.updateMyPatientConsents).toHaveBeenCalledWith({
        sms_reminders_consent: true,
        email_reminders_consent: true,
      });
    });

    expect(await screen.findByText("Consent Preferences Saved")).toBeInTheDocument();
  });
});
