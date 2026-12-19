/**
 * Canonical MediConnect TypeScript contracts aligned with Database Design v2.0
 * and FastAPI /api/v1/ schemas.
 */

export type RoleName = "SuperAdmin" | "HospitalAdmin" | "Doctor" | "Patient";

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

export type AccountStatus = "Active" | "Disabled" | "Pending";

export type HospitalStatus = "Active" | "Inactive" | "Suspended" | "Pending";

export interface HospitalMembershipSummary {
  hospital_id: number;
  hospital_code: string;
  hospital_name: string;
  hospital_status: HospitalStatus;
  role: RoleName;
  is_active: boolean;
}

export interface CurrentPrincipal {
  user_id?: number;
  subject_id: string;
  identity_provider: IdentityProvider;
  roles: RoleName[];
  email: string | null;
  display_name: string | null;
  account_status?: AccountStatus;
  mfa_verified: boolean;
  patient_id?: number | null;
  doctor_id?: number | null;
  hospital_memberships?: HospitalMembershipSummary[];
}

export interface PatientRegistrationRequest {
  first_name: string;
  last_name: string;
  privacy_notice_accepted: boolean;
  sms_reminders_consent?: boolean;
  email_reminders_consent?: boolean;
}

export interface PatientRegistrationResponse {
  user_id: number;
  patient_id: number;
  subject_id: string;
  identity_provider: IdentityProvider;
  email: string | null;
  display_name: string;
  account_status: AccountStatus;
  roles: RoleName[];
  already_registered: boolean;
}

export interface PatientProfile {
  patient_id: number;
  user_id: number;
  first_name: string;
  last_name: string;
  date_of_birth: string | null;
  phone: string | null;
  is_active: boolean;
  created_at: string;
  updated_at: string;
}

export interface PatientProfileUpdateRequest {
  first_name?: string;
  last_name?: string;
  date_of_birth?: string | null;
  phone?: string | null;
}

export type ConsentType = "PrivacyNotice" | "SmsReminders" | "EmailReminders";

export interface ConsentRecord {
  consent_id: number;
  patient_id: number;
  consent_type: ConsentType;
  policy_version: string;
  is_granted: boolean;
  recorded_at: string;
}

export interface PatientConsentsResponse {
  patient_id: number;
  current_preferences: Record<string, boolean>;
  history: ConsentRecord[];
}

export interface PatientConsentUpdateRequest {
  sms_reminders_consent?: boolean;
  email_reminders_consent?: boolean;
  policy_version?: string;
}

export interface AdminDashboardKpis {
  total_doctors: number;
  active_doctors: number;
  total_departments: number;
  total_specializations: number;
  upcoming_appointments: number;
  todays_appointments: number;
}

export interface DepartmentDoctorCount {
  department_id: number;
  department_name: string;
  is_active: boolean;
  doctor_count: number;
}

export interface AppointmentTrendPoint {
  trend_date: string;
  label: string;
  total_appointments: number;
}

export interface OperationalOverview {
  total_slots: number;
  available_slots: number;
  reserved_slots: number;
  blocked_slots: number;
  pending_doctors: number;
  active_departments: number;
  active_specializations: number;
  waiting_list_entries: number;
}

export interface AdminDashboardResponse {
  generated_at_utc: string;
  kpis: AdminDashboardKpis;
  doctors_by_department: DepartmentDoctorCount[];
  appointment_trends: AppointmentTrendPoint[];
  operational_overview: OperationalOverview;
}

export interface HospitalProfile {
  name: string;
  registration_number: string;
}

export interface HospitalContact {
  email: string;
  phone: string;
}

export interface HospitalAddress {
  line1: string;
  line2: string | null;
  city: string;
  state: string;
  country: string;
  postal_code: string;
}

export interface HospitalConfigurationUpsertRequest {
  profile: HospitalProfile;
  contact: HospitalContact;
  address: HospitalAddress;
}

export interface HospitalConfigurationResponse {
  is_configured: boolean;
  is_active: boolean;
  is_complete: boolean;
  missing_required_fields: string[];
  profile: HospitalProfile | null;
  contact: HospitalContact | null;
  address: HospitalAddress | null;
  last_updated_at: string | null;
}

export interface HospitalConfigurationValidationResponse {
  valid: boolean;
  is_complete: boolean;
  errors: ErrorDetail[];
}

export interface DepartmentResponse {
  department_id: number;
  hospital_id: number;
  department_name: string;
  description: string | null;
  is_active: boolean;
}

export interface DepartmentListResponse {
  items: DepartmentResponse[];
  total: number;
  page: number;
  page_size: number;
  total_pages: number;
  active_count: number;
  inactive_count: number;
}

export interface DepartmentCreateRequest {
  department_name: string;
  description?: string | null;
}

export interface DepartmentUpdateRequest {
  department_name?: string;
  description?: string | null;
}

export interface SpecializationResponse {
  specialization_id: number;
  hospital_id: number;
  specialization_name: string;
  is_active: boolean;
}

export interface SpecializationListResponse {
  items: SpecializationResponse[];
  total: number;
  page: number;
  page_size: number;
  total_pages: number;
  active_count: number;
  inactive_count: number;
}

export interface SpecializationCreateRequest {
  specialization_name: string;
}

export interface TimeSeriesPoint {
  label: string;
  count: number;
}

export interface StatusBreakdownItem {
  status: string;
  count: number;
}

export interface PlatformDashboardResponse {
  total_hospitals: number;
  active_hospitals: number;
  pending_hospitals: number;
  inactive_hospitals: number;
  suspended_hospitals: number;
  total_users: number;
  active_users: number;
  super_admin_count: number;
  hospital_admin_count: number;
  active_hospital_memberships: number;
  total_doctors: number;
  total_patients: number;
  global_specializations_count: number;
  recent_audit_events_count: number;
  hospital_status_distribution: StatusBreakdownItem[];
  hospital_growth: TimeSeriesPoint[];
  user_registrations: TimeSeriesPoint[];
  recent_hospitals: PlatformHospitalSummary[];
  recent_audit_events: AuditLogItem[];
  recent_security_events: AuditLogItem[];
}

export interface PlatformHospitalSummary {
  hospital_id: number;
  hospital_code: string;
  hospital_name: string;
  registration_number: string;
  hospital_status: HospitalStatus;
  created_at: string;
  updated_at: string;
}

export interface PlatformHospitalDepartmentItem {
  department_id: number;
  department_name: string;
  description: string | null;
  is_active: boolean;
}

export interface PlatformHospitalSpecializationItem {
  specialization_id: number;
  specialization_name: string;
  is_active: boolean;
}

export interface PlatformHospitalDetailResponse extends PlatformHospitalSummary {
  active_admin_count: number;
  department_count: number;
  specialization_count: number;
  doctor_count: number;
  configuration_summary: Record<string, string>;
  administrators: PlatformHospitalAdminMembershipItem[];
  departments: PlatformHospitalDepartmentItem[];
  specializations: PlatformHospitalSpecializationItem[];
  audit_history: AuditLogItem[];
}

export interface PlatformHospitalListResponse {
  items: PlatformHospitalSummary[];
  total: number;
  page: number;
  page_size: number;
  total_pages: number;
}

export interface PlatformHospitalCreateRequest {
  hospital_code: string;
  hospital_name: string;
  registration_number: string;
  hospital_status?: HospitalStatus;
}

export interface PlatformHospitalUpdateRequest {
  hospital_name?: string;
  registration_number?: string;
  hospital_status?: HospitalStatus;
}

export interface PlatformUserSummary {
  user_id: number;
  email: string;
  display_name: string;
  identity_provider: string;
  account_status: string;
  identity_linked: boolean;
  is_active: boolean;
  roles: string[];
  created_at: string;
}

export interface PlatformUserDetailResponse extends PlatformUserSummary {
  memberships: PlatformHospitalAdminMembershipItem[];
  audit_history: AuditLogItem[];
}

export interface PlatformUserListResponse {
  items: PlatformUserSummary[];
  total: number;
  page: number;
  page_size: number;
  total_pages: number;
}

export interface PlatformHospitalAdminMembershipItem {
  membership_id: number;
  hospital_id: number;
  hospital_code: string;
  hospital_name: string;
  user_id: number;
  email: string;
  display_name: string;
  account_status: string;
  invitation_status: "PendingInvitation" | "Active" | "Suspended";
  identity_linked: boolean;
  is_active: boolean;
  created_at: string;
}

export interface PlatformHospitalAdminInviteRequest {
  hospital_id: number;
  full_name: string;
  work_email: string;
  external_subject_id?: string | null;
}

export interface PlatformHospitalAdminInviteResponse {
  membership: PlatformHospitalAdminMembershipItem;
  invitation_status: "PendingInvitation" | "Active";
  email_delivery_status: "not_configured";
  email_delivery_note: string;
}

export interface PlatformLinkAdminIdentityRequest {
  external_subject_id: string;
}

export interface PlatformHospitalAdminListResponse {
  items: PlatformHospitalAdminMembershipItem[];
  total: number;
  page: number;
  page_size: number;
  total_pages: number;
}

export interface PlatformAssignHospitalAdminRequest {
  hospital_id: number;
  user_id: number;
}

export interface PlatformSpecializationItem {
  specialization_id: number;
  specialization_name: string;
  is_active: boolean;
  hospital_count: number;
}

export interface PlatformSpecializationListResponse {
  items: PlatformSpecializationItem[];
  total: number;
  page: number;
  page_size: number;
  total_pages: number;
}

export interface PlatformSpecializationCreateRequest {
  specialization_name: string;
}

export interface PlatformSpecializationUpdateRequest {
  specialization_name?: string;
  is_active?: boolean;
}

export interface AuditLogItem {
  audit_event_id: number;
  actor_user_id: number | null;
  event_type: string;
  entity_name: string;
  entity_id: string | null;
  event_summary: string;
  occurred_at: string;
  hospital_id: number | null;
}

export interface AuditLogListResponse {
  items: AuditLogItem[];
  total: number;
  page: number;
  page_size: number;
  total_pages: number;
}

export interface RoleCatalogItem {
  role_id: number;
  role_name: string;
  description: string;
  user_count: number;
  permissions: string[];
}

export interface PlatformRolesResponse {
  roles: RoleCatalogItem[];
  recent_role_events: AuditLogItem[];
}

export interface PlatformReportsResponse {
  generated_at_utc: string;
  hospital_status_breakdown: StatusBreakdownItem[];
  role_distribution: StatusBreakdownItem[];
  onboarding_funnel: StatusBreakdownItem[];
  hospital_registrations: TimeSeriesPoint[];
  user_registrations: TimeSeriesPoint[];
  recent_hospitals: PlatformHospitalSummary[];
  recent_memberships: PlatformHospitalAdminMembershipItem[];
}

export interface PlatformSettingsResponse {
  app_name: string;
  app_version: string;
  environment: string;
  auth_mode: string;
  db_auth_mode: string;
  db_rls_enabled: boolean;
  mfa_required_for_admin_and_doctor: boolean;
  email_delivery_configured: boolean;
  self_assign_superadmin_allowed: boolean;
}

export interface PlatformNotificationItem {
  notification_id: string;
  category: "hospital" | "onboarding" | "security" | "audit";
  severity: "info" | "warning" | "critical";
  title: string;
  description: string;
  occurred_at: string;
  target_path: string;
}

export interface PlatformNotificationsResponse {
  items: PlatformNotificationItem[];
  total: number;
}

export interface PlatformSystemHealthResponse {
  api_status: "ok" | "degraded";
  database_status: "connected" | "unavailable";
  database_latency_ms: number | null;
  app_version: string;
  environment: string;
  auth_mode: string;
  db_rls_enabled: boolean;
  email_delivery_status: "not_configured" | "configured";
  checked_at_utc: string;
}
