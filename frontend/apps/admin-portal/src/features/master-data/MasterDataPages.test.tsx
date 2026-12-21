import type {
  DepartmentCreateRequest,
  DepartmentResponse,
  DepartmentUpdateRequest,
  SpecializationCreateRequest,
  SpecializationResponse,
} from "@mediconnect/shared-types";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";

const {
  listDepartmentsMock,
  createDepartmentMock,
  updateDepartmentMock,
  deactivateDepartmentMock,
  listSpecializationsMock,
  listGlobalSpecializationCatalogMock,
  addSpecializationMock,
  deactivateSpecializationMock,
} = vi.hoisted(() => ({
  listDepartmentsMock: vi.fn(),
  createDepartmentMock: vi.fn(),
  updateDepartmentMock: vi.fn(),
  deactivateDepartmentMock: vi.fn(),
  listSpecializationsMock: vi.fn(),
  listGlobalSpecializationCatalogMock: vi.fn(),
  addSpecializationMock: vi.fn(),
  deactivateSpecializationMock: vi.fn(),
}));

vi.mock("../../lib/api", () => ({
  registerAdminUnauthorizedHandler: vi.fn(),
  registerAdminHospitalIdProvider: vi.fn(),
  adminApiClient: {
    listDepartments: listDepartmentsMock,
    createDepartment: createDepartmentMock,
    updateDepartment: updateDepartmentMock,
    activateDepartment: vi.fn(),
    deactivateDepartment: deactivateDepartmentMock,
    listSpecializations: listSpecializationsMock,
    listGlobalSpecializationCatalog: listGlobalSpecializationCatalogMock,
    addSpecialization: addSpecializationMock,
    activateSpecialization: vi.fn(),
    deactivateSpecialization: deactivateSpecializationMock,
    replaceSpecializationDepartments: vi.fn(),
    replaceDepartmentSpecializations: vi.fn(),
  },
}));

vi.mock("@mediconnect/ui", async () => {
  const actual = await vi.importActual<typeof import("@mediconnect/ui")>("@mediconnect/ui");
  return {
    ...actual,
    useTenantContext: () => ({
      authorizedHospitals: [],
      selectedHospitalId: 1,
      selectedHospital: {
        hospital_id: 1,
        hospital_code: "MC_TEST",
        hospital_name: "Alpha Hospital",
        hospital_status: "Active" as const,
        role: "HospitalAdmin" as const,
        is_active: true,
      },
      hasMembershipContract: true,
      requiresExplicitSelection: false,
      selectHospital: vi.fn(),
      clearTenantContext: vi.fn(),
    }),
  };
});

import { DepartmentsPage } from "./DepartmentsPage";
import { SpecializationsPage } from "./SpecializationsPage";

function renderWithQuery(ui: React.ReactElement) {
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  return render(
    <QueryClientProvider client={client}>
      <MemoryRouter>{ui}</MemoryRouter>
    </QueryClientProvider>,
  );
}

describe("DepartmentsPage & SpecializationsPage", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("lists, creates, edits, and deactivates hospital departments", async () => {
    const user = userEvent.setup();
    let departments: DepartmentResponse[] = [
      {
        department_id: 1,
        hospital_id: 1,
        department_name: "Cardiology",
        description: "Heart care",
        is_active: true,
      },
    ];

    listDepartmentsMock.mockImplementation(async () => {
      const activeCount = departments.filter((d) => d.is_active).length;
      return {
        items: departments,
        total: departments.length,
        page: 1,
        page_size: 10,
        total_pages: 1,
        active_count: activeCount,
        inactive_count: departments.length - activeCount,
      };
    });

    createDepartmentMock.mockImplementation(async (body: DepartmentCreateRequest) => {
      const created: DepartmentResponse = {
        department_id: 2,
        hospital_id: 1,
        department_name: body.department_name,
        description: body.description ?? null,
        is_active: true,
      };
      departments = [...departments, created];
      return created;
    });

    updateDepartmentMock.mockImplementation(
      async (departmentId: number, body: DepartmentUpdateRequest) => {
        departments = departments.map((d) =>
          d.department_id === departmentId
            ? {
                ...d,
                department_name: body.department_name ?? d.department_name,
                description: body.description !== undefined ? body.description : d.description,
              }
            : d,
        );
        return departments[0]!;
      },
    );

    deactivateDepartmentMock.mockImplementation(async (departmentId: number) => {
      departments = departments.map((d) =>
        d.department_id === departmentId ? { ...d, is_active: false } : d,
      );
      return departments[0]!;
    });

    renderWithQuery(<DepartmentsPage />);

    expect(await screen.findByText("Cardiology")).toBeInTheDocument();

    // Create new department
    await user.click(screen.getByRole("button", { name: "New Department" }));
    await user.type(screen.getByLabelText("Department Name"), "Neurology");
    await user.click(screen.getByRole("button", { name: "Create" }));

    expect(await screen.findByText('Department "Neurology" created.')).toBeInTheDocument();
    await waitFor(() => expect(screen.getByText("Neurology")).toBeInTheDocument());

    // Edit Cardiology
    const editButtons = screen.getAllByRole("button", { name: "Edit" });
    await user.click(editButtons[0]!);
    const descInput = screen.getByLabelText("Description (optional)");
    await user.clear(descInput);
    await user.type(descInput, "Interventional cardiac care");
    await user.click(screen.getByRole("button", { name: "Save Changes" }));

    expect(await screen.findByText('Department "Cardiology" updated.')).toBeInTheDocument();

    // Deactivate Cardiology
    const deactivateButtons = screen.getAllByRole("button", { name: "Deactivate" });
    await user.click(deactivateButtons[0]!);
    await user.click(
      within(screen.getByRole("dialog")).getByRole("button", { name: "Deactivate" }),
    );

    expect(await screen.findByText('Department "Cardiology" deactivated.')).toBeInTheDocument();
  });

  it("lists, adds, and toggles hospital specializations", async () => {
    const user = userEvent.setup();
    let specs: SpecializationResponse[] = [
      {
        specialization_id: 10,
        hospital_id: 1,
        specialization_name: "Cardiology",
        is_active: true,
      },
    ];

    listSpecializationsMock.mockImplementation(async () => {
      const activeCount = specs.filter((s) => s.is_active).length;
      return {
        items: specs,
        total: specs.length,
        page: 1,
        page_size: 10,
        total_pages: 1,
        active_count: activeCount,
        inactive_count: specs.length - activeCount,
      };
    });

    listDepartmentsMock.mockResolvedValue({
      items: [
        {
          department_id: 1,
          hospital_id: 1,
          department_name: "Cardiology",
          description: null,
          is_active: true,
        },
      ],
      total: 1,
      page: 1,
      page_size: 100,
      total_pages: 1,
      active_count: 1,
      inactive_count: 0,
    });

    listGlobalSpecializationCatalogMock.mockResolvedValue({
      items: [
        {
          specialization_id: 10,
          specialization_name: "Cardiology",
          is_active: true,
          adopted: true,
          hospital_is_active: true,
        },
        {
          specialization_id: 11,
          specialization_name: "Pediatrics",
          is_active: true,
          adopted: false,
          hospital_is_active: null,
        },
      ],
      total: 2,
    });

    addSpecializationMock.mockImplementation(async (body: SpecializationCreateRequest) => {
      const created: SpecializationResponse = {
        specialization_id: body.specialization_id ?? 11,
        hospital_id: 1,
        specialization_name: body.specialization_name ?? "Pediatrics",
        is_active: true,
      };
      specs = [...specs, created];
      return created;
    });

    deactivateSpecializationMock.mockImplementation(async (specializationId: number) => {
      specs = specs.map((s) =>
        s.specialization_id === specializationId ? { ...s, is_active: false } : s,
      );
      return specs[0]!;
    });

    renderWithQuery(<SpecializationsPage />);

    expect(await screen.findByRole("cell", { name: "Cardiology" })).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Adopt Global Specialization" }));
    await user.selectOptions(await screen.findByLabelText("Global Specialization Catalog"), "11");
    await user.click(screen.getByRole("button", { name: "Adopt Specialization" }));

    expect(
      await screen.findByText('Global specialization "Pediatrics" adopted for hospital.'),
    ).toBeInTheDocument();
    await waitFor(() => expect(screen.getByText("Pediatrics")).toBeInTheDocument());

    const deactivateButtons = screen.getAllByRole("button", { name: "Deactivate" });
    await user.click(deactivateButtons[0]!);
    await user.click(
      within(screen.getByRole("dialog")).getByRole("button", { name: "Deactivate" }),
    );

    expect(await screen.findByText('Specialization "Cardiology" deactivated.')).toBeInTheDocument();
  });

  it("displays duplicate conflict errors inside the Create Department dialog", async () => {
    const user = userEvent.setup();
    listDepartmentsMock.mockResolvedValue({
      items: [],
      total: 0,
      page: 1,
      page_size: 10,
      total_pages: 1,
      active_count: 0,
      inactive_count: 0,
    });
    createDepartmentMock.mockRejectedValue(
      new Error("A department with this name already exists in the active hospital."),
    );

    renderWithQuery(<DepartmentsPage />);
    await user.click(await screen.findByRole("button", { name: "New Department" }));
    await user.type(screen.getByLabelText("Department Name"), "Cardiology");
    await user.click(screen.getByRole("button", { name: "Create" }));

    const dialog = screen.getByRole("dialog");
    expect(
      await within(dialog).findByText(
        "A department with this name already exists in the active hospital.",
      ),
    ).toBeInTheDocument();
  });
});
