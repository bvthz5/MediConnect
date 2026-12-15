import { render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import App from "./App";

vi.mock("./lib/api", () => ({
  patientApiClient: {
    getApiHealth: vi.fn().mockResolvedValue({
      status: "ok",
      service: "MediConnect API",
      version: "0.1.0",
      environment: "local",
      api_version: "v1",
      timestamp_utc: "2026-12-15T00:00:00Z",
      registered_modules: [],
    }),
  },
}));

describe("Patient Portal App", () => {
  it("renders Patient Portal shell and live API health status", async () => {
    render(<App />);
    expect(screen.getByText("Patient Portal")).toBeInTheDocument();
    expect(await screen.findByText(/MediConnect API v0\.1\.0 Connected/i)).toBeInTheDocument();
  });
});
