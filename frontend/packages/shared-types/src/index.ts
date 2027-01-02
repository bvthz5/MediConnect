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
  graph_error_code?: string | null;
  graph_http_status?: number | null;
  graph_request_id?: string | null;
  graph_correlation_id?: string | null;
  retryable?: boolean | null;
  submitted?: boolean | null;
  invitation_id?: number | null;
  graph_invitation_id?: string | null;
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

export type AccountStatus = "Active" | "Disabled" | "Pending" | "Suspended" | "Deprovisioned";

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
  mfa_required?: boolean;
  patient_id?: number | null;
  doctor_id?: number | null;
  hospital_memberships?: HospitalMembershipSummary[];
  auth_method?: "entra" | "dev_mock" | "local_password" | "google_oauth";
  must_change_password?: boolean;
}

export interface DoctorPasswordLoginRequest {
  email: string;
  password: string;
}

export interface DoctorPasswordLoginResponse {
  access_token: string;
  token_type: "bearer";
  expires_in: number;
  must_change_password: boolean;
  user_id: number;
  email: string;
  display_name: string;
  auth_method: "local_password" | "google_oauth";
  mfa_verified?: boolean;
  mfa_required?: boolean;
}

export type DoctorActivationTokenState =
  | "valid"
  | "expired"
  | "revoked"
  | "consumed"
  | "invalid";

export interface DoctorActivationStatusResponse {
  status: DoctorActivationTokenState;
  email_masked: string | null;
  hospital_name: string | null;
  doctor_name: string | null;
  expires_at: string | null;
  allowed_auth_methods?: string[];
  detail: string;
}

export interface DoctorGoogleOAuthConfigResponse {
  enabled: boolean;
}

export interface DoctorGoogleOAuthAuthorizeResponse {
  authorize_url: string;
  state: string;
}

export interface DoctorGoogleOAuthCallbackRequest {
  code: string;
  state: string;
}

export interface DoctorMfaStatusResponse {
  mfa_state: "NOT_REQUIRED" | "NOT_ENROLLED" | "ENROLLMENT_PENDING" | "VERIFIED";
  mfa_verified: boolean;
  totp_enrolled: boolean;
  recovery_codes_remaining: number;
}

export interface DoctorMfaEnrollResponse {
  factor_type: "TOTP";
  secret: string;
  otpauth_uri: string;
  status: "ENROLLMENT_PENDING" | "VERIFIED";
}

export interface DoctorMfaVerifyRequest {
  code: string;
}

export interface DoctorMfaRecoveryRequest {
  recovery_code: string;
}

export interface DoctorMfaVerifyResponse {
  status: "mfa_verified";
  access_token: string;
  token_type: "bearer";
  expires_in: number;
  mfa_verified: boolean;
  recovery_codes?: string[] | null;
  message: string;
}

export interface DoctorActivateAccountRequest {
  token: string;
  password: string;
  confirm_password: string;
}

export interface DoctorActivateAccountResponse {
  status: "activated";
  email: string;
  hospital_name: string | null;
  message: string;
}

export interface DoctorChangePasswordRequest {
  current_password: string;
  new_password: string;
  confirm_password: string;
}

export interface DoctorChangePasswordResponse {
  status: "password_updated";
  access_token: string;
  token_type: "bearer";
  expires_in: number;
  must_change_password: boolean;
  message: string;
}

export interface DoctorForgotPasswordRequest {
  email: string;
}

export interface DoctorResetPasswordRequest {
  token: string;
  new_password: string;
  confirm_password: string;
}

export interface DoctorGenericMessageResponse {
  status: string;
  message: string;
}

export interface DoctorLinkLocalPasswordRequest {
  new_password: string;
  confirm_password: string;
}

export interface DoctorLinkLocalPasswordResponse {
  status: "local_password_linked";
  email: string;
  entra_oid_preserved: boolean;
  message: string;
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
  gender?: string | null;
  preferred_language?: string | null;
  address_line1?: string | null;
  address_line2?: string | null;
  city?: string | null;
  district?: string | null;
  state?: string | null;
  postal_code?: string | null;
  country?: string | null;
  emergency_contact_name?: string | null;
  emergency_contact_relationship?: string | null;
  emergency_contact_phone?: string | null;
  blood_group?: string | null;
  known_allergies_note?: string | null;
  chronic_conditions_note?: string | null;
  current_medications_note?: string | null;
  onboarding_completed?: boolean;
  onboarding_completed_at?: string | null;
  profile_completion?: number;
  is_active: boolean;
  created_at: string;
  updated_at: string;
}

export interface PatientProfileUpdateRequest {
  first_name?: string;
  last_name?: string;
  date_of_birth?: string | null;
  phone?: string | null;
  gender?: string | null;
  preferred_language?: string | null;
  address_line1?: string | null;
  address_line2?: string | null;
  city?: string | null;
  district?: string | null;
  state?: string | null;
  postal_code?: string | null;
  country?: string | null;
  emergency_contact_name?: string | null;
  emergency_contact_relationship?: string | null;
  emergency_contact_phone?: string | null;
  blood_group?: string | null;
  known_allergies_note?: string | null;
  chronic_conditions_note?: string | null;
  current_medications_note?: string | null;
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

export interface HospitalIdentityInfo {
  hospital_id: number;
  hospital_code: string;
  hospital_name: string;
  registration_number: string;
  hospital_status: string;
}

export interface PartialHospitalContact {
  email?: string | null;
  phone?: string | null;
}

export interface PartialHospitalAddress {
  line1?: string | null;
  line2?: string | null;
  city?: string | null;
  state?: string | null;
  country?: string | null;
  postal_code?: string | null;
}

export interface HospitalConfigurationDraftRequest {
  contact?: PartialHospitalContact | null;
  address?: PartialHospitalAddress | null;
}

export interface HospitalConfigurationResponse {
  is_configured: boolean;
  is_active: boolean;
  is_complete: boolean;
  completion_percentage?: number;
  missing_required_fields: string[];
  hospital_identity?: HospitalIdentityInfo | null;
  profile: HospitalProfile | null;
  contact: HospitalContact | PartialHospitalContact | null;
  address: HospitalAddress | PartialHospitalAddress | null;
  last_updated_at: string | null;
}

export interface HospitalConfigurationValidationResponse {
  valid: boolean;
  is_complete: boolean;
  errors: ErrorDetail[];
}

export interface DepartmentRef {
  department_id: number;
  department_name: string;
  is_active: boolean;
}

export interface SpecializationRef {
  specialization_id: number;
  specialization_name: string;
  is_active: boolean;
}

export interface DepartmentResponse {
  department_id: number;
  hospital_id: number;
  department_name: string;
  description: string | null;
  is_active: boolean;
  doctor_count?: number;
  associated_specializations?: SpecializationRef[];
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

export type SpecializationSourceType = "Global" | "HospitalLocal";

export interface SpecializationResponse {
  specialization_id: number;
  hospital_id: number;
  specialization_name: string;
  description?: string | null;
  source_type?: SpecializationSourceType;
  is_active: boolean;
  doctor_count?: number;
  departments?: DepartmentRef[];
}

export interface GlobalSpecializationCatalogItem {
  specialization_id: number;
  specialization_name: string;
  is_active: boolean;
  adopted: boolean;
  hospital_is_active: boolean | null;
}

export interface GlobalSpecializationCatalogResponse {
  items: GlobalSpecializationCatalogItem[];
  total: number;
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
  specialization_id?: number;
  specialization_name?: string;
  description?: string | null;
  is_active?: boolean;
  department_ids?: number[];
}

export interface SpecializationUpdateRequest {
  specialization_name?: string;
  description?: string | null;
  is_active?: boolean;
  department_ids?: number[];
}

export interface TimeSeriesPoint {
  label: string;
  count: number;
}

export interface StatusBreakdownItem {
  status: string;
  count: number;
}

export type AuditOutcome = "Success" | "Denied" | "Failure";

export type HealthState = "healthy" | "degraded" | "unavailable" | "not_configured";

export interface PlatformHealthSnapshot {
  overall_status: "healthy" | "degraded" | "unavailable";
  api_status: "healthy" | "degraded";
  database_status: "healthy" | "unavailable";
  database_latency_ms: number | null;
  auth_mode: string;
  mfa_enforced: boolean;
  db_rls_enabled: boolean;
  email_delivery_status: "configured" | "not_configured";
  checked_at_utc: string;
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
  pending_admin_invitations?: number;
  total_doctors: number;
  active_doctors?: number;
  total_departments?: number;
  active_departments?: number;
  total_patients: number;
  global_specializations_count: number;
  recent_audit_events_count: number;
  hospital_status_distribution: StatusBreakdownItem[];
  hospital_growth: TimeSeriesPoint[];
  user_registrations: TimeSeriesPoint[];
  recent_hospitals: PlatformHospitalSummary[];
  recent_audit_events: AuditLogItem[];
  recent_security_events: AuditLogItem[];
  operational_health?: PlatformHealthSnapshot | null;
}

export interface PlatformHospitalSummary {
  hospital_id: number;
  hospital_code: string;
  hospital_name: string;
  registration_number: string;
  hospital_status: HospitalStatus;
  created_at: string;
  updated_at: string;
  active_admin_count?: number;
  department_count?: number;
  doctor_count?: number;
  specialization_count?: number;
}

export interface PlatformHospitalDepartmentItem {
  department_id: number;
  department_name: string;
  description: string | null;
  is_active: boolean;
  doctor_count?: number;
}

export interface PlatformHospitalSpecializationItem {
  specialization_id: number;
  specialization_name: string;
  is_active: boolean;
  global_is_active?: boolean;
}

export interface PlatformHospitalDoctorItem {
  doctor_id: number;
  user_id: number;
  first_name: string;
  last_name: string;
  display_name: string;
  email: string;
  professional_registration_no: string;
  doctor_status: DoctorStatus | string;
  global_doctor_status: DoctorStatus | string;
  account_status: AccountStatus | string;
  is_online_enabled: boolean;
  membership_active: boolean;
  joined_at: string;
  departments: string[];
  specializations: string[];
}

export interface PlatformHospitalConfigurationItem {
  config_key: string;
  config_value: string;
  description: string | null;
  updated_at: string | null;
}

export interface PlatformHospitalOperationalStats {
  active_admins: number;
  pending_admins: number;
  active_departments: number;
  inactive_departments: number;
  active_doctors: number;
  pending_doctors: number;
  inactive_doctors: number;
  active_specializations: number;
  enrolled_patients: number;
  total_appointments: number;
  upcoming_appointments: number;
  available_slots: number;
  reserved_slots: number;
}

export interface PlatformHospitalDependencySummary {
  can_delete: boolean;
  departments: number;
  doctors: number;
  memberships: number;
  patients: number;
  appointments: number;
  pending_invitations?: number;
  audit_events: number;
  reason: string | null;
}

export interface PlatformHospitalDetailResponse extends PlatformHospitalSummary {
  active_admin_count: number;
  department_count: number;
  specialization_count: number;
  doctor_count: number;
  configuration_summary: Record<string, string>;
  configuration_items?: PlatformHospitalConfigurationItem[];
  administrators: PlatformHospitalAdminMembershipItem[];
  departments: PlatformHospitalDepartmentItem[];
  doctors?: PlatformHospitalDoctorItem[];
  specializations: PlatformHospitalSpecializationItem[];
  operational_stats?: PlatformHospitalOperationalStats;
  dependencies?: PlatformHospitalDependencySummary;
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

export interface PlatformUserHospitalMembershipItem {
  membership_id: number;
  hospital_id: number;
  hospital_code: string;
  hospital_name: string;
  hospital_status: string;
  role_name: string;
  is_active: boolean;
  created_at: string;
}

export interface PlatformUserSummary {
  user_id: number;
  email: string;
  display_name: string;
  identity_provider: string;
  external_subject_id?: string;
  account_status: string;
  identity_linked: boolean;
  is_active: boolean;
  roles: string[];
  hospital_count?: number;
  primary_membership_id?: number | null;
  primary_membership_role?: string | null;
  has_doctor_profile?: boolean;
  has_patient_profile?: boolean;
  last_activity_at?: string | null;
  created_at: string;
  entra_cleanup_status?: string | null;
  entra_cleanup_detail?: string | null;
}

export interface PlatformUserDetailResponse extends PlatformUserSummary {
  doctor_id?: number | null;
  patient_id?: number | null;
  last_sign_in_supported?: boolean;
  memberships: PlatformHospitalAdminMembershipItem[];
  all_memberships?: PlatformUserHospitalMembershipItem[];
  audit_history: AuditLogItem[];
}

export interface PlatformUserListResponse {
  items: PlatformUserSummary[];
  total: number;
  page: number;
  page_size: number;
  total_pages: number;
}

export interface PlatformUserActionReasonRequest {
  reason?: string | null;
}

export interface PlatformUserDeprovisionRequest {
  confirm: boolean;
  reason: string;
  delete_from_entra?: boolean;
}

export interface PlatformPendingInvitationDeleteRequest {
  confirm: boolean;
  reason: string;
  delete_from_entra?: boolean;
}

export interface PlatformPendingInvitationDeleteResponse {
  deleted: boolean;
  membership_id: number;
  hospital_id: number;
  user_id: number;
  user_deleted: boolean;
  invitations_deleted: number;
  entra_cleanup_status: string;
  entra_cleanup_detail?: string | null;
  entra_http_status?: number | null;
}

export interface PlatformPendingAccountDeleteResponse {
  deleted: boolean;
  user_id: number;
  user_deleted: boolean;
  doctor_deleted: boolean;
  invitations_deleted: number;
  memberships_deleted: number;
  entra_cleanup_status: string;
  entra_cleanup_detail?: string | null;
  entra_http_status?: number | null;
}

export interface PlatformEntraUserStatusResponse {
  user_id: number;
  entra_oid_masked?: string | null;
  status: string;
  account_enabled?: boolean | null;
  http_status?: number | null;
  required_permission?: string | null;
  detail?: string | null;
}

export interface PlatformHospitalStatusActionRequest {
  reason?: string | null;
}

export interface PlatformUserRestoreRequest {
  reason: string;
  membership_ids: number[];
}

export interface PlatformUserRoleAssignRequest {
  role_name: RoleName;
}

export type PlatformInvitationRecordStatus =
  | "Pending"
  | "Accepted"
  | "Expired"
  | "Revoked"
  | "Failed";

export type PlatformInvitationStatus =
  | "PendingInvitation"
  | "Active"
  | "Suspended"
  | "Deprovisioned"
  | "Expired"
  | "Revoked"
  | "Failed";

export type PlatformInvitationDeliveryStatus =
  | "not_configured"
  | "graph_request_accepted"
  | "invitation_created"
  | "invitation_redeemed"
  | "account_provisioned"
  | "membership_active"
  | "delivery_failed";

export type PlatformInvitationLifecycleStage =
  | "Created"
  | "Delivery Pending"
  | "Invitation Sent"
  | "Delivery Failed"
  | "Invitation Redeemed"
  | "Identity Verified"
  | "Membership Active"
  | "Suspended"
  | "Deprovisioned"
  | "Expired"
  | "Revoked";

export type PlatformEntraInvitationState =
  | "NotSubmitted"
  | "SubmissionFailed"
  | "Submitted"
  | "Redeemed"
  | "Revoked"
  | "Expired";

export type PlatformEmailDeliveryState =
  | "NotSent"
  | "NotConfigured"
  | "Pending"
  | "Sent"
  | "Failed"
  | "GraphNative";

export type PlatformRedemptionState =
  | "NotApplicable"
  | "Pending"
  | "Redeemed"
  | "Expired"
  | "Revoked";

export type PlatformEmailTemplateKey =
  | "hospital_admin_invitation"
  | "doctor_invitation"
  | "welcome"
  | "invitation_reminder"
  | "account_suspended"
  | "account_activated"
  | "invitation_revoked";

export interface PlatformHospitalAdminMembershipItem {
  membership_id: number;
  invitation_id?: number | null;
  hospital_id: number;
  hospital_code: string;
  hospital_name: string;
  role_name?: string;
  user_id: number;
  email: string;
  display_name: string;
  account_status: string;
  invitation_status: PlatformInvitationStatus;
  invitation_record_status?: PlatformInvitationRecordStatus | null;
  membership_status?: "Active" | "Inactive";
  entra_identity_status?: "Verified" | "PendingVerification";
  lifecycle_stage?: PlatformInvitationLifecycleStage;
  delivery_status?: PlatformInvitationDeliveryStatus;
  delivery_detail?: string | null;
  failure_guidance?: string | null;
  graph_invitation_id?: string | null;
  invited_user_entra_oid_masked?: string | null;
  graph_redemption_status?: string | null;
  entra_invitation_status?: PlatformEntraInvitationState;
  email_delivery_state?: PlatformEmailDeliveryState;
  redemption_status?: PlatformRedemptionState;
  graph_request_id?: string | null;
  graph_correlation_id?: string | null;
  graph_error_code?: string | null;
  tenant_invitations_blocked?: boolean;
  email_provider?: string | null;
  email_provider_message_id?: string | null;
  email_delivery_detail?: string | null;
  can_resubmit_entra?: boolean;
  can_resend_branded_email?: boolean;
  redirect_url?: string | null;
  expires_at?: string | null;
  send_count?: number;
  last_sent_at?: string | null;
  redeemed_at?: string | null;
  revoked_at?: string | null;
  identity_linked: boolean;
  is_active: boolean;
  created_at: string;
}

export interface PlatformInvitationEmailResendResponse {
  membership: PlatformHospitalAdminMembershipItem;
  email_sent: boolean;
  email_provider: string;
  email_delivery_state: PlatformEmailDeliveryState;
  provider_message_id?: string | null;
  detail: string;
}

export interface PlatformInvitationRedemptionCheckResponse {
  membership: PlatformHospitalAdminMembershipItem;
  directory_status: string;
  redemption_status: PlatformRedemptionState;
  entra_oid_masked?: string | null;
  detail?: string | null;
}

export interface PlatformEmailTemplateCatalogItem {
  template_key: PlatformEmailTemplateKey;
  label: string;
  eyebrow: string;
}

export interface PlatformEmailProviderStatusResponse {
  provider: string;
  configured: boolean;
  branded_html_enabled: boolean;
  sender_name: string;
  sender_address?: string | null;
  connection_status: string;
  detail: string;
  available_templates: PlatformEmailTemplateCatalogItem[];
}

export interface PlatformGraphCircuitBreakerStatusResponse {
  enabled: boolean;
  state: "CLOSED" | "OPEN" | "HALF_OPEN";
  tenant_configured: boolean;
  opened_at?: string | null;
  next_probe_at?: string | null;
  last_failure_category?: string | null;
  last_http_status?: number | null;
  last_graph_request_id?: string | null;
  consecutive_failures: number;
  probe_in_flight: boolean;
  reset_at?: string | null;
  updated_at?: string | null;
  note?: string | null;
}

export interface PlatformEmailTemplatePreviewRequest {
  template_key: PlatformEmailTemplateKey;
  recipient_name?: string | null;
  hospital_name?: string | null;
  hospital_code?: string | null;
  role_name?: string | null;
  inviter_name?: string | null;
}

export interface PlatformEmailTemplatePreviewResponse {
  template_key: PlatformEmailTemplateKey;
  subject: string;
  html_body: string;
  plain_body: string;
  is_sample_preview: boolean;
  rendering_status: "rendered";
}

export interface PlatformEmailTestSendRequest {
  template_key: PlatformEmailTemplateKey;
  recipient_email: string;
  confirm_send: boolean;
}

export interface PlatformEmailTestSendResponse {
  template_key: PlatformEmailTemplateKey;
  provider: string;
  provider_configured: boolean;
  sender_address?: string | null;
  connection_status: string;
  rendering_status: string;
  submission_status: string;
  provider_message_id?: string | null;
  detail: string;
}

export interface PlatformHospitalAdminInviteRequest {
  hospital_id: number;
  full_name: string;
  email?: string;
  work_email?: string;
  phone_number?: string;
  auth_method?: "local_password_google" | "microsoft_graph_b2b";
}

export interface PlatformHospitalAdminInviteResponse {
  membership: PlatformHospitalAdminMembershipItem;
  invitation_status: PlatformInvitationStatus;
  lifecycle_stage?: PlatformInvitationLifecycleStage;
  email_delivery_status: PlatformInvitationDeliveryStatus;
  email_delivery_note: string;
  graph_http_status?: number | null;
}

export interface HospitalAdminInvitationAcceptResponse {
  invitation_id: number;
  membership_id: number;
  hospital_id: number;
  hospital_code: string;
  hospital_name: string;
  user_id: number;
  email: string;
  display_name: string;
  roles: RoleName[];
  invitation_status: "Accepted";
  delivery_status: string;
  already_accepted: boolean;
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

export interface PlatformSpecializationHospitalUsage {
  hospital_id: number;
  hospital_code: string;
  hospital_name: string;
  is_active: boolean;
}

export interface PlatformSpecializationItem {
  specialization_id: number;
  specialization_name: string;
  description?: string | null;
  source_type?: SpecializationSourceType;
  hospital_id?: number | null;
  hospital_code?: string | null;
  hospital_name?: string | null;
  is_active: boolean;
  hospital_count: number;
  active_hospital_count?: number;
  doctor_count?: number;
  hospitals?: PlatformSpecializationHospitalUsage[];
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
  actor_display_name?: string | null;
  actor_email?: string | null;
  event_type: string;
  entity_name: string;
  entity_id: string | null;
  event_summary: string;
  occurred_at: string;
  hospital_id: number | null;
  hospital_code?: string | null;
  hospital_name?: string | null;
  correlation_id?: string | null;
  outcome?: AuditOutcome;
}

export interface AuditLogListResponse {
  items: AuditLogItem[];
  total: number;
  page: number;
  page_size: number;
  total_pages: number;
  available_event_types?: string[];
  available_entity_names?: string[];
}

export interface RoleCatalogItem {
  role_id: number;
  role_name: string;
  description: string;
  user_count: number;
  permissions: string[];
  scope?: "Platform" | "Hospital" | "Self-Service";
  identity_provider?: string;
  mfa_required?: boolean;
  portal?: string;
  restrictions?: string;
}

export interface PlatformRoleAssignmentItem {
  user_id: number;
  display_name: string;
  email: string;
  identity_provider: string;
  account_status: string;
  roles: string[];
  hospital_scopes: string[];
  is_current_user: boolean;
}

export interface PlatformRolesResponse {
  roles: RoleCatalogItem[];
  role_assignments?: PlatformRoleAssignmentItem[];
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

export interface SchemaVerificationStatus {
  status: HealthState;
  schemas_verified: boolean;
  tables_verified: boolean;
  procedures_verified: boolean;
  roles_verified: boolean;
  detail: string | null;
}

export interface AuthProviderHealth {
  status: HealthState;
  auth_mode: string;
  staff_entra_configured: boolean;
  patient_entra_configured: boolean;
  mfa_required_for_workforce: boolean;
  self_assign_superadmin_allowed: boolean;
  detail: string | null;
}

export interface ServiceHealthItem {
  name: string;
  category: "core" | "messaging" | "integration" | "background";
  status: HealthState;
  detail: string;
}

export interface SafeEnvironmentInfo {
  app_name: string;
  app_version: string;
  environment: string;
  db_auth_mode: string;
  db_rls_enabled: boolean;
  default_hospital_timezone: string;
  registered_modules_count: number;
  registered_modules: string[];
}

export interface PlatformSystemHealthResponse {
  overall_status?: "healthy" | "degraded" | "unavailable";
  api_status: "ok" | "degraded";
  database_status: "connected" | "unavailable";
  database_latency_ms: number | null;
  alembic_revision?: string | null;
  alembic_head?: string | null;
  migration_status?: HealthState;
  schema_verification?: SchemaVerificationStatus | null;
  auth_provider?: AuthProviderHealth | null;
  services?: ServiceHealthItem[];
  safe_environment?: SafeEnvironmentInfo | null;
  app_version: string;
  environment: string;
  auth_mode: string;
  db_rls_enabled: boolean;
  email_delivery_status: "not_configured" | "configured";
  checked_at_utc: string;
}

// ---------------------------------------------------------------------------
// SuperAdmin Clinical Directory Contracts
// ---------------------------------------------------------------------------

export interface PlatformDepartmentItem {
  department_id: number;
  hospital_id: number;
  hospital_code: string;
  hospital_name: string;
  department_name: string;
  description: string | null;
  is_active: boolean;
  doctor_count: number;
  active_doctor_count: number;
}

export interface PlatformDepartmentListResponse {
  items: PlatformDepartmentItem[];
  total: number;
  page: number;
  page_size: number;
  total_pages: number;
  active_count: number;
  inactive_count: number;
}

export interface PlatformDepartmentAssignedDoctorItem {
  doctor_id: number;
  user_id: number;
  first_name: string;
  last_name: string;
  display_name: string;
  email: string;
  professional_registration_no: string;
  doctor_status: string;
  hospital_doctor_status: string;
  account_status: string;
  is_online_enabled: boolean;
  specializations: string[];
}

export interface PlatformDepartmentDetailResponse extends PlatformDepartmentItem {
  assigned_doctors: PlatformDepartmentAssignedDoctorItem[];
  can_delete: boolean;
  delete_block_reason: string | null;
  department_head_supported: boolean;
  department_code_supported: boolean;
  audit_history: AuditLogItem[];
}

export interface PlatformDepartmentCreateRequest {
  hospital_id: number;
  department_name: string;
  description?: string | null;
}

export interface PlatformDepartmentUpdateRequest {
  department_name?: string;
  description?: string | null;
}

export interface PlatformDoctorAffiliationItem {
  hospital_doctor_id: number;
  hospital_id: number;
  hospital_code: string;
  hospital_name: string;
  doctor_status: DoctorStatus | string;
  is_online_enabled: boolean;
  membership_active: boolean;
  joined_at: string;
}

export interface PlatformDoctorDepartmentAssignmentItem {
  department_id: number;
  department_name: string;
  hospital_id: number;
  hospital_code: string;
  hospital_name: string;
  is_active: boolean;
}

export interface PlatformDoctorSpecializationAssignmentItem {
  specialization_id: number;
  specialization_name: string;
  is_active: boolean;
}

export interface PlatformDoctorWorkingHourItem {
  working_hour_id: number;
  hospital_id: number;
  hospital_name: string;
  day_of_week: number;
  start_time: string;
  end_time: string;
  is_active: boolean;
}

export interface PlatformDoctorLeaveItem {
  leave_id: number;
  hospital_id: number;
  hospital_name: string;
  start_date: string;
  end_date: string;
  leave_reason: string | null;
  is_active: boolean;
}

export interface PlatformDoctorScheduleSummary {
  total_slots: number;
  available_slots: number;
  reserved_slots: number;
  blocked_slots: number;
  booked_appointments: number;
  completed_appointments: number;
  cancelled_appointments: number;
}

export interface PlatformDoctorSummary {
  doctor_id: number;
  user_id: number;
  first_name: string;
  last_name: string;
  display_name: string;
  email: string;
  identity_provider: string;
  external_subject_id: string;
  identity_linked: boolean;
  account_status: string;
  professional_registration_no: string;
  profile_summary: string | null;
  has_profile_photo?: boolean;
  profile_photo_url?: string | null;
  is_online_enabled: boolean;
  doctor_status: DoctorStatus | string;
  activated_at: string | null;
  created_at: string;
  affiliations: PlatformDoctorAffiliationItem[];
  departments: PlatformDoctorDepartmentAssignmentItem[];
  specializations: PlatformDoctorSpecializationAssignmentItem[];
}

export interface PlatformDoctorDetailResponse extends PlatformDoctorSummary {
  working_hours: PlatformDoctorWorkingHourItem[];
  leaves: PlatformDoctorLeaveItem[];
  schedule_summary: PlatformDoctorScheduleSummary;
  audit_history: AuditLogItem[];
}

export interface PlatformDoctorListResponse {
  items: PlatformDoctorSummary[];
  total: number;
  page: number;
  page_size: number;
  total_pages: number;
  active_count: number;
  pending_count: number;
  inactive_count: number;
}

export interface PlatformDoctorCreateRequest {
  first_name: string;
  last_name: string;
  professional_registration_no: string;
  profile_summary?: string | null;
  is_online_enabled?: boolean;
  doctor_status?: DoctorStatus;
  existing_user_id?: number | null;
  work_email?: string | null;
  external_subject_id?: string | null;
  hospital_id?: number | null;
  department_ids?: number[];
  specialization_ids?: number[];
}

export interface PlatformDoctorUpdateRequest {
  first_name?: string;
  last_name?: string;
  professional_registration_no?: string;
  profile_summary?: string | null;
  is_online_enabled?: boolean;
}

export interface PlatformDoctorAffiliationCreateRequest {
  hospital_id: number;
  doctor_status?: DoctorStatus;
  is_online_enabled?: boolean;
}

export interface PlatformDoctorAffiliationUpdateRequest {
  doctor_status?: DoctorStatus;
  is_online_enabled?: boolean;
  membership_active?: boolean;
}

export interface PlatformHospitalSpecializationAdoptionItem {
  specialization_id: number;
  specialization_name: string;
  global_is_active: boolean;
  adopted: boolean;
  hospital_is_active: boolean;
  hospital_doctor_count: number;
}

export interface PlatformHospitalSpecializationAdoptionResponse {
  hospital_id: number;
  hospital_code: string;
  hospital_name: string;
  items: PlatformHospitalSpecializationAdoptionItem[];
  adopted_count: number;
  active_count: number;
}

// ---------------------------------------------------------------------------
// HospitalAdmin Operations Workspace Contracts (/api/v1/hospital/*)
// ---------------------------------------------------------------------------

export type HospitalStaffRole = "HospitalAdmin" | "Doctor";
export type AppointmentOperationalStatus = "Booked" | "Completed" | "Cancelled" | "NoShow";

export interface HospitalUpcomingAppointmentItem {
  appointment_id: number;
  slot_id: number;
  slot_date: string;
  start_time: string;
  end_time: string;
  doctor_id: number;
  doctor_name: string;
  department_name: string | null;
  patient_id: number;
  patient_name: string;
  medical_record_number: string | null;
  appointment_mode: AppointmentMode | string;
  appointment_status: AppointmentOperationalStatus | string;
  created_at: string;
}

export interface HospitalDoctorAvailabilityItem {
  doctor_id: number;
  full_name: string;
  doctor_status: DoctorStatus | string;
  is_online_enabled: boolean;
  department_names: string[];
  working_days_count: number;
  on_leave_today: boolean;
  available_slots_7d: number;
}

export interface HospitalPendingTaskItem {
  task_id: string;
  category: "configuration" | "staff" | "doctors" | "schedules";
  severity: "info" | "warning" | "critical";
  title: string;
  description: string;
  target_path: string;
  count: number;
}

export interface HospitalOperationsOverviewResponse {
  hospital_id: number;
  hospital_code: string;
  hospital_name: string;
  registered_patients: number;
  pending_staff_invitations: number;
  available_doctors_today: number;
  doctors_with_schedules: number;
  upcoming_holidays_count: number;
  active_leaves_count: number;
  configuration_complete: boolean;
  completed_appointments?: number;
  cancelled_appointments?: number;
  pending_appointments?: number;
  upcoming_appointments: HospitalUpcomingAppointmentItem[];
  doctor_availability: HospitalDoctorAvailabilityItem[];
  recent_activity: AuditLogItem[];
  pending_tasks: HospitalPendingTaskItem[];
  generated_at_utc: string;
}

export interface HospitalNotificationItem {
  notification_id: string;
  category: "staff" | "doctors" | "schedules" | "configuration" | "audit";
  severity: "info" | "warning" | "critical";
  title: string;
  description: string;
  occurred_at: string;
  target_path: string;
}

export interface HospitalNotificationsResponse {
  items: HospitalNotificationItem[];
  total: number;
}

export interface HospitalDoctorDepartmentRef {
  department_id: number;
  department_name: string;
  is_active: boolean;
}

export interface HospitalDoctorSpecializationRef {
  specialization_id: number;
  specialization_name: string;
  is_active: boolean;
}

export interface HospitalDoctorSummary {
  doctor_id: number;
  user_id: number;
  hospital_doctor_id: number;
  first_name: string;
  last_name: string;
  full_name: string;
  professional_registration_no: string;
  profile_summary: string | null;
  email: string | null;
  account_status: string;
  identity_linked: boolean;
  doctor_status: DoctorStatus | string;
  is_online_enabled: boolean;
  joined_at: string;
  departments: HospitalDoctorDepartmentRef[];
  specializations: HospitalDoctorSpecializationRef[];
  working_hours_count: number;
  upcoming_appointments_count: number;
  membership_id?: number | null;
  invitation_status?: PlatformInvitationStatus | null;
  delivery_status?: PlatformInvitationDeliveryStatus | null;
  delivery_detail?: string | null;
}

export interface HospitalDoctorWorkingHourItem {
  working_hour_id: number;
  doctor_id: number;
  doctor_name: string;
  day_of_week: number;
  start_time: string;
  end_time: string;
  is_active: boolean;
}

export interface HospitalDoctorLeaveItem {
  leave_id: number;
  doctor_id: number;
  doctor_name: string;
  start_date: string;
  end_date: string;
  leave_reason: string | null;
  is_active: boolean;
}

export interface HospitalDoctorDetailResponse extends HospitalDoctorSummary {
  working_hours: HospitalDoctorWorkingHourItem[];
  leaves: HospitalDoctorLeaveItem[];
  total_slots: number;
  available_slots: number;
  reserved_slots: number;
  booked_appointments: number;
  completed_appointments: number;
}

export interface HospitalDoctorListResponse {
  items: HospitalDoctorSummary[];
  total: number;
  page: number;
  page_size: number;
  total_pages: number;
}

export type DoctorAuthMethodOption = "local_password" | "google_oauth" | "entra_b2b";

export interface HospitalDoctorCreateRequest {
  first_name: string;
  last_name: string;
  professional_registration_no: string;
  email: string;
  profile_summary?: string | null;
  is_online_enabled?: boolean;
  doctor_status?: DoctorStatus;
  department_ids?: number[];
  specialization_ids?: number[];
  send_invitation?: boolean;
  auth_method?: "entra_b2b" | "local_password";
  auth_methods?: DoctorAuthMethodOption[];
}

export interface HospitalDoctorUpdateRequest {
  first_name?: string;
  last_name?: string;
  professional_registration_no?: string;
  profile_summary?: string | null;
  is_online_enabled?: boolean;
  doctor_status?: DoctorStatus;
}

export interface HospitalStaffMemberItem {
  membership_id: number;
  user_id: number;
  email: string;
  display_name: string;
  role_name: HospitalStaffRole | string;
  account_status: string;
  invitation_status: PlatformInvitationStatus;
  delivery_status: PlatformInvitationDeliveryStatus;
  delivery_detail: string | null;
  graph_invitation_id: string | null;
  expires_at: string | null;
  send_count: number;
  last_sent_at: string | null;
  identity_linked: boolean;
  is_active: boolean;
  created_at: string;
}

export interface HospitalStaffListResponse {
  items: HospitalStaffMemberItem[];
  total: number;
  page: number;
  page_size: number;
  total_pages: number;
}

export interface HospitalStaffInviteRequest {
  full_name: string;
  email: string;
  role_name: HospitalStaffRole;
}

export interface HospitalStaffInviteResponse {
  member: HospitalStaffMemberItem;
  invitation_status: PlatformInvitationStatus;
  email_delivery_status: PlatformInvitationDeliveryStatus;
  email_delivery_note: string;
}

export interface WorkingHourCreateRequest {
  doctor_id: number;
  day_of_week: number;
  start_time: string;
  end_time: string;
  is_active?: boolean;
}

export interface WorkingHourUpdateRequest {
  day_of_week?: number;
  start_time?: string;
  end_time?: string;
  is_active?: boolean;
}

export interface DoctorLeaveCreateRequest {
  doctor_id: number;
  start_date: string;
  end_date: string;
  leave_reason?: string | null;
}

export interface HospitalHolidayItem {
  holiday_id: number;
  holiday_date: string;
  holiday_name: string;
  is_active: boolean;
}

export interface HospitalHolidayCreateRequest {
  holiday_date: string;
  holiday_name: string;
}

export interface AppointmentSlotItem {
  slot_id: number;
  doctor_id: number;
  doctor_name: string;
  slot_date: string;
  start_time: string;
  end_time: string;
  slot_status: string;
}

export interface SlotGenerateRequest {
  doctor_id: number;
  start_date: string;
  end_date: string;
  slot_duration_minutes?: number;
}

export interface SlotGenerateResponse {
  doctor_id: number;
  created_count: number;
  skipped_count: number;
}

export interface HospitalScheduleBundleResponse {
  working_hours: HospitalDoctorWorkingHourItem[];
  leaves: HospitalDoctorLeaveItem[];
  holidays: HospitalHolidayItem[];
  slots: AppointmentSlotItem[];
}

export type AvailabilityRequestTypeValue =
  | "PlannedUnavailability"
  | "EmergencyUnavailability"
  | "TemporaryScheduleChange";

export type AvailabilityRequestStatusValue =
  | "Pending"
  | "Approved"
  | "Rejected"
  | "EmergencyReported"
  | "Resolved"
  | "Withdrawn";

export interface HospitalAvailabilityRequestAffectedAppointmentItem {
  appointment_id: number;
  patient_id: number;
  patient_name: string;
  medical_record_number: string | null;
  slot_id: number;
  slot_date: string;
  start_time: string;
  end_time: string;
  appointment_mode: string;
  appointment_status: string;
}

export interface HospitalAvailabilityRequestWaitingListItem {
  waiting_list_id: number;
  patient_id: number;
  patient_name: string;
  medical_record_number: string | null;
  preferred_date: string;
  entry_status: string;
  queue_position: number;
  created_at: string;
}

export interface HospitalAvailabilityRequestItem {
  request_id: number;
  doctor_id: number;
  doctor_name: string;
  registration_no: string;
  hospital_id: number;
  request_type: AvailabilityRequestTypeValue | string;
  request_date: string;
  start_at: string;
  end_at: string;
  is_full_day: boolean;
  reason: string;
  request_status: AvailabilityRequestStatusValue | string;
  submitted_at: string;
  reviewed_by_user_id: number | null;
  reviewed_by_name: string | null;
  reviewed_at: string | null;
  admin_comment: string | null;
  updated_at: string;
  blocked_slots_count: number;
  affected_booked_appointments_count: number;
  affected_waiting_list_count: number;
}

export interface HospitalAvailabilityRequestSummary {
  pending_count: number;
  emergency_reported_count: number;
  approved_count: number;
  rejected_count: number;
  resolved_count: number;
  withdrawn_count: number;
}

export interface HospitalAvailabilityRequestListResponse {
  hospital_timezone: string;
  items: HospitalAvailabilityRequestItem[];
  summary: HospitalAvailabilityRequestSummary;
}

export interface HospitalAvailabilityRequestImpactResponse {
  request: HospitalAvailabilityRequestItem;
  affected_appointments: HospitalAvailabilityRequestAffectedAppointmentItem[];
  affected_waiting_list: HospitalAvailabilityRequestWaitingListItem[];
  alternative_slots: HospitalRescheduleSlotItem[];
}

export interface HospitalAvailabilityRequestReviewRequest {
  decision: "approve" | "reject" | "resolve";
  admin_comment?: string | null;
  block_overlapping_slots?: boolean | null;
}

export interface HospitalAvailabilityRequestReviewResponse {
  request: HospitalAvailabilityRequestItem;
  blocked_slots_created: number;
  preserved_slots_count: number;
  affected_booked_appointments_count: number;
  affected_waiting_list_count: number;
  message: string;
}

export interface HospitalAppointmentListResponse {
  items: HospitalUpcomingAppointmentItem[];
  total: number;
  page: number;
  page_size: number;
  total_pages: number;
}

export interface HospitalAppointmentDetailResponse extends HospitalUpcomingAppointmentItem {
  doctor_registration_no: string;
  patient_email: string | null;
  updated_at: string;
}

export interface HospitalAppointmentStatusUpdateRequest {
  appointment_status: "Completed" | "Cancelled" | "NoShow";
  reason?: string | null;
}

export interface HospitalPatientSummary {
  patient_id: number;
  hospital_patient_id: number;
  medical_record_number: string | null;
  first_name: string;
  last_name: string;
  full_name: string;
  email: string | null;
  date_of_birth: string | null;
  is_active: boolean;
  enrolled_at: string;
  appointment_count: number;
  upcoming_appointments_count: number;
}

export interface HospitalPatientConsentFlag {
  consent_type: string;
  is_granted: boolean;
  policy_version: string;
  updated_at: string;
}

export interface HospitalPatientDetailResponse extends HospitalPatientSummary {
  restricted_clinical_phi_redacted: boolean;
  consents: HospitalPatientConsentFlag[];
  recent_appointments: HospitalUpcomingAppointmentItem[];
}

export interface HospitalPatientListResponse {
  items: HospitalPatientSummary[];
  total: number;
  page: number;
  page_size: number;
  total_pages: number;
}

export interface HospitalPatientUpdateRequest {
  medical_record_number?: string | null;
  is_active?: boolean;
}

export interface StatusCountBucket {
  label: string;
  count: number;
}

export interface DailyVolumePoint {
  date_label: string;
  booked: number;
  completed: number;
  cancelled: number;
  no_show: number;
}

export interface DepartmentPerformanceRow {
  department_id: number;
  department_name: string;
  is_active: boolean;
  doctor_count: number;
  booked_appointments: number;
  completed_appointments: number;
  cancelled_appointments: number;
}

export interface DoctorUtilizationRow {
  doctor_id: number;
  doctor_name: string;
  doctor_status: string;
  total_slots: number;
  reserved_slots: number;
  available_slots: number;
  utilization_pct: number;
  completed_appointments: number;
  no_show_appointments: number;
}

export interface HospitalReportsResponse {
  hospital_id: number;
  hospital_code: string;
  hospital_name: string;
  days: number;
  total_appointments: number;
  completed_appointments: number;
  cancelled_appointments: number;
  no_show_appointments: number;
  completion_rate_pct: number;
  no_show_rate_pct: number;
  slot_utilization_pct: number;
  registered_patients: number;
  active_doctors: number;
  status_distribution: StatusCountBucket[];
  mode_distribution: StatusCountBucket[];
  daily_volume: DailyVolumePoint[];
  department_performance: DepartmentPerformanceRow[];
  doctor_utilization: DoctorUtilizationRow[];
  generated_at_utc: string;
}

export type WaitingListStatusValue = "Waiting" | "Notified" | "Fulfilled" | "Cancelled";

export interface HospitalWaitingListItem {
  waiting_list_id: number;
  patient_id: number;
  patient_name: string;
  medical_record_number: string | null;
  doctor_id: number;
  doctor_name: string;
  preferred_date: string;
  entry_status: WaitingListStatusValue;
  created_at: string;
}

export interface HospitalWaitingListResponse {
  items: HospitalWaitingListItem[];
  total: number;
  page: number;
  page_size: number;
  total_pages: number;
}

export interface HospitalWaitingListCreateRequest {
  patient_id: number;
  doctor_id: number;
  preferred_date: string;
}

export interface HospitalWaitingListUpdateRequest {
  entry_status: WaitingListStatusValue;
}

export interface HospitalWaitingListPromoteRequest {
  slot_id: number;
  appointment_mode?: "InPerson" | "Online";
  reason?: string | null;
}

export interface HospitalAppointmentRescheduleRequest {
  new_slot_id: number;
  reason?: string | null;
}

export interface HospitalRescheduleSlotItem {
  slot_id: number;
  doctor_id: number;
  doctor_name: string;
  slot_date: string;
  start_time: string;
  end_time: string;
  slot_status: string;
}

export interface HospitalRescheduleSlotListResponse {
  items: HospitalRescheduleSlotItem[];
}

export interface HospitalProfileResponse {
  hospital_id: number;
  hospital_code: string;
  hospital_name: string;
  registration_number: string;
  hospital_status: string;
  hospital_type: string | null;
  description: string | null;
  logo_url: string | null;
  email: string | null;
  phone: string | null;
  website: string | null;
  emergency_phone: string | null;
  emergency_email: string | null;
  line1: string | null;
  line2: string | null;
  city: string | null;
  district: string | null;
  state: string | null;
  country: string | null;
  postal_code: string | null;
  latitude: number | null;
  longitude: number | null;
  timezone: string | null;
  last_updated_at: string | null;
}

export interface HospitalProfileUpdateRequest {
  hospital_name: string;
  registration_number: string;
  hospital_type?: string | null;
  description?: string | null;
  logo_url?: string | null;
  email: string;
  phone: string;
  website?: string | null;
  emergency_phone?: string | null;
  emergency_email?: string | null;
  line1: string;
  line2?: string | null;
  city: string;
  district?: string | null;
  state: string;
  country: string;
  postal_code: string;
  latitude?: number | null;
  longitude?: number | null;
  timezone: string;
}

export interface HospitalPreferencesResponse {
  timezone: string;
  locale: string;
  date_format: "YYYY-MM-DD" | "DD/MM/YYYY" | "MM/DD/YYYY";
  opening_time: string;
  closing_time: string;
  working_days: ("Mon" | "Tue" | "Wed" | "Thu" | "Fri" | "Sat" | "Sun")[];
  default_slot_minutes: number;
  max_advance_days: number;
  cancellation_window_hours: number;
  allow_online_booking: boolean;
  allow_waiting_list: boolean;
  buffer_minutes: number;
  reminder_24h_enabled: boolean;
  reminder_1h_enabled: boolean;
  waiting_list_alerts_enabled: boolean;
  session_idle_minutes: number;
  primary_color: string;
  accent_color: string;
  last_updated_at: string | null;
}

export type HospitalPreferencesUpdateRequest = Omit<HospitalPreferencesResponse, "last_updated_at">;

export type NameChangeRequestStatusValue =
  | "Draft"
  | "Pending"
  | "UnderReview"
  | "Approved"
  | "Rejected"
  | "Cancelled";

export interface HospitalNameChangeRequestItem {
  request_id: number;
  hospital_id: number;
  hospital_code: string;
  requested_by_user_id: number;
  requested_by_name: string;
  requested_by_email: string;
  current_hospital_name: string;
  proposed_hospital_name: string;
  reason: string;
  supporting_document_ref: string | null;
  request_status: NameChangeRequestStatusValue;
  reviewed_by_user_id: number | null;
  reviewed_by_name: string | null;
  decision_reason: string | null;
  reviewed_at: string | null;
  created_at: string;
  updated_at: string;
}

export interface HospitalNameChangeRequestListResponse {
  items: HospitalNameChangeRequestItem[];
  total: number;
}

export interface HospitalNameChangeRequestCreate {
  proposed_hospital_name: string;
  reason: string;
  supporting_document_ref?: string | null;
  save_as_draft?: boolean;
}

export interface PlatformNameChangeRequestListResponse {
  items: HospitalNameChangeRequestItem[];
  total: number;
  page: number;
  page_size: number;
  total_pages: number;
}

export interface NameChangeDecisionRequest {
  decision_reason: string;
}

export interface DoctorGoogleLinkResponse {
  status: "google_linked";
  email: string;
  message: string;
}

export interface DoctorMfaRecoveryRegenerateResponse {
  status: "recovery_codes_regenerated";
  recovery_codes: string[];
  message: string;
}

export interface DoctorSelfDepartmentRef {
  department_id: number;
  department_name: string;
  is_active: boolean;
}

export interface DoctorSelfSpecializationRef {
  specialization_id: number;
  specialization_name: string;
  source_type: string;
  is_active: boolean;
}

export interface DoctorSelfProfileResponse {
  doctor_id: number;
  user_id: number;
  first_name: string;
  last_name: string;
  full_name: string;
  email: string | null;
  professional_registration_no: string;
  profile_summary: string | null;
  qualifications?: string | null;
  experience_years?: number | null;
  languages_spoken?: string | null;
  has_profile_photo?: boolean;
  account_status: string;
  doctor_status: string;
  hospital_doctor_status: string;
  is_online_enabled: boolean;
  hospital_id: number;
  hospital_code: string;
  hospital_name: string;
  joined_at: string;
  activated_at: string | null;
  departments: DoctorSelfDepartmentRef[];
  specializations: DoctorSelfSpecializationRef[];
}

export interface DoctorSelfProfileUpdateRequest {
  profile_summary?: string | null;
  qualifications?: string | null;
  experience_years?: number | null;
  languages_spoken?: string | null;
}

export interface DoctorLoginActivityItem {
  audit_event_id: number;
  event_type: string;
  event_summary: string;
  occurred_at: string;
  hospital_id: number | null;
}

export interface DoctorLoginActivityResponse {
  items: DoctorLoginActivityItem[];
  total: number;
}

export interface DoctorScheduleSettings {
  timezone: string;
  slot_duration_minutes: number;
  buffer_minutes: number;
}

export interface DoctorScheduleWorkingHourItem {
  working_hour_id: number;
  day_of_week: number;
  start_time: string;
  end_time: string;
  is_active: boolean;
}

export interface DoctorScheduleBreakItem {
  day_of_week: number;
  start_time: string;
  end_time: string;
}

export interface DoctorScheduleHolidayItem {
  holiday_id: number;
  holiday_date: string;
  holiday_name: string;
  is_active: boolean;
}

export interface DoctorScheduleLeaveItem {
  leave_id: number;
  start_date: string;
  end_date: string;
  leave_reason: string | null;
  is_active: boolean;
  approval_status: string;
}

export interface DoctorScheduleSlotItem {
  slot_id: number;
  slot_date: string;
  start_time: string;
  end_time: string;
  start_at: string;
  end_at: string;
  slot_status: string;
  appointment_mode: string | null;
}

export interface DoctorScheduleSummary {
  available_slots: number;
  booked_slots: number;
  reserved_slots: number;
  blocked_slots: number;
  holiday_days: number;
  leave_periods: number;
}

export interface DoctorScheduleResponse {
  doctor_id: number;
  hospital_id: number;
  hospital_name: string;
  date_from: string;
  date_to: string;
  settings: DoctorScheduleSettings;
  working_hours: DoctorScheduleWorkingHourItem[];
  breaks: DoctorScheduleBreakItem[];
  holidays: DoctorScheduleHolidayItem[];
  leaves: DoctorScheduleLeaveItem[];
  slots: DoctorScheduleSlotItem[];
  summary: DoctorScheduleSummary;
  request_workflow_supported: boolean;
  request_workflow_message: string;
}

export interface DoctorAvailabilityRequestCreate {
  request_type: AvailabilityRequestTypeValue;
  request_date: string;
  is_full_day: boolean;
  start_time?: string | null;
  end_time?: string | null;
  reason: string;
}

export interface DoctorAffectedAppointmentSummary {
  appointment_id: number;
  slot_id: number;
  slot_date: string;
  start_time: string;
  end_time: string;
  appointment_mode: string;
  appointment_status: string;
}

export interface DoctorAvailabilityRequestItem {
  request_id: number;
  doctor_id: number;
  hospital_id: number;
  request_type: AvailabilityRequestTypeValue | string;
  request_date: string;
  start_at: string;
  end_at: string;
  is_full_day: boolean;
  reason: string;
  request_status: AvailabilityRequestStatusValue | string;
  submitted_at: string;
  reviewed_at: string | null;
  reviewed_by_name: string | null;
  admin_comment: string | null;
  updated_at: string;
  blocked_slots_count: number;
  affected_booked_appointments_count: number;
  affected_appointments: DoctorAffectedAppointmentSummary[];
}

export interface DoctorAvailabilityRequestSummary {
  pending_count: number;
  approved_count: number;
  rejected_count: number;
  emergency_reported_count: number;
  resolved_count: number;
  withdrawn_count: number;
  total_affected_booked_appointments: number;
}

export interface DoctorAvailabilityRequestListResponse {
  doctor_id: number;
  hospital_id: number;
  hospital_timezone: string;
  items: DoctorAvailabilityRequestItem[];
  summary: DoctorAvailabilityRequestSummary;
}

export interface DoctorAvailabilityRequestActionResponse {
  request: DoctorAvailabilityRequestItem;
  blocked_slots_created: number;
  preserved_slots_count: number;
  message: string;
}

export interface DoctorWorkingHourInput {
  day_of_week: number;
  start_time: string;
  end_time: string;
  is_active?: boolean;
}

export interface DoctorWorkingHoursUpdateRequest {
  working_hours: DoctorWorkingHourInput[];
}

export interface DoctorSlotCreateRequest {
  slot_date: string;
  start_time: string;
  end_time: string;
}

export interface DoctorSlotStatusUpdateRequest {
  slot_status: "Available" | "Blocked";
}

export type DoctorAppointmentModeValue = "InPerson" | "Online";
export type DoctorAppointmentStatusValue = "Booked" | "Completed" | "Cancelled" | "NoShow";
export type DoctorMutableAppointmentStatusValue = "Completed" | "Cancelled" | "NoShow";

export interface DoctorAppointmentItem {
  appointment_id: number;
  slot_id: number;
  slot_date: string;
  start_time: string;
  end_time: string;
  start_at: string;
  end_at: string;
  doctor_id: number;
  hospital_id: number;
  hospital_name: string;
  department_name: string | null;
  patient_id: number;
  patient_name: string;
  medical_record_number: string | null;
  appointment_mode: string;
  appointment_status: string;
  created_at: string;
  updated_at: string;
}

export interface DoctorAppointmentStatusCounts {
  booked: number;
  completed: number;
  cancelled: number;
  no_show: number;
}

export interface DoctorAppointmentListResponse {
  items: DoctorAppointmentItem[];
  total: number;
  page: number;
  page_size: number;
  total_pages: number;
  status_counts: DoctorAppointmentStatusCounts;
}

export interface DoctorAppointmentStatusUpdateRequest {
  appointment_status: DoctorMutableAppointmentStatusValue;
  reason?: string | null;
}

export interface DoctorEntitledPatientSummary {
  patient_id: number;
  first_name: string;
  last_name: string;
  full_name: string;
  medical_record_number: string | null;
  date_of_birth: string | null;
  is_active: boolean;
  enrolled_at: string;
  appointment_count: number;
  upcoming_appointments_count: number;
  last_visit_at: string | null;
}

export interface DoctorEntitledPatientListResponse {
  items: DoctorEntitledPatientSummary[];
  total: number;
  page: number;
  page_size: number;
  total_pages: number;
}

export interface DoctorPatientAppointmentItem {
  appointment_id: number;
  slot_id: number;
  slot_date: string;
  start_time: string;
  end_time: string;
  start_at: string;
  end_at: string;
  appointment_mode: string;
  appointment_status: string;
  is_upcoming: boolean;
}

export interface DoctorPatientConsultationNoteItem {
  note_id: number;
  version_no: number;
  author_doctor_id: number;
  author_doctor_name: string;
  note_text: string;
  created_at: string;
}

export interface DoctorPatientConsultationItem {
  consultation_id: number;
  appointment_id: number;
  doctor_id: number;
  doctor_name: string;
  consultation_status: string;
  started_at: string;
  completed_at: string | null;
  notes: DoctorPatientConsultationNoteItem[];
}

export interface DoctorPatientPrescriptionItemDetail {
  prescription_item_id: number;
  medication_name: string;
  dosage: string;
  frequency: string;
  duration: string | null;
  instructions: string | null;
  display_order: number;
}

export interface DoctorPatientPrescriptionItem {
  prescription_id: number;
  prescription_number: string;
  consultation_id: number;
  doctor_id: number;
  doctor_name: string;
  prescription_status: string;
  prescribed_at: string;
  supersedes_prescription_id: number | null;
  items: DoctorPatientPrescriptionItemDetail[];
}

export interface DoctorPatientDocumentItem {
  medical_document_id: number;
  consultation_id: number | null;
  document_type: string;
  original_file_name: string;
  content_type: string;
  uploaded_at: string;
  is_released: boolean;
}

export interface DoctorEntitledPatientDetailResponse extends DoctorEntitledPatientSummary {
  hospital_id: number;
  hospital_name: string;
  appointments: DoctorPatientAppointmentItem[];
  consultations: DoctorPatientConsultationItem[];
  prescriptions: DoctorPatientPrescriptionItem[];
  released_documents: DoctorPatientDocumentItem[];
  clinical_schema_notes: string;
}

export interface ConsultationNoteItem {
  note_id: number;
  consultation_id: number;
  version_no: number;
  note_status?: "Draft" | "Finalized" | "Amended";
  amended_from_note_id?: number | null;
  amendment_reason?: string | null;
  author_doctor_id: number;
  author_doctor_name: string;
  note_text: string;
  symptoms: string | null;
  clinical_observations: string | null;
  assessment_notes: string | null;
  subjective?: string | null;
  objective?: string | null;
  assessment?: string | null;
  plan?: string | null;
  created_at: string;
  updated_at?: string | null;
}

export interface EligibleConsultationAppointmentItem {
  appointment_id: number;
  slot_id: number;
  slot_date: string;
  start_time: string;
  end_time: string;
  start_at: string;
  end_at: string;
  patient_id: number;
  patient_name: string;
  medical_record_number: string | null;
  date_of_birth: string | null;
  appointment_mode: string;
  appointment_status: string;
}

export interface DoctorConsultationSummary {
  consultation_id: number;
  appointment_id: number;
  patient_id: number;
  patient_name: string;
  medical_record_number: string | null;
  date_of_birth: string | null;
  doctor_id: number;
  doctor_name: string;
  hospital_id: number;
  hospital_name: string;
  appointment_mode: string;
  appointment_status: string;
  slot_date: string;
  start_time: string;
  end_time: string;
  consultation_status: ConsultationStatus | string;
  started_at: string;
  completed_at: string | null;
  note_count: number;
  latest_note_version: number | null;
  latest_note_preview: string | null;
}

export interface DoctorConsultationStatusCounts {
  open: number;
  completed: number;
}

export interface DoctorConsultationListResponse {
  items: DoctorConsultationSummary[];
  total: number;
  page: number;
  page_size: number;
  total_pages: number;
  status_counts: DoctorConsultationStatusCounts;
}

export interface DoctorConsultationDetailResponse extends DoctorConsultationSummary {
  notes: ConsultationNoteItem[];
  previous_consultations: DoctorConsultationSummary[];
}

export interface DoctorConsultationStartRequest {
  appointment_id: number;
  symptoms?: string | null;
  clinical_observations?: string | null;
  assessment_notes?: string | null;
  note_text?: string | null;
}

export interface DoctorConsultationNoteCreateRequest {
  symptoms?: string | null;
  clinical_observations?: string | null;
  assessment_notes?: string | null;
  subjective?: string | null;
  objective?: string | null;
  assessment?: string | null;
  plan?: string | null;
  note_text?: string | null;
  note_status?: "Draft" | "Finalized";
}

export interface DoctorConsultationNoteDraftUpdateRequest {
  symptoms?: string | null;
  clinical_observations?: string | null;
  assessment_notes?: string | null;
  subjective?: string | null;
  objective?: string | null;
  assessment?: string | null;
  plan?: string | null;
  note_text?: string | null;
  expected_updated_at?: string | null;
}

export interface DoctorConsultationNoteAmendRequest {
  symptoms?: string | null;
  clinical_observations?: string | null;
  assessment_notes?: string | null;
  subjective?: string | null;
  objective?: string | null;
  assessment?: string | null;
  plan?: string | null;
  note_text?: string | null;
  amendment_reason: string;
}

export interface DoctorConsultationCompleteRequest {
  completion_summary?: string | null;
  digital_attestation?: boolean;
  attestation_statement?: string | null;
}

export interface PrescriptionItemInput {
  medication_name: string;
  dosage: string;
  frequency: string;
  duration?: string | null;
  instructions?: string | null;
}

export interface DoctorPrescriptionCreateRequest {
  consultation_id: number;
  items: PrescriptionItemInput[];
  safety_acknowledgement?: string | null;
}

export interface DoctorPrescriptionAmendRequest {
  items: PrescriptionItemInput[];
  amendment_reason?: string | null;
  safety_acknowledgement?: string | null;
}

export interface DoctorPrescriptionWithdrawRequest {
  withdrawal_reason?: string | null;
}

export interface DoctorPrescriptionItemResponse {
  prescription_item_id: number;
  medication_name: string;
  dosage: string;
  frequency: string;
  duration: string | null;
  instructions: string | null;
  display_order: number;
}

export interface EligiblePrescriptionConsultationItem {
  consultation_id: number;
  appointment_id: number;
  patient_id: number;
  patient_name: string;
  medical_record_number: string | null;
  date_of_birth: string | null;
  slot_date: string;
  start_time: string;
  end_time: string;
  appointment_mode: string;
  consultation_status: ConsultationStatus | string;
  started_at: string;
  completed_at: string | null;
  existing_prescription_count: number;
}

export interface DoctorPrescriptionAmendmentLink {
  prescription_id: number;
  prescription_number: string;
  prescription_status: PrescriptionStatus | string;
  prescribed_at: string;
  supersedes_prescription_id: number | null;
}

export interface DoctorPrescriptionSummary {
  prescription_id: number;
  prescription_number: string;
  consultation_id: number;
  consultation_status: ConsultationStatus | string;
  consultation_started_at: string;
  appointment_id: number;
  slot_date: string;
  start_time: string;
  end_time: string;
  appointment_mode: string;
  patient_id: number;
  patient_name: string;
  medical_record_number: string | null;
  date_of_birth: string | null;
  doctor_id: number;
  doctor_name: string;
  hospital_id: number;
  hospital_name: string;
  prescribed_at: string;
  prescription_status: PrescriptionStatus | string;
  supersedes_prescription_id: number | null;
  item_count: number;
  items: DoctorPrescriptionItemResponse[];
}

export interface DoctorPrescriptionStatusCounts {
  issued: number;
  amended: number;
  withdrawn: number;
}

export interface DoctorPrescriptionListResponse {
  items: DoctorPrescriptionSummary[];
  total: number;
  page: number;
  page_size: number;
  total_pages: number;
  status_counts: DoctorPrescriptionStatusCounts;
}

export interface DoctorPrescriptionDetailResponse extends DoctorPrescriptionSummary {
  supersedes: DoctorPrescriptionAmendmentLink | null;
  superseded_by: DoctorPrescriptionAmendmentLink | null;
  amendment_history: DoctorPrescriptionAmendmentLink[];
}

export type InvestigationCategory = "Lab" | "Imaging";
export type InvestigationPriority = "Routine" | "Urgent" | "Stat";
export type InvestigationStatus = "Requested" | "InProgress" | "Completed" | "Cancelled";
export type MedicalDocumentType =
  | "LabReport"
  | "ImagingReport"
  | "ClinicalDocument"
  | "DischargeSummary";

export interface MedicalDocumentItem {
  medical_document_id: number;
  hospital_id: number;
  patient_id: number;
  consultation_id: number | null;
  uploaded_by_user_id: number;
  document_type: string;
  original_file_name: string;
  content_type: string;
  uploaded_at: string;
  is_released: boolean;
}

export interface InvestigationRequestCreateRequest {
  patient_id: number;
  consultation_id?: number | null;
  investigation_category: InvestigationCategory;
  test_name: string;
  clinical_indication?: string | null;
  priority?: InvestigationPriority;
}

export interface InvestigationRequestUpdateRequest {
  investigation_status?: InvestigationStatus;
  findings_summary?: string | null;
  clinical_interpretation?: string | null;
  consultation_id?: number | null;
  medical_document_id?: number | null;
}

export interface InvestigationRequestItem {
  investigation_request_id: number;
  hospital_id: number;
  patient_id: number;
  patient_name: string;
  medical_record_number: string | null;
  doctor_id: number;
  consultation_id: number | null;
  medical_document_id: number | null;
  document: MedicalDocumentItem | null;
  investigation_category: InvestigationCategory;
  test_name: string;
  clinical_indication: string | null;
  priority: InvestigationPriority;
  investigation_status: InvestigationStatus;
  findings_summary: string | null;
  clinical_interpretation: string | null;
  requested_at: string;
  completed_at: string | null;
  updated_at: string;
}

export interface InvestigationRequestListResponse {
  items: InvestigationRequestItem[];
  total: number;
  page: number;
  page_size: number;
}

export interface PatientInvestigationHistoryResponse {
  patient_id: number;
  patient_name: string;
  medical_record_number: string | null;
  investigations: InvestigationRequestItem[];
  documents: MedicalDocumentItem[];
}

export type DoctorNotificationCategory =
  | "Appointments"
  | "Schedule"
  | "Investigations"
  | "Credentials"
  | "Reminders";

export interface DoctorNotificationItem {
  notification_id: string;
  notification_type: string;
  category: DoctorNotificationCategory;
  title: string;
  message: string;
  timestamp: string;
  target_route: string;
  severity: "info" | "success" | "warning" | "danger";
  is_read?: boolean;
  read_at?: string | null;
}

export interface DoctorNotificationsResponse {
  hospital_id: number;
  total: number;
  unread_count?: number;
  items: DoctorNotificationItem[];
}

export interface DoctorNotificationReadResponse {
  marked_count: number;
  read_at: string;
}

export interface DoctorPreferenceResponse {
  hospital_id: number;
  notify_appointments: boolean;
  notify_investigations: boolean;
  notify_leave_decisions: boolean;
  notify_credentials: boolean;
  compact_schedule_view: boolean;
  preferred_language: string;
  date_format: string;
  time_format: "12h" | "24h";
  theme_preference: "light" | "dark" | "system";
  updated_at: string | null;
}

export interface DoctorPreferenceUpdateRequest {
  notify_appointments: boolean;
  notify_investigations: boolean;
  notify_leave_decisions: boolean;
  notify_credentials: boolean;
  compact_schedule_view: boolean;
  preferred_language: string;
  date_format: string;
  time_format: "12h" | "24h";
  theme_preference: "light" | "dark" | "system";
}

export interface ConsultationVolumePoint {
  period_label: string;
  count: number;
}

export interface DoctorFollowUpTrends {
  total_unique_patients: number;
  repeat_visit_patients: number;
  single_visit_patients: number;
  follow_up_rate_percent: number;
}

export interface DoctorAppointmentUtilization {
  total_appointments: number;
  booked_appointments: number;
  completed_appointments: number;
  cancelled_appointments: number;
  no_show_appointments: number;
  available_slots: number;
  booked_slots: number;
  blocked_slots: number;
  utilization_rate_percent: number;
}

export interface DoctorAnalyticsResponse {
  doctor_id: number;
  hospital_id: number;
  date_from: string;
  date_to: string;
  total_consultations: number;
  completed_consultations: number;
  open_consultations: number;
  daily_volume: ConsultationVolumePoint[];
  weekly_volume: ConsultationVolumePoint[];
  monthly_volume: ConsultationVolumePoint[];
  follow_up_trends: DoctorFollowUpTrends;
  utilization: DoctorAppointmentUtilization;
}

export type CredentialDocumentCategory =
  | "Qualification"
  | "MedicalRegistration"
  | "BoardCertificate"
  | "Other";

export type CredentialVerificationStatus = "Pending" | "Verified" | "Rejected";

export interface DoctorCredentialDocumentItem {
  credential_document_id: number;
  doctor_id: number;
  hospital_id: number;
  document_category: CredentialDocumentCategory;
  title: string;
  original_file_name: string;
  content_type: string;
  verification_status: CredentialVerificationStatus;
  uploaded_at: string;
  reviewed_at: string | null;
  reviewed_by_user_id?: number | null;
  reviewer_notes: string | null;
}

export interface DoctorCredentialDocumentListResponse {
  items: DoctorCredentialDocumentItem[];
  total: number;
}

export interface AdminCredentialDocumentItem extends DoctorCredentialDocumentItem {
  doctor_name: string;
  professional_registration_no: string;
}

export interface AdminCredentialDocumentListResponse {
  items: AdminCredentialDocumentItem[];
  total: number;
  pending_count: number;
}

export interface AdminCredentialReviewRequest {
  decision: "Verified" | "Rejected";
  reviewer_notes?: string | null;
}

export interface DoctorTelehealthSessionItem {
  appointment_id: number;
  telehealth_session_id: number | null;
  consultation_id: number | null;
  patient_id: number;
  patient_name: string;
  medical_record_number: string | null;
  slot_date: string;
  start_time: string;
  end_time: string;
  start_at: string;
  end_at: string;
  appointment_status: string;
  session_status: TelehealthSessionStatus | null;
  provider_session_ref: string | null;
  scheduled_start_at: string | null;
  started_at: string | null;
  ended_at: string | null;
  recording_enabled: boolean;
}

export interface DoctorTelehealthSessionListResponse {
  hospital_id: number;
  acs_configured: boolean;
  acs_status_message: string;
  total: number;
  items: DoctorTelehealthSessionItem[];
}

export interface DoctorTelehealthJoinTokenResponse {
  telehealth_session_id: number;
  appointment_id: number;
  provider_session_ref: string;
  acs_user_id: string;
  token: string;
  expires_on: string;
  recording_enabled: boolean;
}

export interface PatientTelehealthSessionResponse {
  telehealth_session_id: number;
  appointment_id: number;
  provider_session_ref: string;
  session_status: TelehealthSessionStatus;
  doctor_name: string;
  hospital_name: string;
  start_at: string;
  end_at: string;
  recording_enabled: boolean;
}

export interface PatientTelehealthSessionListResponse {
  total: number;
  active_incoming_call: PatientTelehealthSessionResponse | null;
  items: PatientTelehealthSessionResponse[];
}

export interface PatientAiChatTurn {
  role: "user" | "assistant";
  content: string;
}

export interface PatientAiChatRequest {
  message: string;
  history?: PatientAiChatTurn[];
}

export interface PatientAiSuggestedDoctor {
  doctor_id: number;
  doctor_name: string;
  qualifications: string | null;
  hospital_id: number;
  hospital_name: string;
  specialties: string[];
  is_online_enabled: boolean;
}

export interface PatientAiSuggestedAction {
  label: string;
  route: string;
}

export interface PatientAiChatResponse {
  reply: string;
  intent: string;
  urgency_level: "routine" | "soon" | "urgent_emergency";
  ai_engine: "azure_openai" | "openai" | "gemini" | "clinical_nlp_grounded";
  suggested_doctors: PatientAiSuggestedDoctor[];
  suggested_actions: PatientAiSuggestedAction[];
  follow_up_prompts: string[];
  disclaimer: string;
}

export interface PatientAiHealthBriefResponse {
  greeting: string;
  summary: string;
  highlights: string[];
  recommended_actions: PatientAiSuggestedAction[];
  ai_engine: "azure_openai" | "openai" | "gemini" | "clinical_nlp_grounded";
}

export interface HospitalAnnouncementItem {
  announcement_id: number;
  hospital_id: number;
  title: string;
  body: string;
  target_audience: "All" | "Doctors" | "Admins";
  priority: "Normal" | "Important" | "Urgent";
  published_at: string;
  expires_at: string | null;
}

export interface HospitalAnnouncementListResponse {
  hospital_id: number;
  total: number;
  items: HospitalAnnouncementItem[];
}

export interface ThreadMessageItem {
  message_id: number;
  thread_id: number;
  sender_user_id: number;
  sender_role: "Doctor" | "Patient";
  body: string;
  is_read: boolean;
  sent_at: string;
}

export interface DoctorMessageThreadSummary {
  thread_id: number;
  hospital_id: number;
  doctor_id: number;
  patient_id: number;
  patient_name: string;
  medical_record_number: string | null;
  consultation_id: number | null;
  subject: string;
  thread_status: "Open" | "Closed";
  unread_count: number;
  last_message_preview: string | null;
  created_at: string;
  last_message_at: string;
}

export interface DoctorMessageThreadListResponse {
  items: DoctorMessageThreadSummary[];
  total: number;
}

export interface DoctorMessageThreadDetailResponse extends DoctorMessageThreadSummary {
  messages: ThreadMessageItem[];
}

export interface DoctorMessageThreadCreateRequest {
  patient_id: number;
  consultation_id?: number | null;
  subject: string;
  initial_message: string;
}

export interface DoctorMessageSendRequest {
  body: string;
}

export type AllergyAssessmentStatus =
  | "NotAssessed"
  | "KnownAllergies"
  | "NoKnownAllergies"
  | "Unknown";

export type AllergyCategory =
  | "Medication"
  | "Food"
  | "Environmental"
  | "Biologic"
  | "Other";

export type AllergySeverity = "Mild" | "Moderate" | "Severe" | "LifeThreatening" | "Unknown";
export type AllergyVerificationStatus = "Unconfirmed" | "Confirmed" | "Refuted";

export interface PatientAllergyItem {
  allergy_id: number;
  patient_id: number;
  hospital_id: number;
  allergen_name: string;
  normalized_allergen_code: string | null;
  allergy_category: AllergyCategory;
  reaction: string | null;
  severity: AllergySeverity;
  verification_status: AllergyVerificationStatus;
  clinical_notes: string | null;
  recorded_at: string;
  created_by_doctor_id: number;
  updated_at: string;
  is_active: boolean;
}

export interface PatientAllergySummaryResponse {
  patient_id: number;
  hospital_id: number;
  allergy_status: AllergyAssessmentStatus;
  assessment_notes: string | null;
  assessed_at: string | null;
  items: PatientAllergyItem[];
}

export interface PatientAllergyCreateRequest {
  allergen_name: string;
  normalized_allergen_code?: string | null;
  allergy_category: AllergyCategory;
  reaction?: string | null;
  severity: AllergySeverity;
  verification_status: AllergyVerificationStatus;
  clinical_notes?: string | null;
}

export interface PatientAllergyUpdateRequest {
  allergen_name?: string;
  normalized_allergen_code?: string | null;
  allergy_category?: AllergyCategory;
  reaction?: string | null;
  severity?: AllergySeverity;
  verification_status?: AllergyVerificationStatus;
  clinical_notes?: string | null;
  is_active?: boolean;
}

export interface PatientAllergyStatusUpdateRequest {
  allergy_status: "NotAssessed" | "NoKnownAllergies" | "Unknown";
  clinical_notes?: string | null;
}

export interface PrescriptionSafetyWarning {
  warning_category:
    | "Allergy"
    | "AllergyStatus"
    | "AllergyCrossReactivity"
    | "DrugInteraction"
    | "DuplicateTherapy"
    | "DuplicateIngredient"
    | "Contraindication";
  severity:
    | "Mild"
    | "Moderate"
    | "Major"
    | "Severe"
    | "LifeThreatening"
    | "Contraindicated"
    | "Unknown";
  affected_medications: string[];
  explanation: string;
  clinical_source: string;
  requires_acknowledgement: boolean;
}

export interface PrescriptionSafetyScreenResponse {
  screening_complete: boolean;
  knowledge_base_status: "CONFIGURED" | "UNCONFIGURED";
  knowledge_base_source: string | null;
  knowledge_base_version: string | null;
  screened_at: string;
  allergy_status: AllergyAssessmentStatus;
  screening_notice: string | null;
  warnings: PrescriptionSafetyWarning[];
}

// ============================================================
// PATIENT PORTAL PHASE 1 AUTH, ONBOARDING, DASHBOARD & NOTIFS
// ============================================================

export interface PatientLocalRegisterRequest {
  full_name: string;
  email: string;
  password: string;
  confirm_password: string;
  privacy_consent: boolean;
  terms_consent: boolean;
}

export interface PatientLocalRegisterResponse {
  message: string;
  next_step: "email_verification" | "login";
}

export interface PatientVerifyEmailRequest {
  token: string;
}

export interface PatientVerifyEmailResponse {
  status: "verified" | "already_verified";
  message: string;
}

export interface PatientResendVerificationRequest {
  email: string;
}

export interface PatientGenericMessageResponse {
  status: string;
  message: string;
}

export interface PatientPasswordLoginRequest {
  email: string;
  password: string;
}

export interface PatientLoginResponse {
  access_token: string;
  token_type: "bearer";
  expires_in: number;
  user_id: number;
  patient_id: number;
  email: string;
  display_name: string;
  auth_method: "local_password" | "google_oauth";
  onboarding_completed: boolean;
}

export interface PatientForgotPasswordRequest {
  email: string;
}

export interface PatientResetPasswordRequest {
  token: string;
  new_password: string;
  confirm_password: string;
}

export interface PatientChangePasswordRequest {
  current_password: string;
  new_password: string;
  confirm_password: string;
}

export interface PatientChangePasswordResponse {
  access_token: string;
  token_type: "bearer";
  expires_in: number;
  message: string;
}

export interface PatientGoogleOAuthConfigResponse {
  enabled: boolean;
}

export interface PatientGoogleOAuthAuthorizeResponse {
  authorize_url: string;
  state: string;
}

export interface PatientGoogleOAuthCallbackRequest {
  code: string;
  state: string;
}

export interface PatientOnboardingRequest {
  first_name: string;
  last_name: string;
  date_of_birth: string;
  phone: string;
  gender?: string | null;
  preferred_language?: string | null;
  address_line1?: string | null;
  address_line2?: string | null;
  city?: string | null;
  district?: string | null;
  state?: string | null;
  postal_code?: string | null;
  country?: string | null;
  emergency_contact_name?: string | null;
  emergency_contact_relationship?: string | null;
  emergency_contact_phone?: string | null;
  blood_group?: string | null;
  known_allergies_note?: string | null;
  chronic_conditions_note?: string | null;
  current_medications_note?: string | null;
  privacy_notice_accepted: boolean;
  sms_reminders_consent: boolean;
  email_reminders_consent: boolean;
}

export interface PatientProfileCompletionResponse {
  percentage: number;
  onboarding_completed: boolean;
  completed_fields: string[];
  missing_fields: string[];
}

export interface PatientDashboardPatientSummary {
  patient_id: number;
  display_name: string;
  first_name: string;
  last_name: string;
  email: string | null;
  email_verified: boolean;
  onboarding_completed: boolean;
  profile_completion: number;
}

export interface PatientDashboardStatistics {
  upcoming_appointments: number;
  total_appointments: number;
  prescriptions: number;
  medical_records: number;
}

export interface PatientNextAppointmentSummary {
  appointment_id: number;
  doctor_name: string;
  hospital_name: string;
  department_name: string | null;
  scheduled_at: string;
  appointment_mode: string;
  status: string;
}

export interface PatientNotificationItem {
  notification_id: number;
  notification_type: string;
  channel: string;
  status: string;
  scheduled_at: string;
  created_at: string;
  read_at: string | null;
  is_read: boolean;
}

export interface PatientNotificationsResponse {
  unread_count: number;
  items: PatientNotificationItem[];
}

export interface PatientDashboardResponse {
  patient: PatientDashboardPatientSummary;
  statistics: PatientDashboardStatistics;
  next_appointment: PatientNextAppointmentSummary | null;
  unread_notifications_count: number;
  recent_notifications: PatientNotificationItem[];
}

export interface PatientHospitalDepartmentSummary {
  department_id: number;
  department_name: string;
  description: string | null;
}

export interface PatientHospitalSpecializationSummary {
  specialization_id: number;
  specialization_name: string;
  description: string | null;
}

export interface PatientHospitalDirectoryItem {
  hospital_id: number;
  hospital_name: string;
  hospital_type: string | null;
  logo_url: string | null;
  short_description: string | null;
  city: string | null;
  district: string | null;
  state: string | null;
  latitude?: number | null;
  longitude?: number | null;
  departments: PatientHospitalDepartmentSummary[];
  specializations: PatientHospitalSpecializationSummary[];
}

export interface PatientHospitalDirectoryFilterOptions {
  cities: string[];
  districts: string[];
  hospital_types: string[];
  departments: PatientHospitalDepartmentSummary[];
  specializations: PatientHospitalSpecializationSummary[];
}

export interface PatientHospitalDirectoryQuery {
  q?: string;
  city?: string;
  district?: string;
  hospital_type?: string;
  department_id?: number;
  specialization_id?: number;
  page?: number;
  page_size?: number;
}

export interface PatientHospitalDirectoryResponse {
  items: PatientHospitalDirectoryItem[];
  meta: PaginationMeta;
  filters: PatientHospitalDirectoryFilterOptions;
}

export interface PatientHospitalDetailResponse {
  hospital_id: number;
  hospital_name: string;
  hospital_type: string | null;
  description: string | null;
  logo_url: string | null;
  phone: string | null;
  email: string | null;
  emergency_phone?: string | null;
  website: string | null;
  line1: string | null;
  line2: string | null;
  city: string | null;
  district: string | null;
  state: string | null;
  country: string | null;
  postal_code: string | null;
  latitude?: number | null;
  longitude?: number | null;
  timezone: string;
  departments: PatientHospitalDepartmentSummary[];
  specializations: PatientHospitalSpecializationSummary[];
}

export interface PatientDoctorHospitalAffiliation {
  hospital_id: number;
  hospital_name: string;
  is_online_enabled: boolean;
}

export interface PatientDoctorDirectoryItem {
  doctor_id: number;
  full_name: string;
  qualifications: string | null;
  experience_years: number | null;
  languages_spoken: string[];
  profile_summary: string | null;
  has_profile_photo?: boolean;
  profile_photo_url?: string | null;
  is_online_enabled: boolean;
  hospitals: PatientDoctorHospitalAffiliation[];
  departments: PatientHospitalDepartmentSummary[];
  specializations: PatientHospitalSpecializationSummary[];
}

export interface PatientDoctorDirectoryFilterOptions {
  hospitals: PatientDoctorHospitalAffiliation[];
  departments: PatientHospitalDepartmentSummary[];
  specializations: PatientHospitalSpecializationSummary[];
}

export interface PatientDoctorDirectoryQuery {
  q?: string;
  hospital_id?: number;
  department_id?: number;
  specialization_id?: number;
  online_only?: boolean;
  page?: number;
  page_size?: number;
}

export interface PatientDoctorDirectoryResponse {
  items: PatientDoctorDirectoryItem[];
  meta: PaginationMeta;
  filters: PatientDoctorDirectoryFilterOptions;
}

export interface PatientDoctorDetailResponse {
  doctor_id: number;
  full_name: string;
  qualifications: string | null;
  experience_years: number | null;
  languages_spoken: string[];
  profile_summary: string | null;
  has_profile_photo?: boolean;
  profile_photo_url?: string | null;
  is_online_enabled: boolean;
  hospitals: PatientDoctorHospitalAffiliation[];
  departments: PatientHospitalDepartmentSummary[];
  specializations: PatientHospitalSpecializationSummary[];
}

export interface PatientAvailableSlotItem {
  slot_id: number;
  start_at: string;
  end_at: string;
}

export interface PatientAvailableSlotsResponse {
  doctor_id: number;
  doctor_name: string;
  hospital_id: number;
  hospital_name: string;
  timezone: string;
  is_online_enabled: boolean;
  items: PatientAvailableSlotItem[];
}

export interface PatientBookAppointmentRequest {
  hospital_id: number;
  doctor_id: number;
  slot_id: number;
  appointment_mode: "InPerson" | "Online";
}

export interface PatientCancelAppointmentRequest {
  reason?: string | null;
}

export interface PatientAppointmentItem {
  appointment_id: number;
  hospital_id: number;
  hospital_name: string;
  hospital_timezone: string;
  doctor_id: number;
  doctor_name: string;
  doctor_qualifications: string | null;
  slot_id: number;
  start_at: string;
  end_at: string;
  appointment_mode: string;
  appointment_status: string;
  created_at: string;
  updated_at: string;
}

export interface PatientAppointmentListResponse {
  items: PatientAppointmentItem[];
  meta: PaginationMeta;
}

export interface PatientConsultationNoteSummary {
  note_id: number;
  version_no: number;
  note_status: string;
  note_text: string;
  created_at: string;
}

export interface PatientMedicalRecordItem {
  consultation_id: number;
  appointment_id: number;
  hospital_id: number;
  hospital_name: string;
  doctor_id: number;
  doctor_name: string;
  doctor_qualifications: string | null;
  started_at: string;
  completed_at: string | null;
  notes_count: number;
  latest_note_preview: string | null;
}

export interface PatientMedicalRecordDetailResponse {
  consultation_id: number;
  appointment_id: number;
  hospital_id: number;
  hospital_name: string;
  doctor_id: number;
  doctor_name: string;
  doctor_qualifications: string | null;
  started_at: string;
  completed_at: string | null;
  notes: PatientConsultationNoteSummary[];
}

export interface PatientMedicalRecordListResponse {
  items: PatientMedicalRecordItem[];
  meta: PaginationMeta;
}

export interface PatientPrescriptionItemDetail {
  prescription_item_id: number;
  medication_name: string;
  dosage: string;
  frequency: string;
  duration: string | null;
  instructions: string | null;
  display_order: number;
}

export interface PatientPrescriptionSummary {
  prescription_id: number;
  prescription_number: string;
  consultation_id: number;
  hospital_id: number;
  hospital_name: string;
  doctor_id: number;
  doctor_name: string;
  prescribed_at: string;
  prescription_status: string;
  items_count: number;
  items: PatientPrescriptionItemDetail[];
}

export interface PatientPrescriptionListResponse {
  items: PatientPrescriptionSummary[];
  meta: PaginationMeta;
}
