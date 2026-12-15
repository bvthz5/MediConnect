import { StatePanel, SurfaceCard } from "@mediconnect/ui";

export interface PlannedFeaturePageProps {
  title: string;
  phase: string;
  summary: string;
}

export function PlannedFeaturePage({ title, phase, summary }: PlannedFeaturePageProps) {
  return (
    <SurfaceCard title={title} description={summary}>
      <StatePanel
        variant="empty"
        title={`Scheduled for ${phase}`}
        description="This route placeholder establishes navigation and layout boundaries in Phase 1 without simulating incomplete workflows or fabricated records."
      />
    </SurfaceCard>
  );
}
