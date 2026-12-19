import { ApiRequestError } from "@mediconnect/api-client";
import type { AdminDashboardResponse } from "@mediconnect/shared-types";
import { StatePanel, useTenantContext } from "@mediconnect/ui";
import { useQuery } from "@tanstack/react-query";
import type { AdminIconName } from "../../components/AdminIcon";
import { useAdminAuth } from "../../auth/AdminAuthContext";
import { adminApiClient } from "../../lib/api";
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

  const healthQuery = useQuery({
    queryKey: ["api-health"],
    queryFn: () => adminApiClient.getApiHealth(),
    retry: false,
  });

  const data = dashboardQuery.data;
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
      waitingListEntries={data ? data.operational_overview.waiting_list_entries : null}
      delayMs={300}
    />
  );
  const connectivity = (
    <SystemConnectivity
      displayName={displayName}
      identityProvider={principal?.identity_provider ?? null}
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
              className="rounded-lg bg-[#0B1428] px-4 py-2 text-xs font-semibold text-white transition-colors hover:bg-[#14233D] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-teal-500 focus-visible:ring-offset-2 active:scale-[0.99]"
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
