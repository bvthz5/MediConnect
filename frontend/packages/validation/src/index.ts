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

const PHONE_REGEX = /^\+?[0-9][0-9\-\s()]{6,18}[0-9]$/;

/** Patient demographic profile update schema matching PATCH /api/v1/patients/me. */
export const patientProfileFormSchema = z.object({
  first_name: z
    .string()
    .trim()
    .min(1, "First name is required.")
    .max(100, "First name must be 100 characters or fewer."),
  last_name: z
    .string()
    .trim()
    .min(1, "Last name is required.")
    .max(100, "Last name must be 100 characters or fewer."),
  date_of_birth: z
    .string()
    .trim()
    .refine((val) => val === "" || dateOfBirthSchema.safeParse(val).success, {
      message: "Date of birth must be YYYY-MM-DD and cannot be in the future.",
    })
    .refine((val) => val === "" || val >= "1900-01-01", {
      message: "Date of birth must be on or after 1900-01-01.",
    }),
  phone: z
    .string()
    .trim()
    .max(20, "Phone number must be 20 characters or fewer.")
    .refine((val) => val === "" || PHONE_REGEX.test(val), {
      message: "Enter a valid phone number (e.g. +91 98765 43210).",
    }),
});

export type PatientProfileFormValues = z.infer<typeof patientProfileFormSchema>;
