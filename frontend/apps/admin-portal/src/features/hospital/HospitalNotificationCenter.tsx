import { useTenantContext } from "@mediconnect/ui";
import { useQuery } from "@tanstack/react-query";
import { useEffect, useMemo, useRef, useState } from "react";
import { useNavigate } from "react-router-dom";
import { AdminIcon } from "../../components/AdminIcon";
import { formatDateTime, SemanticBadge } from "../platform/components/PlatformPrimitives";
import { fetchHospitalNotifications, hospitalKeys } from "./hospitalApi";

type FilterTab = "all" | "tasks" | "activity";

export function HospitalNotificationCenter() {
  const navigate = useNavigate();
  const { selectedHospitalId } = useTenantContext();
  const [open, setOpen] = useState(false);
  const [tab, setTab] = useState<FilterTab>("all");
  const containerRef = useRef<HTMLDivElement | null>(null);

  const query = useQuery({
    queryKey: hospitalKeys.notifications(selectedHospitalId),
    queryFn: fetchHospitalNotifications,
    enabled: selectedHospitalId !== null,
    staleTime: 30_000,
    retry: false,
  });

  useEffect(() => {
    if (!open) return;
    const handlePointerDown = (event: PointerEvent) => {
      if (containerRef.current && !containerRef.current.contains(event.target as Node)) {
        setOpen(false);
      }
    };
    const handleKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") setOpen(false);
    };
    document.addEventListener("pointerdown", handlePointerDown);
    window.addEventListener("keydown", handleKeyDown);
    return () => {
      document.removeEventListener("pointerdown", handlePointerDown);
      window.removeEventListener("keydown", handleKeyDown);
    };
  }, [open]);

  const items = useMemo(() => query.data?.items ?? [], [query.data?.items]);
  const taskItems = useMemo(() => items.filter((i) => i.category !== "audit"), [items]);
  const alertCount = taskItems.length;
  const hasWarning = taskItems.some((i) => i.severity === "warning" || i.severity === "critical");

  const visibleItems = useMemo(() => {
    if (tab === "tasks") return taskItems;
    if (tab === "activity") return items.filter((i) => i.category === "audit");
    return items;
  }, [items, taskItems, tab]);

  if (selectedHospitalId === null) {
    return null;
  }

  return (
    <div ref={containerRef} className="relative">
      <button
        type="button"
        aria-label={`Hospital notifications${alertCount > 0 ? ` (${alertCount} pending)` : ""}`}
        aria-expanded={open}
        aria-haspopup="dialog"
        onClick={() => setOpen((prev) => !prev)}
        className="relative inline-flex h-9 w-9 items-center justify-center rounded-lg border border-slate-200 bg-white text-slate-600 transition-colors hover:border-teal-300 hover:bg-teal-50/50 hover:text-teal-800 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-teal-500"
      >
        <AdminIcon name="bell" className="h-[18px] w-[18px]" />
        {alertCount > 0 && (
          <span
            className={`absolute -right-1 -top-1 flex h-4 min-w-[16px] items-center justify-center rounded-full px-1 text-[10px] font-semibold tabular-nums text-white ${
              hasWarning ? "bg-amber-600" : "bg-teal-600"
            }`}
          >
            {alertCount > 99 ? "99+" : alertCount}
          </span>
        )}
      </button>

      {open && (
        <div
          role="dialog"
          aria-label="Hospital Notification Centre"
          className="mc-menu-in absolute -right-12 top-11 z-50 w-[min(360px,calc(100vw-2rem))] overflow-hidden rounded-xl border border-slate-200 bg-white shadow-[0_20px_48px_-16px_rgba(6,39,46,0.28)] sm:right-0"
        >
          <div className="flex items-center justify-between border-b border-slate-200 bg-[#F4F8F8] px-4 py-3">
            <div>
              <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-900">
                Hospital Notifications
              </h3>
              <p className="mt-0.5 text-[11px] text-slate-500">
                Action items &amp; recent hospital activity
              </p>
            </div>
            <button
              type="button"
              onClick={() => void query.refetch()}
              aria-label="Refresh hospital notifications"
              className="rounded-md border border-slate-200 bg-white p-1.5 text-slate-500 transition-colors hover:bg-teal-50 hover:text-teal-800"
            >
              <AdminIcon name="refresh" className="h-3.5 w-3.5" />
            </button>
          </div>

          <div className="flex gap-1 border-b border-slate-100 px-3 py-2">
            {(
              [
                ["all", "All"],
                ["tasks", "Pending Tasks"],
                ["activity", "Activity"],
              ] as const
            ).map(([key, label]) => (
              <button
                key={key}
                type="button"
                onClick={() => setTab(key)}
                className={`rounded-md px-2.5 py-1 text-[11px] font-medium transition-colors ${
                  tab === key
                    ? "bg-[#06272E] text-white"
                    : "text-slate-600 hover:bg-slate-100"
                }`}
              >
                {label}
              </button>
            ))}
          </div>

          <div className="max-h-[360px] divide-y divide-slate-100 overflow-y-auto">
            {query.isLoading ? (
              <div className="space-y-3 p-4">
                {[0, 1, 2].map((i) => (
                  <div key={i} className="space-y-1.5">
                    <div className="h-3 w-2/3 animate-pulse rounded bg-slate-200" />
                    <div className="h-2.5 w-full animate-pulse rounded bg-slate-100" />
                  </div>
                ))}
              </div>
            ) : query.isError ? (
              <div className="p-4 text-xs text-rose-700">
                Unable to load hospital notifications.{" "}
                <button
                  type="button"
                  onClick={() => void query.refetch()}
                  className="font-semibold underline"
                >
                  Retry
                </button>
              </div>
            ) : visibleItems.length === 0 ? (
              <div className="px-4 py-8 text-center">
                <AdminIcon name="checkCircle" className="mx-auto h-6 w-6 text-teal-600" />
                <p className="mt-2 text-xs font-semibold text-slate-800">All caught up</p>
                <p className="mt-0.5 text-[11px] text-slate-500">
                  No pending items in this view for your hospital.
                </p>
              </div>
            ) : (
              visibleItems.map((item) => (
                <button
                  key={item.notification_id}
                  type="button"
                  onClick={() => {
                    setOpen(false);
                    navigate(item.target_path);
                  }}
                  className="block w-full px-4 py-3 text-left transition-colors hover:bg-teal-50/40 focus-visible:bg-teal-50/40 focus-visible:outline-none"
                >
                  <div className="flex items-center justify-between gap-2">
                    <SemanticBadge
                      tone={
                        item.severity === "critical"
                          ? "danger"
                          : item.severity === "warning"
                            ? "warning"
                            : "info"
                      }
                    >
                      {item.category}
                    </SemanticBadge>
                    <span className="text-[10px] tabular-nums text-slate-400">
                      {formatDateTime(item.occurred_at)}
                    </span>
                  </div>
                  <p className="mt-1.5 text-xs font-semibold text-slate-900">{item.title}</p>
                  <p className="mt-0.5 line-clamp-2 text-[11px] leading-relaxed text-slate-600">
                    {item.description}
                  </p>
                </button>
              ))
            )}
          </div>

          <div className="flex items-center justify-between border-t border-slate-200 bg-[#F4F8F8] px-4 py-2.5">
            <span className="text-[11px] text-slate-500">
              {items.length} hospital {items.length === 1 ? "notification" : "notifications"}
            </span>
            <button
              type="button"
              onClick={() => {
                setOpen(false);
                navigate("/hospital/audit-logs");
              }}
              className="text-[11px] font-semibold text-teal-700 hover:text-teal-900"
            >
              View audit logs →
            </button>
          </div>
        </div>
      )}
    </div>
  );
}
