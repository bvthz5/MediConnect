import { StatePanel, SurfaceCard } from "@mediconnect/ui";

export interface PlannedAdminModuleProps {
  title: string;
  phase: string;
  summary: string;
}

export function PlannedAdminModulePage({ title, phase, summary }: PlannedAdminModuleProps) {
  return (
    <SurfaceCard title={title} description={summary}>
      <StatePanel
        variant="empty"
        title={`Scheduled for ${phase}`}
        description="This Phase 1 route placeholder establishes Hospital Admin navigation and layout boundaries without fake dashboards or synthetic metrics."
      />
    </SurfaceCard>
  );
}
