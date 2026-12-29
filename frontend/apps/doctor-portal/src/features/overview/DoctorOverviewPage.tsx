import { useIsAuthenticated, useMsal } from "@azure/msal-react";
import { StatusBadge, useTenantContext, type BadgeTone } from "@mediconnect/ui";
import { useQuery } from "@tanstack/react-query";
import { useNavigate } from "react-router-dom";
import { useDoctorAuth } from "../../auth/useDoctorAuth";
import { DoctorNavIcon, type DoctorNavIconName } from "../../components/DoctorNavIcons";
import { doctorApiClient } from "../../lib/api";
import { resolveDoctorDisplayName } from "../../utils/doctorName";

interface WorkspaceModuleCard {
  title: string;
  href: string;
  phase: string;
  description: string;
  icon: DoctorNavIconName;
}

const WORKSPACE_MODULES: WorkspaceModuleCard[] = [
  {
    title: "Daily Schedule & Availability",
    href: "/schedule",
    phase: "Schedule",
    description: "Chronological daily appointments, working hours, and leave periods.",
    icon: "schedule",
  },
  {
    title: "Doctor Appointments",
    href: "/appointments",
    phase: "Active",
    description: "Review booked outpatient appointments, details, and visit status transitions.",
    icon: "appointments",
  },
  {
    title: "Entitled Patient Records",
    href: "/patients",
    phase: "Active",
    description: "Patient history strictly scoped to authorized care relationships.",
    icon: "patients",
  },
  {
    title: "Consultations & Clinical Notes",
    href: "/consultations",
    phase: "Active",
    description: "Eligible appointments and append-only versioned clinical notes.",
    icon: "consultations",
  },
  {
    title: "Electronic Prescriptions",
    href: "/prescriptions",
    phase: "Active",
    description: "Structured e-prescriptions, medicine items, and formal amendments.",
    icon: "prescriptions",
  },
  {
    title: "Investigations & Reports",
    href: "/investigations",
    phase: "Active",
    description: "Order lab/imaging investigations, upload reports, and interpret findings.",
    icon: "investigations",
  },
  {
    title: "Telehealth Video Sessions",
    href: "/telehealth",
    phase: "Phase 9",
    description: "Online video consultations powered by Azure Communication Services.",
    icon: "telehealth",
  },
  {
    title: "Profile & Leave",
    href: "/profile",
    phase: "Phase 5",
    description: "Assigned departments, specializations, and availability details.",
    icon: "profile",
  },
];

function CardSkeleton() {
  return (
    <div className="space-y-2.5 animate-pulse motion-reduce:animate-none" aria-hidden="true">
      <div className="h-3 w-24 rounded bg-slate-200" />
      <div className="h-6 w-36 rounded bg-slate-200" />
      <div className="h-3 w-44 rounded bg-slate-100" />
    </div>
  );
}

function formatAuthMethodLabel(authMethod?: string | null): string {
  switch (authMethod) {
    case "local_password":
      return "Email & Password";
    case "google_oauth":
      return "Google";
    case "entra":
      return "Microsoft Entra ID";
    default:
      return "Authentication method unavailable";
  }
}

function formatTimeShort(raw: string): string {
  const parts = raw.split(":");
  const hh = parts[0] ?? "00";
  const mm = parts[1] ?? "00";
  return `${hh.padStart(2, "0")}:${mm.padStart(2, "0")}`;
}

function getTodayIsoDate(): string {
  const now = new Date();
  const year = now.getFullYear();
  const month = String(now.getMonth() + 1).padStart(2, "0");
  const day = String(now.getDate()).padStart(2, "0");
  return `${year}-${month}-${day}`;
}

function statusBadgeTone(status: string): BadgeTone {
  switch (status) {
    case "Booked":
    case "Ordered":
    case "Pending":
      return "info";
    case "Completed":
    case "Reviewed":
    case "Approved":
      return "success";
    case "InProgress":
      return "warning";
    case "Cancelled":
    case "NoShow":
    case "Rejected":
      return "danger";
    default:
      return "neutral";
  }
}

export function DoctorOverviewPage() {
  const navigate = useNavigate();
  const isMsalAuthenticated = useIsAuthenticated();
  const { instance, accounts } = useMsal();
  const { status, displayName } = useDoctorAuth();
  const { selectedHospitalId } = useTenantContext();
  const activeAccount = instance.getActiveAccount() ?? accounts[0] ?? null;
  const isSessionActive = status === "authorized" || isMsalAuthenticated;
  const todayIso = getTodayIsoDate();
  const canQueryHospitalData = isSessionActive && selectedHospitalId !== null;

  const healthQuery = useQuery({
    queryKey: ["api-health"],
    queryFn: () => doctorApiClient.getApiHealth(),
    retry: false,
  });

  const principalQuery = useQuery({
    queryKey: [
      "doctor-identity-me",
      activeAccount?.homeAccountId ?? activeAccount?.username ?? "local-session",
    ],
    queryFn: () => doctorApiClient.getCurrentPrincipal(),
    enabled: isSessionActive,
    retry: false,
  });

  const appointmentsQuery = useQuery({
    queryKey: ["doctor-dashboard", selectedHospitalId, "appointments"],
    queryFn: () => doctorApiClient.listDoctorAppointments({ page: 1, page_size: 20 }),
    enabled: canQueryHospitalData,
    retry: false,
  });

  const openConsultationsQuery = useQuery({
    queryKey: ["doctor-dashboard", selectedHospitalId, "open-consultations"],
    queryFn: () =>
      doctorApiClient.listDoctorConsultations({
        consultation_status: "Open",
        page: 1,
        page_size: 10,
      }),
    enabled: canQueryHospitalData,
    retry: false,
  });

  const eligibleRxQuery = useQuery({
    queryKey: ["doctor-dashboard", selectedHospitalId, "eligible-rx"],
    queryFn: () => doctorApiClient.listEligiblePrescriptionConsultations(),
    enabled: canQueryHospitalData,
    retry: false,
  });

  const scheduleQuery = useQuery({
    queryKey: ["doctor-dashboard", selectedHospitalId, "schedule", todayIso],
    queryFn: () =>
      doctorApiClient.getDoctorSchedule({
        date_from: todayIso,
        date_to: todayIso,
      }),
    enabled: canQueryHospitalData,
    retry: false,
  });

  const availabilityRequestsQuery = useQuery({
    queryKey: ["doctor-dashboard", selectedHospitalId, "availability-requests"],
    queryFn: () => doctorApiClient.listDoctorAvailabilityRequests(),
    enabled: canQueryHospitalData,
    retry: false,
  });

  const investigationsQuery = useQuery({
    queryKey: ["doctor-dashboard", selectedHospitalId, "investigations"],
    queryFn: () => doctorApiClient.listMyInvestigations({ page: 1, page_size: 10 }),
    enabled: canQueryHospitalData,
    retry: false,
  });

  const announcementsQuery = useQuery({
    queryKey: ["doctor-dashboard", selectedHospitalId, "announcements"],
    queryFn: () => doctorApiClient.listDoctorHospitalAnnouncements(),
    enabled: canQueryHospitalData,
    retry: false,
  });

  const allAppointments = appointmentsQuery.data?.items ?? [];
  const todaysAppointments = allAppointments
    .filter((appt) => appt.slot_date === todayIso)
    .sort((a, b) => a.start_time.localeCompare(b.start_time));
  const waitingQueue = todaysAppointments.filter((appt) => appt.appointment_status === "Booked");
  const upcomingAppointments = allAppointments
    .filter((appt) => appt.slot_date > todayIso && appt.appointment_status === "Booked")
    .sort((a, b) => `${a.slot_date}T${a.start_time}`.localeCompare(`${b.slot_date}T${b.start_time}`))
    .slice(0, 5);
  const appointmentCounts = appointmentsQuery.data?.status_counts ?? {
    booked: 0,
    completed: 0,
    cancelled: 0,
    no_show: 0,
  };
  const openConsultations = openConsultationsQuery.data?.items ?? [];
  const pendingRxConsultations = (eligibleRxQuery.data ?? []).filter(
    (c) => c.existing_prescription_count === 0,
  );
  const recentInvestigations = investigationsQuery.data?.items ?? [];
  const completedUnreviewedInvCount = recentInvestigations.filter(
    (inv) => inv.investigation_status === "Completed",
  ).length;
  const recentAvailabilityRequests = availabilityRequestsQuery.data?.items ?? [];

  const resolvedDoctorName = resolveDoctorDisplayName(
    displayName,
    activeAccount?.name,
    activeAccount?.username,
  );
  const isMfaVerified = principalQuery.isSuccess && principalQuery.data.mfa_verified === true;
  const isMfaRequired =
    principalQuery.isSuccess && principalQuery.data.mfa_required === true;
  const mfaBadgeText = principalQuery.isPending
    ? "Checking MFA..."
    : principalQuery.isError
      ? "Status Unavailable"
      : isMfaVerified
        ? "MFA Verified"
        : isMfaRequired
          ? "Verification Required"
          : "MFA Not Required";
  const mfaDetailText = principalQuery.isSuccess
    ? isMfaVerified
      ? "Verified"
      : isMfaRequired
        ? "Verification required"
        : "Not required"
    : "Status unavailable";
  const resolvedProvider = principalQuery.isSuccess
    ? formatAuthMethodLabel(principalQuery.data.auth_method)
    : principalQuery.isError
      ? "Authentication method unavailable"
      : "Checking...";
  const membershipCount = principalQuery.isSuccess
    ? (principalQuery.data.hospital_memberships?.length ?? 0)
    : null;

  return (
    <div className="space-y-6">
      {/* Calm Clinical Greeting Header */}
      <section className="flex flex-col gap-3 rounded-2xl border border-[#E5EAF0] bg-white px-6 py-5 shadow-[0_1px_3px_rgba(15,23,42,0.04)] sm:flex-row sm:items-center sm:justify-between">
        <div className="min-w-0">
          <p className="text-xs font-medium uppercase tracking-[0.06em] text-[#0B6F70]">
            Clinical Workspace
          </p>
          <h2 className="mt-1 truncate text-xl font-semibold tracking-tight text-[#14243A]">
            Welcome, {resolvedDoctorName}
          </h2>
          <p className="mt-1 text-sm text-[#66758A]">
            Hospital-scoped doctor portal with care-relationship entitlement and full audit logging.
          </p>
        </div>

        <div className="flex shrink-0 flex-wrap items-center gap-2">
          <span
            className={`inline-flex items-center gap-1.5 rounded-full px-3 py-1 text-xs font-medium ${
              isMfaVerified
                ? "bg-[#EAF7F5] text-[#16866B]"
                : principalQuery.isError
                  ? "bg-rose-50 text-[#C24C5A]"
                  : isMfaRequired
                    ? "bg-amber-50 text-[#C4862D]"
                    : "bg-slate-100 text-[#475569]"
            }`}
          >
            <span
              className={`h-1.5 w-1.5 rounded-full ${
                isMfaVerified
                  ? "bg-[#16866B]"
                  : principalQuery.isError
                    ? "bg-[#C24C5A]"
                    : isMfaRequired
                      ? "bg-[#C4862D]"
                      : "bg-[#66758A]"
              }`}
              aria-hidden="true"
            />
            {mfaBadgeText}
          </span>
        </div>
      </section>

      {/* Summary Cards (Real Context & API Telemetry Only) */}
      <section
        aria-label="Workspace Status Summary"
        className="grid gap-4 md:grid-cols-3"
      >
        {/* Card 1: Identity & MFA */}
        <article className="rounded-2xl border border-[#E5EAF0] bg-white p-5 shadow-[0_1px_3px_rgba(15,23,42,0.04)]">
          <div className="flex items-start justify-between gap-3">
            <div className="min-w-0 flex-1">
              <p className="text-xs font-medium text-[#66758A]">Identity Assurance</p>
              {isSessionActive && principalQuery.isPending ? (
                <div className="mt-2">
                  <CardSkeleton />
                </div>
              ) : principalQuery.isError ? (
                <>
                  <p className="mt-1.5 text-lg font-semibold text-[#C24C5A]">
                    Verification unavailable
                  </p>
                  <p className="mt-1 text-xs text-[#66758A]">
                    Unable to confirm session assurance
                  </p>
                </>
              ) : (
                <>
                  <p className="mt-1.5 truncate text-lg font-semibold text-[#14243A]">
                    {resolvedProvider}
                  </p>
                  <p className="mt-1 text-xs text-[#66758A]">
                    MFA status:{" "}
                    <span
                      className={`font-medium ${
                        isMfaVerified
                          ? "text-[#16866B]"
                          : isMfaRequired
                            ? "text-[#C4862D]"
                            : "text-[#475569]"
                      }`}
                    >
                      {mfaDetailText}
                    </span>
                  </p>
                </>
              )}
            </div>
            <div
              aria-hidden="true"
              className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-[#EAF7F5] text-[#0B6F70]"
            >
              <svg className="h-5 w-5" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.75">
                <path strokeLinecap="round" strokeLinejoin="round" d="M12 3 5 6v6c0 4.5 3 8.2 7 9.5 4-1.3 7-5 7-9.5V6l-7-3Z" />
                <path strokeLinecap="round" strokeLinejoin="round" d="m9.5 12 1.7 1.7 3.3-3.4" />
              </svg>
            </div>
          </div>
        </article>

        {/* Card 2: Hospital Scope */}
        <article className="rounded-2xl border border-[#E5EAF0] bg-white p-5 shadow-[0_1px_3px_rgba(15,23,42,0.04)]">
          <div className="flex items-start justify-between gap-3">
            <div className="min-w-0 flex-1">
              <p className="text-xs font-medium text-[#66758A]">Authorized Hospitals</p>
              {isSessionActive && principalQuery.isPending ? (
                <div className="mt-2">
                  <CardSkeleton />
                </div>
              ) : (
                <>
                  <p className="mt-1.5 text-lg font-semibold text-[#14243A]">
                    {membershipCount !== null
                      ? `${membershipCount} ${membershipCount === 1 ? "Hospital" : "Hospitals"}`
                      : "Tenant-Scoped"}
                  </p>
                  <p className="mt-1 truncate text-xs text-[#66758A]">
                    {principalQuery.data?.roles?.length
                      ? `Role: ${principalQuery.data.roles.join(", ")}`
                      : "Strict hospital-scoped isolation"}
                  </p>
                </>
              )}
            </div>
            <div
              aria-hidden="true"
              className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-[#EAF7F5] text-[#0B6F70]"
            >
              <svg className="h-5 w-5" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.75">
                <path strokeLinecap="round" strokeLinejoin="round" d="M3 21h18M5 21V7l7-4 7 4v14M9 21v-4h6v4M9 10h.01M15 10h.01M9 14h.01M15 14h.01" />
              </svg>
            </div>
          </div>
        </article>

        {/* Card 3: Backend API Connectivity */}
        <article className="rounded-2xl border border-[#E5EAF0] bg-white p-5 shadow-[0_1px_3px_rgba(15,23,42,0.04)]">
          <div className="flex items-start justify-between gap-3">
            <div className="min-w-0 flex-1">
              <p className="text-xs font-medium text-[#66758A]">Clinical API Status</p>
              {healthQuery.isPending ? (
                <div className="mt-2">
                  <CardSkeleton />
                </div>
              ) : healthQuery.isError ? (
                <>
                  <p className="mt-1.5 text-lg font-semibold text-[#C24C5A]">Unavailable</p>
                  <button
                    type="button"
                    disabled={healthQuery.isFetching}
                    onClick={() => void healthQuery.refetch()}
                    className="mt-1 text-xs font-medium text-[#0B6F70] hover:underline disabled:cursor-not-allowed disabled:opacity-50 focus-visible:outline-2 focus-visible:outline-[#0B6F70]"
                  >
                    {healthQuery.isFetching ? "Retrying..." : "Retry connection"}
                  </button>
                </>
              ) : (
                <>
                  <p className="mt-1.5 truncate text-lg font-semibold text-[#16866B]">
                    Connected
                  </p>
                  <p className="mt-1 truncate text-xs text-[#66758A]">
                    {healthQuery.data.service} v{healthQuery.data.version} ·{" "}
                    {healthQuery.data.registered_modules.length} modules
                  </p>
                </>
              )}
            </div>
            <div
              aria-hidden="true"
              className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-[#EAF7F5] text-[#0B6F70]"
            >
              <svg className="h-5 w-5" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.75">
                <path strokeLinecap="round" strokeLinejoin="round" d="M3 12h4l3-7 4 14 3-7h4" />
              </svg>
            </div>
          </div>
        </article>
      </section>

      {/* Live Clinical Operations Summary (Doctor & Hospital Scoped) */}
      <section aria-label="Clinical Operations Dashboard" className="space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <h2 className="text-base font-semibold text-[#14243A]">
              Today&apos;s Clinical Overview
            </h2>
            <p className="text-xs text-[#66758A]">
              Live doctor-specific appointments, pending documentation, availability, and investigation updates.
            </p>
          </div>
        </div>

        {selectedHospitalId === null ? (
          <div className="rounded-2xl border border-[#E5EAF0] bg-white p-5 text-xs text-[#66758A]">
            Select an authorized hospital in the header to view live clinical dashboard metrics.
          </div>
        ) : (
          <>
            {/* Clinical KPI Strip */}
            <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
              <article className="rounded-2xl border border-[#E5EAF0] bg-white p-4 shadow-[0_1px_3px_rgba(15,23,42,0.04)]">
                <p className="text-xs font-medium text-[#66758A]">Today&apos;s Appointments</p>
                {appointmentsQuery.isPending ? (
                  <div className="mt-2">
                    <CardSkeleton />
                  </div>
                ) : appointmentsQuery.isError ? (
                  <p className="mt-2 text-xs text-[#C24C5A]">Unable to load appointments</p>
                ) : (
                  <>
                    <p className="mt-1 text-2xl font-bold text-[#14243A]">
                      {todaysAppointments.length}
                    </p>
                    <p className="mt-0.5 text-xs text-[#66758A]">
                      {waitingQueue.length} waiting in queue today
                    </p>
                  </>
                )}
              </article>

              <article className="rounded-2xl border border-[#E5EAF0] bg-white p-4 shadow-[0_1px_3px_rgba(15,23,42,0.04)]">
                <p className="text-xs font-medium text-[#66758A]">Pending Consultation Notes</p>
                {openConsultationsQuery.isPending ? (
                  <div className="mt-2">
                    <CardSkeleton />
                  </div>
                ) : openConsultationsQuery.isError ? (
                  <p className="mt-2 text-xs text-[#C24C5A]">Unable to load consultations</p>
                ) : (
                  <>
                    <p className="mt-1 text-2xl font-bold text-[#1E40AF]">
                      {openConsultationsQuery.data?.status_counts.open ?? openConsultations.length}
                    </p>
                    <p className="mt-0.5 text-xs text-[#66758A]">
                      Open consultations awaiting completion
                    </p>
                  </>
                )}
              </article>

              <article className="rounded-2xl border border-[#E5EAF0] bg-white p-4 shadow-[0_1px_3px_rgba(15,23,42,0.04)]">
                <p className="text-xs font-medium text-[#66758A]">Pending Prescriptions</p>
                {eligibleRxQuery.isPending ? (
                  <div className="mt-2">
                    <CardSkeleton />
                  </div>
                ) : eligibleRxQuery.isError ? (
                  <p className="mt-2 text-xs text-[#C24C5A]">Unable to load prescriptions</p>
                ) : (
                  <>
                    <p className="mt-1 text-2xl font-bold text-[#0B6F70]">
                      {pendingRxConsultations.length}
                    </p>
                    <p className="mt-0.5 text-xs text-[#66758A]">
                      Eligible consultations without an Rx
                    </p>
                  </>
                )}
              </article>

              <article className="rounded-2xl border border-[#E5EAF0] bg-white p-4 shadow-[0_1px_3px_rgba(15,23,42,0.04)]">
                <p className="text-xs font-medium text-[#66758A]">Investigation Updates</p>
                {investigationsQuery.isPending ? (
                  <div className="mt-2">
                    <CardSkeleton />
                  </div>
                ) : investigationsQuery.isError ? (
                  <p className="mt-2 text-xs text-[#C24C5A]">Unable to load investigations</p>
                ) : (
                  <>
                    <p className="mt-1 text-2xl font-bold text-[#14243A]">
                      {investigationsQuery.data?.total ?? recentInvestigations.length}
                    </p>
                    <p className="mt-0.5 text-xs text-[#66758A]">
                      {completedUnreviewedInvCount} completed awaiting review
                    </p>
                  </>
                )}
              </article>
            </div>

            {/* Today's Queue + Appointment Stats & Upcoming */}
            <div className="grid gap-5 lg:grid-cols-2">
              <article className="rounded-2xl border border-[#E5EAF0] bg-white p-5 shadow-[0_1px_3px_rgba(15,23,42,0.04)]">
                <div className="flex items-center justify-between gap-2 border-b border-[#E5EAF0] pb-3">
                  <div>
                    <h3 className="text-sm font-semibold text-[#14243A]">
                      Today&apos;s Appointments &amp; Waiting Queue
                    </h3>
                    <p className="text-xs text-[#66758A]">Scheduled visits for {todayIso}</p>
                  </div>
                  <button
                    type="button"
                    onClick={() => navigate("/appointments")}
                    className="text-xs font-semibold text-[#0B6F70] hover:underline"
                  >
                    View All
                  </button>
                </div>

                <div className="mt-3">
                  {appointmentsQuery.isPending ? (
                    <CardSkeleton />
                  ) : appointmentsQuery.isError ? (
                    <div className="flex items-center justify-between gap-2 rounded-xl border border-rose-200 bg-rose-50 p-3 text-xs text-[#C24C5A]">
                      <span>Unable to load today&apos;s appointments.</span>
                      <button
                        type="button"
                        onClick={() => void appointmentsQuery.refetch()}
                        className="font-semibold underline"
                      >
                        Retry
                      </button>
                    </div>
                  ) : todaysAppointments.length === 0 ? (
                    <p className="rounded-xl bg-[#F8FAFC] p-4 text-xs text-[#66758A]">
                      No appointments scheduled for today.
                    </p>
                  ) : (
                    <ul className="space-y-2">
                      {todaysAppointments.slice(0, 5).map((appt) => (
                        <li
                          key={appt.appointment_id}
                          className="flex items-center justify-between gap-3 rounded-xl border border-[#E5EAF0] bg-[#F8FAFC] px-3.5 py-2.5 text-xs"
                        >
                          <div className="min-w-0">
                            <p className="truncate font-semibold text-[#14243A]">
                              {appt.patient_name}
                            </p>
                            <p className="text-[#66758A]">
                              {formatTimeShort(appt.start_time)}–{formatTimeShort(appt.end_time)}{" "}
                              &middot; {appt.appointment_mode}
                            </p>
                          </div>
                          <StatusBadge tone={statusBadgeTone(appt.appointment_status)}>
                            {appt.appointment_status}
                          </StatusBadge>
                        </li>
                      ))}
                    </ul>
                  )}
                </div>
              </article>

              <article className="rounded-2xl border border-[#E5EAF0] bg-white p-5 shadow-[0_1px_3px_rgba(15,23,42,0.04)]">
                <div className="flex items-center justify-between gap-2 border-b border-[#E5EAF0] pb-3">
                  <div>
                    <h3 className="text-sm font-semibold text-[#14243A]">
                      Appointment Statistics &amp; Upcoming
                    </h3>
                    <p className="text-xs text-[#66758A]">
                      Hospital-scoped status totals and next booked visits
                    </p>
                  </div>
                  <button
                    type="button"
                    onClick={() => navigate("/schedule")}
                    className="text-xs font-semibold text-[#0B6F70] hover:underline"
                  >
                    Schedule
                  </button>
                </div>

                <div className="mt-3 space-y-3">
                  <dl className="grid grid-cols-4 gap-2 text-center text-xs">
                    <div className="rounded-lg bg-[#EFF6FF] p-2">
                      <dt className="text-[11px] text-[#1E40AF]">Booked</dt>
                      <dd className="mt-0.5 font-bold text-[#14243A]">{appointmentCounts.booked}</dd>
                    </div>
                    <div className="rounded-lg bg-[#EAF7F5] p-2">
                      <dt className="text-[11px] text-[#0B6F70]">Completed</dt>
                      <dd className="mt-0.5 font-bold text-[#14243A]">
                        {appointmentCounts.completed}
                      </dd>
                    </div>
                    <div className="rounded-lg bg-slate-100 p-2">
                      <dt className="text-[11px] text-[#475569]">Cancelled</dt>
                      <dd className="mt-0.5 font-bold text-[#14243A]">
                        {appointmentCounts.cancelled}
                      </dd>
                    </div>
                    <div className="rounded-lg bg-rose-50 p-2">
                      <dt className="text-[11px] text-rose-700">No-Show</dt>
                      <dd className="mt-0.5 font-bold text-[#14243A]">
                        {appointmentCounts.no_show}
                      </dd>
                    </div>
                  </dl>

                  {upcomingAppointments.length === 0 ? (
                    <p className="rounded-xl bg-[#F8FAFC] p-3 text-xs text-[#66758A]">
                      No upcoming booked appointments found.
                    </p>
                  ) : (
                    <ul className="space-y-1.5">
                      {upcomingAppointments.map((appt) => (
                        <li
                          key={appt.appointment_id}
                          className="flex items-center justify-between gap-2 rounded-lg border border-[#E5EAF0] px-3 py-2 text-xs"
                        >
                          <span className="truncate font-medium text-[#14243A]">
                            {appt.patient_name}
                          </span>
                          <span className="shrink-0 text-[#66758A]">
                            {appt.slot_date} · {formatTimeShort(appt.start_time)}
                          </span>
                        </li>
                      ))}
                    </ul>
                  )}
                </div>
              </article>
            </div>

            {/* Clinical Actions, Availability, Notifications & Announcements */}
            <div className="grid gap-5 lg:grid-cols-2">
              <article className="rounded-2xl border border-[#E5EAF0] bg-white p-5 shadow-[0_1px_3px_rgba(15,23,42,0.04)]">
                <div className="flex items-center justify-between gap-2 border-b border-[#E5EAF0] pb-3">
                  <div>
                    <h3 className="text-sm font-semibold text-[#14243A]">
                      Pending Clinical Actions &amp; Investigations
                    </h3>
                    <p className="text-xs text-[#66758A]">
                      Open notes, pending prescriptions, and recent lab/imaging orders
                    </p>
                  </div>
                  <button
                    type="button"
                    onClick={() => navigate("/investigations")}
                    className="text-xs font-semibold text-[#0B6F70] hover:underline"
                  >
                    Investigations
                  </button>
                </div>

                <div className="mt-3 space-y-3 text-xs">
                  <div className="flex items-center justify-between rounded-xl bg-[#F8FAFC] px-3.5 py-2.5">
                    <span className="font-medium text-[#14243A]">
                      Open consultations awaiting completion
                    </span>
                    <button
                      type="button"
                      onClick={() => navigate("/consultations")}
                      className="font-semibold text-[#1E40AF] hover:underline"
                    >
                      {openConsultations.length} open &rarr;
                    </button>
                  </div>
                  <div className="flex items-center justify-between rounded-xl bg-[#F8FAFC] px-3.5 py-2.5">
                    <span className="font-medium text-[#14243A]">
                      Consultations without prescriptions
                    </span>
                    <button
                      type="button"
                      onClick={() => navigate("/prescriptions")}
                      className="font-semibold text-[#0B6F70] hover:underline"
                    >
                      {pendingRxConsultations.length} pending &rarr;
                    </button>
                  </div>

                  {recentInvestigations.length === 0 ? (
                    <p className="rounded-xl bg-[#F8FAFC] p-3 text-[#66758A]">
                      No investigation updates yet.
                    </p>
                  ) : (
                    <ul className="space-y-1.5">
                      {recentInvestigations.slice(0, 4).map((inv) => (
                        <li
                          key={inv.investigation_request_id}
                          className="flex items-center justify-between gap-2 rounded-lg border border-[#E5EAF0] px-3 py-2"
                        >
                          <div className="min-w-0">
                            <p className="truncate font-semibold text-[#14243A]">
                              {inv.test_name} ({inv.investigation_category})
                            </p>
                            <p className="text-[#66758A]">{inv.patient_name}</p>
                          </div>
                          <StatusBadge tone={statusBadgeTone(inv.investigation_status)}>
                            {inv.investigation_status}
                          </StatusBadge>
                        </li>
                      ))}
                    </ul>
                  )}
                </div>
              </article>

              <article className="rounded-2xl border border-[#E5EAF0] bg-white p-5 shadow-[0_1px_3px_rgba(15,23,42,0.04)]">
                <div className="flex items-center justify-between gap-2 border-b border-[#E5EAF0] pb-3">
                  <div>
                    <h3 className="text-sm font-semibold text-[#14243A]">
                      Availability, Notifications &amp; Announcements
                    </h3>
                    <p className="text-xs text-[#66758A]">
                      Today&apos;s slot capacity, leave updates, and hospital notices
                    </p>
                  </div>
                  <button
                    type="button"
                    onClick={() => navigate("/schedule")}
                    className="text-xs font-semibold text-[#0B6F70] hover:underline"
                  >
                    Manage
                  </button>
                </div>

                <div className="mt-3 space-y-3 text-xs">
                  {scheduleQuery.isPending ? (
                    <CardSkeleton />
                  ) : scheduleQuery.isError ? (
                    <p className="text-[#C24C5A]">Unable to load today&apos;s availability.</p>
                  ) : (
                    <dl className="grid grid-cols-3 gap-2 text-center">
                      <div className="rounded-lg bg-[#EAF7F5] p-2">
                        <dt className="text-[11px] text-[#0B6F70]">Available Slots</dt>
                        <dd className="mt-0.5 font-bold text-[#14243A]">
                          {scheduleQuery.data.summary.available_slots}
                        </dd>
                      </div>
                      <div className="rounded-lg bg-[#EFF6FF] p-2">
                        <dt className="text-[11px] text-[#1E40AF]">Booked Slots</dt>
                        <dd className="mt-0.5 font-bold text-[#14243A]">
                          {scheduleQuery.data.summary.booked_slots}
                        </dd>
                      </div>
                      <div className="rounded-lg bg-slate-100 p-2">
                        <dt className="text-[11px] text-[#475569]">Blocked</dt>
                        <dd className="mt-0.5 font-bold text-[#14243A]">
                          {scheduleQuery.data.summary.blocked_slots}
                        </dd>
                      </div>
                    </dl>
                  )}

                  {recentAvailabilityRequests.length > 0 ? (
                    <ul className="space-y-1.5">
                      {recentAvailabilityRequests.slice(0, 3).map((req) => (
                        <li
                          key={req.request_id}
                          className="flex items-center justify-between gap-2 rounded-lg border border-[#E5EAF0] px-3 py-2"
                        >
                          <span className="truncate font-medium text-[#14243A]">
                            {req.request_type} · {req.request_date}
                          </span>
                          <StatusBadge tone={statusBadgeTone(req.request_status)}>
                            {req.request_status}
                          </StatusBadge>
                        </li>
                      ))}
                    </ul>
                  ) : (
                    <p className="rounded-xl bg-[#F8FAFC] p-3 text-[#66758A]">
                      No recent leave or availability request notifications.
                    </p>
                  )}

                  <div className="rounded-xl border border-[#E5EAF0] bg-[#F8FAFC] p-3 text-[#66758A]">
                    <p className="font-semibold text-[#14243A]">Hospital Announcements</p>
                    {announcementsQuery.isPending ? (
                      <p className="mt-1">Loading announcements...</p>
                    ) : announcementsQuery.isError ? (
                      <p className="mt-1 text-[#C24C5A]">Unable to load hospital announcements.</p>
                    ) : (announcementsQuery.data?.items.length ?? 0) === 0 ? (
                      <p className="mt-0.5">No hospital announcements published.</p>
                    ) : (
                      <ul className="mt-2 space-y-2">
                        {announcementsQuery.data!.items.slice(0, 3).map((ann) => (
                          <li
                            key={ann.announcement_id}
                            className="rounded-lg border border-[#E5EAF0] bg-white p-2.5"
                          >
                            <div className="flex items-center justify-between gap-2">
                              <span className="font-semibold text-[#14243A]">{ann.title}</span>
                              <StatusBadge
                                tone={
                                  ann.priority === "Urgent"
                                    ? "danger"
                                    : ann.priority === "Important"
                                      ? "warning"
                                      : "info"
                                }
                              >
                                {ann.priority}
                              </StatusBadge>
                            </div>
                            <p className="mt-1 text-[#475569]">{ann.body}</p>
                          </li>
                        ))}
                      </ul>
                    )}
                  </div>
                </div>
              </article>
            </div>
          </>
        )}
      </section>

      {/* Clinical Modules Directory (Existing Doctor Portal Routes Only) */}
      <section className="rounded-2xl border border-[#E5EAF0] bg-white p-6 shadow-[0_1px_3px_rgba(15,23,42,0.04)]">
        <div className="flex flex-col gap-1 border-b border-[#E5EAF0] pb-4 sm:flex-row sm:items-center sm:justify-between">
          <div>
            <h2 className="text-base font-semibold text-[#14243A]">Clinical Modules</h2>
            <p className="text-xs text-[#66758A]">
              Authorized Doctor Portal workflows and scheduled clinical capabilities.
            </p>
          </div>
        </div>

        <div className="mt-5 grid gap-3.5 sm:grid-cols-2 lg:grid-cols-3">
          {WORKSPACE_MODULES.map((mod) => (
            <button
              key={mod.href}
              type="button"
              onClick={() => navigate(mod.href)}
              className="group flex flex-col justify-between rounded-xl border border-[#E5EAF0] bg-[#F5F7F9]/55 p-4 text-left transition-colors duration-150 hover:border-[#0B6F70]/40 hover:bg-[#EAF7F5]/45 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#0B6F70] motion-reduce:transition-none"
            >
              <div>
                <div className="flex items-center justify-between gap-2">
                  <span className="flex h-9 w-9 items-center justify-center rounded-lg bg-white text-[#0B6F70] ring-1 ring-[#E5EAF0]">
                    <DoctorNavIcon name={mod.icon} />
                  </span>
                  <span className="rounded-md bg-white px-2 py-0.5 text-[11px] font-medium text-[#66758A] ring-1 ring-[#E5EAF0]">
                    {mod.phase}
                  </span>
                </div>
                <p className="mt-3 text-sm font-semibold text-[#14243A] group-hover:text-[#0B6F70]">
                  {mod.title}
                </p>
                <p className="mt-1 text-xs leading-relaxed text-[#66758A]">{mod.description}</p>
              </div>
            </button>
          ))}
        </div>
      </section>

      {/* Security & Connectivity Details */}
      <section className="grid gap-4 lg:grid-cols-2">
        {/* Identity Verification Details */}
        <article className="rounded-2xl border border-[#E5EAF0] bg-white p-6 shadow-[0_1px_3px_rgba(15,23,42,0.04)]">
          <div className="flex items-start justify-between gap-3 border-b border-[#E5EAF0] pb-4">
            <div>
              <h2 className="text-sm font-semibold text-[#14243A]">
                Identity & MFA Verification
              </h2>
              <p className="mt-0.5 text-xs text-[#66758A]">
                Server-side verification of Doctor role and MFA assurance.
              </p>
            </div>
            {isSessionActive && principalQuery.isError && (
              <button
                type="button"
                disabled={principalQuery.isFetching}
                onClick={() => void principalQuery.refetch()}
                className="shrink-0 rounded-lg border border-[#E5EAF0] bg-white px-2.5 py-1.5 text-xs font-medium text-[#172338] hover:bg-slate-50 disabled:cursor-not-allowed disabled:opacity-50 focus-visible:outline-2 focus-visible:outline-[#0B6F70]"
              >
                {principalQuery.isFetching ? "Retrying..." : "Retry"}
              </button>
            )}
          </div>

          <div className="mt-4">
            {!isSessionActive && (
              <div className="rounded-xl border border-[#E5EAF0] bg-[#F5F7F9] p-4 text-xs text-[#66758A]">
                <p className="font-semibold text-[#172338]">Sign in to verify your Doctor token</p>
                <p className="mt-1 leading-relaxed">
                  FastAPI independently validates verified MFA assurance and an active Doctor role.
                </p>
              </div>
            )}

            {isSessionActive && principalQuery.isPending && (
              <div className="rounded-xl border border-[#E5EAF0] bg-[#F5F7F9] p-4" role="status">
                <CardSkeleton />
              </div>
            )}

            {isSessionActive && principalQuery.isError && (
              <div
                role="alert"
                className="rounded-xl border border-rose-200 bg-rose-50 p-4 text-xs text-[#C24C5A]"
              >
                <p className="font-semibold">Unable to load workspace identity</p>
                <p className="mt-1 leading-relaxed">
                  We couldn&apos;t verify your workspace identity details. Please try again.
                </p>
              </div>
            )}

            {isSessionActive && principalQuery.isSuccess && (
              <dl className="grid gap-3 text-xs sm:grid-cols-2">
                <div className="rounded-xl bg-[#F5F7F9] p-3">
                  <dt className="text-[#66758A]">Authentication Method</dt>
                  <dd className="mt-1 font-semibold text-[#172338]">
                    {formatAuthMethodLabel(principalQuery.data.auth_method)}
                  </dd>
                </div>
                <div className="rounded-xl bg-[#F5F7F9] p-3">
                  <dt className="text-[#66758A]">MFA Assurance</dt>
                  <dd
                    className={`mt-1 font-semibold ${
                      principalQuery.data.mfa_verified
                        ? "text-[#16866B]"
                        : principalQuery.data.mfa_required
                          ? "text-[#C4862D]"
                          : "text-[#475569]"
                    }`}
                  >
                    {mfaDetailText}
                  </dd>
                </div>
                <div className="rounded-xl bg-[#F5F7F9] p-3">
                  <dt className="text-[#66758A]">Assigned Roles</dt>
                  <dd className="mt-1 font-semibold text-[#172338]">
                    {principalQuery.data.roles.join(", ") || "None"}
                  </dd>
                </div>
                <div className="rounded-xl bg-[#F5F7F9] p-3">
                  <dt className="text-[#66758A]">Subject Reference</dt>
                  <dd className="mt-1 truncate font-mono text-[11px] text-[#172338]">
                    {principalQuery.data.subject_id}
                  </dd>
                </div>
              </dl>
            )}
          </div>
        </article>

        {/* Backend API Health Details */}
        <article className="rounded-2xl border border-[#E5EAF0] bg-white p-6 shadow-[0_1px_3px_rgba(15,23,42,0.04)]">
          <div className="flex items-start justify-between gap-3 border-b border-[#E5EAF0] pb-4">
            <div>
              <h2 className="text-sm font-semibold text-[#14243A]">Backend API Connectivity</h2>
              <p className="mt-0.5 text-xs text-[#66758A]">
                Live health status of the MediConnect clinical API.
              </p>
            </div>
            {healthQuery.isError && (
              <button
                type="button"
                disabled={healthQuery.isFetching}
                onClick={() => void healthQuery.refetch()}
                className="shrink-0 rounded-lg border border-[#E5EAF0] bg-white px-2.5 py-1.5 text-xs font-medium text-[#172338] hover:bg-slate-50 disabled:cursor-not-allowed disabled:opacity-50 focus-visible:outline-2 focus-visible:outline-[#0B6F70]"
              >
                {healthQuery.isFetching ? "Retrying..." : "Retry"}
              </button>
            )}
          </div>

          <div className="mt-4">
            {healthQuery.isPending && (
              <div className="rounded-xl border border-[#E5EAF0] bg-[#F5F7F9] p-4" role="status">
                <CardSkeleton />
              </div>
            )}

            {healthQuery.isError && (
              <div
                role="alert"
                className="rounded-xl border border-rose-200 bg-rose-50 p-4 text-xs text-[#C24C5A]"
              >
                <p className="font-semibold">Unable to reach clinical API</p>
                <p className="mt-1 leading-relaxed">
                  We couldn&apos;t retrieve the API health status. Please try again.
                </p>
              </div>
            )}

            {healthQuery.isSuccess && (
              <dl className="grid gap-3 text-xs sm:grid-cols-2">
                <div className="rounded-xl bg-[#F5F7F9] p-3">
                  <dt className="text-[#66758A]">Service</dt>
                  <dd className="mt-1 font-semibold text-[#172338]">
                    {healthQuery.data.service} v{healthQuery.data.version}
                  </dd>
                </div>
                <div className="rounded-xl bg-[#F5F7F9] p-3">
                  <dt className="text-[#66758A]">Connection</dt>
                  <dd className="mt-1 font-semibold text-[#16866B]">Connected</dd>
                </div>
                <div className="rounded-xl bg-[#F5F7F9] p-3">
                  <dt className="text-[#66758A]">Environment</dt>
                  <dd className="mt-1 font-semibold text-[#172338]">
                    {healthQuery.data.environment}
                  </dd>
                </div>
                <div className="rounded-xl bg-[#F5F7F9] p-3">
                  <dt className="text-[#66758A]">Registered Modules</dt>
                  <dd className="mt-1 font-semibold text-[#172338]">
                    {healthQuery.data.registered_modules.length}
                  </dd>
                </div>
              </dl>
            )}
          </div>
        </article>
      </section>
    </div>
  );
}
