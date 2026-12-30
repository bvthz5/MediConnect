import { Link } from "react-router-dom";
import { AnimatedPage } from "../../components/Motion";
import { EmptyState, PageHeader } from "../../components/ui/Primitives";

export interface PlannedFeaturePageProps {
  title: string;
  phase?: string;
  summary: string;
}

export function PlannedFeaturePage({ title, summary }: PlannedFeaturePageProps) {
  return (
    <AnimatedPage className="space-y-6">
      <PageHeader title={title} description={summary} />
      <EmptyState
        title="Not yet available"
        description="This service will become available in your patient portal once participating hospitals connect it. You can continue managing your profile, preferences, and notifications in the meantime."
        action={
          <Link
            to="/dashboard"
            className="inline-flex min-h-[42px] items-center justify-center rounded-xl bg-[#087F75] px-5 py-2 text-sm font-semibold text-white hover:bg-[#066B63]"
          >
            Back to overview
          </Link>
        }
      />
    </AnimatedPage>
  );
}
