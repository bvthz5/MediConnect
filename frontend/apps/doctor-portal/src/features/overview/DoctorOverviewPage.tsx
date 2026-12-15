import { useQuery } from "@tanstack/react-query";
import { StatePanel, StatusBadge, SurfaceCard } from "@mediconnect/ui";
import { doctorApiClient } from "../../lib/api";

export function DoctorOverviewPage() {
  const healthQuery = useQuery({
    queryKey: ["api-health"],
    queryFn: () => doctorApiClient.getApiHealth(),
    retry: false,
  });

  return (
    <div className="space-y-6">
      <SurfaceCard
        title="Doctor Portal — Phase 1 Foundation"
        description="Independent clinical React + TypeScript + Vite entry point. Daily schedules, entitled patient history, versioned clinical notes, and e-prescriptions are built in Phases 5, 8, and 9."
        action={<StatusBadge tone="warning">MFA Enforced at API</StatusBadge>}
      >
        <dl className="grid gap-4 text-sm sm:grid-cols-3">
          <div className="rounded-lg bg-slate-50 p-3">
            <dt className="text-xs font-medium text-slate-500">Identity Provider</dt>
            <dd className="mt-1 font-medium text-slate-900">Microsoft Entra ID (Staff + MFA)</dd>
          </div>
          <div className="rounded-lg bg-slate-50 p-3">
            <dt className="text-xs font-medium text-slate-500">Clinical Access Control</dt>
            <dd className="mt-1 font-medium text-slate-900">
              Care-relationship entitlement + full PatientRecordAccessLog audit
            </dd>
          </div>
          <div className="rounded-lg bg-slate-50 p-3">
            <dt className="text-xs font-medium text-slate-500">Clinical Modules</dt>
            <dd className="mt-1 font-medium text-slate-900">
              Calendar, Consultations, Versioned Notes, E-Prescriptions, Telehealth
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
