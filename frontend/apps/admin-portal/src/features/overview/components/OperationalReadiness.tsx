import { StatusBadge, type BadgeTone } from "@mediconnect/ui";
import { AdminIcon, type AdminIconName } from "../../../components/AdminIcon";
import { DashboardCard } from "./DashboardCard";

export interface OperationalReadinessProps {
  /** Server-verified MFA from the identity endpoint. */
  mfaVerified: boolean;
  authMethod?: string | null;
  /** `operational_overview.waiting_list_entries`, or null while data is unavailable. */
  waitingListEntries: number | null;
  delayMs?: number;
}

interface ReadinessRow {
  title: string;
  detail: string;
  icon: AdminIconName;
  badge: string;
  tone: BadgeTone;
}

export function OperationalReadiness({
  mfaVerified,
  authMethod,
  waitingListEntries,
  delayMs,
}: OperationalReadinessProps) {
  const authReadinessRow: ReadinessRow =
    authMethod === "local_password"
      ? {
          title: "MediConnect Password Session",
          detail: "Authenticated with Argon2id local credentials and hospital-scoped JWT.",
          icon: "shieldCheck",
          badge: "Active",
          tone: "success",
        }
      : authMethod === "google_oauth"
        ? {
            title: "Google OAuth Identity Verified",
            detail: "Authenticated with verified Google OAuth 2.0 subject binding and hospital-scoped JWT.",
            icon: "shieldCheck",
            badge: "Active",
            tone: "success",
          }
        : {
            title: "Entra ID Workforce MFA Verified",
            detail: mfaVerified
              ? "Administrator session authenticated with server-side amr=mfa assurance."
              : "Server-side MFA assurance has not been confirmed for this session.",
            icon: "shieldCheck",
            badge: mfaVerified ? "Active" : "Unverified",
            tone: mfaVerified ? "success" : "danger",
          };

  const rows: ReadinessRow[] = [
    authReadinessRow,
    {
      title: "SDR-19 Clinical Boundary Enforced",
      detail:
        "This dashboard returns aggregate operational counts only; clinical notes, prescriptions, and audit logs are not part of it.",
      icon: "lock",
      badge: "Policy",
      tone: "neutral",
    },
    {
      title: "Waiting List Queue",
      detail:
        waitingListEntries === null
          ? "Waiting for live reporting summary."
          : `${waitingListEntries.toLocaleString()} ${
              waitingListEntries === 1 ? "patient is" : "patients are"
            } currently waiting for open slots.`,
      icon: "hourglass",
      badge: "Read-Only",
      tone: "info",
    },
  ];

  return (
    <DashboardCard
      title="Operational Readiness & Activity"
      description="Governance summary (non-clinical; restricted audit logs excluded)."
      delayMs={delayMs}
    >
      <ul className="divide-y divide-[#EEF2F7]">
        {rows.map((row) => (
          <li key={row.title} className="flex items-start gap-3 py-3.5 first:pt-0 last:pb-0">
            <span
              aria-hidden="true"
              className="mt-0.5 flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-slate-50 text-slate-500"
            >
              <AdminIcon name={row.icon} className="h-4 w-4" />
            </span>
            <div className="min-w-0 flex-1">
              <p className="text-[13px] font-semibold text-[#14213D]">{row.title}</p>
              <p className="mt-0.5 text-xs leading-relaxed text-[#64748B]">{row.detail}</p>
            </div>
            <StatusBadge tone={row.tone}>{row.badge}</StatusBadge>
          </li>
        ))}
      </ul>
    </DashboardCard>
  );
}
