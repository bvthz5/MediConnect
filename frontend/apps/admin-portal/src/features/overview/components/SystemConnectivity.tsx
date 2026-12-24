import { StatusBadge } from "@mediconnect/ui";
import type { ReactNode } from "react";
import { DashboardCard } from "./DashboardCard";
import type { LoadState } from "./DashboardHero";

export interface BackendHealthView {
  state: LoadState;
  service: string | null;
  version: string | null;
  environment: string | null;
  errorMessage: string | null;
}

export interface SystemConnectivityProps {
  displayName: string | null;
  identityProvider: string | null;
  authMethod?: string | null;
  roles: readonly string[];
  mfaVerified: boolean;
  health: BackendHealthView;
  delayMs?: number;
}

function Row({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div className="flex items-center justify-between gap-4 py-3 first:pt-0 last:pb-0">
      <dt className="shrink-0 text-xs font-medium text-[#64748B]">{label}</dt>
      <dd className="min-w-0 text-right text-[13px] font-semibold text-[#14213D]">{children}</dd>
    </div>
  );
}

function providerLabel(provider: string | null, authMethod?: string | null): string {
  if (authMethod === "local_password") {
    return "MediConnect Password";
  }
  if (authMethod === "google_oauth") {
    return "Google";
  }
  if (provider === null || provider === "EntraID") {
    return "Microsoft Entra ID (Workforce)";
  }
  return provider;
}

/** Shows only real session/health values — never tokens, subject IDs, or raw claims. */
export function SystemConnectivity({
  displayName,
  identityProvider,
  authMethod,
  roles,
  mfaVerified,
  health,
  delayMs,
}: SystemConnectivityProps) {
  return (
    <DashboardCard
      title="Live Session & Backend Connectivity"
      description="Verified against /api/v1/identity/me and /api/v1/health."
      delayMs={delayMs}
      action={
        <StatusBadge tone={health.state === "error" ? "danger" : "success"}>
          {health.state === "loading" ? "Checking" : health.state === "error" ? "Offline" : "Online"}
        </StatusBadge>
      }
    >
      <dl className="divide-y divide-[#EEF2F7]">
        <Row label="Signed in as">
          <span className="block truncate">{displayName ?? "Hospital Admin"}</span>
        </Row>
        <Row label="Identity provider">{providerLabel(identityProvider, authMethod)}</Row>
        <Row label="Verified role">{roles.length > 0 ? roles.join(", ") : "None"}</Row>
        <Row label="Multi-factor auth">
          {mfaVerified ? (
            <StatusBadge tone="success">Verified by server</StatusBadge>
          ) : authMethod === "local_password" || authMethod === "google_oauth" ? (
            <StatusBadge tone="neutral">Session verified</StatusBadge>
          ) : (
            <StatusBadge tone="danger">Not verified</StatusBadge>
          )}
        </Row>
        <Row label="Backend API">
          {health.state === "loading" && <span className="text-[#64748B]">Checking MediConnect API…</span>}
          {health.state === "error" && (
            <span className="text-rose-700">{health.errorMessage ?? "API currently unreachable"}</span>
          )}
          {health.state === "ready" && (
            <span>
              {health.service ?? "MediConnect API"}
              {health.version ? ` v${health.version}` : ""} · Connected
            </span>
          )}
        </Row>
        <Row label="Environment">{health.environment ?? "—"}</Row>
      </dl>
    </DashboardCard>
  );
}
