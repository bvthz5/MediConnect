import { useIsAuthenticated, useMsal } from "@azure/msal-react";
import { useQuery } from "@tanstack/react-query";
import { StatePanel, StatusBadge, SurfaceCard } from "@mediconnect/ui";
import { doctorApiClient } from "../../lib/api";

export function DoctorOverviewPage() {
  const isAuthenticated = useIsAuthenticated();
  const { instance, accounts } = useMsal();
  const activeAccount = instance.getActiveAccount() ?? accounts[0] ?? null;

  const healthQuery = useQuery({
    queryKey: ["api-health"],
    queryFn: () => doctorApiClient.getApiHealth(),
    retry: false,
  });

  const principalQuery = useQuery({
    queryKey: [
      "doctor-identity-me",
      activeAccount?.homeAccountId ?? activeAccount?.username ?? "none",
    ],
    queryFn: () => doctorApiClient.getCurrentPrincipal(),
    enabled: isAuthenticated,
    retry: false,
  });

  return (
    <div className="space-y-6">
      <SurfaceCard
        title="Doctor Portal — Microsoft Entra ID (Workforce + MFA)"
        description="Independent clinical React + TypeScript + Vite portal using MSAL Authorization Code + PKCE and delegated Workforce API access tokens."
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
        title="Backend Identity & MFA Verification (/api/v1/identity/me)"
        description="Verifies the Workforce API access token, Doctor role, and server-side MFA (`amr`) assurance."
      >
        {!isAuthenticated && (
          <StatePanel
            variant="empty"
            title="Sign in to verify your Workforce Doctor token"
            description="Sign in with your hospital Entra ID account. FastAPI independently requires verified MFA (`amr` containing `mfa`) and an active Doctor role."
          />
        )}
        {isAuthenticated && principalQuery.isPending && (
          <StatePanel
            variant="loading"
            title="Verifying Workforce API token..."
            description="Calling GET /api/v1/identity/me with the Workforce API bearer token."
          />
        )}
        {isAuthenticated && principalQuery.isError && (
          <StatePanel
            variant="error"
            title="Workforce Verification Rejected"
            description={principalQuery.error.message}
          />
        )}
        {isAuthenticated && principalQuery.isSuccess && (
          <StatePanel
            variant="success"
            title={`Verified via ${principalQuery.data.identity_provider} (MFA: ${principalQuery.data.mfa_verified ? "Verified" : "Unverified"})`}
            description={`Roles: ${principalQuery.data.roles.join(", ") || "None"} · Subject: ${principalQuery.data.subject_id}`}
          />
        )}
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
