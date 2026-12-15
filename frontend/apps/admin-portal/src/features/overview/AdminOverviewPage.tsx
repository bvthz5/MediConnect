import { useQuery } from "@tanstack/react-query";
import { StatePanel, StatusBadge, SurfaceCard } from "@mediconnect/ui";
import { adminApiClient } from "../../lib/api";

export function AdminOverviewPage() {
  const healthQuery = useQuery({
    queryKey: ["api-health"],
    queryFn: () => adminApiClient.getApiHealth(),
    retry: false,
  });

  return (
    <div className="space-y-6">
      <SurfaceCard
        title="Hospital Administrator Portal — Phase 1 Foundation"
        description="Independent operational administration React + TypeScript + Vite app. Master data management (departments, specializations, doctors, working hours, holidays, settings) is implemented in Phase 4."
        action={<StatusBadge tone="neutral">Separation of Duties Enforced</StatusBadge>}
      >
        <dl className="grid gap-4 text-sm sm:grid-cols-3">
          <div className="rounded-lg bg-slate-50 p-3">
            <dt className="text-xs font-medium text-slate-500">Identity Provider</dt>
            <dd className="mt-1 font-medium text-slate-900">Microsoft Entra ID (Workforce)</dd>
          </div>
          <div className="rounded-lg bg-slate-50 p-3">
            <dt className="text-xs font-medium text-slate-500">Build Dependency Order</dt>
            <dd className="mt-1 font-medium text-slate-900">
              Departments → Specializations → Doctors → Schedules
            </dd>
          </div>
          <div className="rounded-lg bg-slate-50 p-3">
            <dt className="text-xs font-medium text-slate-500">Clinical Boundary</dt>
            <dd className="mt-1 font-medium text-slate-900">
              Administrators cannot edit clinical notes or prescriptions
            </dd>
          </div>
        </dl>
      </SurfaceCard>

      <SurfaceCard
        title="Backend API Connectivity"
        description="Live verification against FastAPI /api/v1/health via @mediconnect/api-client."
      >
        {healthQuery.isPending && (
          <StatePanel
            variant="loading"
            title="Checking MediConnect API..."
            description="Contacting /api/v1/health."
          />
        )}
        {healthQuery.isError && (
          <StatePanel
            variant="error"
            title="API Currently Unreachable"
            description={healthQuery.error.message}
          />
        )}
        {healthQuery.isSuccess && (
          <StatePanel
            variant="success"
            title={`${healthQuery.data.service} v${healthQuery.data.version} Connected`}
            description={`Environment: ${healthQuery.data.environment} · Registered backend modules: ${healthQuery.data.registered_modules.length}`}
          />
        )}
      </SurfaceCard>
    </div>
  );
}
