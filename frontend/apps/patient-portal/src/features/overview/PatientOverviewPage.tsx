import { useQuery } from "@tanstack/react-query";
import { StatePanel, StatusBadge, SurfaceCard } from "@mediconnect/ui";
import { patientApiClient } from "../../lib/api";

export function PatientOverviewPage() {
  const healthQuery = useQuery({
    queryKey: ["api-health"],
    queryFn: () => patientApiClient.getApiHealth(),
    retry: false,
  });

  return (
    <div className="space-y-6">
      <SurfaceCard
        title="Patient Portal — Phase 1 Foundation"
        description="Independent React + TypeScript + Vite entry point sharing @mediconnect/* packages. Clinical features and patient data are intentionally deferred to Phases 3–9."
        action={<StatusBadge tone="neutral">No Demo PHI Loaded</StatusBadge>}
      >
        <dl className="grid gap-4 text-sm sm:grid-cols-3">
          <div className="rounded-lg bg-slate-50 p-3">
            <dt className="text-xs font-medium text-slate-500">Identity Provider</dt>
            <dd className="mt-1 font-medium text-slate-900">Microsoft Entra External ID</dd>
          </div>
          <div className="rounded-lg bg-slate-50 p-3">
            <dt className="text-xs font-medium text-slate-500">API Boundary</dt>
            <dd className="mt-1 font-medium text-slate-900">/api/v1/ (FastAPI Modular Monolith)</dd>
          </div>
          <div className="rounded-lg bg-slate-50 p-3">
            <dt className="text-xs font-medium text-slate-500">Planned Capabilities</dt>
            <dd className="mt-1 font-medium text-slate-900">
              Doctor discovery, atomic booking, prescriptions, telehealth
            </dd>
          </div>
        </dl>
      </SurfaceCard>

      <SurfaceCard
        title="Backend API Connectivity"
        description="Live verification against FastAPI /api/v1/health via @mediconnect/api-client and TanStack Query."
      >
        {healthQuery.isPending && (
          <StatePanel
            variant="loading"
            title="Checking MediConnect API..."
            description="Contacting /api/v1/health to verify local or staging API availability."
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
