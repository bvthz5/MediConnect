import { describe, expect, it } from "vitest";
import { dateOfBirthSchema, paginationParamsSchema, workingHourRangeSchema } from "./index";

describe("@mediconnect/validation", () => {
  it("validates pagination bounds", () => {
    expect(paginationParamsSchema.parse({ page: "2", pageSize: "25" })).toEqual({
      page: 2,
      pageSize: 25,
    });
    expect(() => paginationParamsSchema.parse({ page: 0, pageSize: 10 })).toThrow();
    expect(() => paginationParamsSchema.parse({ page: 1, pageSize: 250 })).toThrow();
  });

  it("rejects future dates of birth", () => {
    expect(dateOfBirthSchema.safeParse("1990-04-12").success).toBe(true);
    expect(dateOfBirthSchema.safeParse("2099-01-01").success).toBe(false);
  });

  it("enforces EndTime > StartTime for doctor working hours", () => {
    expect(
      workingHourRangeSchema.safeParse({ startTime: "09:00", endTime: "13:00" }).success,
    ).toBe(true);
    expect(
      workingHourRangeSchema.safeParse({ startTime: "13:00", endTime: "09:00" }).success,
    ).toBe(false);
  });
});
