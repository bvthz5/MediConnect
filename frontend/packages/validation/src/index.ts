import { z } from "zod";

/** Shared pagination query validation matching backend /api/v1/ standards. */
export const paginationParamsSchema = z.object({
  page: z.coerce.number().int().min(1).default(1),
  pageSize: z.coerce.number().int().min(1).max(100).default(20),
});

export type PaginationParamsInput = z.input<typeof paginationParamsSchema>;
export type PaginationParams = z.output<typeof paginationParamsSchema>;

/** ISO calendar date (YYYY-MM-DD) validation. */
export const isoDateSchema = z
  .string()
  .regex(/^\d{4}-\d{2}-\d{2}$/, "Date must follow YYYY-MM-DD format.");

/** Date-of-birth validator enforcing Database Design v2.0 rule: cannot be in the future. */
export const dateOfBirthSchema = isoDateSchema.refine(
  (value) => {
    const parsed = new Date(`${value}T00:00:00Z`);
    return !Number.isNaN(parsed.getTime()) && parsed <= new Date();
  },
  { message: "Date of birth cannot be in the future." },
);

/** Email validation matching UserAccount.Email NVARCHAR(254). */
export const emailSchema = z.string().trim().email("Enter a valid email address.").max(254);

/** Time-range validation matching DoctorWorkingHour CHECK (EndTime > StartTime). */
export const workingHourRangeSchema = z
  .object({
    startTime: z.string().regex(/^\d{2}:\d{2}(:\d{2})?$/, "Invalid start time (HH:MM)."),
    endTime: z.string().regex(/^\d{2}:\d{2}(:\d{2})?$/, "Invalid end time (HH:MM)."),
  })
  .refine((data) => data.endTime > data.startTime, {
    message: "End time must be strictly after start time.",
    path: ["endTime"],
  });
