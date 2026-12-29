import type {
  AuditLogListResponse,
  DoctorLeaveCreateRequest,
  DoctorStatus,
  HospitalAppointmentDetailResponse,
  HospitalAppointmentListResponse,
  HospitalAppointmentRescheduleRequest,
  HospitalAppointmentStatusUpdateRequest,
  HospitalAvailabilityRequestImpactResponse,
  HospitalAvailabilityRequestListResponse,
  HospitalAvailabilityRequestReviewRequest,
  HospitalAvailabilityRequestReviewResponse,
  HospitalDoctorCreateRequest,
  HospitalDoctorDetailResponse,
  HospitalDoctorLeaveItem,
  HospitalDoctorListResponse,
  HospitalDoctorSummary,
  HospitalDoctorUpdateRequest,
  HospitalDoctorWorkingHourItem,
  HospitalHolidayCreateRequest,
  HospitalHolidayItem,
  HospitalNotificationsResponse,
  HospitalOperationsOverviewResponse,
  HospitalPatientDetailResponse,
  HospitalPatientListResponse,
  HospitalPatientUpdateRequest,
  HospitalPreferencesResponse,
  HospitalPreferencesUpdateRequest,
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
  SlotGenerateRequest,
  SlotGenerateResponse,
  WorkingHourCreateRequest,
  WorkingHourUpdateRequest,
} from "@mediconnect/shared-types";
import { adminApiClient } from "../../lib/api";

export const hospitalKeys = {
  overview: (hospitalId: number | null) => ["hospital", hospitalId, "overview"] as const,
  notifications: (hospitalId: number | null) => ["hospital", hospitalId, "notifications"] as const,
  doctors: (hospitalId: number | null, params?: Record<string, string>) =>
    ["hospital", hospitalId, "doctors", params ?? {}] as const,
  doctorDetail: (hospitalId: number | null, doctorId: number | null) =>
    ["hospital", hospitalId, "doctor", doctorId] as const,
  staff: (hospitalId: number | null, params?: Record<string, string>) =>
    ["hospital", hospitalId, "staff", params ?? {}] as const,
  schedules: (hospitalId: number | null, params?: Record<string, string>) =>
    ["hospital", hospitalId, "schedules", params ?? {}] as const,
  availabilityRequests: (
    hospitalId: number | null,
    params?: { request_status?: string; request_type?: string; doctor_id?: number },
  ) => ["hospital", hospitalId, "availability-requests", params ?? {}] as const,
  availabilityRequestImpact: (hospitalId: number | null, requestId: number | null) =>
    ["hospital", hospitalId, "availability-request-impact", requestId] as const,
  appointments: (hospitalId: number | null, params?: Record<string, string>) =>
    ["hospital", hospitalId, "appointments", params ?? {}] as const,
  appointmentDetail: (hospitalId: number | null, appointmentId: number | null) =>
    ["hospital", hospitalId, "appointment", appointmentId] as const,
  patients: (hospitalId: number | null, params?: Record<string, string>) =>
    ["hospital", hospitalId, "patients", params ?? {}] as const,
  patientDetail: (hospitalId: number | null, patientId: number | null) =>
    ["hospital", hospitalId, "patient", patientId] as const,
  reports: (hospitalId: number | null, days: number) =>
    ["hospital", hospitalId, "reports", days] as const,
  auditLogs: (hospitalId: number | null, params?: Record<string, string>) =>
    ["hospital", hospitalId, "audit-logs", params ?? {}] as const,
  waitingList: (hospitalId: number | null, params?: Record<string, string>) =>
    ["hospital", hospitalId, "waiting-list", params ?? {}] as const,
  rescheduleSlots: (hospitalId: number | null, params?: Record<string, string>) =>
    ["hospital", hospitalId, "reschedule-slots", params ?? {}] as const,
  profile: (hospitalId: number | null) => ["hospital", hospitalId, "profile"] as const,
  preferences: (hospitalId: number | null) => ["hospital", hospitalId, "preferences"] as const,
};

export function fetchHospitalOverview(): Promise<HospitalOperationsOverviewResponse> {
  return adminApiClient.getHospitalOverview();
}

export function fetchHospitalNotifications(): Promise<HospitalNotificationsResponse> {
  return adminApiClient.getHospitalNotifications();
}

export function fetchHospitalDoctors(
  params?: Record<string, string>,
): Promise<HospitalDoctorListResponse> {
  return adminApiClient.listHospitalDoctors(params);
}

export function fetchHospitalDoctorDetail(doctorId: number): Promise<HospitalDoctorDetailResponse> {
  return adminApiClient.getHospitalDoctorDetail(doctorId);
}

export function createHospitalDoctor(
  payload: HospitalDoctorCreateRequest,
): Promise<HospitalDoctorSummary> {
  return adminApiClient.createHospitalDoctor(payload);
}

export function updateHospitalDoctor(
  doctorId: number,
  payload: HospitalDoctorUpdateRequest,
): Promise<HospitalDoctorSummary> {
  return adminApiClient.updateHospitalDoctor(doctorId, payload);
}

export function setHospitalDoctorStatus(
  doctorId: number,
  doctorStatus: DoctorStatus,
): Promise<HospitalDoctorSummary> {
  return adminApiClient.setHospitalDoctorStatus(doctorId, doctorStatus);
}

export function replaceHospitalDoctorDepartments(
  doctorId: number,
  departmentIds: number[],
): Promise<HospitalDoctorSummary> {
  return adminApiClient.replaceHospitalDoctorDepartments(doctorId, departmentIds);
}

export function replaceHospitalDoctorSpecializations(
  doctorId: number,
  specializationIds: number[],
): Promise<HospitalDoctorSummary> {
  return adminApiClient.replaceHospitalDoctorSpecializations(doctorId, specializationIds);
}

export function fetchHospitalStaff(
  params?: Record<string, string>,
): Promise<HospitalStaffListResponse> {
  return adminApiClient.listHospitalStaff(params);
}

export function inviteHospitalStaff(
  payload: HospitalStaffInviteRequest,
): Promise<HospitalStaffInviteResponse> {
  return adminApiClient.inviteHospitalStaff(payload);
}

export function resendHospitalStaffInvitation(
  membershipId: number,
): Promise<HospitalStaffInviteResponse> {
  return adminApiClient.resendHospitalStaffInvitation(membershipId);
}

export function activateHospitalStaff(membershipId: number): Promise<HospitalStaffMemberItem> {
  return adminApiClient.activateHospitalStaff(membershipId);
}

export function suspendHospitalStaff(membershipId: number): Promise<HospitalStaffMemberItem> {
  return adminApiClient.suspendHospitalStaff(membershipId);
}

export function revokeHospitalStaff(membershipId: number): Promise<HospitalStaffMemberItem> {
  return adminApiClient.revokeHospitalStaff(membershipId);
}

export function fetchHospitalSchedules(
  params?: Record<string, string>,
): Promise<HospitalScheduleBundleResponse> {
  return adminApiClient.getHospitalSchedules(params);
}

export function createHospitalWorkingHour(
  payload: WorkingHourCreateRequest,
): Promise<HospitalDoctorWorkingHourItem> {
  return adminApiClient.createHospitalWorkingHour(payload);
}

export function updateHospitalWorkingHour(
  workingHourId: number,
  payload: WorkingHourUpdateRequest,
): Promise<HospitalDoctorWorkingHourItem> {
  return adminApiClient.updateHospitalWorkingHour(workingHourId, payload);
}

export function deleteHospitalWorkingHour(workingHourId: number): Promise<void> {
  return adminApiClient.deleteHospitalWorkingHour(workingHourId);
}

export function createHospitalDoctorLeave(
  payload: DoctorLeaveCreateRequest,
): Promise<HospitalDoctorLeaveItem> {
  return adminApiClient.createHospitalDoctorLeave(payload);
}

export function deleteHospitalDoctorLeave(leaveId: number): Promise<void> {
  return adminApiClient.deleteHospitalDoctorLeave(leaveId);
}

export function createHospitalHoliday(
  payload: HospitalHolidayCreateRequest,
): Promise<HospitalHolidayItem> {
  return adminApiClient.createHospitalHoliday(payload);
}

export function deleteHospitalHoliday(holidayId: number): Promise<void> {
  return adminApiClient.deleteHospitalHoliday(holidayId);
}

export function generateHospitalSlots(payload: SlotGenerateRequest): Promise<SlotGenerateResponse> {
  return adminApiClient.generateHospitalSlots(payload);
}

export function fetchHospitalAppointments(
  params?: Record<string, string>,
): Promise<HospitalAppointmentListResponse> {
  return adminApiClient.listHospitalAppointments(params);
}

export function fetchHospitalAppointmentDetail(
  appointmentId: number,
): Promise<HospitalAppointmentDetailResponse> {
  return adminApiClient.getHospitalAppointmentDetail(appointmentId);
}

export function updateHospitalAppointmentStatus(
  appointmentId: number,
  payload: HospitalAppointmentStatusUpdateRequest,
): Promise<HospitalAppointmentDetailResponse> {
  return adminApiClient.updateHospitalAppointmentStatus(appointmentId, payload);
}

export function fetchHospitalPatients(
  params?: Record<string, string>,
): Promise<HospitalPatientListResponse> {
  return adminApiClient.listHospitalPatients(params);
}

export function fetchHospitalPatientDetail(
  patientId: number,
): Promise<HospitalPatientDetailResponse> {
  return adminApiClient.getHospitalPatientDetail(patientId);
}

export function updateHospitalPatientEnrollment(
  patientId: number,
  payload: HospitalPatientUpdateRequest,
): Promise<HospitalPatientDetailResponse> {
  return adminApiClient.updateHospitalPatientEnrollment(patientId, payload);
}

export function fetchHospitalReports(days: number): Promise<HospitalReportsResponse> {
  return adminApiClient.getHospitalReports({ days: String(days) });
}

export function fetchHospitalAuditLogs(
  params?: Record<string, string>,
): Promise<AuditLogListResponse> {
  return adminApiClient.listHospitalAuditLogs(params);
}

export function fetchAvailableRescheduleSlots(
  params?: Record<string, string>,
): Promise<HospitalRescheduleSlotListResponse> {
  return adminApiClient.listAvailableRescheduleSlots(params);
}

export function rescheduleHospitalAppointment(
  appointmentId: number,
  payload: HospitalAppointmentRescheduleRequest,
): Promise<HospitalAppointmentDetailResponse> {
  return adminApiClient.rescheduleHospitalAppointment(appointmentId, payload);
}

export function fetchHospitalWaitingList(
  params?: Record<string, string>,
): Promise<HospitalWaitingListResponse> {
  return adminApiClient.listHospitalWaitingList(params);
}

export function createHospitalWaitingListEntry(
  payload: HospitalWaitingListCreateRequest,
): Promise<HospitalWaitingListItem> {
  return adminApiClient.createHospitalWaitingListEntry(payload);
}

export function updateHospitalWaitingListEntry(
  waitingListId: number,
  payload: HospitalWaitingListUpdateRequest,
): Promise<HospitalWaitingListItem> {
  return adminApiClient.updateHospitalWaitingListEntry(waitingListId, payload);
}

export function promoteHospitalWaitingListEntry(
  waitingListId: number,
  payload: HospitalWaitingListPromoteRequest,
): Promise<HospitalAppointmentDetailResponse> {
  return adminApiClient.promoteHospitalWaitingListEntry(waitingListId, payload);
}

export function fetchHospitalProfile(): Promise<HospitalProfileResponse> {
  return adminApiClient.getHospitalProfile();
}

export function updateHospitalProfile(
  payload: HospitalProfileUpdateRequest,
): Promise<HospitalProfileResponse> {
  return adminApiClient.updateHospitalProfile(payload);
}

export function fetchHospitalPreferences(): Promise<HospitalPreferencesResponse> {
  return adminApiClient.getHospitalPreferences();
}

export function updateHospitalPreferences(
  payload: HospitalPreferencesUpdateRequest,
): Promise<HospitalPreferencesResponse> {
  return adminApiClient.updateHospitalPreferences(payload);
}

export function fetchHospitalAvailabilityRequests(params?: {
  request_status?: string;
  request_type?: string;
  doctor_id?: number;
}): Promise<HospitalAvailabilityRequestListResponse> {
  return adminApiClient.listHospitalAvailabilityRequests(params);
}

export function fetchHospitalAvailabilityRequestImpact(
  requestId: number,
): Promise<HospitalAvailabilityRequestImpactResponse> {
  return adminApiClient.getHospitalAvailabilityRequestImpact(requestId);
}

export function reviewHospitalAvailabilityRequest(
  requestId: number,
  payload: HospitalAvailabilityRequestReviewRequest,
): Promise<HospitalAvailabilityRequestReviewResponse> {
  return adminApiClient.reviewHospitalAvailabilityRequest(requestId, payload);
}
