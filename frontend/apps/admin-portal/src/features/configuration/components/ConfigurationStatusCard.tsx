import type { HospitalConfigurationResponse } from "@mediconnect/shared-types";
import { StatusBadge, type BadgeTone } from "@mediconnect/ui";
import { AdminIcon } from "../../../components/AdminIcon";

export interface ConfigurationStatusCardProps {
  config: HospitalConfigurationResponse;
  hasUnsavedChanges: boolean;
  isBusy: boolean;
  statusError: string | null;
  onRequestActivate: () => void;
  onRequestDeactivate: () => void;
}

function deriveStatusPresentation(
  config: HospitalConfigurationResponse,
  hasUnsavedChanges: boolean,
): { label: string; tone: BadgeTone; summary: string } {
  if (!config.is_configured || !config.is_complete) {
    return {
      label: "Incomplete",
      tone: "warning",
      summary: "All mandatory hospital profile, contact, and address fields must be saved before activation.",
    };
  }
  if (hasUnsavedChanges) {
    return {
      label: "Validation required",
      tone: "info",
      summary: "You have unsaved edits. Validate and save your changes before activating.",
    };
  }
  if (config.is_active) {
    return {
      label: "Active",
      tone: "success",
      summary: "Hospital configuration is validated and active in SQL Server.",
    };
  }
  return {
    label: "Inactive",
    tone: "neutral",
    summary: "Configuration is complete and saved, but currently deactivated.",
  };
}

export function ConfigurationStatusCard({
  config,
  hasUnsavedChanges,
  isBusy,
  statusError,
  onRequestActivate,
  onRequestDeactivate,
}: ConfigurationStatusCardProps) {
  const presentation = deriveStatusPresentation(config, hasUnsavedChanges);
  const canActivate = config.is_configured && config.is_complete && !config.is_active && !isBusy;
  const canDeactivate = config.is_configured && config.is_active && !isBusy;

  return (
    <aside
      aria-labelledby="configuration-status-heading"
      className="rounded-2xl border border-[#E5EAF1] bg-white p-5 shadow-[0_1px_2px_rgba(20,33,61,0.04)] sm:p-6"
    >
      <div className="flex items-start justify-between gap-3">
        <div>
          <h3 id="configuration-status-heading" className="text-[15px] font-semibold text-[#14213D]">
            Configuration Status
          </h3>
          <p className="mt-0.5 text-xs text-[#64748B]">
            Derived directly from dbo.HospitalConfiguration.
          </p>
        </div>
        <StatusBadge tone={presentation.tone}>{presentation.label}</StatusBadge>
      </div>

      <p className="mt-4 text-xs leading-relaxed text-[#64748B]">{presentation.summary}</p>

      <dl className="mt-5 divide-y divide-[#EEF2F7] rounded-xl border border-[#E5EAF1] bg-slate-50/60 px-4 text-xs">
        <div className="flex items-center justify-between gap-3 py-3">
          <dt className="font-medium text-[#64748B]">Completeness</dt>
          <dd className="font-semibold text-[#14213D]">
            {config.is_complete ? "Complete" : "Incomplete"}
          </dd>
        </div>
        <div className="flex items-center justify-between gap-3 py-3">
          <dt className="font-medium text-[#64748B]">Last Updated</dt>
          <dd className="font-semibold text-[#14213D]">
            {config.last_updated_at
              ? new Date(config.last_updated_at).toLocaleString()
              : "Not yet configured"}
          </dd>
        </div>
      </dl>

      {!config.is_complete && config.missing_required_fields.length > 0 && (
        <div className="mt-4 rounded-xl border border-amber-200 bg-amber-50/70 p-3.5 text-xs text-amber-900">
          <p className="font-semibold">Missing Required Fields ({config.missing_required_fields.length})</p>
          <ul className="mt-1.5 list-disc space-y-0.5 pl-4 text-[11px]">
            {config.missing_required_fields.map((field) => (
              <li key={field}>{field}</li>
            ))}
          </ul>
        </div>
      )}

      {statusError && (
        <div
          role="alert"
          className="mt-4 rounded-xl border border-rose-200 bg-rose-50 px-3.5 py-2.5 text-xs text-rose-800"
        >
          {statusError}
        </div>
      )}

      <div className="mt-5 space-y-2.5">
        {!config.is_active ? (
          <button
            type="button"
            disabled={!canActivate}
            onClick={onRequestActivate}
            className="flex w-full cursor-pointer items-center justify-center gap-2 rounded-xl bg-teal-600 px-4 py-2.5 text-xs font-semibold text-white transition hover:bg-teal-700 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-teal-500 focus-visible:ring-offset-2 disabled:cursor-not-allowed disabled:opacity-50"
          >
            <AdminIcon name="shieldCheck" className="h-4 w-4" />
            Activate Configuration
          </button>
        ) : (
          <button
            type="button"
            disabled={!canDeactivate}
            onClick={onRequestDeactivate}
            className="flex w-full cursor-pointer items-center justify-center gap-2 rounded-xl border border-rose-300 bg-white px-4 py-2.5 text-xs font-semibold text-rose-700 transition hover:bg-rose-50 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-rose-500 focus-visible:ring-offset-2 disabled:cursor-not-allowed disabled:opacity-50"
          >
            <AdminIcon name="lock" className="h-4 w-4" />
            Deactivate Configuration
          </button>
        )}
      </div>
    </aside>
  );
}
