import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { PortalShell, StatePanel, StatusBadge, SurfaceCard } from "./index";

describe("@mediconnect/ui", () => {
  it("renders accessible StatePanel alerts for errors", () => {
    render(
      <StatePanel
        variant="error"
        title="API Unavailable"
        description="Backend health check could not be reached."
      />,
    );
    expect(screen.getByRole("alert")).toHaveTextContent("API Unavailable");
  });

  it("renders PortalShell landmarks and SurfaceCard content", () => {
    render(
      <PortalShell
        portalName="Patient Portal"
        portalRoleLabel="Patient"
        identityProviderLabel="Microsoft Entra External ID"
        navItems={[{ label: "Overview", href: "/", active: true }]}
      >
        <SurfaceCard title="Foundation">
          <StatusBadge tone="success">Ready</StatusBadge>
        </SurfaceCard>
      </PortalShell>,
    );
    expect(screen.getByRole("navigation", { name: "Patient Portal navigation" })).toBeInTheDocument();
    expect(screen.getByRole("main")).toHaveTextContent("Foundation");
  });
});
