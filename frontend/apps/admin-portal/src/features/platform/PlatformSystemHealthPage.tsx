import type { HealthState } from "@mediconnect/shared-types";
import { useQuery } from "@tanstack/react-query";
import { AdminIcon } from "../../components/AdminIcon";
import {
  CardGridSkeleton,
  ErrorState,
  formatDateTime,
  PageHeader,
  SemanticBadge,
  TableSkeleton,
} from "./components/PlatformPrimitives";
import { extractPlatformError, fetchPlatformSystemHealth, platformKeys } from "./platformApi";

function HealthStateBadge({ state }: { state: HealthState | string }) {
  const normalized = state.toLowerCase();
  if (normalized === "healthy" || normalized === "ok" || normalized === "connected" || normalized === "configured") {
    return <SemanticBadge tone="success">Healthy</SemanticBadge>;
  }
  if (normalized === "degraded") {
    return <SemanticBadge tone="warning">Degraded</SemanticBadge>;
  }
  if (normalized === "unavailable") {
    return <SemanticBadge tone="danger">Unavailable</SemanticBadge>;
  }
  return (
    <SemanticBadge tone="neutral" showDot={true}>
      Not Configured
    </SemanticBadge>
  );
}

function VerificationPill({ ok, label }: { ok: boolean; label: string }) {
  return (
    <span
      className={`inline-flex items-center gap-1.5 rounded-md border px-2 py-1 text-[11px] font-medium ${
        ok
          ? "border-emerald-200 bg-emerald-50 text-emerald-800"
          : "border-amber-200 bg-amber-50 text-amber-800"
      }`}
    >
      <AdminIcon name={ok ? "checkCircle" : "alertTriangle"} className="h-3.5 w-3.5" />
      {label}
    </span>
  );
}

export function PlatformSystemHealthPage() {
  const query = useQuery({
    queryKey: platformKeys.systemHealth,
    queryFn: fetchPlatformSystemHealth,
  });

  if (query.isLoading) {
    return (
      <div className="space-y-6">
        <PageHeader
          eyebrow="Platform Operations"
          title="System Health"
          description="Live API availability, SQL Server connectivity, Alembic migration verification, authentication posture, and safe environment telemetry."
        />
        <CardGridSkeleton count={6} />
        <TableSkeleton rows={5} cols={3} />
      </div>
    );
  }

  if (query.isError) {
    return (
      <div className="space-y-6">
        <PageHeader
          eyebrow="Platform Operations"
          title="System Health"
          description="Live API availability, SQL Server connectivity, Alembic migration verification, authentication posture, and safe environment telemetry."
        />
        <ErrorState
          title="Unable to run system health diagnostics"
          description={extractPlatformError(query.error, "Failed to retrieve health telemetry.")}
          onRetry={() => void query.refetch()}
        />
      </div>
    );
  }

  const h = query.data;
  if (!h) return null;

  const overall: HealthState =
    h.overall_status ??
    (h.api_status === "ok" && h.database_status === "connected" ? "healthy" : "degraded");

  const schema = h.schema_verification;
  const auth = h.auth_provider;
  const envInfo = h.safe_environment;
  const services = h.services ?? [];

  return (
    <div className="space-y-6">
      <PageHeader
        eyebrow="Platform Operations"
        title="System Health"
        description="Real-time operational diagnostics, database migration & schema verification, identity provider posture, and integration readiness."
        actions={
          <button
            type="button"
            disabled={query.isFetching}
            onClick={() => void query.refetch()}
            className="inline-flex items-center gap-1.5 rounded-md bg-indigo-700 px-3.5 py-1.5 text-xs font-semibold text-white shadow-xs hover:bg-indigo-800 disabled:opacity-50"
          >
            <AdminIcon name="refresh" className="h-3.5 w-3.5" />
            {query.isFetching ? "Checking..." : "Run Health Check"}
          </button>
        }
      />

      {/* Overall Health Summary Banner */}
      <div className="flex flex-wrap items-center justify-between gap-4 rounded-lg border border-slate-200/90 bg-white p-5 shadow-[0_1px_2px_rgba(15,23,42,0.04)]">
        <div className="flex items-center gap-3.5">
          <span
            className={`inline-flex h-10 w-10 items-center justify-center rounded-lg ${
              overall === "healthy"
                ? "bg-emerald-50 text-emerald-700"
                : overall === "degraded"
                  ? "bg-amber-50 text-amber-700"
                  : "bg-rose-50 text-rose-700"
            }`}
          >
            <AdminIcon
              name={overall === "healthy" ? "checkCircle" : "alertTriangle"}
              className="h-5 w-5"
            />
          </span>
          <div>
            <div className="flex flex-wrap items-center gap-2">
              <h3 className="text-base font-semibold text-slate-900">
                {overall === "healthy"
                  ? "All Core Platform Systems Healthy"
                  : overall === "degraded"
                    ? "Platform Operating in Degraded State"
                    : "Core Service Unavailable"}
              </h3>
              <HealthStateBadge state={overall} />
            </div>
            <p className="mt-0.5 text-xs text-slate-500">
              Last health check:{" "}
              <span className="font-medium tabular-nums text-slate-700">
                {formatDateTime(h.checked_at_utc)}
              </span>
            </p>
          </div>
        </div>
        <div className="text-right text-xs text-slate-500">
          <p>
            Version <span className="font-mono font-semibold text-slate-800">v{h.app_version}</span>
          </p>
          <p className="mt-0.5">
            Environment:{" "}
            <span className="font-semibold uppercase text-slate-800">{h.environment}</span>
          </p>
        </div>
      </div>

      {/* 6 Core Diagnostic Cards */}
      <div className="grid grid-cols-1 gap-4 md:grid-cols-2 xl:grid-cols-3">
        {/* API Availability */}
        <section className="rounded-lg border border-slate-200/90 bg-white p-5 shadow-[0_1px_2px_rgba(15,23,42,0.04)]">
          <div className="flex items-center justify-between gap-2">
            <p className="text-xs font-semibold uppercase tracking-wider text-slate-500">
              API Availability
            </p>
            <HealthStateBadge state={h.api_status === "ok" ? "healthy" : "degraded"} />
          </div>
          <p className="mt-2 text-lg font-semibold text-slate-900">
            {h.api_status === "ok" ? "Operational" : "Degraded"}
          </p>
          <p className="mt-1 text-xs text-slate-600">
            MediConnect FastAPI v{h.app_version}
            {envInfo ? ` · ${envInfo.registered_modules_count} modular monolith domains` : ""}
          </p>
        </section>

        {/* Database Connectivity */}
        <section className="rounded-lg border border-slate-200/90 bg-white p-5 shadow-[0_1px_2px_rgba(15,23,42,0.04)]">
          <div className="flex items-center justify-between gap-2">
            <p className="text-xs font-semibold uppercase tracking-wider text-slate-500">
              Database Connectivity
            </p>
            <HealthStateBadge
              state={h.database_status === "connected" ? "healthy" : "unavailable"}
            />
          </div>
          <p className="mt-2 text-lg font-semibold tabular-nums text-slate-900">
            {h.database_status === "connected"
              ? h.database_latency_ms !== null
                ? `${h.database_latency_ms} ms`
                : "Connected"
              : "Unavailable"}
          </p>
          <p className="mt-1 text-xs text-slate-600">
            SELECT 1 probe · DB Auth: {envInfo?.db_auth_mode ?? "configured"} · RLS:{" "}
            {h.db_rls_enabled ? "Enabled" : "Disabled"}
          </p>
        </section>

        {/* Database Migration Revision */}
        <section className="rounded-lg border border-slate-200/90 bg-white p-5 shadow-[0_1px_2px_rgba(15,23,42,0.04)]">
          <div className="flex items-center justify-between gap-2">
            <p className="text-xs font-semibold uppercase tracking-wider text-slate-500">
              Migration Revision
            </p>
            <HealthStateBadge state={h.migration_status ?? "not_configured"} />
          </div>
          <p className="mt-2 font-mono text-sm font-semibold text-slate-900">
            {h.alembic_revision ?? "No alembic_version table"}
          </p>
          <p className="mt-1 text-xs text-slate-600">
            Expected HEAD:{" "}
            <span className="font-mono text-slate-800">{h.alembic_head ?? "Unknown"}</span>
          </p>
        </section>

        {/* Schema Verification */}
        <section className="rounded-lg border border-slate-200/90 bg-white p-5 shadow-[0_1px_2px_rgba(15,23,42,0.04)]">
          <div className="flex items-center justify-between gap-2">
            <p className="text-xs font-semibold uppercase tracking-wider text-slate-500">
              Schema Verification
            </p>
            <HealthStateBadge state={schema?.status ?? "not_configured"} />
          </div>
          {schema ? (
            <>
              <div className="mt-3 flex flex-wrap gap-1.5">
                <VerificationPill ok={schema.schemas_verified} label="Schemas" />
                <VerificationPill ok={schema.tables_verified} label="Tables" />
                <VerificationPill ok={schema.procedures_verified} label="Audit Proc" />
                <VerificationPill ok={schema.roles_verified} label="Roles" />
              </div>
              {schema.detail && (
                <p className="mt-2 text-xs text-slate-600">{schema.detail}</p>
              )}
            </>
          ) : (
            <p className="mt-2 text-xs text-slate-500">Schema telemetry not reported.</p>
          )}
        </section>

        {/* Authentication & MFA */}
        <section className="rounded-lg border border-slate-200/90 bg-white p-5 shadow-[0_1px_2px_rgba(15,23,42,0.04)]">
          <div className="flex items-center justify-between gap-2">
            <p className="text-xs font-semibold uppercase tracking-wider text-slate-500">
              Authentication &amp; MFA
            </p>
            <HealthStateBadge state={auth?.status ?? "healthy"} />
          </div>
          <p className="mt-2 text-base font-semibold text-slate-900">
            Mode: {auth?.auth_mode ?? h.auth_mode}
          </p>
          <p className="mt-1 text-xs text-slate-600">
            Workforce MFA:{" "}
            <strong>{auth?.mfa_required_for_workforce !== false ? "Enforced" : "Optional"}</strong>{" "}
            · Self-assign SuperAdmin: <strong>Blocked</strong>
          </p>
          {auth?.detail && <p className="mt-1.5 text-[11px] text-slate-500">{auth.detail}</p>}
        </section>

        {/* Email Delivery */}
        <section className="rounded-lg border border-slate-200/90 bg-white p-5 shadow-[0_1px_2px_rgba(15,23,42,0.04)]">
          <div className="flex items-center justify-between gap-2">
            <p className="text-xs font-semibold uppercase tracking-wider text-slate-500">
              Email Delivery
            </p>
            <HealthStateBadge
              state={h.email_delivery_status === "configured" ? "healthy" : "not_configured"}
            />
          </div>
          <p className="mt-2 text-base font-semibold text-slate-900">
            {h.email_delivery_status === "configured" ? "Configured" : "Not Configured"}
          </p>
          <p className="mt-1 text-xs text-slate-600">
            {h.email_delivery_status === "configured"
              ? "Azure Communication Services endpoint is active."
              : "Invitations are persisted in SQL; manual Entra sign-in link handoff is active."}
          </p>
        </section>
      </div>

      {/* Services, Background Workers & Integrations Readiness Table */}
      {services.length > 0 && (
        <section className="overflow-hidden rounded-lg border border-slate-200/90 bg-white shadow-[0_1px_2px_rgba(15,23,42,0.04)]">
          <div className="border-b border-slate-200 bg-slate-50/70 px-5 py-3.5">
            <h3 className="text-sm font-semibold text-slate-900">
              Core Services, Background Workers &amp; Cloud Integrations
            </h3>
            <p className="mt-0.5 text-xs text-slate-500">
              Honest runtime status strictly reflecting real configured services. No connection
              strings, secrets, or tokens are displayed.
            </p>
          </div>
          <div className="overflow-x-auto">
            <table className="min-w-full divide-y divide-slate-200 text-left text-xs">
              <thead className="bg-slate-50 text-[11px] font-semibold uppercase tracking-wider text-slate-500">
                <tr>
                  <th className="px-4 py-3">Component</th>
                  <th className="px-4 py-3">Category</th>
                  <th className="px-4 py-3">Status</th>
                  <th className="px-4 py-3">Diagnostic Summary</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {services.map((svc) => (
                  <tr key={svc.name} className="hover:bg-slate-50/70">
                    <td className="whitespace-nowrap px-4 py-3 font-semibold text-slate-900">
                      {svc.name}
                    </td>
                    <td className="whitespace-nowrap px-4 py-3 capitalize text-slate-500">
                      {svc.category}
                    </td>
                    <td className="whitespace-nowrap px-4 py-3">
                      <HealthStateBadge state={svc.status} />
                    </td>
                    <td className="px-4 py-3 text-slate-600">{svc.detail}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      )}

      {/* Safe Operational Configuration Summary (replaces generic Platform Settings) */}
      {envInfo && (
        <section className="rounded-lg border border-slate-200/90 bg-white p-5 shadow-[0_1px_2px_rgba(15,23,42,0.04)]">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <h3 className="text-sm font-semibold text-slate-900">
                Safe Operational Environment Summary
              </h3>
              <p className="mt-0.5 text-xs text-slate-500">
                Read-only runtime configuration posture. Secrets, credentials, and raw endpoints are
                redacted by backend policy.
              </p>
            </div>
            <SemanticBadge tone="info" showDot={false}>
              Read-Only Posture
            </SemanticBadge>
          </div>

          <dl className="mt-4 grid grid-cols-1 gap-3 text-xs sm:grid-cols-2 lg:grid-cols-3">
            <div className="rounded-md border border-slate-100 bg-slate-50/70 p-3">
              <dt className="text-[11px] uppercase tracking-wider text-slate-500">Application</dt>
              <dd className="mt-1 font-semibold text-slate-900">
                {envInfo.app_name} v{envInfo.app_version}
              </dd>
            </div>
            <div className="rounded-md border border-slate-100 bg-slate-50/70 p-3">
              <dt className="text-[11px] uppercase tracking-wider text-slate-500">Environment</dt>
              <dd className="mt-1 font-semibold uppercase text-slate-900">{envInfo.environment}</dd>
            </div>
            <div className="rounded-md border border-slate-100 bg-slate-50/70 p-3">
              <dt className="text-[11px] uppercase tracking-wider text-slate-500">
                Database Auth &amp; RLS
              </dt>
              <dd className="mt-1 font-semibold text-slate-900">
                {envInfo.db_auth_mode} · RLS {envInfo.db_rls_enabled ? "Enabled" : "Disabled"}
              </dd>
            </div>
            <div className="rounded-md border border-slate-100 bg-slate-50/70 p-3">
              <dt className="text-[11px] uppercase tracking-wider text-slate-500">
                Default Hospital Timezone
              </dt>
              <dd className="mt-1 font-mono font-semibold text-slate-900">
                {envInfo.default_hospital_timezone}
              </dd>
            </div>
            <div className="rounded-md border border-slate-100 bg-slate-50/70 p-3 sm:col-span-2">
              <dt className="text-[11px] uppercase tracking-wider text-slate-500">
                Registered Backend Modules ({envInfo.registered_modules_count})
              </dt>
              <dd className="mt-1.5 flex flex-wrap gap-1.5">
                {envInfo.registered_modules.map((mod) => (
                  <span
                    key={mod}
                    className="rounded border border-slate-200 bg-white px-2 py-0.5 font-mono text-[11px] text-slate-700"
                  >
                    {mod}
                  </span>
                ))}
              </dd>
            </div>
          </dl>
        </section>
      )}
    </div>
  );
}
