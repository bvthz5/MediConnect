import { StatePanel, SurfaceCard } from "@mediconnect/ui";

export interface PlannedDoctorModuleProps {
  title: string;
  phase: string;
  summary: string;
}

export function PlannedDoctorModulePage({ title, phase, summary }: PlannedDoctorModuleProps) {
  return (
    <SurfaceCard title={title} description={summary}>
      <StatePanel
        variant="empty"
        title={`Scheduled for ${phase}`}
        description="This Phase 1 route shell establishes Doctor Portal boundaries without displaying fabricated patient or clinical data."
      />
    </SurfaceCard>
  );
}
