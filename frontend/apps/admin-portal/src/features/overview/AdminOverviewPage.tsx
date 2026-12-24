import { ApiRequestError } from "@mediconnect/api-client";
import type { AdminDashboardResponse } from "@mediconnect/shared-types";
import { StatePanel, useTenantContext } from "@mediconnect/ui";
import { useQuery } from "@tanstack/react-query";
import { Link } from "react-router-dom";
import { AdminIcon, type AdminIconName } from "../../components/AdminIcon";
import { useAdminAuth } from "../../auth/useAdminAuth";
import { adminApiClient } from "../../lib/api";
import { fetchHospitalOverview, hospitalKeys } from "../hospital/hospitalApi";
import { formatDateTime, SemanticBadge } from "../platform/components/PlatformPrimitives";
import { AppointmentTrendsChart } from "./components/AppointmentTrendsChart";
import { DashboardCard } from "./components/DashboardCard";
import { DashboardHero, type LoadState } from "./components/DashboardHero";
import { DashboardKpiCard, type KpiTone } from "./components/DashboardKpiCard";
import { ChartsSkeletonGrid, KpiSkeletonGrid } from "./components/DashboardSkeleton";
import { DoctorsByDepartment } from "./components/DoctorsByDepartment";
import { OperationalReadiness } from "./components/OperationalReadiness";
import { SlotUtilization } from "./components/SlotUtilization";
import { SystemConnectivity, type BackendHealthView } from "./components/SystemConnectivity";
import { KPI_GRID_CLASS } from "./components/dashboardLayout";

interface KpiCardConfig {
  label: string;
  value: number;
  description: string;
  icon: AdminIconName;
  tone: KpiTone;
}

const formatCount = (value: number): string => value.toLocaleString();

function buildKpiCards(data: AdminDashboardResponse): KpiCardConfig[] {
  const { kpis, operational_overview: ops } = data;
  return [
    {
      label: "Total Doctors",
      value: kpis.total_doctors,
      description: `${formatCount(ops.pending_doctors)} pending activation`,
      icon: "users",
      tone: "navy",
    },
    {
      label: "Active Doctors",
      value: kpis.active_doctors,
      description: "Approved and bookable",
      icon: "userCheck",
      tone: "teal",
    },
    {
      label: "Total Departments",
      value: kpis.total_departments,
      description: `${formatCount(ops.active_departments)} active`,
      icon: "building",
      tone: "navy",
    },
    {
      label: "Total Specializations",
      value: kpis.total_specializations,
      description: `${formatCount(ops.active_specializations)} active`,
      icon: "layers",
      tone: "navy",
    },
    {
      label: "Upcoming Appointments",
      value: kpis.upcoming_appointments,
      description: "Booked from now onward (UTC)",
      icon: "clock",
      tone: "sky",
    },
    {
      label: "Today's Appointments",
      value: kpis.todays_appointments,
      description: "Booked or completed today (UTC)",
      icon: "calendarCheck",
      tone: "sky",
    },
  ];
}

export function AdminOverviewPage() {
  const { principal, displayName, isHospitalAdmin, isSuperAdmin } = useAdminAuth();
  const { selectedHospitalId } = useTenantContext();

  const dashboardQuery = useQuery({
    queryKey: ["admin-dashboard", selectedHospitalId, principal?.subject_id ?? "none"],
    queryFn: () => adminApiClient.getAdminDashboard(),
    enabled: isHospitalAdmin && selectedHospitalId !== null,
    retry: false,
  });

  const opsQuery = useQuery({
    queryKey: hospitalKeys.overview(selectedHospitalId),
    queryFn: fetchHospitalOverview,
    enabled: isHospitalAdmin && selectedHospitalId !== null,
    retry: false,
  });

  const healthQuery = useQuery({
    queryKey: ["api-health"],
    queryFn: () => adminApiClient.getApiHealth(),
    retry: false,
  });

  const data = dashboardQuery.data;
  const ops = opsQuery.data;
  const departments = data?.doctors_by_department ?? [];
  const trends = data?.appointment_trends ?? [];
  const mfaVerified = principal?.mfa_verified === true;

  const dataState: LoadState = dashboardQuery.isPending
    ? "loading"
    : dashboardQuery.isError
      ? "error"
      : "ready";
  const apiState: LoadState = healthQuery.isPending
    ? "loading"
    : healthQuery.isError
      ? "error"
      : "ready";

  const health: BackendHealthView = {
    state: apiState,
    service: healthQuery.data?.service ?? null,
    version: healthQuery.data?.version ?? null,
    environment: healthQuery.data?.environment ?? null,
    errorMessage: healthQuery.isError ? healthQuery.error.message : null,
  };

  const isForbiddenError =
    dashboardQuery.isError &&
    dashboardQuery.error instanceof ApiRequestError &&
    dashboardQuery.error.statusCode === 403;

  const readiness = (
    <OperationalReadiness
      mfaVerified={mfaVerified}
      authMethod={principal?.auth_method ?? null}
      waitingListEntries={data ? data.operational_overview.waiting_list_entries : null}
      delayMs={300}
    />
  );
  const connectivity = (
    <SystemConnectivity
      displayName={displayName}
      identityProvider={principal?.identity_provider ?? null}
      authMethod={principal?.auth_method ?? null}
      roles={principal?.roles ?? []}
      mfaVerified={mfaVerified}
      health={health}
      delayMs={360}
    />
  );

  if (isSuperAdmin && !isHospitalAdmin) {
    return (
      <div className="space-y-6">
        <StatePanel
          variant="empty"
          title="Platform SuperAdmin Workspace (Pre-M2)"
          description="Your SuperAdmin identity and MFA are verified by FastAPI. Hospital operational dashboards require a HospitalAdmin role, and SuperAdmin does not hold direct clinical-record access. Platform hospital management features will activate after M2."
        />
        {connectivity}
      </div>
    );
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-end gap-2">
        <button
          type="button"
          onClick={() => {
            void dashboardQuery.refetch();
            void opsQuery.refetch();
            void healthQuery.refetch();
          }}
          disabled={dashboardQuery.isFetching || opsQuery.isFetching}
          className="inline-flex items-center gap-1.5 rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-xs font-semibold text-slate-700 shadow-xs hover:bg-slate-50 disabled:opacity-50"
        >
          <AdminIcon name="refresh" className="h-3.5 w-3.5" />
          {dashboardQuery.isFetching || opsQuery.isFetching ? "Refreshing..." : "Refresh Metrics"}
        </button>
      </div>
      <DashboardHero
        dataState={dataState}
        generatedAtUtc={data?.generated_at_utc ?? null}
        apiState={apiState}
      />

      {dashboardQuery.isPending && (
        <>
          <KpiSkeletonGrid />
          <ChartsSkeletonGrid />
        </>
      )}

      {dashboardQuery.isError && (
        <DashboardCard
          title="Unable to Load Dashboard Metrics"
          description="Operational reporting could not be retrieved from /api/v1/reporting/admin-dashboard."
        >
          <div className="space-y-4">
            <StatePanel
              variant="error"
              title={
                isForbiddenError
                  ? "Administrator Authorization Required"
                  : "Dashboard Metrics Unavailable"
              }
              description={dashboardQuery.error.message}
            />
            <button
              type="button"
              onClick={() => void dashboardQuery.refetch()}
              className="rounded-lg bg-[#06272E] px-4 py-2 text-xs font-semibold text-white transition-colors hover:bg-[#0B3C47] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-teal-500 focus-visible:ring-offset-2 active:scale-[0.99]"
            >
              Retry Dashboard Load
            </button>
          </div>
        </DashboardCard>
      )}

      {data && (
        <>
          <section aria-label="Operational KPI summary">
            <div className={KPI_GRID_CLASS}>
              {buildKpiCards(data).map((kpi, index) => (
                <DashboardKpiCard key={kpi.label} index={index} {...kpi} />
              ))}
            </div>
          </section>

          {/* Hospital Operational Pulse (Live Patients, Invitations & Doctor Availability) */}
          {ops && (
            <section aria-label="Hospital operational indicators">
              <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
                <Link
                  to="/hospital/patients"
                  className="flex items-center justify-between rounded-xl border border-teal-200/70 bg-white p-4 shadow-[0_1px_2px_rgba(6,39,46,0.05)] transition-colors hover:border-teal-400"
                >
                  <div>
                    <p className="text-[11px] font-semibold uppercase tracking-wider text-slate-500">
                      Registered Patients
                    </p>
                    <p className="mt-1 text-2xl font-semibold tabular-nums text-slate-900">
                      {formatCount(ops.registered_patients)}
                    </p>
                    <p className="mt-0.5 text-xs text-slate-500">Active hospital enrollments</p>
                  </div>
                  <span className="inline-flex h-10 w-10 items-center justify-center rounded-lg bg-teal-50 text-teal-700">
                    <AdminIcon name="users" className="h-5 w-5" />
                  </span>
                </Link>

                <Link
                  to="/hospital/staff"
                  className="flex items-center justify-between rounded-xl border border-slate-200/90 bg-white p-4 shadow-[0_1px_2px_rgba(6,39,46,0.05)] transition-colors hover:border-teal-400"
                >
                  <div>
                    <p className="text-[11px] font-semibold uppercase tracking-wider text-slate-500">
                      Pending Staff Invitations
                    </p>
                    <p
                      className={`mt-1 text-2xl font-semibold tabular-nums ${
                        ops.pending_staff_invitations > 0 ? "text-amber-700" : "text-slate-900"
                      }`}
                    >
                      {formatCount(ops.pending_staff_invitations)}
                    </p>
                    <p className="mt-0.5 text-xs text-slate-500">Awaiting Entra ID verification</p>
                  </div>
                  <span className="inline-flex h-10 w-10 items-center justify-center rounded-lg bg-amber-50 text-amber-700">
                    <AdminIcon name="userCheck" className="h-5 w-5" />
                  </span>
                </Link>

                <Link
                  to="/hospital/schedules"
                  className="flex items-center justify-between rounded-xl border border-slate-200/90 bg-white p-4 shadow-[0_1px_2px_rgba(6,39,46,0.05)] transition-colors hover:border-teal-400"
                >
                  <div>
                    <p className="text-[11px] font-semibold uppercase tracking-wider text-slate-500">
                      Doctors Available Today
                    </p>
                    <p className="mt-1 text-2xl font-semibold tabular-nums text-teal-800">
                      {formatCount(ops.available_doctors_today)}
                    </p>
                    <p className="mt-0.5 text-xs text-slate-500">
                      {formatCount(ops.doctors_with_schedules)} with weekly schedules ·{" "}
                      {formatCount(ops.active_leaves_count)} on leave
                    </p>
                  </div>
                  <span className="inline-flex h-10 w-10 items-center justify-center rounded-lg bg-emerald-50 text-emerald-700">
                    <AdminIcon name="stethoscope" className="h-5 w-5" />
                  </span>
                </Link>
              </div>
            </section>
          )}

          <div className="grid gap-6 xl:grid-cols-3">
            <AppointmentTrendsChart trends={trends} className="xl:col-span-2" delayMs={120} />
            <SlotUtilization overview={data.operational_overview} delayMs={180} />
          </div>

          <div className="grid gap-6 xl:grid-cols-3">
            <DoctorsByDepartment departments={departments} className="xl:col-span-2" delayMs={240} />
            <div className="grid gap-6 md:grid-cols-2 xl:grid-cols-1">
              {readiness}
              {connectivity}
            </div>
          </div>

          {/* Hospital Operational Widgets: Upcoming Appointments, Doctor Availability, Pending Tasks & Recent Activity */}
          {ops && (
            <div className="grid gap-6 xl:grid-cols-2">
              <DashboardCard
                title="Upcoming Appointment Queue"
                description="Next scheduled patient visits for this hospital"
              >
                {ops.upcoming_appointments.length === 0 ? (
                  <p className="py-6 text-center text-xs text-slate-500">
                    No upcoming booked appointments for this hospital.
                  </p>
                ) : (
                  <div className="divide-y divide-slate-100">
                    {ops.upcoming_appointments.map((appt) => (
                      <div
                        key={appt.appointment_id}
                        className="flex items-center justify-between gap-3 py-2.5 text-xs"
                      >
                        <div className="min-w-0">
                          <p className="truncate font-semibold text-slate-900">
                            {appt.patient_name}{" "}
                            {appt.medical_record_number && (
                              <span className="font-mono text-[10px] text-slate-500">
                                ({appt.medical_record_number})
                              </span>
                            )}
                          </p>
                          <p className="truncate text-slate-500">
                            {appt.doctor_name} · {appt.department_name ?? "General"}
                          </p>
                        </div>
                        <div className="shrink-0 text-right">
                          <p className="font-mono font-semibold text-slate-800">
                            {appt.slot_date} {appt.start_time.slice(0, 5)}
                          </p>
                          <SemanticBadge tone="info" showDot={false}>
                            {appt.appointment_mode}
                          </SemanticBadge>
                        </div>
                      </div>
                    ))}
                  </div>
                )}
                <div className="mt-3 border-t border-slate-100 pt-2.5 text-right">
                  <Link
                    to="/hospital/appointments"
                    className="text-xs font-semibold text-teal-700 hover:text-teal-900"
                  >
                    Open full appointment queue →
                  </Link>
                </div>
              </DashboardCard>

              <DashboardCard
                title="Doctor Availability Overview"
                description="Live clinical roster readiness and 7-day open slots"
              >
                {ops.doctor_availability.length === 0 ? (
                  <p className="py-6 text-center text-xs text-slate-500">
                    No doctors are currently affiliated with this hospital.
                  </p>
                ) : (
                  <div className="divide-y divide-slate-100">
                    {ops.doctor_availability.map((doc) => (
                      <div
                        key={doc.doctor_id}
                        className="flex items-center justify-between gap-3 py-2.5 text-xs"
                      >
                        <div className="min-w-0">
                          <p className="truncate font-semibold text-slate-900">{doc.full_name}</p>
                          <p className="truncate text-[11px] text-slate-500">
                            {doc.department_names.length > 0
                              ? doc.department_names.join(", ")
                              : "No department assigned"}{" "}
                            · {doc.working_days_count}d/wk
                          </p>
                        </div>
                        <div className="flex shrink-0 items-center gap-2">
                          {doc.on_leave_today ? (
                            <SemanticBadge tone="warning">On Leave</SemanticBadge>
                          ) : (
                            <SemanticBadge tone={doc.doctor_status === "Active" ? "success" : "neutral"}>
                              {doc.available_slots_7d} open (7d)
                            </SemanticBadge>
                          )}
                        </div>
                      </div>
                    ))}
                  </div>
                )}
                <div className="mt-3 border-t border-slate-100 pt-2.5 text-right">
                  <Link
                    to="/hospital/schedules"
                    className="text-xs font-semibold text-teal-700 hover:text-teal-900"
                  >
                    Manage doctor schedules →
                  </Link>
                </div>
              </DashboardCard>

              <DashboardCard
                title="Pending Administrative Tasks"
                description="Hospital onboarding and setup actions needing attention"
              >
                {ops.pending_tasks.length === 0 ? (
                  <div className="flex items-center gap-2.5 rounded-lg border border-emerald-200/80 bg-emerald-50/50 p-3.5 text-xs text-emerald-900">
                    <AdminIcon name="checkCircle" className="h-4 w-4 text-emerald-700" />
                    <span>All operational readiness checks are complete for this hospital.</span>
                  </div>
                ) : (
                  <div className="space-y-2.5">
                    {ops.pending_tasks.map((task) => (
                      <Link
                        key={task.task_id}
                        to={task.target_path}
                        className="flex items-start justify-between gap-3 rounded-lg border border-slate-200 bg-slate-50/60 p-3 transition-colors hover:border-teal-300 hover:bg-teal-50/30"
                      >
                        <div>
                          <p className="text-xs font-semibold text-slate-900">{task.title}</p>
                          <p className="mt-0.5 text-[11px] text-slate-600">{task.description}</p>
                        </div>
                        <SemanticBadge tone={task.severity === "warning" ? "warning" : "info"}>
                          {task.count}
                        </SemanticBadge>
                      </Link>
                    ))}
                  </div>
                )}
              </DashboardCard>

              <DashboardCard
                title="Recent Hospital Activity"
                description="Latest audited administrative changes in this hospital"
              >
                {ops.recent_activity.length === 0 ? (
                  <p className="py-6 text-center text-xs text-slate-500">
                    No administrative events recorded yet for this hospital.
                  </p>
                ) : (
                  <div className="divide-y divide-slate-100">
                    {ops.recent_activity.slice(0, 6).map((ev) => (
                      <div key={ev.audit_event_id} className="py-2 text-xs">
                        <div className="flex items-center justify-between gap-2">
                          <span className="font-semibold text-teal-800">{ev.event_type}</span>
                          <span className="text-[10px] tabular-nums text-slate-400">
                            {formatDateTime(ev.occurred_at)}
                          </span>
                        </div>
                        <p className="mt-0.5 line-clamp-1 text-slate-600">{ev.event_summary}</p>
                      </div>
                    ))}
                  </div>
                )}
                <div className="mt-3 border-t border-slate-100 pt-2.5 text-right">
                  <Link
                    to="/hospital/audit-logs"
                    className="text-xs font-semibold text-teal-700 hover:text-teal-900"
                  >
                    Inspect hospital audit trail →
                  </Link>
                </div>
              </DashboardCard>
            </div>
          )}
        </>
      )}

      {!data && (
        <div className="grid gap-6 md:grid-cols-2">
          {readiness}
          {connectivity}
        </div>
      )}
    </div>
  );
}
