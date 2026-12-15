/**
 * Canonical MediConnect TypeScript contracts aligned with Database Design v2.0
 * and FastAPI /api/v1/ schemas.
 */

export type RoleName = "Admin" | "Doctor" | "Patient";

export type IdentityProvider = "EntraID" | "EntraExternalID";

export type DoctorStatus = "Pending" | "Active" | "Inactive";

export type SlotStatus = "Available" | "Reserved" | "Blocked";

export type AppointmentMode = "InPerson" | "Online";

export type AppointmentStatus = "Booked" | "Completed" | "Cancelled" | "NoShow";

export type WaitingListStatus = "Waiting" | "Notified" | "Fulfilled" | "Cancelled";

export type ConsultationStatus = "Open" | "Completed";

export type PrescriptionStatus = "Issued" | "Amended" | "Withdrawn";

export type TelehealthSessionStatus = "Scheduled" | "Started" | "Completed" | "Failed";

export type NotificationChannel = "SMS" | "Email";

export type NotificationStatus = "Queued" | "Sent" | "Failed" | "Cancelled";

export interface ErrorDetail {
  field: string | null;
  message: string;
  code: string | null;
}

export interface ErrorEnvelope {
  error: string;
  message: string;
  status_code: number;
  correlation_id: string | null;
  details: ErrorDetail[];
}

export interface PaginationMeta {
  page: number;
  page_size: number;
  total_items: number;
  total_pages: number;
  has_next: boolean;
  has_previous: boolean;
}

export interface PaginatedResponse<T> {
  items: T[];
  meta: PaginationMeta;
}

export interface ModuleManifestItem {
  name: string;
  owned_tables: string[];
}

export interface ApiHealthResponse {
  status: string;
  service: string;
  version: string;
  environment: string;
  api_version: string;
  timestamp_utc: string;
  registered_modules: ModuleManifestItem[];
}

export interface CurrentPrincipal {
  subject_id: string;
  identity_provider: IdentityProvider;
  roles: RoleName[];
  email: string | null;
  display_name: string | null;
  mfa_verified: boolean;
}
