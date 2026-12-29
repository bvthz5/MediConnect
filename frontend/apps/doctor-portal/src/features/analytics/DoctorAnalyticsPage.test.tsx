import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { DoctorAnalyticsPage } from "./DoctorAnalyticsPage";

const tenantMock = vi.hoisted(() => ({
  selectedHospitalId: 7 as number | null,
}));

const apiMocks = vi.hoisted(() => ({
  getDoctorAnalytics: vi.fn(),
}));

vi.mock("@mediconnect/ui", async () => {
  const actual = await vi.importActual<typeof import("@mediconnect/ui")>("@mediconnect/ui");
  return {
    ...actual,
    useTenantContext: () => ({
      selectedHospitalId: tenantMock.selectedHospitalId,
      selectedHospital: null,
      hospitals: [],
      setSelectedHospitalId: vi.fn(),
    }),
  };
});

vi.mock("../../lib/api", () => ({
  doctorApiClient: apiMocks,
}));

function renderAnalyticsPage() {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={qc}>
      <DoctorAnalyticsPage />
    </QueryClientProvider>,
  );
}

describe("DoctorAnalyticsPage", () => {
  beforeEach(() => {
    tenantMock.selectedHospitalId = 7;
    apiMocks.getDoctorAnalytics.mockReset();
  });

  it("renders KPIs, volume granularity tabs, follow-up trends, and utilization", async () => {
    apiMocks.getDoctorAnalytics.mockResolvedValue({
      doctor_id: 101,
      hospital_id: 7,
      date_from: "2027-04-01",
      date_to: "2027-04-30",
      total_consultations: 12,
      completed_consultations: 10,
      open_consultations: 2,
      daily_volume: [
        { period_label: "2027-04-01", count: 4 },
        { period_label: "2027-04-02", count: 8 },
      ],
      weekly_volume: [{ period_label: "2027-W13", count: 12 }],
      monthly_volume: [{ period_label: "2027-04", count: 12 }],
      follow_up_trends: {
        total_unique_patients: 8,
        repeat_visit_patients: 3,
        single_visit_patients: 5,
        follow_up_rate_percent: 37.5,
      },
      utilization: {
        total_appointments: 14,
        booked_appointments: 2,
        completed_appointments: 10,
        cancelled_appointments: 1,
        no_show_appointments: 1,
        available_slots: 6,
        booked_slots: 12,
        blocked_slots: 2,
        utilization_rate_percent: 66.7,
      },
    });

    renderAnalyticsPage();

    await waitFor(() => {
      expect(screen.getByText(/10 completed · 2 open/i)).toBeInTheDocument();
    });
    expect(screen.getByText("37.5% Follow-Up Rate")).toBeInTheDocument();
    expect(screen.getByText("66.7% Utilized")).toBeInTheDocument();
    expect(screen.getByRole("img", { name: "daily consultation volume chart" })).toBeInTheDocument();

    fireEvent.click(screen.getByRole("tab", { name: "weekly" }));
    expect(screen.getByRole("img", { name: "weekly consultation volume chart" })).toBeInTheDocument();

    fireEvent.click(screen.getByRole("tab", { name: "monthly" }));
    expect(screen.getByRole("img", { name: "monthly consultation volume chart" })).toBeInTheDocument();
  });

  it("guards missing active hospital and handles API errors", async () => {
    apiMocks.getDoctorAnalytics.mockRejectedValueOnce(new Error("Analytics unavailable"));
    renderAnalyticsPage();
    expect(await screen.findByText("Unable to Load Analytics")).toBeInTheDocument();

    tenantMock.selectedHospitalId = null;
    renderAnalyticsPage();
    expect(screen.getByText("No Active Hospital Selected")).toBeInTheDocument();
  });
});
