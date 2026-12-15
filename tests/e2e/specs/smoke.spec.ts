import { expect, test } from "@playwright/test";

const API_URL = process.env.E2E_API_URL ?? "http://localhost:8000";
const PATIENT_URL = process.env.E2E_PATIENT_URL ?? "http://localhost:5173";
const DOCTOR_URL = process.env.E2E_DOCTOR_URL ?? "http://localhost:5174";
const ADMIN_URL = process.env.E2E_ADMIN_URL ?? "http://localhost:5175";

test.describe("MediConnect Staging & Local Smoke Checks @smoke", () => {
  test("API liveness and versioned health respond cleanly", async ({ request }) => {
    const live = await request.get(`${API_URL}/health/live`);
    expect(live.status()).toBe(200);

    const apiHealth = await request.get(`${API_URL}/api/v1/health`);
    expect(apiHealth.status()).toBe(200);
    const body = (await apiHealth.json()) as { status: string; registered_modules: unknown[] };
    expect(body.status).toBe("ok");
    expect(body.registered_modules).toHaveLength(13);
  });

  test("Patient Portal renders Phase 1 shell", async ({ page }) => {
    await page.goto(PATIENT_URL);
    await expect(page.getByText("Patient Portal")).toBeVisible();
  });

  test("Doctor Portal renders Phase 1 shell", async ({ page }) => {
    await page.goto(DOCTOR_URL);
    await expect(page.getByText("Doctor Portal")).toBeVisible();
  });

  test("Hospital Admin Portal renders Phase 1 shell", async ({ page }) => {
    await page.goto(ADMIN_URL);
    await expect(page.getByText("Hospital Admin Portal")).toBeVisible();
  });
});
