import axios, { type AxiosError, type AxiosInstance } from "axios";
import type {
  AdminCredentialDocumentItem,
  AdminCredentialDocumentListResponse,
  AdminCredentialReviewRequest,
  AdminDashboardResponse,
  ApiHealthResponse,
  AuditLogListResponse,
  ConsultationNoteItem,
  CredentialDocumentCategory,
  CurrentPrincipal,
  DepartmentCreateRequest,
  DepartmentListResponse,
  DepartmentResponse,
  DepartmentUpdateRequest,
  GlobalSpecializationCatalogResponse,
  DoctorActivateAccountRequest,
  DoctorActivateAccountResponse,
  DoctorActivationStatusResponse,
  DoctorAnalyticsResponse,
  DoctorAppointmentItem,
  DoctorAppointmentListResponse,
  DoctorAppointmentStatusUpdateRequest,
  DoctorAvailabilityRequestActionResponse,
  DoctorAvailabilityRequestCreate,
  DoctorAvailabilityRequestItem,
  DoctorAvailabilityRequestListResponse,
  DoctorScheduleSlotItem,
  DoctorScheduleWorkingHourItem,
  DoctorSlotCreateRequest,
  DoctorSlotStatusUpdateRequest,
  DoctorWorkingHoursUpdateRequest,
  DoctorChangePasswordRequest,
  DoctorChangePasswordResponse,
  DoctorConsultationCompleteRequest,
  DoctorConsultationDetailResponse,
  DoctorConsultationListResponse,
  DoctorConsultationNoteAmendRequest,
  DoctorConsultationNoteCreateRequest,
  DoctorConsultationNoteDraftUpdateRequest,
  DoctorConsultationStartRequest,
  DoctorCredentialDocumentItem,
  DoctorCredentialDocumentListResponse,
  DoctorEntitledPatientDetailResponse,
  DoctorEntitledPatientListResponse,
  DoctorForgotPasswordRequest,
  DoctorGenericMessageResponse,
  DoctorGoogleLinkResponse,
  DoctorGoogleOAuthAuthorizeResponse,
  DoctorGoogleOAuthCallbackRequest,
  DoctorGoogleOAuthConfigResponse,
  DoctorLeaveCreateRequest,
  DoctorLinkLocalPasswordRequest,
  DoctorLinkLocalPasswordResponse,
  DoctorLoginActivityResponse,
  DoctorMessageSendRequest,
  DoctorMessageThreadCreateRequest,
  DoctorMessageThreadDetailResponse,
  DoctorMessageThreadListResponse,
  DoctorNotificationReadResponse,
  DoctorNotificationsResponse,
  DoctorPreferenceResponse,
  DoctorPreferenceUpdateRequest,
  DoctorTelehealthJoinTokenResponse,
  DoctorTelehealthSessionItem,
  DoctorTelehealthSessionListResponse,
  PatientAiChatRequest,
  PatientAiChatResponse,
  PatientAiHealthBriefResponse,
  PatientTelehealthSessionListResponse,
  PatientTelehealthSessionResponse,
  DoctorMfaEnrollResponse,
  DoctorMfaRecoveryRegenerateResponse,
  DoctorMfaRecoveryRequest,
  DoctorMfaStatusResponse,
  DoctorMfaVerifyRequest,
  DoctorMfaVerifyResponse,
  DoctorPasswordLoginRequest,
  DoctorPasswordLoginResponse,
  DoctorPrescriptionAmendRequest,
  DoctorPrescriptionCreateRequest,
  DoctorPrescriptionDetailResponse,
  DoctorPrescriptionListResponse,
  DoctorPrescriptionWithdrawRequest,
  InvestigationCategory,
  InvestigationRequestCreateRequest,
  InvestigationRequestItem,
  InvestigationRequestListResponse,
  InvestigationRequestUpdateRequest,
  InvestigationStatus,
  MedicalDocumentItem,
  MedicalDocumentType,
  PatientInvestigationHistoryResponse,
  DoctorResetPasswordRequest,
  DoctorScheduleResponse,
  DoctorSelfProfileResponse,
  DoctorSelfProfileUpdateRequest,
  DoctorStatus,
  EligibleConsultationAppointmentItem,
  EligiblePrescriptionConsultationItem,
  ErrorDetail,
  ErrorEnvelope,
  HospitalAdminInvitationAcceptResponse,
  HospitalAppointmentDetailResponse,
  HospitalAppointmentListResponse,
  HospitalAppointmentRescheduleRequest,
  HospitalAppointmentStatusUpdateRequest,
  HospitalAvailabilityRequestImpactResponse,
  HospitalAvailabilityRequestListResponse,
  HospitalAvailabilityRequestReviewRequest,
  HospitalAvailabilityRequestReviewResponse,
  HospitalConfigurationDraftRequest,
  HospitalConfigurationResponse,
  HospitalConfigurationUpsertRequest,
  HospitalConfigurationValidationResponse,
  HospitalDoctorCreateRequest,
  HospitalDoctorDetailResponse,
  HospitalDoctorLeaveItem,
  HospitalDoctorListResponse,
  HospitalDoctorSummary,
  HospitalDoctorUpdateRequest,
  HospitalDoctorWorkingHourItem,
  HospitalHolidayCreateRequest,
  HospitalHolidayItem,
  HospitalNameChangeRequestCreate,
  HospitalNameChangeRequestItem,
  HospitalNameChangeRequestListResponse,
  HospitalNotificationsResponse,
  HospitalOperationsOverviewResponse,
  HospitalPatientDetailResponse,
  HospitalPatientListResponse,
  HospitalPatientUpdateRequest,
  HospitalPreferencesResponse,
  HospitalPreferencesUpdateRequest,
  HospitalAnnouncementListResponse,
  HospitalProfileResponse,
  HospitalProfileUpdateRequest,
  HospitalReportsResponse,
  HospitalRescheduleSlotListResponse,
  HospitalScheduleBundleResponse,
  HospitalStaffInviteRequest,
  HospitalStaffInviteResponse,
  HospitalStaffListResponse,
  HospitalStaffMemberItem,
  HospitalWaitingListCreateRequest,
  HospitalWaitingListItem,
  HospitalWaitingListPromoteRequest,
  HospitalWaitingListResponse,
  HospitalWaitingListUpdateRequest,
  NameChangeDecisionRequest,
  PatientAllergyCreateRequest,
  PatientAllergyItem,
  PatientAllergyStatusUpdateRequest,
  PatientAllergySummaryResponse,
  PatientAllergyUpdateRequest,
  PatientConsentsResponse,
  PatientConsentUpdateRequest,
  PatientProfile,
  PatientProfileUpdateRequest,
  PatientRegistrationRequest,
  PatientRegistrationResponse,
  ThreadMessageItem,
  PlatformAssignHospitalAdminRequest,
  PlatformEntraUserStatusResponse,
  PlatformHospitalStatusActionRequest,
  PlatformPendingAccountDeleteResponse,
  PlatformPendingInvitationDeleteRequest,
  PlatformPendingInvitationDeleteResponse,
  PlatformDashboardResponse,
  PlatformDepartmentCreateRequest,
  PlatformDepartmentDetailResponse,
  PlatformGraphCircuitBreakerStatusResponse,
  PlatformDepartmentItem,
  PlatformDepartmentListResponse,
  PlatformDepartmentUpdateRequest,
  PlatformDoctorAffiliationCreateRequest,
  PlatformDoctorAffiliationUpdateRequest,
  PlatformDoctorCreateRequest,
  PlatformDoctorDetailResponse,
  PlatformDoctorListResponse,
  PlatformDoctorSummary,
  PlatformDoctorUpdateRequest,
  PlatformHospitalAdminInviteRequest,
  PlatformHospitalAdminInviteResponse,
  PlatformHospitalAdminListResponse,
  PlatformHospitalAdminMembershipItem,
  PlatformInvitationEmailResendResponse,
  PlatformInvitationRedemptionCheckResponse,
  PlatformHospitalCreateRequest,
  PlatformHospitalDetailResponse,
  PlatformHospitalListResponse,
  PlatformHospitalSpecializationAdoptionItem,
  PlatformHospitalSpecializationAdoptionResponse,
  PlatformHospitalSummary,
  PlatformHospitalUpdateRequest,
  PlatformLinkAdminIdentityRequest,
  PlatformNameChangeRequestListResponse,
  PlatformNotificationsResponse,
  PlatformReportsResponse,
  PlatformRolesResponse,
  PlatformSettingsResponse,
  PlatformSpecializationCreateRequest,
  PlatformSpecializationItem,
  PlatformSpecializationListResponse,
  PlatformSpecializationUpdateRequest,
  PlatformSystemHealthResponse,
  PlatformUserActionReasonRequest,
  PlatformUserDeprovisionRequest,
  PlatformUserDetailResponse,
  PlatformUserListResponse,
  PlatformUserRestoreRequest,
  PlatformUserRoleAssignRequest,
  PatientAppointmentItem,
  PatientAppointmentListResponse,
  PatientAvailableSlotsResponse,
  PatientBookAppointmentRequest,
  PatientCancelAppointmentRequest,
  PatientChangePasswordRequest,
  PatientChangePasswordResponse,
  PatientDashboardResponse,
  PatientDoctorDetailResponse,
  PatientDoctorDirectoryQuery,
  PatientDoctorDirectoryResponse,
  PatientForgotPasswordRequest,
  PatientGenericMessageResponse,
  PatientHospitalDetailResponse,
  PatientHospitalDirectoryQuery,
  PatientHospitalDirectoryResponse,
  PatientMedicalRecordDetailResponse,
  PatientMedicalRecordListResponse,
  PatientPrescriptionListResponse,
  PatientPrescriptionSummary,
  PatientGoogleOAuthAuthorizeResponse,
  PatientGoogleOAuthCallbackRequest,
  PatientGoogleOAuthConfigResponse,
  PatientLocalRegisterRequest,
  PatientLocalRegisterResponse,
  PatientLoginResponse,
  PatientNotificationItem,
  PatientNotificationsResponse,
  PatientOnboardingRequest,
  PatientPasswordLoginRequest,
  PatientProfileCompletionResponse,
  PatientResendVerificationRequest,
  PatientResetPasswordRequest,
  PatientVerifyEmailRequest,
  PatientVerifyEmailResponse,
  PrescriptionSafetyScreenResponse,
  PlatformUserSummary,
  RoleName,
  SlotGenerateRequest,
  SlotGenerateResponse,
  SpecializationCreateRequest,
  SpecializationListResponse,
  SpecializationResponse,
  SpecializationUpdateRequest,
  WorkingHourCreateRequest,
  WorkingHourUpdateRequest,
} from "@mediconnect/shared-types";

export interface ApiClientConfig {
  baseUrl: string;
  getAccessToken?: () => Promise<string | null> | string | null;
  /**
   * Optional forced refresh hook (e.g. MSAL acquireTokenSilent with forceRefresh: true)
   * invoked once per failed request on HTTP 401 before failing the session.
   */
  refreshAccessToken?: () => Promise<string | null>;
  getHospitalId?: () => number | null;
  onUnauthorized?: () => void;
  timeoutMs?: number;
}

const GLOBAL_OR_SELF_SCOPED_PREFIXES = [
  "/health/live",
  "/health/ready",
  "/api/v1/health",
  "/api/v1/identity/me",
  "/api/v1/identity/logout",
  "/api/v1/auth/doctor",
  "/api/v1/auth/patient",
  "/api/v1/identity/register/patient",
  "/api/v1/identity/invitations/accept",
  "/api/v1/patients/me",
  "/api/v1/patients/hospitals",
  "/api/v1/patients/doctors",
  "/api/v1/telehealth/patient",
  "/api/v1/platform",
] as const;

export function normalizeApiPath(url: string | undefined): string {
  if (!url) {
    return "";
  }
  const trimmed = url.trim();
  if (!trimmed) {
    return "";
  }
  const withoutFragment = trimmed.split("#")[0] ?? "";
  const withoutQuery = withoutFragment.split("?")[0] ?? "";
  let pathPart = withoutQuery;

  if (/^[a-zA-Z][a-zA-Z0-9+.-]*:\/\//.test(withoutQuery)) {
    try {
      pathPart = new URL(withoutQuery).pathname;
    } catch {
      return "";
    }
  }

  const withLeadingSlash = pathPart.startsWith("/") ? pathPart : `/${pathPart}`;
  const collapsed = withLeadingSlash.replace(/\/{2,}/g, "/");
  return collapsed.length > 1 ? collapsed.replace(/\/+$/, "") : collapsed;
}

export function isHospitalScopedApiPath(url: string | undefined): boolean {
  const normalized = normalizeApiPath(url);
  if (!normalized || normalized === "/") {
    return false;
  }
  return !GLOBAL_OR_SELF_SCOPED_PREFIXES.some(
    (prefix) => normalized === prefix || normalized.startsWith(`${prefix}/`),
  );
}

export class ApiRequestError extends Error {
  readonly statusCode: number;
  readonly errorCode: string;
  readonly correlationId: string | null;
  readonly details: ErrorDetail[];
  readonly graphErrorCode: string | null;
  readonly graphHttpStatus: number | null;
  readonly graphRequestId: string | null;
  readonly graphCorrelationId: string | null;
  readonly retryable: boolean | null;
  readonly submitted: boolean | null;
  readonly invitationId: number | null;
  readonly graphInvitationId: string | null;

  constructor(params: {
    message: string;
    statusCode: number;
    errorCode: string;
    correlationId: string | null;
    details?: ErrorDetail[];
    graphErrorCode?: string | null;
    graphHttpStatus?: number | null;
    graphRequestId?: string | null;
    graphCorrelationId?: string | null;
    retryable?: boolean | null;
    submitted?: boolean | null;
    invitationId?: number | null;
    graphInvitationId?: string | null;
  }) {
    super(params.message);
    this.name = "ApiRequestError";
    this.statusCode = params.statusCode;
    this.errorCode = params.errorCode;
    this.correlationId = params.correlationId;
    this.details = params.details ?? [];
    this.graphErrorCode = params.graphErrorCode ?? null;
    this.graphHttpStatus = params.graphHttpStatus ?? null;
    this.graphRequestId = params.graphRequestId ?? null;
    this.graphCorrelationId = params.graphCorrelationId ?? null;
    this.retryable = params.retryable ?? null;
    this.submitted = params.submitted ?? null;
    this.invitationId = params.invitationId ?? null;
    this.graphInvitationId = params.graphInvitationId ?? null;
  }
}

export function normalizeAxiosError(error: unknown): ApiRequestError {
  if (error instanceof ApiRequestError) {
    return error;
  }
  if (axios.isAxiosError(error)) {
    const axiosErr = error as AxiosError<Partial<ErrorEnvelope>>;
    const statusCode = axiosErr.response?.status ?? 0;
    const data = axiosErr.response?.data;
    return new ApiRequestError({
      message: data?.message ?? axiosErr.message ?? "API request failed.",
      statusCode,
      errorCode: data?.error ?? (statusCode === 0 ? "network_error" : "api_error"),
      correlationId: data?.correlation_id ?? null,
      details: Array.isArray(data?.details) ? data.details : [],
      graphErrorCode: data?.graph_error_code ?? null,
      graphHttpStatus: data?.graph_http_status ?? null,
      graphRequestId: data?.graph_request_id ?? null,
      graphCorrelationId: data?.graph_correlation_id ?? null,
      retryable: data?.retryable ?? null,
      submitted: data?.submitted ?? null,
      invitationId: data?.invitation_id ?? null,
      graphInvitationId: data?.graph_invitation_id ?? null,
    });
  }
  return new ApiRequestError({
    message: error instanceof Error ? error.message : "Unexpected client error.",
    statusCode: 0,
    errorCode: "unexpected_error",
    correlationId: null,
    details: [],
  });
}

export interface MediConnectApiClient {
  readonly http: AxiosInstance;
  getApiHealth: () => Promise<ApiHealthResponse>;
  getCurrentPrincipal: () => Promise<CurrentPrincipal>;
  logoutSession: () => Promise<{ status: string; revoked: boolean }>;
  acceptHospitalAdminInvitation: (
    invitationId?: number,
  ) => Promise<HospitalAdminInvitationAcceptResponse>;
  registerPatient: (payload: PatientRegistrationRequest) => Promise<PatientRegistrationResponse>;
  getMyPatientProfile: () => Promise<PatientProfile>;
  updateMyPatientProfile: (payload: PatientProfileUpdateRequest) => Promise<PatientProfile>;
  getMyPatientConsents: () => Promise<PatientConsentsResponse>;
  updateMyPatientConsents: (
    payload: PatientConsentUpdateRequest,
  ) => Promise<PatientConsentsResponse>;
  getAdminDashboard: () => Promise<AdminDashboardResponse>;
  getHospitalConfiguration: () => Promise<HospitalConfigurationResponse>;
  upsertHospitalConfiguration: (
    payload: HospitalConfigurationUpsertRequest,
  ) => Promise<HospitalConfigurationResponse>;
  saveHospitalConfigurationDraft: (
    payload: HospitalConfigurationDraftRequest,
  ) => Promise<HospitalConfigurationResponse>;
  listHospitalNameChangeRequests: () => Promise<HospitalNameChangeRequestListResponse>;
  createHospitalNameChangeRequest: (
    payload: HospitalNameChangeRequestCreate,
  ) => Promise<HospitalNameChangeRequestItem>;
  cancelHospitalNameChangeRequest: (requestId: number) => Promise<HospitalNameChangeRequestItem>;
  listPlatformNameChangeRequests: (
    params?: Record<string, string>,
  ) => Promise<PlatformNameChangeRequestListResponse>;
  reviewPlatformNameChangeRequest: (requestId: number) => Promise<HospitalNameChangeRequestItem>;
  approvePlatformNameChangeRequest: (
    requestId: number,
    payload: NameChangeDecisionRequest,
  ) => Promise<HospitalNameChangeRequestItem>;
  rejectPlatformNameChangeRequest: (
    requestId: number,
    payload: NameChangeDecisionRequest,
  ) => Promise<HospitalNameChangeRequestItem>;
  validateHospitalConfiguration: (
    payload: HospitalConfigurationUpsertRequest,
  ) => Promise<HospitalConfigurationValidationResponse>;
  activateHospitalConfiguration: () => Promise<HospitalConfigurationResponse>;
  deactivateHospitalConfiguration: () => Promise<HospitalConfigurationResponse>;
  listDepartments: (params?: Record<string, string>) => Promise<DepartmentListResponse>;
  getDepartment: (departmentId: number) => Promise<DepartmentResponse>;
  createDepartment: (payload: DepartmentCreateRequest) => Promise<DepartmentResponse>;
  updateDepartment: (
    departmentId: number,
    payload: DepartmentUpdateRequest,
  ) => Promise<DepartmentResponse>;
  activateDepartment: (departmentId: number) => Promise<DepartmentResponse>;
  deactivateDepartment: (departmentId: number) => Promise<DepartmentResponse>;
  listSpecializations: (params?: Record<string, string>) => Promise<SpecializationListResponse>;
  getSpecialization: (specializationId: number) => Promise<SpecializationResponse>;
  listGlobalSpecializationCatalog: () => Promise<GlobalSpecializationCatalogResponse>;
  addSpecialization: (payload: SpecializationCreateRequest) => Promise<SpecializationResponse>;
  updateSpecialization: (
    specializationId: number,
    payload: SpecializationUpdateRequest,
  ) => Promise<SpecializationResponse>;
  replaceSpecializationDepartments: (
    specializationId: number,
    departmentIds: number[],
  ) => Promise<SpecializationResponse>;
  replaceDepartmentSpecializations: (
    departmentId: number,
    specializationIds: number[],
  ) => Promise<DepartmentResponse>;
  activateSpecialization: (specializationId: number) => Promise<SpecializationResponse>;
  deactivateSpecialization: (specializationId: number) => Promise<SpecializationResponse>;
  listHospitalAuditLogs: (params?: Record<string, string>) => Promise<AuditLogListResponse>;
  getHospitalOverview: () => Promise<HospitalOperationsOverviewResponse>;
  getHospitalNotifications: () => Promise<HospitalNotificationsResponse>;
  listHospitalDoctors: (params?: Record<string, string>) => Promise<HospitalDoctorListResponse>;
  getHospitalDoctorDetail: (doctorId: number) => Promise<HospitalDoctorDetailResponse>;
  createHospitalDoctor: (payload: HospitalDoctorCreateRequest) => Promise<HospitalDoctorSummary>;
  updateHospitalDoctor: (
    doctorId: number,
    payload: HospitalDoctorUpdateRequest,
  ) => Promise<HospitalDoctorSummary>;
  setHospitalDoctorStatus: (
    doctorId: number,
    doctorStatus: DoctorStatus,
  ) => Promise<HospitalDoctorSummary>;
  replaceHospitalDoctorDepartments: (
    doctorId: number,
    departmentIds: number[],
  ) => Promise<HospitalDoctorSummary>;
  replaceHospitalDoctorSpecializations: (
    doctorId: number,
    specializationIds: number[],
  ) => Promise<HospitalDoctorSummary>;
  listHospitalStaff: (params?: Record<string, string>) => Promise<HospitalStaffListResponse>;
  inviteHospitalStaff: (
    payload: HospitalStaffInviteRequest,
  ) => Promise<HospitalStaffInviteResponse>;
  resendHospitalStaffInvitation: (membershipId: number) => Promise<HospitalStaffInviteResponse>;
  activateHospitalStaff: (membershipId: number) => Promise<HospitalStaffMemberItem>;
  suspendHospitalStaff: (membershipId: number) => Promise<HospitalStaffMemberItem>;
  revokeHospitalStaff: (membershipId: number) => Promise<HospitalStaffMemberItem>;
  getHospitalSchedules: (
    params?: Record<string, string>,
  ) => Promise<HospitalScheduleBundleResponse>;
  createHospitalWorkingHour: (
    payload: WorkingHourCreateRequest,
  ) => Promise<HospitalDoctorWorkingHourItem>;
  updateHospitalWorkingHour: (
    workingHourId: number,
    payload: WorkingHourUpdateRequest,
  ) => Promise<HospitalDoctorWorkingHourItem>;
  deleteHospitalWorkingHour: (workingHourId: number) => Promise<void>;
  createHospitalDoctorLeave: (
    payload: DoctorLeaveCreateRequest,
  ) => Promise<HospitalDoctorLeaveItem>;
  deleteHospitalDoctorLeave: (leaveId: number) => Promise<void>;
  createHospitalHoliday: (payload: HospitalHolidayCreateRequest) => Promise<HospitalHolidayItem>;
  deleteHospitalHoliday: (holidayId: number) => Promise<void>;
  generateHospitalSlots: (payload: SlotGenerateRequest) => Promise<SlotGenerateResponse>;
  listHospitalAvailabilityRequests: (params?: {
    request_status?: string;
    request_type?: string;
    doctor_id?: number;
  }) => Promise<HospitalAvailabilityRequestListResponse>;
  getHospitalAvailabilityRequestImpact: (
    requestId: number,
  ) => Promise<HospitalAvailabilityRequestImpactResponse>;
  reviewHospitalAvailabilityRequest: (
    requestId: number,
    payload: HospitalAvailabilityRequestReviewRequest,
  ) => Promise<HospitalAvailabilityRequestReviewResponse>;
  listHospitalAppointments: (
    params?: Record<string, string>,
  ) => Promise<HospitalAppointmentListResponse>;
  getHospitalAppointmentDetail: (
    appointmentId: number,
  ) => Promise<HospitalAppointmentDetailResponse>;
  updateHospitalAppointmentStatus: (
    appointmentId: number,
    payload: HospitalAppointmentStatusUpdateRequest,
  ) => Promise<HospitalAppointmentDetailResponse>;
  listAvailableRescheduleSlots: (
    params?: Record<string, string>,
  ) => Promise<HospitalRescheduleSlotListResponse>;
  rescheduleHospitalAppointment: (
    appointmentId: number,
    payload: HospitalAppointmentRescheduleRequest,
  ) => Promise<HospitalAppointmentDetailResponse>;
  listHospitalWaitingList: (
    params?: Record<string, string>,
  ) => Promise<HospitalWaitingListResponse>;
  createHospitalWaitingListEntry: (
    payload: HospitalWaitingListCreateRequest,
  ) => Promise<HospitalWaitingListItem>;
  updateHospitalWaitingListEntry: (
    waitingListId: number,
    payload: HospitalWaitingListUpdateRequest,
  ) => Promise<HospitalWaitingListItem>;
  promoteHospitalWaitingListEntry: (
    waitingListId: number,
    payload: HospitalWaitingListPromoteRequest,
  ) => Promise<HospitalAppointmentDetailResponse>;
  getHospitalProfile: () => Promise<HospitalProfileResponse>;
  updateHospitalProfile: (
    payload: HospitalProfileUpdateRequest,
  ) => Promise<HospitalProfileResponse>;
  uploadHospitalProfileImage: (file: File) => Promise<HospitalProfileResponse>;
  deleteHospitalProfileImage: () => Promise<HospitalProfileResponse>;
  getHospitalPreferences: () => Promise<HospitalPreferencesResponse>;
  updateHospitalPreferences: (
    payload: HospitalPreferencesUpdateRequest,
  ) => Promise<HospitalPreferencesResponse>;
  listHospitalPatients: (params?: Record<string, string>) => Promise<HospitalPatientListResponse>;
  getHospitalPatientDetail: (patientId: number) => Promise<HospitalPatientDetailResponse>;
  updateHospitalPatientEnrollment: (
    patientId: number,
    payload: HospitalPatientUpdateRequest,
  ) => Promise<HospitalPatientDetailResponse>;
  getHospitalReports: (params?: Record<string, string>) => Promise<HospitalReportsResponse>;
  getPlatformDashboard: (params?: Record<string, string>) => Promise<PlatformDashboardResponse>;
  listPlatformHospitals: (params?: Record<string, string>) => Promise<PlatformHospitalListResponse>;
  getPlatformHospitalDetail: (hospitalId: number) => Promise<PlatformHospitalDetailResponse>;
  createPlatformHospital: (
    payload: PlatformHospitalCreateRequest,
  ) => Promise<PlatformHospitalSummary>;
  updatePlatformHospital: (
    hospitalId: number,
    payload: PlatformHospitalUpdateRequest,
  ) => Promise<PlatformHospitalSummary>;
  activatePlatformHospital: (
    hospitalId: number,
    payload?: PlatformHospitalStatusActionRequest,
  ) => Promise<PlatformHospitalSummary>;
  reactivatePlatformHospital: (
    hospitalId: number,
    payload?: PlatformHospitalStatusActionRequest,
  ) => Promise<PlatformHospitalSummary>;
  deactivatePlatformHospital: (
    hospitalId: number,
    payload?: PlatformHospitalStatusActionRequest,
  ) => Promise<PlatformHospitalSummary>;
  suspendPlatformHospital: (
    hospitalId: number,
    payload?: PlatformHospitalStatusActionRequest,
  ) => Promise<PlatformHospitalSummary>;
  deletePlatformHospital: (hospitalId: number, reason?: string) => Promise<void>;
  listPlatformUsers: (params?: Record<string, string>) => Promise<PlatformUserListResponse>;
  getPlatformUserDetail: (userId: number) => Promise<PlatformUserDetailResponse>;
  getPlatformUserEntraStatus: (userId: number) => Promise<PlatformEntraUserStatusResponse>;
  activatePlatformUser: (userId: number) => Promise<PlatformUserSummary>;
  reactivatePlatformUser: (
    userId: number,
    payload?: PlatformUserActionReasonRequest,
  ) => Promise<PlatformUserSummary>;
  deactivatePlatformUser: (userId: number) => Promise<PlatformUserSummary>;
  suspendPlatformUser: (
    userId: number,
    payload?: PlatformUserActionReasonRequest,
  ) => Promise<PlatformUserSummary>;
  deprovisionPlatformUser: (
    userId: number,
    payload: PlatformUserDeprovisionRequest,
  ) => Promise<PlatformUserSummary>;
  restorePlatformUser: (
    userId: number,
    payload: PlatformUserRestoreRequest,
  ) => Promise<PlatformUserSummary>;
  blockPlatformUser: (
    userId: number,
    payload?: PlatformUserActionReasonRequest,
  ) => Promise<PlatformUserSummary>;
  linkPlatformUserIdentity: (
    userId: number,
    payload: PlatformLinkAdminIdentityRequest,
  ) => Promise<PlatformUserSummary>;
  assignPlatformUserRole: (
    userId: number,
    payload: PlatformUserRoleAssignRequest,
  ) => Promise<PlatformUserSummary>;
  revokePlatformUserRole: (userId: number, roleName: RoleName) => Promise<PlatformUserSummary>;
  listPlatformHospitalAdmins: (
    params?: Record<string, string>,
  ) => Promise<PlatformHospitalAdminListResponse>;
  assignPlatformHospitalAdmin: (
    payload: PlatformAssignHospitalAdminRequest,
  ) => Promise<PlatformHospitalAdminMembershipItem>;
  invitePlatformHospitalAdmin: (
    payload: PlatformHospitalAdminInviteRequest,
  ) => Promise<PlatformHospitalAdminInviteResponse>;
  linkPlatformHospitalAdminIdentity: (
    membershipId: number,
    payload: PlatformLinkAdminIdentityRequest,
  ) => Promise<PlatformHospitalAdminMembershipItem>;
  resendPlatformHospitalAdminInvitation: (
    membershipId: number,
  ) => Promise<PlatformHospitalAdminInviteResponse>;
  resendPlatformHospitalAdminBrandedEmail: (
    membershipId: number,
  ) => Promise<PlatformInvitationEmailResendResponse>;
  checkPlatformHospitalAdminRedemption: (
    membershipId: number,
  ) => Promise<PlatformInvitationRedemptionCheckResponse>;
  createNewPlatformHospitalAdminInvitation: (
    membershipId: number,
  ) => Promise<PlatformHospitalAdminInviteResponse>;
  getPlatformInvitationCircuitBreaker: () => Promise<PlatformGraphCircuitBreakerStatusResponse>;
  resetPlatformInvitationCircuitBreaker: () => Promise<PlatformGraphCircuitBreakerStatusResponse>;
  activatePlatformHospitalAdminMembership: (
    membershipId: number,
    payload?: PlatformUserActionReasonRequest,
  ) => Promise<PlatformHospitalAdminMembershipItem>;
  deactivatePlatformHospitalAdminMembership: (
    membershipId: number,
    payload?: PlatformUserActionReasonRequest,
  ) => Promise<PlatformHospitalAdminMembershipItem>;
  revokePlatformHospitalAdminMembership: (
    membershipId: number,
  ) => Promise<PlatformHospitalAdminMembershipItem>;
  deletePendingPlatformHospitalAdminInvitation: (
    membershipId: number,
    payload: PlatformPendingInvitationDeleteRequest,
  ) => Promise<PlatformPendingInvitationDeleteResponse>;
  deletePendingPlatformUserAccount: (
    userId: number,
    payload: PlatformPendingInvitationDeleteRequest,
  ) => Promise<PlatformPendingAccountDeleteResponse>;
  listPlatformSpecializations: (
    params?: Record<string, string>,
  ) => Promise<PlatformSpecializationListResponse>;
  createPlatformSpecialization: (
    payload: PlatformSpecializationCreateRequest,
  ) => Promise<PlatformSpecializationItem>;
  updatePlatformSpecialization: (
    specializationId: number,
    payload: PlatformSpecializationUpdateRequest,
  ) => Promise<PlatformSpecializationItem>;
  listPlatformAuditLogs: (params?: Record<string, string>) => Promise<AuditLogListResponse>;
  getPlatformRoles: () => Promise<PlatformRolesResponse>;
  getPlatformReports: (params?: Record<string, string>) => Promise<PlatformReportsResponse>;
  getPlatformSettings: () => Promise<PlatformSettingsResponse>;
  getPlatformNotifications: () => Promise<PlatformNotificationsResponse>;
  getPlatformSystemHealth: () => Promise<PlatformSystemHealthResponse>;
  // SuperAdmin Clinical Directory
  listClinicalDepartments: (
    params?: Record<string, string>,
  ) => Promise<PlatformDepartmentListResponse>;
  getClinicalDepartmentDetail: (departmentId: number) => Promise<PlatformDepartmentDetailResponse>;
  createClinicalDepartment: (
    payload: PlatformDepartmentCreateRequest,
  ) => Promise<PlatformDepartmentItem>;
  updateClinicalDepartment: (
    departmentId: number,
    payload: PlatformDepartmentUpdateRequest,
  ) => Promise<PlatformDepartmentItem>;
  activateClinicalDepartment: (departmentId: number) => Promise<PlatformDepartmentItem>;
  deactivateClinicalDepartment: (departmentId: number) => Promise<PlatformDepartmentItem>;
  archiveClinicalDepartment: (departmentId: number) => Promise<PlatformDepartmentItem>;
  deleteClinicalDepartment: (departmentId: number) => Promise<void>;
  listClinicalDoctors: (params?: Record<string, string>) => Promise<PlatformDoctorListResponse>;
  getClinicalDoctorDetail: (doctorId: number) => Promise<PlatformDoctorDetailResponse>;
  createClinicalDoctor: (payload: PlatformDoctorCreateRequest) => Promise<PlatformDoctorSummary>;
  updateClinicalDoctor: (
    doctorId: number,
    payload: PlatformDoctorUpdateRequest,
  ) => Promise<PlatformDoctorSummary>;
  activateClinicalDoctor: (
    doctorId: number,
    hospitalId?: number,
  ) => Promise<PlatformDoctorSummary>;
  deactivateClinicalDoctor: (
    doctorId: number,
    hospitalId?: number,
  ) => Promise<PlatformDoctorSummary>;
  suspendClinicalDoctor: (
    doctorId: number,
    payload?: PlatformUserActionReasonRequest,
  ) => Promise<PlatformDoctorSummary>;
  blockClinicalDoctorLogin: (
    doctorId: number,
    payload?: PlatformUserActionReasonRequest,
  ) => Promise<PlatformDoctorSummary>;
  restoreClinicalDoctor: (doctorId: number) => Promise<PlatformDoctorSummary>;
  addClinicalDoctorAffiliation: (
    doctorId: number,
    payload: PlatformDoctorAffiliationCreateRequest,
  ) => Promise<PlatformDoctorSummary>;
  updateClinicalDoctorAffiliation: (
    doctorId: number,
    hospitalId: number,
    payload: PlatformDoctorAffiliationUpdateRequest,
  ) => Promise<PlatformDoctorSummary>;
  removeClinicalDoctorAffiliation: (
    doctorId: number,
    hospitalId: number,
  ) => Promise<PlatformDoctorSummary>;
  replaceClinicalDoctorDepartments: (
    doctorId: number,
    hospitalId: number,
    departmentIds: number[],
  ) => Promise<PlatformDoctorSummary>;
  replaceClinicalDoctorSpecializations: (
    doctorId: number,
    specializationIds: number[],
  ) => Promise<PlatformDoctorSummary>;
  getHospitalSpecializationsAdoption: (
    hospitalId: number,
  ) => Promise<PlatformHospitalSpecializationAdoptionResponse>;
  adoptHospitalSpecialization: (
    hospitalId: number,
    specializationId: number,
  ) => Promise<PlatformHospitalSpecializationAdoptionItem>;
  toggleHospitalSpecialization: (
    hospitalId: number,
    specializationId: number,
    isActive: boolean,
  ) => Promise<PlatformHospitalSpecializationAdoptionItem>;
  doctorLoginWithPassword: (
    payload: DoctorPasswordLoginRequest,
  ) => Promise<DoctorPasswordLoginResponse>;
  getDoctorActivationStatus: (token: string) => Promise<DoctorActivationStatusResponse>;
  activateDoctorAccount: (
    payload: DoctorActivateAccountRequest,
  ) => Promise<DoctorActivateAccountResponse>;
  changeDoctorPassword: (
    payload: DoctorChangePasswordRequest,
  ) => Promise<DoctorChangePasswordResponse>;
  forgotDoctorPassword: (
    payload: DoctorForgotPasswordRequest,
  ) => Promise<DoctorGenericMessageResponse>;
  resetDoctorPassword: (
    payload: DoctorResetPasswordRequest,
  ) => Promise<DoctorGenericMessageResponse>;
  linkDoctorLocalPassword: (
    payload: DoctorLinkLocalPasswordRequest,
  ) => Promise<DoctorLinkLocalPasswordResponse>;
  revokeHospitalDoctorInvitation: (doctorId: number) => Promise<HospitalDoctorSummary>;
  getDoctorGoogleConfig: () => Promise<DoctorGoogleOAuthConfigResponse>;
  getDoctorGoogleAuthorizeUrl: () => Promise<DoctorGoogleOAuthAuthorizeResponse>;
  completeDoctorGoogleCallback: (
    payload: DoctorGoogleOAuthCallbackRequest,
  ) => Promise<DoctorPasswordLoginResponse>;
  getDoctorMfaStatus: () => Promise<DoctorMfaStatusResponse>;
  enrollDoctorMfa: () => Promise<DoctorMfaEnrollResponse>;
  verifyDoctorMfa: (payload: DoctorMfaVerifyRequest) => Promise<DoctorMfaVerifyResponse>;
  verifyDoctorMfaRecovery: (
    payload: DoctorMfaRecoveryRequest,
  ) => Promise<DoctorMfaVerifyResponse>;
  linkDoctorGoogleAccount: (
    payload: DoctorGoogleOAuthCallbackRequest,
  ) => Promise<DoctorGoogleLinkResponse>;
  regenerateDoctorMfaRecoveryCodes: () => Promise<DoctorMfaRecoveryRegenerateResponse>;
  getDoctorProfile: () => Promise<DoctorSelfProfileResponse>;
  updateDoctorProfile: (
    payload: DoctorSelfProfileUpdateRequest,
  ) => Promise<DoctorSelfProfileResponse>;
  getDoctorSchedule: (params?: {
    date_from?: string;
    date_to?: string;
  }) => Promise<DoctorScheduleResponse>;
  listDoctorAvailabilityRequests: (params?: {
    request_status?: string;
    request_type?: string;
  }) => Promise<DoctorAvailabilityRequestListResponse>;
  createDoctorAvailabilityRequest: (
    payload: DoctorAvailabilityRequestCreate,
  ) => Promise<DoctorAvailabilityRequestActionResponse>;
  withdrawDoctorAvailabilityRequest: (
    requestId: number,
  ) => Promise<DoctorAvailabilityRequestItem>;
  updateDoctorWorkingHours: (
    payload: DoctorWorkingHoursUpdateRequest,
  ) => Promise<DoctorScheduleWorkingHourItem[]>;
  createDoctorSlot: (payload: DoctorSlotCreateRequest) => Promise<DoctorScheduleSlotItem>;
  updateDoctorSlotStatus: (
    slotId: number,
    payload: DoctorSlotStatusUpdateRequest,
  ) => Promise<DoctorScheduleSlotItem>;
  listDoctorAppointments: (params?: {
    appointment_status?: string;
    appointment_mode?: string;
    date_from?: string;
    date_to?: string;
    search?: string;
    page?: number;
    page_size?: number;
  }) => Promise<DoctorAppointmentListResponse>;
  getDoctorAppointmentDetail: (appointmentId: number) => Promise<DoctorAppointmentItem>;
  updateDoctorAppointmentStatus: (
    appointmentId: number,
    payload: DoctorAppointmentStatusUpdateRequest,
  ) => Promise<DoctorAppointmentItem>;
  listDoctorPatients: (params?: {
    search?: string;
    page?: number;
    page_size?: number;
  }) => Promise<DoctorEntitledPatientListResponse>;
  getDoctorPatientDetail: (patientId: number) => Promise<DoctorEntitledPatientDetailResponse>;
  listDoctorConsultations: (params?: {
    consultation_status?: string;
    search?: string;
    page?: number;
    page_size?: number;
  }) => Promise<DoctorConsultationListResponse>;
  listEligibleConsultationAppointments: () => Promise<EligibleConsultationAppointmentItem[]>;
  startDoctorConsultation: (
    payload: DoctorConsultationStartRequest,
  ) => Promise<DoctorConsultationDetailResponse>;
  getDoctorConsultationDetail: (
    consultationId: number,
  ) => Promise<DoctorConsultationDetailResponse>;
  addDoctorConsultationNote: (
    consultationId: number,
    payload: DoctorConsultationNoteCreateRequest,
  ) => Promise<ConsultationNoteItem>;
  completeDoctorConsultation: (
    consultationId: number,
    payload?: DoctorConsultationCompleteRequest,
  ) => Promise<DoctorConsultationDetailResponse>;
  listDoctorPrescriptions: (params?: {
    prescription_status?: string;
    search?: string;
    page?: number;
    page_size?: number;
  }) => Promise<DoctorPrescriptionListResponse>;
  listEligiblePrescriptionConsultations: () => Promise<
    EligiblePrescriptionConsultationItem[]
  >;
  issueDoctorPrescription: (
    payload: DoctorPrescriptionCreateRequest,
  ) => Promise<DoctorPrescriptionDetailResponse>;
  getDoctorPrescriptionDetail: (
    prescriptionId: number,
  ) => Promise<DoctorPrescriptionDetailResponse>;
  amendDoctorPrescription: (
    prescriptionId: number,
    payload: DoctorPrescriptionAmendRequest,
  ) => Promise<DoctorPrescriptionDetailResponse>;
  withdrawDoctorPrescription: (
    prescriptionId: number,
    payload?: DoctorPrescriptionWithdrawRequest,
  ) => Promise<DoctorPrescriptionDetailResponse>;
  downloadDoctorPrescriptionPdf: (prescriptionId: number) => Promise<Blob>;
  listDoctorNotifications: (params?: {
    category?: string;
    limit?: number;
  }) => Promise<DoctorNotificationsResponse>;
  markDoctorNotificationRead: (notificationId: string) => Promise<DoctorNotificationReadResponse>;
  markAllDoctorNotificationsRead: (
    notificationIds?: string[],
  ) => Promise<DoctorNotificationReadResponse>;
  getDoctorPreferences: () => Promise<DoctorPreferenceResponse>;
  updateDoctorPreferences: (
    payload: DoctorPreferenceUpdateRequest,
  ) => Promise<DoctorPreferenceResponse>;
  uploadDoctorProfilePhoto: (file: File) => Promise<DoctorSelfProfileResponse>;
  getDoctorProfilePhoto: () => Promise<Blob>;
  deleteDoctorProfilePhoto: () => Promise<void>;
  getDoctorLoginActivity: (limit?: number) => Promise<DoctorLoginActivityResponse>;
  updateConsultationDraftNote: (
    consultationId: number,
    noteId: number,
    payload: DoctorConsultationNoteDraftUpdateRequest,
  ) => Promise<ConsultationNoteItem>;
  finalizeConsultationDraftNote: (
    consultationId: number,
    noteId: number,
  ) => Promise<ConsultationNoteItem>;
  amendConsultationNote: (
    consultationId: number,
    noteId: number,
    payload: DoctorConsultationNoteAmendRequest,
  ) => Promise<ConsultationNoteItem>;
  listAdminDoctorCredentials: (params?: {
    verification_status?: string;
    doctor_id?: number;
  }) => Promise<AdminCredentialDocumentListResponse>;
  downloadAdminDoctorCredential: (credentialDocumentId: number) => Promise<Blob>;
  reviewAdminDoctorCredential: (
    credentialDocumentId: number,
    payload: AdminCredentialReviewRequest,
  ) => Promise<AdminCredentialDocumentItem>;
  listDoctorTelehealthSessions: (params?: {
    session_status?: string;
  }) => Promise<DoctorTelehealthSessionListResponse>;
  createDoctorTelehealthSession: (
    appointmentId: number,
  ) => Promise<DoctorTelehealthSessionItem>;
  updateDoctorTelehealthSessionStatus: (
    sessionId: number,
    sessionStatus: "Started" | "Completed" | "Failed",
  ) => Promise<DoctorTelehealthSessionItem>;
  getDoctorTelehealthJoinToken: (
    sessionId: number,
  ) => Promise<DoctorTelehealthJoinTokenResponse>;
  getPatientAppointmentTelehealthSession: (
    appointmentId: number,
  ) => Promise<PatientTelehealthSessionResponse>;
  listPatientTelehealthSessions: () => Promise<PatientTelehealthSessionListResponse>;
  getPatientAiHealthBrief: () => Promise<PatientAiHealthBriefResponse>;
  chatWithPatientAi: (payload: PatientAiChatRequest) => Promise<PatientAiChatResponse>;
  getDoctorAnalytics: (params?: {
    date_from?: string;
    date_to?: string;
  }) => Promise<DoctorAnalyticsResponse>;
  listDoctorCredentialDocuments: () => Promise<DoctorCredentialDocumentListResponse>;
  uploadDoctorCredentialDocument: (payload: {
    document_category: CredentialDocumentCategory;
    title: string;
    file: File;
  }) => Promise<DoctorCredentialDocumentItem>;
  downloadDoctorCredentialDocument: (credentialDocumentId: number) => Promise<Blob>;
  deleteDoctorCredentialDocument: (credentialDocumentId: number) => Promise<void>;
  listDoctorHospitalAnnouncements: () => Promise<HospitalAnnouncementListResponse>;
  listDoctorMessageThreads: () => Promise<DoctorMessageThreadListResponse>;
  createDoctorMessageThread: (
    payload: DoctorMessageThreadCreateRequest,
  ) => Promise<DoctorMessageThreadDetailResponse>;
  getDoctorMessageThread: (threadId: number) => Promise<DoctorMessageThreadDetailResponse>;
  sendDoctorThreadMessage: (
    threadId: number,
    payload: DoctorMessageSendRequest,
  ) => Promise<ThreadMessageItem>;
  getPatientAllergies: (patientId: number) => Promise<PatientAllergySummaryResponse>;
  updatePatientAllergyStatus: (
    patientId: number,
    payload: PatientAllergyStatusUpdateRequest,
  ) => Promise<PatientAllergySummaryResponse>;
  addPatientAllergy: (
    patientId: number,
    payload: PatientAllergyCreateRequest,
  ) => Promise<PatientAllergyItem>;
  updatePatientAllergy: (
    patientId: number,
    allergyId: number,
    payload: PatientAllergyUpdateRequest,
  ) => Promise<PatientAllergyItem>;
  screenPrescriptionSafety: (
    payload: DoctorPrescriptionCreateRequest,
  ) => Promise<PrescriptionSafetyScreenResponse>;
  listMyInvestigations: (params?: {
    patient_id?: number;
    investigation_status?: InvestigationStatus;
    category?: InvestigationCategory;
    consultation_id?: number;
    search?: string;
    page?: number;
    page_size?: number;
  }) => Promise<InvestigationRequestListResponse>;
  createMyInvestigation: (
    payload: InvestigationRequestCreateRequest,
  ) => Promise<InvestigationRequestItem>;
  getMyInvestigationDetail: (investigationId: number) => Promise<InvestigationRequestItem>;
  updateMyInvestigation: (
    investigationId: number,
    payload: InvestigationRequestUpdateRequest,
  ) => Promise<InvestigationRequestItem>;
  listPatientInvestigations: (patientId: number) => Promise<PatientInvestigationHistoryResponse>;
  uploadDoctorMedicalReport: (payload: {
    patient_id: number;
    document_type: MedicalDocumentType;
    consultation_id?: number | null;
    investigation_id?: number | null;
    file: File;
  }) => Promise<MedicalDocumentItem>;
  downloadDoctorMedicalReport: (documentId: number) => Promise<Blob>;
  registerPatientLocal: (
    payload: PatientLocalRegisterRequest,
  ) => Promise<PatientLocalRegisterResponse>;
  verifyPatientEmail: (payload: PatientVerifyEmailRequest) => Promise<PatientVerifyEmailResponse>;
  resendPatientVerification: (
    payload: PatientResendVerificationRequest,
  ) => Promise<PatientGenericMessageResponse>;
  loginPatientWithPassword: (payload: PatientPasswordLoginRequest) => Promise<PatientLoginResponse>;
  requestPatientPasswordReset: (
    payload: PatientForgotPasswordRequest,
  ) => Promise<PatientGenericMessageResponse>;
  resetPatientPassword: (
    payload: PatientResetPasswordRequest,
  ) => Promise<PatientGenericMessageResponse>;
  changePatientPassword: (
    payload: PatientChangePasswordRequest,
  ) => Promise<PatientChangePasswordResponse>;
  getPatientGoogleConfig: () => Promise<PatientGoogleOAuthConfigResponse>;
  authorizePatientGoogle: () => Promise<PatientGoogleOAuthAuthorizeResponse>;
  completePatientGoogleCallback: (
    payload: PatientGoogleOAuthCallbackRequest,
  ) => Promise<PatientLoginResponse>;
  completePatientOnboarding: (payload: PatientOnboardingRequest) => Promise<PatientProfile>;
  getPatientProfileCompletion: () => Promise<PatientProfileCompletionResponse>;
  getPatientDashboard: () => Promise<PatientDashboardResponse>;
  getPatientNotifications: (limit?: number) => Promise<PatientNotificationsResponse>;
  markPatientNotificationRead: (notificationId: number) => Promise<PatientNotificationItem>;
  markAllPatientNotificationsRead: () => Promise<PatientNotificationsResponse>;
  listPatientHospitals: (
    query?: PatientHospitalDirectoryQuery,
    options?: { signal?: AbortSignal },
  ) => Promise<PatientHospitalDirectoryResponse>;
  getPatientHospitalDetail: (
    hospitalId: number,
    options?: { signal?: AbortSignal },
  ) => Promise<PatientHospitalDetailResponse>;
  listPatientDoctors: (
    query?: PatientDoctorDirectoryQuery,
    options?: { signal?: AbortSignal },
  ) => Promise<PatientDoctorDirectoryResponse>;
  getPatientDoctorDetail: (
    doctorId: number,
    options?: { signal?: AbortSignal },
  ) => Promise<PatientDoctorDetailResponse>;
  getPatientDoctorSlots: (
    doctorId: number,
    hospitalId: number,
    params?: { from_date?: string; to_date?: string },
    options?: { signal?: AbortSignal },
  ) => Promise<PatientAvailableSlotsResponse>;
  listMyPatientAppointments: (
    params?: { timeframe?: "upcoming" | "past" | "all"; status?: string; page?: number; page_size?: number },
    options?: { signal?: AbortSignal },
  ) => Promise<PatientAppointmentListResponse>;
  bookMyPatientAppointment: (
    payload: PatientBookAppointmentRequest,
  ) => Promise<PatientAppointmentItem>;
  getMyPatientAppointment: (
    appointmentId: number,
    options?: { signal?: AbortSignal },
  ) => Promise<PatientAppointmentItem>;
  cancelMyPatientAppointment: (
    appointmentId: number,
    payload?: PatientCancelAppointmentRequest,
  ) => Promise<PatientAppointmentItem>;
  listMyMedicalRecords: (
    params?: { hospital_id?: number; page?: number; page_size?: number },
    options?: { signal?: AbortSignal },
  ) => Promise<PatientMedicalRecordListResponse>;
  getMyMedicalRecordDetail: (
    consultationId: number,
    options?: { signal?: AbortSignal },
  ) => Promise<PatientMedicalRecordDetailResponse>;
  listMyPrescriptions: (
    params?: { hospital_id?: number; page?: number; page_size?: number },
    options?: { signal?: AbortSignal },
  ) => Promise<PatientPrescriptionListResponse>;
  getMyPrescriptionDetail: (
    prescriptionId: number,
    options?: { signal?: AbortSignal },
  ) => Promise<PatientPrescriptionSummary>;
  downloadMyPrescriptionPdf: (prescriptionId: number) => Promise<Blob>;
}

/**
 * Creates a centralized Axios client configured for MediConnect /api/v1/ endpoints.
 * Injects Entra bearer tokens via `getAccessToken` and normalizes API error envelopes.
 */
export function createApiClient(config: ApiClientConfig): MediConnectApiClient {
  const http = axios.create({
    baseURL: config.baseUrl.replace(/\/+$/, ""),
    timeout: config.timeoutMs ?? 15_000,
    headers: {
      Accept: "application/json",
      "Content-Type": "application/json",
    },
  });

  let inFlightRefresh: Promise<string | null> | null = null;

  const runSingleFlightRefresh = async (): Promise<string | null> => {
    if (!config.refreshAccessToken) {
      return null;
    }
    if (!inFlightRefresh) {
      inFlightRefresh = Promise.resolve(config.refreshAccessToken())
        .catch(() => null)
        .finally(() => {
          inFlightRefresh = null;
        });
    }
    return inFlightRefresh;
  };

  http.interceptors.request.use(async (reqConfig) => {
    const taggedConfig = reqConfig as typeof reqConfig & { _mcAuthRetried?: boolean };
    let token: string | null = null;
    if (taggedConfig._mcAuthRetried && typeof reqConfig.headers.Authorization === "string") {
      token = reqConfig.headers.Authorization.replace(/^Bearer\s+/i, "");
    } else if (config.getAccessToken) {
      token = await config.getAccessToken();
      if (token) {
        reqConfig.headers.Authorization = `Bearer ${token}`;
      }
    }

    if (reqConfig.headers["X-Hospital-ID"] !== undefined) {
      delete reqConfig.headers["X-Hospital-ID"];
    }

    if (isHospitalScopedApiPath(reqConfig.url) && (!config.getAccessToken || Boolean(token))) {
      const hospitalId = config.getHospitalId?.() ?? null;
      if (hospitalId !== null) {
        if (!Number.isInteger(hospitalId) || hospitalId <= 0) {
          return Promise.reject(
            new ApiRequestError({
              message: "Invalid active hospital context.",
              statusCode: 400,
              errorCode: "invalid_hospital_context",
              correlationId: null,
            }),
          );
        }
        reqConfig.headers["X-Hospital-ID"] = String(hospitalId);
      } else if (config.getHospitalId) {
        return Promise.reject(
          new ApiRequestError({
            message: "An active authorized hospital must be selected before this request.",
            statusCode: 400,
            errorCode: "missing_hospital_context",
            correlationId: null,
          }),
        );
      }
    }

    return reqConfig;
  });

  http.interceptors.response.use(
    (response) => response,
    async (error: unknown) => {
      const normalized = normalizeAxiosError(error);
      if (normalized.statusCode === 401) {
        const axiosErr = axios.isAxiosError(error) ? error : null;
        const origConfig = axiosErr?.config as
          | (NonNullable<typeof axiosErr>["config"] & { _mcAuthRetried?: boolean })
          | undefined;
        const normalizedPath = normalizeApiPath(origConfig?.url);
        const canRetryWithRefresh =
          Boolean(origConfig) &&
          !origConfig?._mcAuthRetried &&
          normalizedPath !== "/api/v1/identity/logout" &&
          Boolean(config.refreshAccessToken);

        if (canRetryWithRefresh && origConfig) {
          const freshToken = await runSingleFlightRefresh();
          if (freshToken) {
            origConfig._mcAuthRetried = true;
            origConfig.headers = origConfig.headers ?? {};
            origConfig.headers.Authorization = `Bearer ${freshToken}`;
            try {
              return await http.request(origConfig);
            } catch (retryError: unknown) {
              const retryNormalized = normalizeAxiosError(retryError);
              if (retryNormalized.statusCode === 401) {
                config.onUnauthorized?.();
              }
              return Promise.reject(retryNormalized);
            }
          }
        }

        config.onUnauthorized?.();
      }
      return Promise.reject(normalized);
    },
  );

  return {
    http,
    async getApiHealth(): Promise<ApiHealthResponse> {
      const response = await http.get<ApiHealthResponse>("/api/v1/health");
      return response.data;
    },
    async getCurrentPrincipal(): Promise<CurrentPrincipal> {
      const response = await http.get<CurrentPrincipal>("/api/v1/identity/me");
      return response.data;
    },
    async logoutSession(): Promise<{ status: string; revoked: boolean }> {
      const response = await http.post<{ status: string; revoked: boolean }>(
        "/api/v1/identity/logout",
      );
      return response.data;
    },
    async acceptHospitalAdminInvitation(
      invitationId?: number,
    ): Promise<HospitalAdminInvitationAcceptResponse> {
      const response = await http.post<HospitalAdminInvitationAcceptResponse>(
        "/api/v1/identity/invitations/accept",
        invitationId ? { invitation_id: invitationId } : {},
      );
      return response.data;
    },
    async registerPatient(
      payload: PatientRegistrationRequest,
    ): Promise<PatientRegistrationResponse> {
      const response = await http.post<PatientRegistrationResponse>(
        "/api/v1/identity/register/patient",
        payload,
      );
      return response.data;
    },
    async getMyPatientProfile(): Promise<PatientProfile> {
      const response = await http.get<PatientProfile>("/api/v1/patients/me");
      return response.data;
    },
    async updateMyPatientProfile(payload: PatientProfileUpdateRequest): Promise<PatientProfile> {
      const response = await http.patch<PatientProfile>("/api/v1/patients/me", payload);
      return response.data;
    },
    async getMyPatientConsents(): Promise<PatientConsentsResponse> {
      const response = await http.get<PatientConsentsResponse>("/api/v1/patients/me/consents");
      return response.data;
    },
    async updateMyPatientConsents(
      payload: PatientConsentUpdateRequest,
    ): Promise<PatientConsentsResponse> {
      const response = await http.put<PatientConsentsResponse>(
        "/api/v1/patients/me/consents",
        payload,
      );
      return response.data;
    },
    async getAdminDashboard(): Promise<AdminDashboardResponse> {
      const response = await http.get<AdminDashboardResponse>("/api/v1/reporting/admin-dashboard");
      return response.data;
    },
    async getHospitalConfiguration(): Promise<HospitalConfigurationResponse> {
      const response = await http.get<HospitalConfigurationResponse>(
        "/api/v1/hospital/configuration",
      );
      return response.data;
    },
    async upsertHospitalConfiguration(
      payload: HospitalConfigurationUpsertRequest,
    ): Promise<HospitalConfigurationResponse> {
      const response = await http.put<HospitalConfigurationResponse>(
        "/api/v1/hospital/configuration",
        payload,
      );
      return response.data;
    },
    async validateHospitalConfiguration(
      payload: HospitalConfigurationUpsertRequest,
    ): Promise<HospitalConfigurationValidationResponse> {
      const response = await http.post<HospitalConfigurationValidationResponse>(
        "/api/v1/hospital/configuration/validate",
        payload,
      );
      return response.data;
    },
    async activateHospitalConfiguration(): Promise<HospitalConfigurationResponse> {
      const response = await http.post<HospitalConfigurationResponse>(
        "/api/v1/hospital/configuration/activate",
      );
      return response.data;
    },
    async deactivateHospitalConfiguration(): Promise<HospitalConfigurationResponse> {
      const response = await http.post<HospitalConfigurationResponse>(
        "/api/v1/hospital/configuration/deactivate",
      );
      return response.data;
    },
    async listDepartments(params?: Record<string, string>): Promise<DepartmentListResponse> {
      const response = await http.get<DepartmentListResponse>("/api/v1/hospital/departments", {
        params,
      });
      return response.data;
    },
    async getDepartment(departmentId: number): Promise<DepartmentResponse> {
      const response = await http.get<DepartmentResponse>(
        `/api/v1/hospital/departments/${departmentId}`,
      );
      return response.data;
    },
    async createDepartment(payload: DepartmentCreateRequest): Promise<DepartmentResponse> {
      const response = await http.post<DepartmentResponse>("/api/v1/hospital/departments", payload);
      return response.data;
    },
    async updateDepartment(
      departmentId: number,
      payload: DepartmentUpdateRequest,
    ): Promise<DepartmentResponse> {
      const response = await http.patch<DepartmentResponse>(
        `/api/v1/hospital/departments/${departmentId}`,
        payload,
      );
      return response.data;
    },
    async activateDepartment(departmentId: number): Promise<DepartmentResponse> {
      const response = await http.post<DepartmentResponse>(
        `/api/v1/hospital/departments/${departmentId}/activate`,
      );
      return response.data;
    },
    async deactivateDepartment(departmentId: number): Promise<DepartmentResponse> {
      const response = await http.post<DepartmentResponse>(
        `/api/v1/hospital/departments/${departmentId}/deactivate`,
      );
      return response.data;
    },
    async listSpecializations(
      params?: Record<string, string>,
    ): Promise<SpecializationListResponse> {
      const response = await http.get<SpecializationListResponse>(
        "/api/v1/hospital/specializations",
        { params },
      );
      return response.data;
    },
    async listGlobalSpecializationCatalog(): Promise<GlobalSpecializationCatalogResponse> {
      const response = await http.get<GlobalSpecializationCatalogResponse>(
        "/api/v1/hospital/specializations/catalog",
      );
      return response.data;
    },
    async replaceSpecializationDepartments(
      specializationId: number,
      departmentIds: number[],
    ): Promise<SpecializationResponse> {
      const response = await http.put<SpecializationResponse>(
        `/api/v1/hospital/specializations/${specializationId}/departments`,
        { department_ids: departmentIds },
      );
      return response.data;
    },
    async replaceDepartmentSpecializations(
      departmentId: number,
      specializationIds: number[],
    ): Promise<DepartmentResponse> {
      const response = await http.put<DepartmentResponse>(
        `/api/v1/hospital/departments/${departmentId}/specializations`,
        { specialization_ids: specializationIds },
      );
      return response.data;
    },
    async getSpecialization(specializationId: number): Promise<SpecializationResponse> {
      const response = await http.get<SpecializationResponse>(
        `/api/v1/hospital/specializations/${specializationId}`,
      );
      return response.data;
    },
    async addSpecialization(
      payload: SpecializationCreateRequest,
    ): Promise<SpecializationResponse> {
      const response = await http.post<SpecializationResponse>(
        "/api/v1/hospital/specializations",
        payload,
      );
      return response.data;
    },
    async updateSpecialization(
      specializationId: number,
      payload: SpecializationUpdateRequest,
    ): Promise<SpecializationResponse> {
      const response = await http.patch<SpecializationResponse>(
        `/api/v1/hospital/specializations/${specializationId}`,
        payload,
      );
      return response.data;
    },
    async activateSpecialization(specializationId: number): Promise<SpecializationResponse> {
      const response = await http.post<SpecializationResponse>(
        `/api/v1/hospital/specializations/${specializationId}/activate`,
      );
      return response.data;
    },
    async deactivateSpecialization(specializationId: number): Promise<SpecializationResponse> {
      const response = await http.post<SpecializationResponse>(
        `/api/v1/hospital/specializations/${specializationId}/deactivate`,
      );
      return response.data;
    },
    async listHospitalAuditLogs(params?: Record<string, string>): Promise<AuditLogListResponse> {
      const response = await http.get<AuditLogListResponse>("/api/v1/hospital/audit-logs", {
        params,
      });
      return response.data;
    },
    // Hospital Operations Workspace (/api/v1/hospital/*)
    async getHospitalOverview(): Promise<HospitalOperationsOverviewResponse> {
      const response = await http.get<HospitalOperationsOverviewResponse>(
        "/api/v1/hospital/overview",
      );
      return response.data;
    },
    async getHospitalNotifications(): Promise<HospitalNotificationsResponse> {
      const response = await http.get<HospitalNotificationsResponse>(
        "/api/v1/hospital/notifications",
      );
      return response.data;
    },
    async listHospitalDoctors(
      params?: Record<string, string>,
    ): Promise<HospitalDoctorListResponse> {
      const response = await http.get<HospitalDoctorListResponse>("/api/v1/hospital/doctors", {
        params,
      });
      return response.data;
    },
    async getHospitalDoctorDetail(doctorId: number): Promise<HospitalDoctorDetailResponse> {
      const response = await http.get<HospitalDoctorDetailResponse>(
        `/api/v1/hospital/doctors/${doctorId}`,
      );
      return response.data;
    },
    async createHospitalDoctor(
      payload: HospitalDoctorCreateRequest,
    ): Promise<HospitalDoctorSummary> {
      const response = await http.post<HospitalDoctorSummary>("/api/v1/hospital/doctors", payload);
      return response.data;
    },
    async updateHospitalDoctor(
      doctorId: number,
      payload: HospitalDoctorUpdateRequest,
    ): Promise<HospitalDoctorSummary> {
      const response = await http.patch<HospitalDoctorSummary>(
        `/api/v1/hospital/doctors/${doctorId}`,
        payload,
      );
      return response.data;
    },
    async setHospitalDoctorStatus(
      doctorId: number,
      doctorStatus: DoctorStatus,
    ): Promise<HospitalDoctorSummary> {
      const response = await http.post<HospitalDoctorSummary>(
        `/api/v1/hospital/doctors/${doctorId}/status`,
        { doctor_status: doctorStatus },
      );
      return response.data;
    },
    async replaceHospitalDoctorDepartments(
      doctorId: number,
      departmentIds: number[],
    ): Promise<HospitalDoctorSummary> {
      const response = await http.put<HospitalDoctorSummary>(
        `/api/v1/hospital/doctors/${doctorId}/departments`,
        { department_ids: departmentIds },
      );
      return response.data;
    },
    async replaceHospitalDoctorSpecializations(
      doctorId: number,
      specializationIds: number[],
    ): Promise<HospitalDoctorSummary> {
      const response = await http.put<HospitalDoctorSummary>(
        `/api/v1/hospital/doctors/${doctorId}/specializations`,
        { specialization_ids: specializationIds },
      );
      return response.data;
    },
    async listHospitalStaff(params?: Record<string, string>): Promise<HospitalStaffListResponse> {
      const response = await http.get<HospitalStaffListResponse>("/api/v1/hospital/staff", {
        params,
      });
      return response.data;
    },
    async inviteHospitalStaff(
      payload: HospitalStaffInviteRequest,
    ): Promise<HospitalStaffInviteResponse> {
      const response = await http.post<HospitalStaffInviteResponse>(
        "/api/v1/hospital/staff/invitations",
        payload,
      );
      return response.data;
    },
    async resendHospitalStaffInvitation(
      membershipId: number,
    ): Promise<HospitalStaffInviteResponse> {
      const response = await http.post<HospitalStaffInviteResponse>(
        `/api/v1/hospital/staff/${membershipId}/resend-invitation`,
      );
      return response.data;
    },
    async activateHospitalStaff(membershipId: number): Promise<HospitalStaffMemberItem> {
      const response = await http.post<HospitalStaffMemberItem>(
        `/api/v1/hospital/staff/${membershipId}/activate`,
      );
      return response.data;
    },
    async suspendHospitalStaff(membershipId: number): Promise<HospitalStaffMemberItem> {
      const response = await http.post<HospitalStaffMemberItem>(
        `/api/v1/hospital/staff/${membershipId}/suspend`,
      );
      return response.data;
    },
    async revokeHospitalStaff(membershipId: number): Promise<HospitalStaffMemberItem> {
      const response = await http.post<HospitalStaffMemberItem>(
        `/api/v1/hospital/staff/${membershipId}/revoke`,
      );
      return response.data;
    },
    async getHospitalSchedules(
      params?: Record<string, string>,
    ): Promise<HospitalScheduleBundleResponse> {
      const response = await http.get<HospitalScheduleBundleResponse>(
        "/api/v1/hospital/schedules",
        { params },
      );
      return response.data;
    },
    async createHospitalWorkingHour(
      payload: WorkingHourCreateRequest,
    ): Promise<HospitalDoctorWorkingHourItem> {
      const response = await http.post<HospitalDoctorWorkingHourItem>(
        "/api/v1/hospital/schedules/working-hours",
        payload,
      );
      return response.data;
    },
    async updateHospitalWorkingHour(
      workingHourId: number,
      payload: WorkingHourUpdateRequest,
    ): Promise<HospitalDoctorWorkingHourItem> {
      const response = await http.patch<HospitalDoctorWorkingHourItem>(
        `/api/v1/hospital/schedules/working-hours/${workingHourId}`,
        payload,
      );
      return response.data;
    },
    async deleteHospitalWorkingHour(workingHourId: number): Promise<void> {
      await http.delete(`/api/v1/hospital/schedules/working-hours/${workingHourId}`);
    },
    async createHospitalDoctorLeave(
      payload: DoctorLeaveCreateRequest,
    ): Promise<HospitalDoctorLeaveItem> {
      const response = await http.post<HospitalDoctorLeaveItem>(
        "/api/v1/hospital/schedules/leaves",
        payload,
      );
      return response.data;
    },
    async deleteHospitalDoctorLeave(leaveId: number): Promise<void> {
      await http.delete(`/api/v1/hospital/schedules/leaves/${leaveId}`);
    },
    async createHospitalHoliday(
      payload: HospitalHolidayCreateRequest,
    ): Promise<HospitalHolidayItem> {
      const response = await http.post<HospitalHolidayItem>(
        "/api/v1/hospital/schedules/holidays",
        payload,
      );
      return response.data;
    },
    async deleteHospitalHoliday(holidayId: number): Promise<void> {
      await http.delete(`/api/v1/hospital/schedules/holidays/${holidayId}`);
    },
    async generateHospitalSlots(payload: SlotGenerateRequest): Promise<SlotGenerateResponse> {
      const response = await http.post<SlotGenerateResponse>(
        "/api/v1/hospital/schedules/slots/generate",
        payload,
      );
      return response.data;
    },
    async listHospitalAvailabilityRequests(params?: {
      request_status?: string;
      request_type?: string;
      doctor_id?: number;
    }): Promise<HospitalAvailabilityRequestListResponse> {
      const response = await http.get<HospitalAvailabilityRequestListResponse>(
        "/api/v1/hospital/schedules/availability-requests",
        { params },
      );
      return response.data;
    },
    async getHospitalAvailabilityRequestImpact(
      requestId: number,
    ): Promise<HospitalAvailabilityRequestImpactResponse> {
      const response = await http.get<HospitalAvailabilityRequestImpactResponse>(
        `/api/v1/hospital/schedules/availability-requests/${requestId}/impact`,
      );
      return response.data;
    },
    async reviewHospitalAvailabilityRequest(
      requestId: number,
      payload: HospitalAvailabilityRequestReviewRequest,
    ): Promise<HospitalAvailabilityRequestReviewResponse> {
      const response = await http.patch<HospitalAvailabilityRequestReviewResponse>(
        `/api/v1/hospital/schedules/availability-requests/${requestId}/review`,
        payload,
      );
      return response.data;
    },
    async listHospitalAppointments(
      params?: Record<string, string>,
    ): Promise<HospitalAppointmentListResponse> {
      const response = await http.get<HospitalAppointmentListResponse>(
        "/api/v1/hospital/appointments",
        { params },
      );
      return response.data;
    },
    async getHospitalAppointmentDetail(
      appointmentId: number,
    ): Promise<HospitalAppointmentDetailResponse> {
      const response = await http.get<HospitalAppointmentDetailResponse>(
        `/api/v1/hospital/appointments/${appointmentId}`,
      );
      return response.data;
    },
    async updateHospitalAppointmentStatus(
      appointmentId: number,
      payload: HospitalAppointmentStatusUpdateRequest,
    ): Promise<HospitalAppointmentDetailResponse> {
      const response = await http.patch<HospitalAppointmentDetailResponse>(
        `/api/v1/hospital/appointments/${appointmentId}/status`,
        payload,
      );
      return response.data;
    },
    async listHospitalPatients(
      params?: Record<string, string>,
    ): Promise<HospitalPatientListResponse> {
      const response = await http.get<HospitalPatientListResponse>("/api/v1/hospital/patients", {
        params,
      });
      return response.data;
    },
    async getHospitalPatientDetail(patientId: number): Promise<HospitalPatientDetailResponse> {
      const response = await http.get<HospitalPatientDetailResponse>(
        `/api/v1/hospital/patients/${patientId}`,
      );
      return response.data;
    },
    async updateHospitalPatientEnrollment(
      patientId: number,
      payload: HospitalPatientUpdateRequest,
    ): Promise<HospitalPatientDetailResponse> {
      const response = await http.patch<HospitalPatientDetailResponse>(
        `/api/v1/hospital/patients/${patientId}`,
        payload,
      );
      return response.data;
    },
    async getHospitalReports(params?: Record<string, string>): Promise<HospitalReportsResponse> {
      const response = await http.get<HospitalReportsResponse>("/api/v1/hospital/reports", {
        params,
      });
      return response.data;
    },
    async listAvailableRescheduleSlots(
      params?: Record<string, string>,
    ): Promise<HospitalRescheduleSlotListResponse> {
      const response = await http.get<HospitalRescheduleSlotListResponse>(
        "/api/v1/hospital/appointments/available-slots",
        { params },
      );
      return response.data;
    },
    async rescheduleHospitalAppointment(
      appointmentId: number,
      payload: HospitalAppointmentRescheduleRequest,
    ): Promise<HospitalAppointmentDetailResponse> {
      const response = await http.post<HospitalAppointmentDetailResponse>(
        `/api/v1/hospital/appointments/${appointmentId}/reschedule`,
        payload,
      );
      return response.data;
    },
    async listHospitalWaitingList(
      params?: Record<string, string>,
    ): Promise<HospitalWaitingListResponse> {
      const response = await http.get<HospitalWaitingListResponse>(
        "/api/v1/hospital/waiting-list",
        { params },
      );
      return response.data;
    },
    async createHospitalWaitingListEntry(
      payload: HospitalWaitingListCreateRequest,
    ): Promise<HospitalWaitingListItem> {
      const response = await http.post<HospitalWaitingListItem>(
        "/api/v1/hospital/waiting-list",
        payload,
      );
      return response.data;
    },
    async updateHospitalWaitingListEntry(
      waitingListId: number,
      payload: HospitalWaitingListUpdateRequest,
    ): Promise<HospitalWaitingListItem> {
      const response = await http.patch<HospitalWaitingListItem>(
        `/api/v1/hospital/waiting-list/${waitingListId}`,
        payload,
      );
      return response.data;
    },
    async promoteHospitalWaitingListEntry(
      waitingListId: number,
      payload: HospitalWaitingListPromoteRequest,
    ): Promise<HospitalAppointmentDetailResponse> {
      const response = await http.post<HospitalAppointmentDetailResponse>(
        `/api/v1/hospital/waiting-list/${waitingListId}/promote`,
        payload,
      );
      return response.data;
    },
    async getHospitalProfile(): Promise<HospitalProfileResponse> {
      const response = await http.get<HospitalProfileResponse>("/api/v1/hospital/profile");
      return response.data;
    },
    async updateHospitalProfile(
      payload: HospitalProfileUpdateRequest,
    ): Promise<HospitalProfileResponse> {
      const response = await http.put<HospitalProfileResponse>("/api/v1/hospital/profile", payload);
      return response.data;
    },
    async uploadHospitalProfileImage(file: File): Promise<HospitalProfileResponse> {
      const formData = new FormData();
      formData.append("file", file);
      const response = await http.post<HospitalProfileResponse>(
        "/api/v1/hospital/profile/image",
        formData,
        { headers: { "Content-Type": "multipart/form-data" } },
      );
      return response.data;
    },
    async deleteHospitalProfileImage(): Promise<HospitalProfileResponse> {
      const response = await http.delete<HospitalProfileResponse>(
        "/api/v1/hospital/profile/image",
      );
      return response.data;
    },
    async getHospitalPreferences(): Promise<HospitalPreferencesResponse> {
      const response = await http.get<HospitalPreferencesResponse>(
        "/api/v1/hospital/configuration/preferences",
      );
      return response.data;
    },
    async updateHospitalPreferences(
      payload: HospitalPreferencesUpdateRequest,
    ): Promise<HospitalPreferencesResponse> {
      const response = await http.put<HospitalPreferencesResponse>(
        "/api/v1/hospital/configuration/preferences",
        payload,
      );
      return response.data;
    },
    async saveHospitalConfigurationDraft(
      payload: HospitalConfigurationDraftRequest,
    ): Promise<HospitalConfigurationResponse> {
      const response = await http.put<HospitalConfigurationResponse>(
        "/api/v1/hospital/configuration/draft",
        payload,
      );
      return response.data;
    },
    async listHospitalNameChangeRequests(): Promise<HospitalNameChangeRequestListResponse> {
      const response = await http.get<HospitalNameChangeRequestListResponse>(
        "/api/v1/hospital/name-change-requests",
      );
      return response.data;
    },
    async createHospitalNameChangeRequest(
      payload: HospitalNameChangeRequestCreate,
    ): Promise<HospitalNameChangeRequestItem> {
      const response = await http.post<HospitalNameChangeRequestItem>(
        "/api/v1/hospital/name-change-requests",
        payload,
      );
      return response.data;
    },
    async cancelHospitalNameChangeRequest(
      requestId: number,
    ): Promise<HospitalNameChangeRequestItem> {
      const response = await http.post<HospitalNameChangeRequestItem>(
        `/api/v1/hospital/name-change-requests/${requestId}/cancel`,
      );
      return response.data;
    },
    async listPlatformNameChangeRequests(
      params?: Record<string, string>,
    ): Promise<PlatformNameChangeRequestListResponse> {
      const response = await http.get<PlatformNameChangeRequestListResponse>(
        "/api/v1/platform/name-change-requests",
        { params },
      );
      return response.data;
    },
    async reviewPlatformNameChangeRequest(
      requestId: number,
    ): Promise<HospitalNameChangeRequestItem> {
      const response = await http.post<HospitalNameChangeRequestItem>(
        `/api/v1/platform/name-change-requests/${requestId}/review`,
      );
      return response.data;
    },
    async approvePlatformNameChangeRequest(
      requestId: number,
      payload: NameChangeDecisionRequest,
    ): Promise<HospitalNameChangeRequestItem> {
      const response = await http.post<HospitalNameChangeRequestItem>(
        `/api/v1/platform/name-change-requests/${requestId}/approve`,
        payload,
      );
      return response.data;
    },
    async rejectPlatformNameChangeRequest(
      requestId: number,
      payload: NameChangeDecisionRequest,
    ): Promise<HospitalNameChangeRequestItem> {
      const response = await http.post<HospitalNameChangeRequestItem>(
        `/api/v1/platform/name-change-requests/${requestId}/reject`,
        payload,
      );
      return response.data;
    },
    async getPlatformDashboard(
      params?: Record<string, string>,
    ): Promise<PlatformDashboardResponse> {
      const response = await http.get<PlatformDashboardResponse>("/api/v1/platform/dashboard", {
        params,
      });
      return response.data;
    },
    async listPlatformHospitals(
      params?: Record<string, string>,
    ): Promise<PlatformHospitalListResponse> {
      const response = await http.get<PlatformHospitalListResponse>("/api/v1/platform/hospitals", {
        params,
      });
      return response.data;
    },
    async getPlatformHospitalDetail(hospitalId: number): Promise<PlatformHospitalDetailResponse> {
      const response = await http.get<PlatformHospitalDetailResponse>(
        `/api/v1/platform/hospitals/${hospitalId}`,
      );
      return response.data;
    },
    async createPlatformHospital(
      payload: PlatformHospitalCreateRequest,
    ): Promise<PlatformHospitalSummary> {
      const response = await http.post<PlatformHospitalSummary>(
        "/api/v1/platform/hospitals",
        payload,
      );
      return response.data;
    },
    async updatePlatformHospital(
      hospitalId: number,
      payload: PlatformHospitalUpdateRequest,
    ): Promise<PlatformHospitalSummary> {
      const response = await http.patch<PlatformHospitalSummary>(
        `/api/v1/platform/hospitals/${hospitalId}`,
        payload,
      );
      return response.data;
    },
    async activatePlatformHospital(
      hospitalId: number,
      payload?: PlatformHospitalStatusActionRequest,
    ): Promise<PlatformHospitalSummary> {
      const response = await http.post<PlatformHospitalSummary>(
        `/api/v1/platform/hospitals/${hospitalId}/activate`,
        payload ?? {},
      );
      return response.data;
    },
    async reactivatePlatformHospital(
      hospitalId: number,
      payload?: PlatformHospitalStatusActionRequest,
    ): Promise<PlatformHospitalSummary> {
      const response = await http.post<PlatformHospitalSummary>(
        `/api/v1/platform/hospitals/${hospitalId}/reactivate`,
        payload ?? {},
      );
      return response.data;
    },
    async deactivatePlatformHospital(
      hospitalId: number,
      payload?: PlatformHospitalStatusActionRequest,
    ): Promise<PlatformHospitalSummary> {
      const response = await http.post<PlatformHospitalSummary>(
        `/api/v1/platform/hospitals/${hospitalId}/deactivate`,
        payload ?? {},
      );
      return response.data;
    },
    async suspendPlatformHospital(
      hospitalId: number,
      payload?: PlatformHospitalStatusActionRequest,
    ): Promise<PlatformHospitalSummary> {
      const response = await http.post<PlatformHospitalSummary>(
        `/api/v1/platform/hospitals/${hospitalId}/suspend`,
        payload ?? {},
      );
      return response.data;
    },
    async deletePlatformHospital(hospitalId: number, reason?: string): Promise<void> {
      await http.delete(`/api/v1/platform/hospitals/${hospitalId}`, {
        params: reason ? { reason } : undefined,
      });
    },
    async listPlatformUsers(params?: Record<string, string>): Promise<PlatformUserListResponse> {
      const response = await http.get<PlatformUserListResponse>("/api/v1/platform/users", {
        params,
      });
      return response.data;
    },
    async getPlatformUserDetail(userId: number): Promise<PlatformUserDetailResponse> {
      const response = await http.get<PlatformUserDetailResponse>(
        `/api/v1/platform/users/${userId}`,
      );
      return response.data;
    },
    async getPlatformUserEntraStatus(userId: number): Promise<PlatformEntraUserStatusResponse> {
      const response = await http.get<PlatformEntraUserStatusResponse>(
        `/api/v1/platform/users/${userId}/entra-status`,
      );
      return response.data;
    },
    async activatePlatformUser(userId: number): Promise<PlatformUserSummary> {
      const response = await http.post<PlatformUserSummary>(
        `/api/v1/platform/users/${userId}/activate`,
      );
      return response.data;
    },
    async reactivatePlatformUser(
      userId: number,
      payload?: PlatformUserActionReasonRequest,
    ): Promise<PlatformUserSummary> {
      const response = await http.post<PlatformUserSummary>(
        `/api/v1/platform/users/${userId}/reactivate`,
        payload ?? {},
      );
      return response.data;
    },
    async deactivatePlatformUser(userId: number): Promise<PlatformUserSummary> {
      const response = await http.post<PlatformUserSummary>(
        `/api/v1/platform/users/${userId}/deactivate`,
      );
      return response.data;
    },
    async suspendPlatformUser(
      userId: number,
      payload?: PlatformUserActionReasonRequest,
    ): Promise<PlatformUserSummary> {
      const response = await http.post<PlatformUserSummary>(
        `/api/v1/platform/users/${userId}/suspend`,
        payload ?? {},
      );
      return response.data;
    },
    async deprovisionPlatformUser(
      userId: number,
      payload: PlatformUserDeprovisionRequest,
    ): Promise<PlatformUserSummary> {
      const response = await http.post<PlatformUserSummary>(
        `/api/v1/platform/users/${userId}/deprovision`,
        payload,
      );
      return response.data;
    },
    async restorePlatformUser(
      userId: number,
      payload: PlatformUserRestoreRequest,
    ): Promise<PlatformUserSummary> {
      const response = await http.post<PlatformUserSummary>(
        `/api/v1/platform/users/${userId}/restore`,
        payload,
      );
      return response.data;
    },
    async blockPlatformUser(
      userId: number,
      payload?: PlatformUserActionReasonRequest,
    ): Promise<PlatformUserSummary> {
      const response = await http.post<PlatformUserSummary>(
        `/api/v1/platform/users/${userId}/block`,
        payload ?? {},
      );
      return response.data;
    },
    async linkPlatformUserIdentity(
      userId: number,
      payload: PlatformLinkAdminIdentityRequest,
    ): Promise<PlatformUserSummary> {
      const response = await http.post<PlatformUserSummary>(
        `/api/v1/platform/users/${userId}/link-identity`,
        payload,
      );
      return response.data;
    },
    async assignPlatformUserRole(
      userId: number,
      payload: PlatformUserRoleAssignRequest,
    ): Promise<PlatformUserSummary> {
      const response = await http.post<PlatformUserSummary>(
        `/api/v1/platform/users/${userId}/roles`,
        payload,
      );
      return response.data;
    },
    async revokePlatformUserRole(
      userId: number,
      roleName: RoleName,
    ): Promise<PlatformUserSummary> {
      const response = await http.delete<PlatformUserSummary>(
        `/api/v1/platform/users/${userId}/roles/${encodeURIComponent(roleName)}`,
      );
      return response.data;
    },
    async listPlatformHospitalAdmins(
      params?: Record<string, string>,
    ): Promise<PlatformHospitalAdminListResponse> {
      const response = await http.get<PlatformHospitalAdminListResponse>(
        "/api/v1/platform/hospital-admins",
        { params },
      );
      return response.data;
    },
    async assignPlatformHospitalAdmin(
      payload: PlatformAssignHospitalAdminRequest,
    ): Promise<PlatformHospitalAdminMembershipItem> {
      const response = await http.post<PlatformHospitalAdminMembershipItem>(
        "/api/v1/platform/hospital-admins/memberships",
        payload,
      );
      return response.data;
    },
    async invitePlatformHospitalAdmin(
      payload: PlatformHospitalAdminInviteRequest,
    ): Promise<PlatformHospitalAdminInviteResponse> {
      const response = await http.post<PlatformHospitalAdminInviteResponse>(
        "/api/v1/platform/hospital-admins/invitations",
        payload,
      );
      return response.data;
    },
    async linkPlatformHospitalAdminIdentity(
      membershipId: number,
      payload: PlatformLinkAdminIdentityRequest,
    ): Promise<PlatformHospitalAdminMembershipItem> {
      const response = await http.post<PlatformHospitalAdminMembershipItem>(
        `/api/v1/platform/hospital-admins/memberships/${membershipId}/link-identity`,
        payload,
      );
      return response.data;
    },
    async resendPlatformHospitalAdminInvitation(
      membershipId: number,
    ): Promise<PlatformHospitalAdminInviteResponse> {
      const response = await http.post<PlatformHospitalAdminInviteResponse>(
        `/api/v1/platform/hospital-admins/memberships/${membershipId}/resend-invitation`,
      );
      return response.data;
    },
    async resendPlatformHospitalAdminBrandedEmail(
      membershipId: number,
    ): Promise<PlatformInvitationEmailResendResponse> {
      const response = await http.post<PlatformInvitationEmailResendResponse>(
        `/api/v1/platform/hospital-admins/memberships/${membershipId}/resend-email`,
      );
      return response.data;
    },
    async checkPlatformHospitalAdminRedemption(
      membershipId: number,
    ): Promise<PlatformInvitationRedemptionCheckResponse> {
      const response = await http.post<PlatformInvitationRedemptionCheckResponse>(
        `/api/v1/platform/hospital-admins/memberships/${membershipId}/check-redemption`,
      );
      return response.data;
    },
    async createNewPlatformHospitalAdminInvitation(
      membershipId: number,
    ): Promise<PlatformHospitalAdminInviteResponse> {
      const response = await http.post<PlatformHospitalAdminInviteResponse>(
        `/api/v1/platform/hospital-admins/memberships/${membershipId}/new-invitation`,
      );
      return response.data;
    },
    async getPlatformInvitationCircuitBreaker(): Promise<PlatformGraphCircuitBreakerStatusResponse> {
      const response = await http.get<PlatformGraphCircuitBreakerStatusResponse>(
        "/api/v1/platform/invitations/circuit-breaker",
      );
      return response.data;
    },
    async resetPlatformInvitationCircuitBreaker(): Promise<PlatformGraphCircuitBreakerStatusResponse> {
      const response = await http.post<PlatformGraphCircuitBreakerStatusResponse>(
        "/api/v1/platform/invitations/circuit-breaker/reset",
      );
      return response.data;
    },
    async activatePlatformHospitalAdminMembership(
      membershipId: number,
      payload?: PlatformUserActionReasonRequest,
    ): Promise<PlatformHospitalAdminMembershipItem> {
      const response = await http.post<PlatformHospitalAdminMembershipItem>(
        `/api/v1/platform/hospital-admins/memberships/${membershipId}/activate`,
        payload ?? {},
      );
      return response.data;
    },
    async deactivatePlatformHospitalAdminMembership(
      membershipId: number,
      payload?: PlatformUserActionReasonRequest,
    ): Promise<PlatformHospitalAdminMembershipItem> {
      const response = await http.post<PlatformHospitalAdminMembershipItem>(
        `/api/v1/platform/hospital-admins/memberships/${membershipId}/deactivate`,
        payload ?? {},
      );
      return response.data;
    },
    async revokePlatformHospitalAdminMembership(
      membershipId: number,
    ): Promise<PlatformHospitalAdminMembershipItem> {
      const response = await http.post<PlatformHospitalAdminMembershipItem>(
        `/api/v1/platform/hospital-admins/memberships/${membershipId}/revoke`,
      );
      return response.data;
    },
    async deletePendingPlatformHospitalAdminInvitation(
      membershipId: number,
      payload: PlatformPendingInvitationDeleteRequest,
    ): Promise<PlatformPendingInvitationDeleteResponse> {
      const response = await http.delete<PlatformPendingInvitationDeleteResponse>(
        `/api/v1/platform/hospital-admins/memberships/${membershipId}/pending-invitation`,
        { data: payload },
      );
      return response.data;
    },
    async deletePendingPlatformUserAccount(
      userId: number,
      payload: PlatformPendingInvitationDeleteRequest,
    ): Promise<PlatformPendingAccountDeleteResponse> {
      const response = await http.delete<PlatformPendingAccountDeleteResponse>(
        `/api/v1/platform/users/${userId}/pending-account`,
        { data: payload },
      );
      return response.data;
    },
    async listPlatformSpecializations(
      params?: Record<string, string>,
    ): Promise<PlatformSpecializationListResponse> {
      const response = await http.get<PlatformSpecializationListResponse>(
        "/api/v1/platform/specializations",
        { params },
      );
      return response.data;
    },
    async createPlatformSpecialization(
      payload: PlatformSpecializationCreateRequest,
    ): Promise<PlatformSpecializationItem> {
      const response = await http.post<PlatformSpecializationItem>(
        "/api/v1/platform/specializations",
        payload,
      );
      return response.data;
    },
    async updatePlatformSpecialization(
      specializationId: number,
      payload: PlatformSpecializationUpdateRequest,
    ): Promise<PlatformSpecializationItem> {
      const response = await http.patch<PlatformSpecializationItem>(
        `/api/v1/platform/specializations/${specializationId}`,
        payload,
      );
      return response.data;
    },
    async listPlatformAuditLogs(params?: Record<string, string>): Promise<AuditLogListResponse> {
      const response = await http.get<AuditLogListResponse>("/api/v1/platform/audit-logs", {
        params,
      });
      return response.data;
    },
    async getPlatformRoles(): Promise<PlatformRolesResponse> {
      const response = await http.get<PlatformRolesResponse>("/api/v1/platform/roles");
      return response.data;
    },
    async getPlatformReports(
      params?: Record<string, string>,
    ): Promise<PlatformReportsResponse> {
      const response = await http.get<PlatformReportsResponse>("/api/v1/platform/reports", {
        params,
      });
      return response.data;
    },
    async getPlatformSettings(): Promise<PlatformSettingsResponse> {
      const response = await http.get<PlatformSettingsResponse>("/api/v1/platform/settings");
      return response.data;
    },
    async getPlatformNotifications(): Promise<PlatformNotificationsResponse> {
      const response = await http.get<PlatformNotificationsResponse>(
        "/api/v1/platform/notifications",
      );
      return response.data;
    },
    async getPlatformSystemHealth(): Promise<PlatformSystemHealthResponse> {
      const response = await http.get<PlatformSystemHealthResponse>(
        "/api/v1/platform/system-health",
      );
      return response.data;
    },
    async listClinicalDepartments(
      params?: Record<string, string>,
    ): Promise<PlatformDepartmentListResponse> {
      const response = await http.get<PlatformDepartmentListResponse>(
        "/api/v1/platform/clinical/departments",
        { params },
      );
      return response.data;
    },
    async getClinicalDepartmentDetail(
      departmentId: number,
    ): Promise<PlatformDepartmentDetailResponse> {
      const response = await http.get<PlatformDepartmentDetailResponse>(
        `/api/v1/platform/clinical/departments/${departmentId}`,
      );
      return response.data;
    },
    async createClinicalDepartment(
      payload: PlatformDepartmentCreateRequest,
    ): Promise<PlatformDepartmentItem> {
      const response = await http.post<PlatformDepartmentItem>(
        "/api/v1/platform/clinical/departments",
        payload,
      );
      return response.data;
    },
    async updateClinicalDepartment(
      departmentId: number,
      payload: PlatformDepartmentUpdateRequest,
    ): Promise<PlatformDepartmentItem> {
      const response = await http.patch<PlatformDepartmentItem>(
        `/api/v1/platform/clinical/departments/${departmentId}`,
        payload,
      );
      return response.data;
    },
    async activateClinicalDepartment(departmentId: number): Promise<PlatformDepartmentItem> {
      const response = await http.post<PlatformDepartmentItem>(
        `/api/v1/platform/clinical/departments/${departmentId}/activate`,
      );
      return response.data;
    },
    async deactivateClinicalDepartment(departmentId: number): Promise<PlatformDepartmentItem> {
      const response = await http.post<PlatformDepartmentItem>(
        `/api/v1/platform/clinical/departments/${departmentId}/deactivate`,
      );
      return response.data;
    },
    async archiveClinicalDepartment(departmentId: number): Promise<PlatformDepartmentItem> {
      const response = await http.post<PlatformDepartmentItem>(
        `/api/v1/platform/clinical/departments/${departmentId}/archive`,
      );
      return response.data;
    },
    async deleteClinicalDepartment(departmentId: number): Promise<void> {
      await http.delete(`/api/v1/platform/clinical/departments/${departmentId}`);
    },
    async listClinicalDoctors(
      params?: Record<string, string>,
    ): Promise<PlatformDoctorListResponse> {
      const response = await http.get<PlatformDoctorListResponse>(
        "/api/v1/platform/clinical/doctors",
        { params },
      );
      return response.data;
    },
    async getClinicalDoctorDetail(doctorId: number): Promise<PlatformDoctorDetailResponse> {
      const response = await http.get<PlatformDoctorDetailResponse>(
        `/api/v1/platform/clinical/doctors/${doctorId}`,
      );
      return response.data;
    },
    async createClinicalDoctor(
      payload: PlatformDoctorCreateRequest,
    ): Promise<PlatformDoctorSummary> {
      const response = await http.post<PlatformDoctorSummary>(
        "/api/v1/platform/clinical/doctors",
        payload,
      );
      return response.data;
    },
    async updateClinicalDoctor(
      doctorId: number,
      payload: PlatformDoctorUpdateRequest,
    ): Promise<PlatformDoctorSummary> {
      const response = await http.patch<PlatformDoctorSummary>(
        `/api/v1/platform/clinical/doctors/${doctorId}`,
        payload,
      );
      return response.data;
    },
    async activateClinicalDoctor(
      doctorId: number,
      hospitalId?: number,
    ): Promise<PlatformDoctorSummary> {
      const response = await http.post<PlatformDoctorSummary>(
        `/api/v1/platform/clinical/doctors/${doctorId}/activate`,
        undefined,
        { params: hospitalId ? { hospital_id: String(hospitalId) } : undefined },
      );
      return response.data;
    },
    async deactivateClinicalDoctor(
      doctorId: number,
      hospitalId?: number,
    ): Promise<PlatformDoctorSummary> {
      const response = await http.post<PlatformDoctorSummary>(
        `/api/v1/platform/clinical/doctors/${doctorId}/deactivate`,
        undefined,
        { params: hospitalId ? { hospital_id: String(hospitalId) } : undefined },
      );
      return response.data;
    },
    async suspendClinicalDoctor(
      doctorId: number,
      payload?: PlatformUserActionReasonRequest,
    ): Promise<PlatformDoctorSummary> {
      const response = await http.post<PlatformDoctorSummary>(
        `/api/v1/platform/clinical/doctors/${doctorId}/suspend`,
        payload ?? {},
      );
      return response.data;
    },
    async blockClinicalDoctorLogin(
      doctorId: number,
      payload?: PlatformUserActionReasonRequest,
    ): Promise<PlatformDoctorSummary> {
      const response = await http.post<PlatformDoctorSummary>(
        `/api/v1/platform/clinical/doctors/${doctorId}/block-login`,
        payload ?? {},
      );
      return response.data;
    },
    async restoreClinicalDoctor(doctorId: number): Promise<PlatformDoctorSummary> {
      const response = await http.post<PlatformDoctorSummary>(
        `/api/v1/platform/clinical/doctors/${doctorId}/restore`,
      );
      return response.data;
    },
    async addClinicalDoctorAffiliation(
      doctorId: number,
      payload: PlatformDoctorAffiliationCreateRequest,
    ): Promise<PlatformDoctorSummary> {
      const response = await http.post<PlatformDoctorSummary>(
        `/api/v1/platform/clinical/doctors/${doctorId}/affiliations`,
        payload,
      );
      return response.data;
    },
    async updateClinicalDoctorAffiliation(
      doctorId: number,
      hospitalId: number,
      payload: PlatformDoctorAffiliationUpdateRequest,
    ): Promise<PlatformDoctorSummary> {
      const response = await http.patch<PlatformDoctorSummary>(
        `/api/v1/platform/clinical/doctors/${doctorId}/affiliations/${hospitalId}`,
        payload,
      );
      return response.data;
    },
    async removeClinicalDoctorAffiliation(
      doctorId: number,
      hospitalId: number,
    ): Promise<PlatformDoctorSummary> {
      const response = await http.delete<PlatformDoctorSummary>(
        `/api/v1/platform/clinical/doctors/${doctorId}/affiliations/${hospitalId}`,
      );
      return response.data;
    },
    async replaceClinicalDoctorDepartments(
      doctorId: number,
      hospitalId: number,
      departmentIds: number[],
    ): Promise<PlatformDoctorSummary> {
      const response = await http.put<PlatformDoctorSummary>(
        `/api/v1/platform/clinical/doctors/${doctorId}/hospitals/${hospitalId}/departments`,
        { department_ids: departmentIds },
      );
      return response.data;
    },
    async replaceClinicalDoctorSpecializations(
      doctorId: number,
      specializationIds: number[],
    ): Promise<PlatformDoctorSummary> {
      const response = await http.put<PlatformDoctorSummary>(
        `/api/v1/platform/clinical/doctors/${doctorId}/specializations`,
        { specialization_ids: specializationIds },
      );
      return response.data;
    },
    async getHospitalSpecializationsAdoption(
      hospitalId: number,
    ): Promise<PlatformHospitalSpecializationAdoptionResponse> {
      const response = await http.get<PlatformHospitalSpecializationAdoptionResponse>(
        `/api/v1/platform/clinical/hospitals/${hospitalId}/specializations`,
      );
      return response.data;
    },
    async adoptHospitalSpecialization(
      hospitalId: number,
      specializationId: number,
    ): Promise<PlatformHospitalSpecializationAdoptionItem> {
      const response = await http.post<PlatformHospitalSpecializationAdoptionItem>(
        `/api/v1/platform/clinical/hospitals/${hospitalId}/specializations/${specializationId}/adopt`,
      );
      return response.data;
    },
    async toggleHospitalSpecialization(
      hospitalId: number,
      specializationId: number,
      isActive: boolean,
    ): Promise<PlatformHospitalSpecializationAdoptionItem> {
      const response = await http.post<PlatformHospitalSpecializationAdoptionItem>(
        `/api/v1/platform/clinical/hospitals/${hospitalId}/specializations/${specializationId}/toggle`,
        { is_active: isActive },
      );
      return response.data;
    },
    async doctorLoginWithPassword(
      payload: DoctorPasswordLoginRequest,
    ): Promise<DoctorPasswordLoginResponse> {
      const response = await http.post<DoctorPasswordLoginResponse>(
        "/api/v1/auth/doctor/login",
        payload,
      );
      return response.data;
    },
    async getDoctorActivationStatus(token: string): Promise<DoctorActivationStatusResponse> {
      const response = await http.get<DoctorActivationStatusResponse>(
        "/api/v1/auth/doctor/activation-status",
        { params: { token } },
      );
      return response.data;
    },
    async activateDoctorAccount(
      payload: DoctorActivateAccountRequest,
    ): Promise<DoctorActivateAccountResponse> {
      const response = await http.post<DoctorActivateAccountResponse>(
        "/api/v1/auth/doctor/activate",
        payload,
      );
      return response.data;
    },
    async changeDoctorPassword(
      payload: DoctorChangePasswordRequest,
    ): Promise<DoctorChangePasswordResponse> {
      const response = await http.post<DoctorChangePasswordResponse>(
        "/api/v1/auth/doctor/change-password",
        payload,
      );
      return response.data;
    },
    async forgotDoctorPassword(
      payload: DoctorForgotPasswordRequest,
    ): Promise<DoctorGenericMessageResponse> {
      const response = await http.post<DoctorGenericMessageResponse>(
        "/api/v1/auth/doctor/forgot-password",
        payload,
      );
      return response.data;
    },
    async resetDoctorPassword(
      payload: DoctorResetPasswordRequest,
    ): Promise<DoctorGenericMessageResponse> {
      const response = await http.post<DoctorGenericMessageResponse>(
        "/api/v1/auth/doctor/reset-password",
        payload,
      );
      return response.data;
    },
    async linkDoctorLocalPassword(
      payload: DoctorLinkLocalPasswordRequest,
    ): Promise<DoctorLinkLocalPasswordResponse> {
      const response = await http.post<DoctorLinkLocalPasswordResponse>(
        "/api/v1/auth/doctor/link-local-password",
        payload,
      );
      return response.data;
    },
    async revokeHospitalDoctorInvitation(doctorId: number): Promise<HospitalDoctorSummary> {
      const response = await http.post<HospitalDoctorSummary>(
        `/api/v1/hospital/doctors/${doctorId}/invitation/revoke`,
      );
      return response.data;
    },
    async getDoctorGoogleConfig(): Promise<DoctorGoogleOAuthConfigResponse> {
      const response = await http.get<DoctorGoogleOAuthConfigResponse>(
        "/api/v1/auth/doctor/google/config",
      );
      return response.data;
    },
    async getDoctorGoogleAuthorizeUrl(): Promise<DoctorGoogleOAuthAuthorizeResponse> {
      const response = await http.get<DoctorGoogleOAuthAuthorizeResponse>(
        "/api/v1/auth/doctor/google/authorize",
      );
      return response.data;
    },
    async completeDoctorGoogleCallback(
      payload: DoctorGoogleOAuthCallbackRequest,
    ): Promise<DoctorPasswordLoginResponse> {
      const response = await http.post<DoctorPasswordLoginResponse>(
        "/api/v1/auth/doctor/google/callback",
        payload,
      );
      return response.data;
    },
    async getDoctorMfaStatus(): Promise<DoctorMfaStatusResponse> {
      const response = await http.get<DoctorMfaStatusResponse>(
        "/api/v1/auth/doctor/mfa/status",
      );
      return response.data;
    },
    async enrollDoctorMfa(): Promise<DoctorMfaEnrollResponse> {
      const response = await http.post<DoctorMfaEnrollResponse>(
        "/api/v1/auth/doctor/mfa/enroll",
      );
      return response.data;
    },
    async verifyDoctorMfa(payload: DoctorMfaVerifyRequest): Promise<DoctorMfaVerifyResponse> {
      const response = await http.post<DoctorMfaVerifyResponse>(
        "/api/v1/auth/doctor/mfa/verify",
        payload,
      );
      return response.data;
    },
    async verifyDoctorMfaRecovery(
      payload: DoctorMfaRecoveryRequest,
    ): Promise<DoctorMfaVerifyResponse> {
      const response = await http.post<DoctorMfaVerifyResponse>(
        "/api/v1/auth/doctor/mfa/recovery",
        payload,
      );
      return response.data;
    },
    async linkDoctorGoogleAccount(
      payload: DoctorGoogleOAuthCallbackRequest,
    ): Promise<DoctorGoogleLinkResponse> {
      const response = await http.post<DoctorGoogleLinkResponse>(
        "/api/v1/auth/doctor/google/link",
        payload,
      );
      return response.data;
    },
    async regenerateDoctorMfaRecoveryCodes(): Promise<DoctorMfaRecoveryRegenerateResponse> {
      const response = await http.post<DoctorMfaRecoveryRegenerateResponse>(
        "/api/v1/auth/doctor/mfa/recovery/regenerate",
      );
      return response.data;
    },
    async getDoctorProfile(): Promise<DoctorSelfProfileResponse> {
      const response = await http.get<DoctorSelfProfileResponse>("/api/v1/doctors/me");
      return response.data;
    },
    async updateDoctorProfile(
      payload: DoctorSelfProfileUpdateRequest,
    ): Promise<DoctorSelfProfileResponse> {
      const response = await http.patch<DoctorSelfProfileResponse>(
        "/api/v1/doctors/me",
        payload,
      );
      return response.data;
    },
    async getDoctorSchedule(params?: {
      date_from?: string;
      date_to?: string;
    }): Promise<DoctorScheduleResponse> {
      const response = await http.get<DoctorScheduleResponse>("/api/v1/scheduling/me", {
        params,
      });
      return response.data;
    },
    async listDoctorAvailabilityRequests(params?: {
      request_status?: string;
      request_type?: string;
    }): Promise<DoctorAvailabilityRequestListResponse> {
      const response = await http.get<DoctorAvailabilityRequestListResponse>(
        "/api/v1/scheduling/me/availability-requests",
        { params },
      );
      return response.data;
    },
    async createDoctorAvailabilityRequest(
      payload: DoctorAvailabilityRequestCreate,
    ): Promise<DoctorAvailabilityRequestActionResponse> {
      const response = await http.post<DoctorAvailabilityRequestActionResponse>(
        "/api/v1/scheduling/me/availability-requests",
        payload,
      );
      return response.data;
    },
    async withdrawDoctorAvailabilityRequest(
      requestId: number,
    ): Promise<DoctorAvailabilityRequestItem> {
      const response = await http.patch<DoctorAvailabilityRequestItem>(
        `/api/v1/scheduling/me/availability-requests/${requestId}/withdraw`,
      );
      return response.data;
    },
    async updateDoctorWorkingHours(
      payload: DoctorWorkingHoursUpdateRequest,
    ): Promise<DoctorScheduleWorkingHourItem[]> {
      const response = await http.put<DoctorScheduleWorkingHourItem[]>(
        "/api/v1/scheduling/me/working-hours",
        payload,
      );
      return response.data;
    },
    async createDoctorSlot(payload: DoctorSlotCreateRequest): Promise<DoctorScheduleSlotItem> {
      const response = await http.post<DoctorScheduleSlotItem>(
        "/api/v1/scheduling/me/slots",
        payload,
      );
      return response.data;
    },
    async updateDoctorSlotStatus(
      slotId: number,
      payload: DoctorSlotStatusUpdateRequest,
    ): Promise<DoctorScheduleSlotItem> {
      const response = await http.patch<DoctorScheduleSlotItem>(
        `/api/v1/scheduling/me/slots/${slotId}`,
        payload,
      );
      return response.data;
    },
    async listDoctorAppointments(params?: {
      appointment_status?: string;
      appointment_mode?: string;
      date_from?: string;
      date_to?: string;
      search?: string;
      page?: number;
      page_size?: number;
    }): Promise<DoctorAppointmentListResponse> {
      const response = await http.get<DoctorAppointmentListResponse>("/api/v1/appointments/me", {
        params,
      });
      return response.data;
    },
    async getDoctorAppointmentDetail(appointmentId: number): Promise<DoctorAppointmentItem> {
      const response = await http.get<DoctorAppointmentItem>(
        `/api/v1/appointments/me/${appointmentId}`,
      );
      return response.data;
    },
    async updateDoctorAppointmentStatus(
      appointmentId: number,
      payload: DoctorAppointmentStatusUpdateRequest,
    ): Promise<DoctorAppointmentItem> {
      const response = await http.patch<DoctorAppointmentItem>(
        `/api/v1/appointments/me/${appointmentId}/status`,
        payload,
      );
      return response.data;
    },
    async listDoctorPatients(params?: {
      search?: string;
      page?: number;
      page_size?: number;
    }): Promise<DoctorEntitledPatientListResponse> {
      const response = await http.get<DoctorEntitledPatientListResponse>(
        "/api/v1/doctors/me/patients",
        { params },
      );
      return response.data;
    },
    async getDoctorPatientDetail(patientId: number): Promise<DoctorEntitledPatientDetailResponse> {
      const response = await http.get<DoctorEntitledPatientDetailResponse>(
        `/api/v1/doctors/me/patients/${patientId}`,
      );
      return response.data;
    },
    async listDoctorConsultations(params?: {
      consultation_status?: string;
      search?: string;
      page?: number;
      page_size?: number;
    }): Promise<DoctorConsultationListResponse> {
      const response = await http.get<DoctorConsultationListResponse>("/api/v1/consultations/me", {
        params,
      });
      return response.data;
    },
    async listEligibleConsultationAppointments(): Promise<
      EligibleConsultationAppointmentItem[]
    > {
      const response = await http.get<EligibleConsultationAppointmentItem[]>(
        "/api/v1/consultations/me/eligible-appointments",
      );
      return response.data;
    },
    async startDoctorConsultation(
      payload: DoctorConsultationStartRequest,
    ): Promise<DoctorConsultationDetailResponse> {
      const response = await http.post<DoctorConsultationDetailResponse>(
        "/api/v1/consultations/me",
        payload,
      );
      return response.data;
    },
    async getDoctorConsultationDetail(
      consultationId: number,
    ): Promise<DoctorConsultationDetailResponse> {
      const response = await http.get<DoctorConsultationDetailResponse>(
        `/api/v1/consultations/me/${consultationId}`,
      );
      return response.data;
    },
    async addDoctorConsultationNote(
      consultationId: number,
      payload: DoctorConsultationNoteCreateRequest,
    ): Promise<ConsultationNoteItem> {
      const response = await http.post<ConsultationNoteItem>(
        `/api/v1/consultations/me/${consultationId}/notes`,
        payload,
      );
      return response.data;
    },
    async completeDoctorConsultation(
      consultationId: number,
      payload?: DoctorConsultationCompleteRequest,
    ): Promise<DoctorConsultationDetailResponse> {
      const response = await http.patch<DoctorConsultationDetailResponse>(
        `/api/v1/consultations/me/${consultationId}/complete`,
        payload ?? {},
      );
      return response.data;
    },
    async listDoctorPrescriptions(params?: {
      prescription_status?: string;
      search?: string;
      page?: number;
      page_size?: number;
    }): Promise<DoctorPrescriptionListResponse> {
      const response = await http.get<DoctorPrescriptionListResponse>("/api/v1/prescriptions/me", {
        params,
      });
      return response.data;
    },
    async listEligiblePrescriptionConsultations(): Promise<
      EligiblePrescriptionConsultationItem[]
    > {
      const response = await http.get<EligiblePrescriptionConsultationItem[]>(
        "/api/v1/prescriptions/me/eligible-consultations",
      );
      return response.data;
    },
    async issueDoctorPrescription(
      payload: DoctorPrescriptionCreateRequest,
    ): Promise<DoctorPrescriptionDetailResponse> {
      const response = await http.post<DoctorPrescriptionDetailResponse>(
        "/api/v1/prescriptions/me",
        payload,
      );
      return response.data;
    },
    async getDoctorPrescriptionDetail(
      prescriptionId: number,
    ): Promise<DoctorPrescriptionDetailResponse> {
      const response = await http.get<DoctorPrescriptionDetailResponse>(
        `/api/v1/prescriptions/me/${prescriptionId}`,
      );
      return response.data;
    },
    async amendDoctorPrescription(
      prescriptionId: number,
      payload: DoctorPrescriptionAmendRequest,
    ): Promise<DoctorPrescriptionDetailResponse> {
      const response = await http.post<DoctorPrescriptionDetailResponse>(
        `/api/v1/prescriptions/me/${prescriptionId}/amend`,
        payload,
      );
      return response.data;
    },
    async withdrawDoctorPrescription(
      prescriptionId: number,
      payload?: DoctorPrescriptionWithdrawRequest,
    ): Promise<DoctorPrescriptionDetailResponse> {
      const response = await http.patch<DoctorPrescriptionDetailResponse>(
        `/api/v1/prescriptions/me/${prescriptionId}/withdraw`,
        payload ?? {},
      );
      return response.data;
    },
    async downloadDoctorPrescriptionPdf(prescriptionId: number): Promise<Blob> {
      const response = await http.get<Blob>(`/api/v1/prescriptions/me/${prescriptionId}/pdf`, {
        responseType: "blob",
      });
      return response.data;
    },
    async listDoctorNotifications(params?: {
      category?: string;
      limit?: number;
    }): Promise<DoctorNotificationsResponse> {
      const response = await http.get<DoctorNotificationsResponse>("/api/v1/notifications/me", {
        params,
      });
      return response.data;
    },
    async getDoctorAnalytics(params?: {
      date_from?: string;
      date_to?: string;
    }): Promise<DoctorAnalyticsResponse> {
      const response = await http.get<DoctorAnalyticsResponse>("/api/v1/reporting/me/analytics", {
        params,
      });
      return response.data;
    },
    async listMyInvestigations(params?: {
      patient_id?: number;
      investigation_status?: InvestigationStatus;
      category?: InvestigationCategory;
      consultation_id?: number;
      search?: string;
      page?: number;
      page_size?: number;
    }): Promise<InvestigationRequestListResponse> {
      const response = await http.get<InvestigationRequestListResponse>(
        "/api/v1/documents/me/investigations",
        { params },
      );
      return response.data;
    },
    async createMyInvestigation(
      payload: InvestigationRequestCreateRequest,
    ): Promise<InvestigationRequestItem> {
      const response = await http.post<InvestigationRequestItem>(
        "/api/v1/documents/me/investigations",
        payload,
      );
      return response.data;
    },
    async getMyInvestigationDetail(investigationId: number): Promise<InvestigationRequestItem> {
      const response = await http.get<InvestigationRequestItem>(
        `/api/v1/documents/me/investigations/${investigationId}`,
      );
      return response.data;
    },
    async updateMyInvestigation(
      investigationId: number,
      payload: InvestigationRequestUpdateRequest,
    ): Promise<InvestigationRequestItem> {
      const response = await http.patch<InvestigationRequestItem>(
        `/api/v1/documents/me/investigations/${investigationId}`,
        payload,
      );
      return response.data;
    },
    async listPatientInvestigations(
      patientId: number,
    ): Promise<PatientInvestigationHistoryResponse> {
      const response = await http.get<PatientInvestigationHistoryResponse>(
        `/api/v1/documents/me/patients/${patientId}/investigations`,
      );
      return response.data;
    },
    async uploadDoctorMedicalReport(payload: {
      patient_id: number;
      document_type: MedicalDocumentType;
      consultation_id?: number | null;
      investigation_id?: number | null;
      file: File;
    }): Promise<MedicalDocumentItem> {
      const form = new FormData();
      form.append("patient_id", String(payload.patient_id));
      form.append("document_type", payload.document_type);
      if (payload.consultation_id != null) {
        form.append("consultation_id", String(payload.consultation_id));
      }
      if (payload.investigation_id != null) {
        form.append("investigation_id", String(payload.investigation_id));
      }
      form.append("file", payload.file);
      const response = await http.post<MedicalDocumentItem>(
        "/api/v1/documents/me/reports/upload",
        form,
        { headers: { "Content-Type": "multipart/form-data" } },
      );
      return response.data;
    },
    async downloadDoctorMedicalReport(documentId: number): Promise<Blob> {
      const response = await http.get<Blob>(`/api/v1/documents/me/reports/${documentId}/download`, {
        responseType: "blob",
      });
      return response.data;
    },
    async listDoctorCredentialDocuments(): Promise<DoctorCredentialDocumentListResponse> {
      const response = await http.get<DoctorCredentialDocumentListResponse>(
        "/api/v1/documents/me/credentials",
      );
      return response.data;
    },
    async uploadDoctorCredentialDocument(payload: {
      document_category: CredentialDocumentCategory;
      title: string;
      file: File;
    }): Promise<DoctorCredentialDocumentItem> {
      const form = new FormData();
      form.append("document_category", payload.document_category);
      form.append("title", payload.title);
      form.append("file", payload.file);
      const response = await http.post<DoctorCredentialDocumentItem>(
        "/api/v1/documents/me/credentials",
        form,
        { headers: { "Content-Type": "multipart/form-data" } },
      );
      return response.data;
    },
    async downloadDoctorCredentialDocument(credentialDocumentId: number): Promise<Blob> {
      const response = await http.get<Blob>(
        `/api/v1/documents/me/credentials/${credentialDocumentId}/download`,
        { responseType: "blob" },
      );
      return response.data;
    },
    async deleteDoctorCredentialDocument(credentialDocumentId: number): Promise<void> {
      await http.delete(`/api/v1/documents/me/credentials/${credentialDocumentId}`);
    },
    async markDoctorNotificationRead(
      notificationId: string,
    ): Promise<DoctorNotificationReadResponse> {
      const response = await http.post<DoctorNotificationReadResponse>(
        `/api/v1/notifications/me/${encodeURIComponent(notificationId)}/read`,
      );
      return response.data;
    },
    async markAllDoctorNotificationsRead(
      notificationIds?: string[],
    ): Promise<DoctorNotificationReadResponse> {
      const response = await http.post<DoctorNotificationReadResponse>(
        "/api/v1/notifications/me/read-all",
        notificationIds ? { notification_ids: notificationIds } : {},
      );
      return response.data;
    },
    async getDoctorPreferences(): Promise<DoctorPreferenceResponse> {
      const response = await http.get<DoctorPreferenceResponse>(
        "/api/v1/notifications/me/preferences",
      );
      return response.data;
    },
    async updateDoctorPreferences(
      payload: DoctorPreferenceUpdateRequest,
    ): Promise<DoctorPreferenceResponse> {
      const response = await http.put<DoctorPreferenceResponse>(
        "/api/v1/notifications/me/preferences",
        payload,
      );
      return response.data;
    },
    async uploadDoctorProfilePhoto(file: File): Promise<DoctorSelfProfileResponse> {
      const form = new FormData();
      form.append("file", file);
      const response = await http.post<DoctorSelfProfileResponse>(
        "/api/v1/doctors/me/photo",
        form,
        { headers: { "Content-Type": "multipart/form-data" } },
      );
      return response.data;
    },
    async getDoctorProfilePhoto(): Promise<Blob> {
      const response = await http.get<Blob>("/api/v1/doctors/me/photo", {
        responseType: "blob",
      });
      return response.data;
    },
    async deleteDoctorProfilePhoto(): Promise<void> {
      await http.delete("/api/v1/doctors/me/photo");
    },
    async getDoctorLoginActivity(limit = 20): Promise<DoctorLoginActivityResponse> {
      const response = await http.get<DoctorLoginActivityResponse>(
        "/api/v1/doctors/me/login-activity",
        { params: { limit } },
      );
      return response.data;
    },
    async updateConsultationDraftNote(
      consultationId: number,
      noteId: number,
      payload: DoctorConsultationNoteDraftUpdateRequest,
    ): Promise<ConsultationNoteItem> {
      const response = await http.patch<ConsultationNoteItem>(
        `/api/v1/consultations/me/${consultationId}/notes/${noteId}`,
        payload,
      );
      return response.data;
    },
    async finalizeConsultationDraftNote(
      consultationId: number,
      noteId: number,
    ): Promise<ConsultationNoteItem> {
      const response = await http.post<ConsultationNoteItem>(
        `/api/v1/consultations/me/${consultationId}/notes/${noteId}/finalize`,
      );
      return response.data;
    },
    async amendConsultationNote(
      consultationId: number,
      noteId: number,
      payload: DoctorConsultationNoteAmendRequest,
    ): Promise<ConsultationNoteItem> {
      const response = await http.post<ConsultationNoteItem>(
        `/api/v1/consultations/me/${consultationId}/notes/${noteId}/amend`,
        payload,
      );
      return response.data;
    },
    async listAdminDoctorCredentials(params?: {
      verification_status?: string;
      doctor_id?: number;
    }): Promise<AdminCredentialDocumentListResponse> {
      const response = await http.get<AdminCredentialDocumentListResponse>(
        "/api/v1/documents/admin/credentials",
        { params },
      );
      return response.data;
    },
    async downloadAdminDoctorCredential(credentialDocumentId: number): Promise<Blob> {
      const response = await http.get<Blob>(
        `/api/v1/documents/admin/credentials/${credentialDocumentId}/download`,
        { responseType: "blob" },
      );
      return response.data;
    },
    async reviewAdminDoctorCredential(
      credentialDocumentId: number,
      payload: AdminCredentialReviewRequest,
    ): Promise<AdminCredentialDocumentItem> {
      const response = await http.patch<AdminCredentialDocumentItem>(
        `/api/v1/documents/admin/credentials/${credentialDocumentId}/review`,
        payload,
      );
      return response.data;
    },
    async listDoctorTelehealthSessions(params?: {
      session_status?: string;
    }): Promise<DoctorTelehealthSessionListResponse> {
      const response = await http.get<DoctorTelehealthSessionListResponse>(
        "/api/v1/telehealth/me/sessions",
        { params },
      );
      return response.data;
    },
    async createDoctorTelehealthSession(
      appointmentId: number,
    ): Promise<DoctorTelehealthSessionItem> {
      const response = await http.post<DoctorTelehealthSessionItem>(
        "/api/v1/telehealth/me/sessions",
        { appointment_id: appointmentId },
      );
      return response.data;
    },
    async updateDoctorTelehealthSessionStatus(
      sessionId: number,
      sessionStatus: "Started" | "Completed" | "Failed",
    ): Promise<DoctorTelehealthSessionItem> {
      const response = await http.patch<DoctorTelehealthSessionItem>(
        `/api/v1/telehealth/me/sessions/${sessionId}/status`,
        { session_status: sessionStatus },
      );
      return response.data;
    },
    async getDoctorTelehealthJoinToken(
      sessionId: number,
    ): Promise<DoctorTelehealthJoinTokenResponse> {
      const response = await http.post<DoctorTelehealthJoinTokenResponse>(
        `/api/v1/telehealth/me/sessions/${sessionId}/join-token`,
      );
      return response.data;
    },
    async getPatientAppointmentTelehealthSession(
      appointmentId: number,
    ): Promise<PatientTelehealthSessionResponse> {
      const response = await http.get<PatientTelehealthSessionResponse>(
        `/api/v1/telehealth/patient/appointments/${appointmentId}`,
      );
      return response.data;
    },
    async listPatientTelehealthSessions(): Promise<PatientTelehealthSessionListResponse> {
      const response = await http.get<PatientTelehealthSessionListResponse>(
        "/api/v1/telehealth/patient/sessions",
      );
      return response.data;
    },
    async getPatientAiHealthBrief(): Promise<PatientAiHealthBriefResponse> {
      const response = await http.get<PatientAiHealthBriefResponse>(
        "/api/v1/patients/me/ai/health-brief",
      );
      return response.data;
    },
    async chatWithPatientAi(payload: PatientAiChatRequest): Promise<PatientAiChatResponse> {
      const response = await http.post<PatientAiChatResponse>(
        "/api/v1/patients/me/ai/chat",
        payload,
      );
      return response.data;
    },
    async listDoctorHospitalAnnouncements(): Promise<HospitalAnnouncementListResponse> {
      const response = await http.get<HospitalAnnouncementListResponse>(
        "/api/v1/notifications/me/announcements",
      );
      return response.data;
    },
    async listDoctorMessageThreads(): Promise<DoctorMessageThreadListResponse> {
      const response = await http.get<DoctorMessageThreadListResponse>(
        "/api/v1/messaging/me/threads",
      );
      return response.data;
    },
    async createDoctorMessageThread(
      payload: DoctorMessageThreadCreateRequest,
    ): Promise<DoctorMessageThreadDetailResponse> {
      const response = await http.post<DoctorMessageThreadDetailResponse>(
        "/api/v1/messaging/me/threads",
        payload,
      );
      return response.data;
    },
    async getDoctorMessageThread(threadId: number): Promise<DoctorMessageThreadDetailResponse> {
      const response = await http.get<DoctorMessageThreadDetailResponse>(
        `/api/v1/messaging/me/threads/${threadId}`,
      );
      return response.data;
    },
    async sendDoctorThreadMessage(
      threadId: number,
      payload: DoctorMessageSendRequest,
    ): Promise<ThreadMessageItem> {
      const response = await http.post<ThreadMessageItem>(
        `/api/v1/messaging/me/threads/${threadId}/messages`,
        payload,
      );
      return response.data;
    },
    async getPatientAllergies(patientId: number): Promise<PatientAllergySummaryResponse> {
      const response = await http.get<PatientAllergySummaryResponse>(
        `/api/v1/doctors/me/patients/${patientId}/allergies`,
      );
      return response.data;
    },
    async updatePatientAllergyStatus(
      patientId: number,
      payload: PatientAllergyStatusUpdateRequest,
    ): Promise<PatientAllergySummaryResponse> {
      const response = await http.put<PatientAllergySummaryResponse>(
        `/api/v1/doctors/me/patients/${patientId}/allergies/status`,
        payload,
      );
      return response.data;
    },
    async addPatientAllergy(
      patientId: number,
      payload: PatientAllergyCreateRequest,
    ): Promise<PatientAllergyItem> {
      const response = await http.post<PatientAllergyItem>(
        `/api/v1/doctors/me/patients/${patientId}/allergies`,
        payload,
      );
      return response.data;
    },
    async updatePatientAllergy(
      patientId: number,
      allergyId: number,
      payload: PatientAllergyUpdateRequest,
    ): Promise<PatientAllergyItem> {
      const response = await http.patch<PatientAllergyItem>(
        `/api/v1/doctors/me/patients/${patientId}/allergies/${allergyId}`,
        payload,
      );
      return response.data;
    },
    async screenPrescriptionSafety(
      payload: DoctorPrescriptionCreateRequest,
    ): Promise<PrescriptionSafetyScreenResponse> {
      const response = await http.post<PrescriptionSafetyScreenResponse>(
        "/api/v1/prescriptions/me/safety-screen",
        payload,
      );
      return response.data;
    },
    async registerPatientLocal(
      payload: PatientLocalRegisterRequest,
    ): Promise<PatientLocalRegisterResponse> {
      const response = await http.post<PatientLocalRegisterResponse>(
        "/api/v1/auth/patient/register",
        payload,
      );
      return response.data;
    },
    async verifyPatientEmail(
      payload: PatientVerifyEmailRequest,
    ): Promise<PatientVerifyEmailResponse> {
      const response = await http.post<PatientVerifyEmailResponse>(
        "/api/v1/auth/patient/verify-email",
        payload,
      );
      return response.data;
    },
    async resendPatientVerification(
      payload: PatientResendVerificationRequest,
    ): Promise<PatientGenericMessageResponse> {
      const response = await http.post<PatientGenericMessageResponse>(
        "/api/v1/auth/patient/resend-verification",
        payload,
      );
      return response.data;
    },
    async loginPatientWithPassword(
      payload: PatientPasswordLoginRequest,
    ): Promise<PatientLoginResponse> {
      const response = await http.post<PatientLoginResponse>(
        "/api/v1/auth/patient/login",
        payload,
      );
      return response.data;
    },
    async requestPatientPasswordReset(
      payload: PatientForgotPasswordRequest,
    ): Promise<PatientGenericMessageResponse> {
      const response = await http.post<PatientGenericMessageResponse>(
        "/api/v1/auth/patient/forgot-password",
        payload,
      );
      return response.data;
    },
    async resetPatientPassword(
      payload: PatientResetPasswordRequest,
    ): Promise<PatientGenericMessageResponse> {
      const response = await http.post<PatientGenericMessageResponse>(
        "/api/v1/auth/patient/reset-password",
        payload,
      );
      return response.data;
    },
    async changePatientPassword(
      payload: PatientChangePasswordRequest,
    ): Promise<PatientChangePasswordResponse> {
      const response = await http.post<PatientChangePasswordResponse>(
        "/api/v1/auth/patient/change-password",
        payload,
      );
      return response.data;
    },
    async getPatientGoogleConfig(): Promise<PatientGoogleOAuthConfigResponse> {
      const response = await http.get<PatientGoogleOAuthConfigResponse>(
        "/api/v1/auth/patient/google/config",
      );
      return response.data;
    },
    async authorizePatientGoogle(): Promise<PatientGoogleOAuthAuthorizeResponse> {
      const response = await http.get<PatientGoogleOAuthAuthorizeResponse>(
        "/api/v1/auth/patient/google/authorize",
      );
      return response.data;
    },
    async completePatientGoogleCallback(
      payload: PatientGoogleOAuthCallbackRequest,
    ): Promise<PatientLoginResponse> {
      const response = await http.post<PatientLoginResponse>(
        "/api/v1/auth/patient/google/callback",
        payload,
      );
      return response.data;
    },
    async completePatientOnboarding(
      payload: PatientOnboardingRequest,
    ): Promise<PatientProfile> {
      const response = await http.post<PatientProfile>(
        "/api/v1/patients/me/onboarding",
        payload,
      );
      return response.data;
    },
    async getPatientProfileCompletion(): Promise<PatientProfileCompletionResponse> {
      const response = await http.get<PatientProfileCompletionResponse>(
        "/api/v1/patients/me/profile-completion",
      );
      return response.data;
    },
    async getPatientDashboard(): Promise<PatientDashboardResponse> {
      const response = await http.get<PatientDashboardResponse>("/api/v1/patients/me/dashboard");
      return response.data;
    },
    async getPatientNotifications(limit = 30): Promise<PatientNotificationsResponse> {
      const response = await http.get<PatientNotificationsResponse>(
        "/api/v1/patients/me/notifications",
        { params: { limit } },
      );
      return response.data;
    },
    async markPatientNotificationRead(
      notificationId: number,
    ): Promise<PatientNotificationItem> {
      const response = await http.patch<PatientNotificationItem>(
        `/api/v1/patients/me/notifications/${notificationId}/read`,
      );
      return response.data;
    },
    async markAllPatientNotificationsRead(): Promise<PatientNotificationsResponse> {
      const response = await http.post<PatientNotificationsResponse>(
        "/api/v1/patients/me/notifications/read-all",
      );
      return response.data;
    },
    async listPatientHospitals(
      query: PatientHospitalDirectoryQuery = {},
      options?: { signal?: AbortSignal },
    ): Promise<PatientHospitalDirectoryResponse> {
      const cleanParams: Record<string, string | number> = {};
      if (query.q?.trim()) cleanParams.q = query.q.trim();
      if (query.city?.trim()) cleanParams.city = query.city.trim();
      if (query.district?.trim()) cleanParams.district = query.district.trim();
      if (query.hospital_type?.trim()) cleanParams.hospital_type = query.hospital_type.trim();
      if (typeof query.department_id === "number") cleanParams.department_id = query.department_id;
      if (typeof query.specialization_id === "number") {
        cleanParams.specialization_id = query.specialization_id;
      }
      if (typeof query.page === "number") cleanParams.page = query.page;
      if (typeof query.page_size === "number") cleanParams.page_size = query.page_size;

      const response = await http.get<PatientHospitalDirectoryResponse>(
        "/api/v1/patients/hospitals",
        {
          params: cleanParams,
          signal: options?.signal,
        },
      );
      return response.data;
    },
    async getPatientHospitalDetail(
      hospitalId: number,
      options?: { signal?: AbortSignal },
    ): Promise<PatientHospitalDetailResponse> {
      const response = await http.get<PatientHospitalDetailResponse>(
        `/api/v1/patients/hospitals/${hospitalId}`,
        { signal: options?.signal },
      );
      return response.data;
    },
    async listPatientDoctors(
      query: PatientDoctorDirectoryQuery = {},
      options?: { signal?: AbortSignal },
    ): Promise<PatientDoctorDirectoryResponse> {
      const cleanParams: Record<string, string | number | boolean> = {};
      if (query.q?.trim()) cleanParams.q = query.q.trim();
      if (typeof query.hospital_id === "number") cleanParams.hospital_id = query.hospital_id;
      if (typeof query.department_id === "number") cleanParams.department_id = query.department_id;
      if (typeof query.specialization_id === "number") {
        cleanParams.specialization_id = query.specialization_id;
      }
      if (query.online_only) cleanParams.online_only = true;
      if (typeof query.page === "number") cleanParams.page = query.page;
      if (typeof query.page_size === "number") cleanParams.page_size = query.page_size;

      const response = await http.get<PatientDoctorDirectoryResponse>(
        "/api/v1/patients/doctors",
        {
          params: cleanParams,
          signal: options?.signal,
        },
      );
      return response.data;
    },
    async getPatientDoctorDetail(
      doctorId: number,
      options?: { signal?: AbortSignal },
    ): Promise<PatientDoctorDetailResponse> {
      const response = await http.get<PatientDoctorDetailResponse>(
        `/api/v1/patients/doctors/${doctorId}`,
        { signal: options?.signal },
      );
      return response.data;
    },
    async getPatientDoctorSlots(
      doctorId: number,
      hospitalId: number,
      params: { from_date?: string; to_date?: string } = {},
      options?: { signal?: AbortSignal },
    ): Promise<PatientAvailableSlotsResponse> {
      const response = await http.get<PatientAvailableSlotsResponse>(
        `/api/v1/patients/doctors/${doctorId}/slots`,
        {
          params: { hospital_id: hospitalId, ...params },
          signal: options?.signal,
        },
      );
      return response.data;
    },
    async listMyPatientAppointments(
      params: { timeframe?: "upcoming" | "past" | "all"; status?: string; page?: number; page_size?: number } = {},
      options?: { signal?: AbortSignal },
    ): Promise<PatientAppointmentListResponse> {
      const response = await http.get<PatientAppointmentListResponse>(
        "/api/v1/patients/me/appointments",
        { params, signal: options?.signal },
      );
      return response.data;
    },
    async bookMyPatientAppointment(
      payload: PatientBookAppointmentRequest,
    ): Promise<PatientAppointmentItem> {
      const response = await http.post<PatientAppointmentItem>(
        "/api/v1/patients/me/appointments",
        payload,
      );
      return response.data;
    },
    async getMyPatientAppointment(
      appointmentId: number,
      options?: { signal?: AbortSignal },
    ): Promise<PatientAppointmentItem> {
      const response = await http.get<PatientAppointmentItem>(
        `/api/v1/patients/me/appointments/${appointmentId}`,
        { signal: options?.signal },
      );
      return response.data;
    },
    async cancelMyPatientAppointment(
      appointmentId: number,
      payload: PatientCancelAppointmentRequest = {},
    ): Promise<PatientAppointmentItem> {
      const response = await http.post<PatientAppointmentItem>(
        `/api/v1/patients/me/appointments/${appointmentId}/cancel`,
        payload,
      );
      return response.data;
    },
    async listMyMedicalRecords(
      params: { hospital_id?: number; page?: number; page_size?: number } = {},
      options?: { signal?: AbortSignal },
    ): Promise<PatientMedicalRecordListResponse> {
      const response = await http.get<PatientMedicalRecordListResponse>(
        "/api/v1/patients/me/medical-records",
        { params, signal: options?.signal },
      );
      return response.data;
    },
    async getMyMedicalRecordDetail(
      consultationId: number,
      options?: { signal?: AbortSignal },
    ): Promise<PatientMedicalRecordDetailResponse> {
      const response = await http.get<PatientMedicalRecordDetailResponse>(
        `/api/v1/patients/me/medical-records/${consultationId}`,
        { signal: options?.signal },
      );
      return response.data;
    },
    async listMyPrescriptions(
      params: { hospital_id?: number; page?: number; page_size?: number } = {},
      options?: { signal?: AbortSignal },
    ): Promise<PatientPrescriptionListResponse> {
      const response = await http.get<PatientPrescriptionListResponse>(
        "/api/v1/patients/me/prescriptions",
        { params, signal: options?.signal },
      );
      return response.data;
    },
    async getMyPrescriptionDetail(
      prescriptionId: number,
      options?: { signal?: AbortSignal },
    ): Promise<PatientPrescriptionSummary> {
      const response = await http.get<PatientPrescriptionSummary>(
        `/api/v1/patients/me/prescriptions/${prescriptionId}`,
        { signal: options?.signal },
      );
      return response.data;
    },
    async downloadMyPrescriptionPdf(prescriptionId: number): Promise<Blob> {
      const response = await http.get<Blob>(
        `/api/v1/patients/me/prescriptions/${prescriptionId}/pdf`,
        { responseType: "blob" },
      );
      return response.data;
    },
  };
}
