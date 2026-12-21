import { TenantProvider, type TenantPrincipal } from "@mediconnect/ui";
import type { SpecializationResponse } from "@mediconnect/shared-types";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { SpecializationsPage } from "./SpecializationsPage";

const apiMocks = vi.hoisted(() => ({
  listSpecializations: vi.fn(),
  listDepartments: vi.fn(),
  listGlobalSpecializationCatalog: vi.fn(),
  addSpecialization: vi.fn(),
  updateSpecialization: vi.fn(),
  replaceSpecializationDepartments: vi.fn(),
  activateSpecialization: vi.fn(),
  deactivateSpecialization: vi.fn(),
}));

vi.mock("../../lib/api", () => ({
  adminApiClient: {
    listSpecializations: apiMocks.listSpecializations,
    listDepartments: apiMocks.listDepartments,
    listGlobalSpecializationCatalog: apiMocks.listGlobalSpecializationCatalog,
    addSpecialization: apiMocks.addSpecialization,
    updateSpecialization: apiMocks.updateSpecialization,
    replaceSpecializationDepartments: apiMocks.replaceSpecializationDepartments,
    activateSpecialization: apiMocks.activateSpecialization,
    deactivateSpecialization: apiMocks.deactivateSpecialization,
  },
}));

const principal: TenantPrincipal = {
  roles: ["HospitalAdmin"],
  hospital_memberships: [
    {
      hospital_id: 1,
      hospital_code: "MC_APOLLO",
      hospital_name: "Apollo Medical Centre",
      hospital_status: "Active",
      role: "HospitalAdmin",
      is_active: true,
    },
  ],
};

function renderPage() {
  const qc = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  });
  return render(
    <QueryClientProvider client={qc}>
      <TenantProvider principal={principal} allowedRoles={["HospitalAdmin"]}>
        <MemoryRouter>
          <SpecializationsPage />
        </MemoryRouter>
      </TenantProvider>
    </QueryClientProvider>,
  );
}

describe("SpecializationsPage Details Modal & Hospital-Specific Specializations", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    apiMocks.listGlobalSpecializationCatalog.mockResolvedValue({ items: [], total: 0 });
  });

  it("opens Specialization Details with preselected departments, toggles multiple, saves, and persists on reopen", async () => {
    let linkedDepts = [{ department_id: 10, department_name: "Cardiology", is_active: true }];

    apiMocks.listDepartments.mockResolvedValue({
      items: [
        { department_id: 10, hospital_id: 1, department_name: "Cardiology", description: null, is_active: true },
        { department_id: 11, hospital_id: 1, department_name: "General Medicine", description: null, is_active: true },
        { department_id: 12, hospital_id: 1, department_name: "Orthopedics", description: null, is_active: true },
      ],
      total: 3,
      active_count: 3,
      inactive_count: 0,
      page: 1,
      page_size: 100,
      total_pages: 1,
    });

    apiMocks.listSpecializations.mockImplementation(async () => ({
      items: [
        {
          specialization_id: 100,
          hospital_id: 1,
          specialization_name: "Clinical Cardiology",
          source_type: "Global",
          is_active: true,
          doctor_count: 2,
          departments: linkedDepts,
        },
      ],
      total: 1,
      active_count: 1,
      inactive_count: 0,
      page: 1,
      page_size: 10,
      total_pages: 1,
    }));

    apiMocks.replaceSpecializationDepartments.mockImplementation(async (_sid: number, deptIds: number[]) => {
      const map: Record<number, { department_id: number; department_name: string; is_active: boolean }> = {
        10: { department_id: 10, department_name: "Cardiology", is_active: true },
        11: { department_id: 11, department_name: "General Medicine", is_active: true },
        12: { department_id: 12, department_name: "Orthopedics", is_active: true },
      };
      linkedDepts = deptIds.map((id) => map[id]!).filter(Boolean);
      return {
        specialization_id: 100,
        hospital_id: 1,
        specialization_name: "Clinical Cardiology",
        source_type: "Global",
        is_active: true,
        doctor_count: 2,
        departments: linkedDepts,
      };
    });

    renderPage();

    await screen.findByText("Clinical Cardiology");
    fireEvent.click(screen.getByRole("button", { name: "View" }));

    const cardioCheckbox = await screen.findByLabelText("Cardiology");
    const genMedCheckbox = screen.getByLabelText("General Medicine");
    const orthoCheckbox = screen.getByLabelText("Orthopedics");

    expect(cardioCheckbox).toBeChecked();
    expect(genMedCheckbox).not.toBeChecked();
    expect(orthoCheckbox).not.toBeChecked();

    // Remove Cardiology, select General Medicine and Orthopedics
    fireEvent.click(cardioCheckbox);
    fireEvent.click(genMedCheckbox);
    fireEvent.click(orthoCheckbox);

    fireEvent.click(screen.getByRole("button", { name: "Save Links" }));

    await waitFor(() => {
      expect(apiMocks.replaceSpecializationDepartments).toHaveBeenCalledWith(100, [11, 12]);
    });

    await screen.findByText(/Saved department links for "Clinical Cardiology"/i);

    // Close and reopen to verify persistence
    fireEvent.click(screen.getByRole("button", { name: "Close" }));
    fireEvent.click(screen.getByRole("button", { name: "View" }));

    expect(await screen.findByLabelText("Cardiology")).not.toBeChecked();
    expect(screen.getByLabelText("General Medicine")).toBeChecked();
    expect(screen.getByLabelText("Orthopedics")).toBeChecked();
  });

  it("displays empty state when no active departments exist and retry state on department fetch failure", async () => {
    apiMocks.listSpecializations.mockResolvedValue({
      items: [
        {
          specialization_id: 100,
          hospital_id: 1,
          specialization_name: "Clinical Cardiology",
          source_type: "Global",
          is_active: true,
          doctor_count: 0,
          departments: [],
        },
      ],
      total: 1,
      active_count: 1,
      inactive_count: 0,
      page: 1,
      page_size: 10,
      total_pages: 1,
    });

    apiMocks.listDepartments.mockRejectedValueOnce(new Error("Network error"));
    renderPage();

    await screen.findByText("Clinical Cardiology");
    fireEvent.click(screen.getByRole("button", { name: "View" }));

    await screen.findByText(/Network error/i);
    expect(screen.getByRole("button", { name: "Save Links" })).toBeDisabled();

    apiMocks.listDepartments.mockResolvedValueOnce({
      items: [],
      total: 0,
      active_count: 0,
      inactive_count: 0,
      page: 1,
      page_size: 100,
      total_pages: 1,
    });

    fireEvent.click(screen.getByRole("button", { name: "Retry" }));
    await screen.findByText(/No active departments are configured/i);
  });

  it("creates and edits a hospital-specific specialization with clear Hospital-specific badge", async () => {
    let items: SpecializationResponse[] = [
      {
        specialization_id: 100,
        hospital_id: 1,
        specialization_name: "Clinical Cardiology",
        source_type: "Global",
        is_active: true,
        doctor_count: 1,
        departments: [],
      },
    ];

    apiMocks.listDepartments.mockResolvedValue({
      items: [
        { department_id: 10, hospital_id: 1, department_name: "Cardiology", description: null, is_active: true },
      ],
      total: 1,
      active_count: 1,
      inactive_count: 0,
      page: 1,
      page_size: 100,
      total_pages: 1,
    });

    apiMocks.listSpecializations.mockImplementation(async () => ({
      items,
      total: items.length,
      active_count: items.length,
      inactive_count: 0,
      page: 1,
      page_size: 10,
      total_pages: 1,
    }));

    apiMocks.addSpecialization.mockImplementation(async (payload) => {
      const created = {
        specialization_id: 201,
        hospital_id: 1,
        specialization_name: payload.specialization_name,
        description: payload.description ?? null,
        source_type: "HospitalLocal" as const,
        is_active: true,
        doctor_count: 0,
        departments: [{ department_id: 10, department_name: "Cardiology", is_active: true }],
      };
      items = [...items, created];
      return created;
    });

    renderPage();
    await screen.findByText("Clinical Cardiology");

    fireEvent.click(screen.getByRole("button", { name: "Create Hospital Specialization" }));
    fireEvent.change(screen.getByLabelText(/Specialization Name/i), {
      target: { value: "Pediatric Neuro-Cardiology" },
    });
    fireEvent.change(screen.getByLabelText(/Description/i), {
      target: { value: "Congenital cardiac unit" },
    });
    fireEvent.click(screen.getByLabelText("Cardiology"));
    fireEvent.click(screen.getByRole("button", { name: "Create Specialization" }));

    await waitFor(() => {
      expect(apiMocks.addSpecialization).toHaveBeenCalledWith({
        specialization_name: "Pediatric Neuro-Cardiology",
        description: "Congenital cardiac unit",
        is_active: true,
        department_ids: [10],
      });
    });

    await screen.findByText("Pediatric Neuro-Cardiology");
    expect(screen.getByText("Hospital-specific")).toBeInTheDocument();
  });
});
