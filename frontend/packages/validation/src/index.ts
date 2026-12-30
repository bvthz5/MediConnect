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
  gender: z.string().trim().max(30).optional().or(z.literal("")),
  preferred_language: z.string().trim().max(40).optional().or(z.literal("")),
  address_line1: z.string().trim().max(250).optional().or(z.literal("")),
  address_line2: z.string().trim().max(250).optional().or(z.literal("")),
  city: z.string().trim().max(100).optional().or(z.literal("")),
  district: z.string().trim().max(100).optional().or(z.literal("")),
  state: z.string().trim().max(100).optional().or(z.literal("")),
  postal_code: z.string().trim().max(20).optional().or(z.literal("")),
  country: z.string().trim().max(100).optional().or(z.literal("")),
  emergency_contact_name: z.string().trim().max(150).optional().or(z.literal("")),
  emergency_contact_relationship: z.string().trim().max(60).optional().or(z.literal("")),
  emergency_contact_phone: z
    .string()
    .trim()
    .max(20, "Emergency phone must be 20 characters or fewer.")
    .refine((val) => val === "" || PHONE_REGEX.test(val), {
      message: "Enter a valid emergency contact phone number.",
    })
    .optional()
    .or(z.literal("")),
  blood_group: z.string().trim().max(10).optional().or(z.literal("")),
  known_allergies_note: z.string().trim().max(1000).optional().or(z.literal("")),
  chronic_conditions_note: z.string().trim().max(1000).optional().or(z.literal("")),
  current_medications_note: z.string().trim().max(1000).optional().or(z.literal("")),
});

export type PatientProfileFormValues = z.infer<typeof patientProfileFormSchema>;

const HOSPITAL_PHONE_REGEX = /^\+?[0-9][0-9\-\s()]{5,18}[0-9]$/;

const requiredTextField = (label: string, min: number, max: number) =>
  z
    .string()
    .trim()
    .min(min, `${label} must be at least ${min} characters.`)
    .max(max, `${label} must be at most ${max} characters.`);

/** Hospital Configuration form schema matching PUT/POST /api/v1/hospital/configuration. */
export const hospitalConfigurationFormSchema = z.object({
  profile: z.object({
    name: requiredTextField("Hospital name", 2, 150),
    registration_number: requiredTextField("Registration number", 2, 80),
  }),
  contact: z.object({
    email: z
      .string()
      .trim()
      .min(5, "Hospital contact email is required.")
      .max(254, "Email must be 254 characters or fewer.")
      .email("Enter a valid official email address."),
    phone: z
      .string()
      .trim()
      .min(7, "Telephone number must be at least 7 characters.")
      .max(20, "Telephone number must be 20 characters or fewer.")
      .refine((val) => HOSPITAL_PHONE_REGEX.test(val), {
        message: "Enter a valid telephone number (e.g. +1 555 234 5678).",
      }),
  }),
  address: z.object({
    line1: requiredTextField("Address line 1", 2, 250),
    line2: z
      .string()
      .trim()
      .max(250, "Address line 2 must be at most 250 characters.")
      .optional()
      .or(z.literal("")),
    city: requiredTextField("City", 2, 100),
    state: requiredTextField("State", 2, 100),
    country: requiredTextField("Country", 2, 100),
    postal_code: requiredTextField("Postal code", 2, 20),
  }),
});

export type HospitalConfigurationFormValues = z.infer<typeof hospitalConfigurationFormSchema>;

/** Hospital-scoped Department create/edit form schema. */
export const departmentFormSchema = z.object({
  department_name: z
    .string()
    .trim()
    .min(2, "Department name must be at least 2 characters.")
    .max(100, "Department name must be 100 characters or fewer."),
  description: z
    .string()
    .trim()
    .max(300, "Description must be 300 characters or fewer.")
    .optional()
    .or(z.literal("")),
});

export type DepartmentFormValues = z.infer<typeof departmentFormSchema>;

/** Hospital-scoped Specialization add form schema. */
export const specializationFormSchema = z.object({
  specialization_name: z
    .string()
    .trim()
    .min(2, "Specialization name must be at least 2 characters.")
    .max(100, "Specialization name must be 100 characters or fewer."),
});

export type SpecializationFormValues = z.infer<typeof specializationFormSchema>;
