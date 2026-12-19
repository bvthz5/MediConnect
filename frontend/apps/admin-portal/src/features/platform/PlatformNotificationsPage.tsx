import { StatePanel } from "@mediconnect/ui";
import { useQuery } from "@tanstack/react-query";
import { Link } from "react-router-dom";
import { extractPlatformError, fetchPlatformNotifications, platformKeys } from "./platformApi";

export function PlatformNotificationsPage() {
  const query = useQuery({
    queryKey: platformKeys.notifications,
    queryFn: fetchPlatformNotifications,
  });

  if (query.isLoading) {
    return (
      <StatePanel
        variant="loading"
        title="Loading Platform Notifications"
        description="Checking pending onboarding items and recent governance alerts..."
      />
    );
  }

  if (query.isError) {
    return (
      <StatePanel
        variant="error"
        title="Unable to load notifications"
        description={extractPlatformError(query.error, "Failed to load platform alerts.")}
        action={
          <button
            type="button"
            onClick={() => void query.refetch()}
            className="rounded-lg bg-slate-900 px-3 py-1.5 text-xs font-medium text-white hover:bg-slate-800"
          >
            Retry
          </button>
        }
      />
    );
  }

  const items = query.data?.items ?? [];

  return (
    <div className="space-y-4">
      <div className="flex items-center justify-between">
        <p className="text-xs text-slate-600">
          Live operational alerts derived from pending hospitals, unlinked admin invitations, and
          security audit events.
        </p>
        <button
          type="button"
          onClick={() => void query.refetch()}
          className="rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50"
        >
          Refresh
        </button>
      </div>

      {items.length === 0 ? (
        <StatePanel
          variant="empty"
          title="No active platform alerts"
          description="All hospitals are processed and no recent security alerts were flagged."
        />
      ) : (
        <div className="space-y-3">
          {items.map((item) => {
            const badgeStyle =
              item.severity === "critical"
                ? "bg-rose-50 text-rose-700 border-rose-200"
                : item.severity === "warning"
                  ? "bg-amber-50 text-amber-800 border-amber-200"
                  : "bg-indigo-50 text-indigo-700 border-indigo-200";
            return (
              <div
                key={item.notification_id}
                className="flex flex-wrap items-center justify-between gap-4 rounded-xl border border-slate-200 bg-white p-4 shadow-sm"
              >
                <div className="space-y-1">
                  <div className="flex items-center gap-2">
                    <span
                      className={`rounded-full border px-2 py-0.5 text-[11px] font-semibold uppercase ${badgeStyle}`}
                    >
                      {item.severity}
                    </span>
                    <span className="text-xs font-medium uppercase text-slate-400">
                      {item.category}
                    </span>
                  </div>
                  <h3 className="text-sm font-semibold text-slate-900">{item.title}</h3>
                  <p className="text-xs text-slate-600">{item.description}</p>
                </div>
                <div className="flex items-center gap-3">
                  <span className="text-xs text-slate-400">
                    {new Date(item.occurred_at).toLocaleString()}
                  </span>
                  <Link
                    to={item.target_path}
                    className="rounded-lg border border-slate-200 px-3 py-1.5 text-xs font-medium text-indigo-700 hover:bg-indigo-50"
                  >
                    Inspect
                  </Link>
                </div>
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}
