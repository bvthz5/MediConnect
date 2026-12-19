import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import {
  HospitalSelector,
  StatePanel,
  StatusBadge,
  TenantProvider,
  useTenantContext,
  type TenantPrincipal,
} from "./index";

function TenantProbe() {
  const {
    authorizedHospitals,
    selectedHospitalId,
    requiresExplicitSelection,
    selectHospital,
    clearTenantContext,
  } = useTenantContext();

  return (
    <div>
      <HospitalSelector />
      <span data-testid="selected-id">{selectedHospitalId ?? "none"}</span>
      <span data-testid="auth-count">{authorizedHospitals.length}</span>
      <span data-testid="needs-select">{String(requiresExplicitSelection)}</span>
      <button type="button" onClick={() => selectHospital(999)}>
        TryUnauthorized
      </button>
      <button type="button" onClick={() => clearTenantContext()}>
        ClearTenant
      </button>
    </div>
  );
}

describe("@mediconnect/ui", () => {
  it("renders StatusBadge and StatePanel cleanly", () => {
    render(
      <div>
        <StatusBadge tone="success">Active</StatusBadge>
        <StatePanel variant="empty" title="No appointments" description="Nothing scheduled." />
      </div>,
    );
    expect(screen.getByText("Active")).toBeInTheDocument();
    expect(screen.getByText("No appointments")).toBeInTheDocument();
  });

  it("auto-selects single active hospital and rejects unauthorized hospital IDs", () => {
    const principal: TenantPrincipal = {
      roles: ["HospitalAdmin"],
      hospital_memberships: [
        {
          hospital_id: 1,
          hospital_code: "HOSP_A",
          hospital_name: "Hospital A",
          hospital_status: "Active",
          role: "HospitalAdmin",
          is_active: true,
        },
        {
          hospital_id: 2,
          hospital_code: "HOSP_B",
          hospital_name: "Hospital B",
          hospital_status: "Suspended",
          role: "HospitalAdmin",
          is_active: true,
        },
      ],
    };

    render(
      <TenantProvider principal={principal} allowedRoles={["HospitalAdmin"]}>
        <TenantProbe />
      </TenantProvider>,
    );

    expect(screen.getByTestId("auth-count")).toHaveTextContent("1");
    expect(screen.getByTestId("selected-id")).toHaveTextContent("1");
    expect(screen.getByTestId("active-hospital-badge")).toHaveTextContent("Hospital A");

    fireEvent.click(screen.getByRole("button", { name: "TryUnauthorized" }));
    expect(screen.getByTestId("selected-id")).toHaveTextContent("1");
  });

  it("does not silently select when user has multiple active hospitals and invokes onHospitalSwitch", () => {
    const onSwitch = vi.fn();
    const principal: TenantPrincipal = {
      roles: ["Doctor"],
      hospital_memberships: [
        {
          hospital_id: 1,
          hospital_code: "HOSP_A",
          hospital_name: "Hospital A",
          hospital_status: "Active",
          role: "Doctor",
          is_active: true,
        },
        {
          hospital_id: 2,
          hospital_code: "HOSP_B",
          hospital_name: "Hospital B",
          hospital_status: "Active",
          role: "Doctor",
          is_active: true,
        },
      ],
    };

    render(
      <TenantProvider principal={principal} allowedRoles={["Doctor"]} onHospitalSwitch={onSwitch}>
        <TenantProbe />
      </TenantProvider>,
    );

    expect(screen.getByTestId("selected-id")).toHaveTextContent("none");
    expect(screen.getByTestId("needs-select")).toHaveTextContent("true");

    const select = screen.getByLabelText("Active Hospital");
    fireEvent.change(select, { target: { value: "2" } });
    expect(screen.getByTestId("selected-id")).toHaveTextContent("2");
    expect(onSwitch).toHaveBeenCalledWith(2, null);

    fireEvent.change(select, { target: { value: "1" } });
    expect(screen.getByTestId("selected-id")).toHaveTextContent("1");
    expect(onSwitch).toHaveBeenCalledWith(1, 2);

    fireEvent.click(screen.getByRole("button", { name: "ClearTenant" }));
    expect(screen.getByTestId("selected-id")).toHaveTextContent("none");
  });

  it("denies SuperAdmin hospital context even if memberships are present", () => {
    const superPrincipal: TenantPrincipal = {
      roles: ["SuperAdmin"],
      hospital_memberships: [
        {
          hospital_id: 1,
          hospital_code: "HOSP_A",
          hospital_name: "Hospital A",
          hospital_status: "Active",
          role: "SuperAdmin",
          is_active: true,
        },
      ],
    };

    render(
      <TenantProvider principal={superPrincipal} allowedRoles={["HospitalAdmin", "SuperAdmin"]}>
        <TenantProbe />
      </TenantProvider>,
    );

    expect(screen.getByTestId("auth-count")).toHaveTextContent("0");
    expect(screen.getByTestId("selected-id")).toHaveTextContent("none");
  });
});
