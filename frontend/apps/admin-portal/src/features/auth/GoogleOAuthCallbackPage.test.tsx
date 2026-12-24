import { StrictMode } from "react";
import { render, waitFor } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { GoogleOAuthCallbackPage } from "./GoogleOAuthCallbackPage";

const mockCompleteCallback = vi.fn();
const mockCompleteLocalAdminLogin = vi.fn();

vi.mock("../../auth/hospitalAdminSession", () => ({
  completeHospitalAdminGoogleCallback: (...args: unknown[]) => mockCompleteCallback(...args),
}));

vi.mock("../../auth/useAdminAuth", () => ({
  useAdminAuth: () => ({
    completeLocalAdminLogin: mockCompleteLocalAdminLogin,
  }),
}));

describe("GoogleOAuthCallbackPage", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("deduplicates React StrictMode double-mount so the authorization code is exchanged only once", async () => {
    mockCompleteCallback.mockResolvedValue({
      access_token: "jwt-token",
      expires_in: 3600,
      must_change_password: false,
      user_id: 44,
      email: "admin@hospital.org",
      display_name: "Hospital Admin",
      auth_method: "google_oauth",
    });

    render(
      <StrictMode>
        <MemoryRouter initialEntries={["/auth/google/callback?code=auth-code-1&state=state-1"]}>
          <Routes>
            <Route path="/auth/google/callback" element={<GoogleOAuthCallbackPage />} />
            <Route path="/" element={<div>Dashboard</div>} />
          </Routes>
        </MemoryRouter>
      </StrictMode>,
    );

    await waitFor(() => {
      expect(mockCompleteLocalAdminLogin).toHaveBeenCalledWith("jwt-token");
    });
    expect(mockCompleteCallback).toHaveBeenCalledTimes(1);
    expect(mockCompleteCallback).toHaveBeenCalledWith("auth-code-1", "state-1");
  });
});
