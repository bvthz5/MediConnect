import { StatePanel, StatusBadge, SurfaceCard } from "@mediconnect/ui";

export interface PlannedAdminModuleProps {
  title: string;
  phase: string;
  summary: string;
  plannedCapabilities?: string[];
}

export function PlannedAdminModulePage({
  title,
  phase,
  summary,
  plannedCapabilities = [],
}: PlannedAdminModuleProps) {
  return (
    <div className="space-y-6">
      <SurfaceCard
        title={title}
        description={summary}
        action={<StatusBadge tone="info">{phase}</StatusBadge>}
      >
        <div className="space-y-4">
          {plannedCapabilities.length > 0 && (
            <div className="rounded-lg border border-slate-200 bg-slate-50 p-4">
              <p className="text-xs font-semibold uppercase tracking-wide text-slate-500">
                Planned Capabilities
              </p>
              <ul className="mt-2 list-disc space-y-1 pl-5 text-sm text-slate-700">
                {plannedCapabilities.map((item) => (
                  <li key={item}>{item}</li>
                ))}
              </ul>
            </div>
          )}

          <StatePanel
            variant="empty"
            title={`Module Scheduled for ${phase}`}
            description="Navigation and authorization boundaries are active. Backend CRUD and live SQL Server integration will be enabled in the scheduled stage without placeholder mutations."
          />
        </div>
      </SurfaceCard>
    </div>
  );
}
