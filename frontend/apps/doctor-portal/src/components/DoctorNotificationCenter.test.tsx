import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { DoctorNotificationCenter } from "./DoctorNotificationCenter";

const apiMocks = vi.hoisted(() => ({
  listDoctorNotifications: vi.fn(),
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

vi.mock("../lib/api", () => ({
  doctorApiClient: apiMocks,
}));

function renderNotificationCenter() {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={qc}>
      <MemoryRouter initialEntries={["/"]}>
        <Routes>
          <Route path="/" element={<DoctorNotificationCenter />} />
          <Route path="/investigations" element={<div>Investigations Target</div>} />
          <Route path="/schedule" element={<div>Schedule Target</div>} />
        </Routes>
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

describe("DoctorNotificationCenter", () => {
  beforeEach(() => {
    apiMocks.listDoctorNotifications.mockReset();
  });

  it("renders unread count, filters categories, marks notifications read, and navigates", async () => {
    apiMocks.listDoctorNotifications.mockResolvedValue({
      hospital_id: 7,
      total: 2,
      items: [
        {
          notification_id: "inv-801-completed",
          notification_type: "InvestigationResult",
          category: "Investigations",
          title: "Investigation Completed: HbA1c",
          message: "Lab result for Maya Alpha is Completed.",
          timestamp: "2026-12-29T10:00:00Z",
          target_route: "/investigations",
          severity: "success",
        },
        {
          notification_id: "avail-91-approved",
          notification_type: "AvailabilityDecision",
          category: "Schedule",
          title: "PlannedUnavailability: Approved",
          message: "Request for 2026-12-30 is Approved.",
          timestamp: "2026-12-29T09:00:00Z",
          target_route: "/schedule",
          severity: "success",
        },
      ],
    });

    renderNotificationCenter();

    await waitFor(() => {
      expect(screen.getByLabelText("2 unread notifications")).toBeInTheDocument();
    });

    fireEvent.click(screen.getByRole("button", { name: "Notifications" }));
    expect(screen.getByRole("dialog", { name: "Doctor Notification Center" })).toBeInTheDocument();

    // Filter to Investigations only
    fireEvent.click(screen.getByRole("tab", { name: "Investigations" }));
    expect(screen.getByText("Investigation Completed: HbA1c")).toBeInTheDocument();
    expect(screen.queryByText("PlannedUnavailability: Approved")).not.toBeInTheDocument();

    // Mark all read clears unread badge
    fireEvent.click(screen.getByRole("button", { name: "Mark all read" }));
    expect(screen.queryByLabelText(/unread notifications/i)).not.toBeInTheDocument();

    // Click notification navigates to target_route
    fireEvent.click(screen.getByText("Investigation Completed: HbA1c"));
    await waitFor(() => {
      expect(screen.getByText("Investigations Target")).toBeInTheDocument();
    });
  });
});
