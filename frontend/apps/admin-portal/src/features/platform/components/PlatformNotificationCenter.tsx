import { useQuery } from "@tanstack/react-query";
import { useEffect, useMemo, useRef, useState } from "react";
import { useNavigate } from "react-router-dom";
import { AdminIcon } from "../../../components/AdminIcon";
import { fetchPlatformNotifications, platformKeys } from "../platformApi";
import { formatDateTime, SemanticBadge } from "./PlatformPrimitives";

type CategoryFilter = "all" | "hospital" | "onboarding" | "security";

export function PlatformNotificationCenter() {
  const navigate = useNavigate();
  const [open, setOpen] = useState(false);
  const [category, setCategory] = useState<CategoryFilter>("all");
  const containerRef = useRef<HTMLDivElement | null>(null);

  const query = useQuery({
    queryKey: platformKeys.notifications,
    queryFn: fetchPlatformNotifications,
    staleTime: 30_000,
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
  const criticalCount = items.filter((i) => i.severity === "critical").length;
  const warningCount = items.filter((i) => i.severity === "warning").length;
  const actionCount = criticalCount + warningCount + items.filter((i) => i.category === "onboarding").length;

  const filteredItems = useMemo(() => {
    if (category === "all") return items;
    if (category === "security") {
      return items.filter((i) => i.category === "security" || i.category === "audit");
    }
    return items.filter((i) => i.category === category);
  }, [items, category]);

  return (
    <div ref={containerRef} className="relative">
      <button
        type="button"
        aria-label={`Notifications${actionCount > 0 ? ` (${actionCount} alerts)` : ""}`}
        aria-expanded={open}
        aria-haspopup="dialog"
        onClick={() => setOpen((prev) => !prev)}
        className="relative inline-flex h-9 w-9 items-center justify-center rounded-lg border border-slate-200 bg-white text-slate-600 transition-colors hover:bg-slate-50 hover:text-slate-900 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-indigo-500"
      >
        <AdminIcon name="bell" className="h-[18px] w-[18px]" />
        {actionCount > 0 && (
          <span
            className={`absolute -right-1 -top-1 flex h-4 min-w-[16px] items-center justify-center rounded-full px-1 text-[10px] font-semibold tabular-nums text-white ${
              criticalCount > 0 ? "bg-rose-600" : warningCount > 0 ? "bg-amber-600" : "bg-teal-600"
            }`}
          >
            {actionCount > 99 ? "99+" : actionCount}
          </span>
        )}
      </button>

      {open && (
        <div
          role="dialog"
          aria-label="Platform Notification Centre"
          className="mc-menu-in absolute right-0 top-11 z-50 w-[360px] max-w-[92vw] overflow-hidden rounded-xl border border-slate-200 bg-white shadow-[0_20px_48px_-16px_rgba(15,23,42,0.3)]"
        >
          <div className="flex items-center justify-between border-b border-slate-200 bg-slate-50/70 px-4 py-3">
            <div>
              <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-900">
                Notification Centre
              </h3>
              <p className="mt-0.5 text-[11px] text-slate-500">
                Live onboarding queue &amp; governance alerts
              </p>
            </div>
            <button
              type="button"
              onClick={() => void query.refetch()}
              aria-label="Refresh notifications"
              className="rounded-md border border-slate-200 bg-white p-1.5 text-slate-500 transition-colors hover:bg-slate-50 hover:text-slate-800"
            >
              <AdminIcon name="refresh" className="h-3.5 w-3.5" />
            </button>
          </div>

          <div className="flex gap-1 border-b border-slate-100 px-3 py-2">
            {(
              [
                ["all", "All"],
                ["hospital", "Hospitals"],
                ["onboarding", "Onboarding"],
                ["security", "Security"],
              ] as const
            ).map(([key, label]) => (
              <button
                key={key}
                type="button"
                onClick={() => setCategory(key)}
                className={`rounded-md px-2 py-1 text-[11px] font-medium transition-colors ${
                  category === key
                    ? "bg-[#0B1528] text-white"
                    : "text-slate-600 hover:bg-slate-100"
                }`}
              >
                {label}
              </button>
            ))}
          </div>

          <div className="max-h-[380px] overflow-y-auto divide-y divide-slate-100">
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
                Unable to retrieve notifications.{" "}
                <button
                  type="button"
                  onClick={() => void query.refetch()}
                  className="font-semibold underline"
                >
                  Retry
                </button>
              </div>
            ) : filteredItems.length === 0 ? (
              <div className="px-4 py-8 text-center">
                <AdminIcon name="checkCircle" className="mx-auto h-6 w-6 text-teal-600" />
                <p className="mt-2 text-xs font-semibold text-slate-800">All clear</p>
                <p className="mt-0.5 text-[11px] text-slate-500">
                  No pending items or alerts in this category.
                </p>
              </div>
            ) : (
              filteredItems.map((item) => (
                <button
                  key={item.notification_id}
                  type="button"
                  onClick={() => {
                    setOpen(false);
                    navigate(item.target_path);
                  }}
                  className="block w-full px-4 py-3 text-left transition-colors hover:bg-slate-50 focus-visible:bg-slate-50 focus-visible:outline-none"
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

          <div className="flex items-center justify-between border-t border-slate-200 bg-slate-50/70 px-4 py-2.5">
            <span className="text-[11px] text-slate-500">
              {items.length} recent platform {items.length === 1 ? "event" : "events"}
            </span>
            <button
              type="button"
              onClick={() => {
                setOpen(false);
                navigate("/platform/audit-logs");
              }}
              className="text-[11px] font-semibold text-indigo-700 hover:text-indigo-900"
            >
              Open Audit Logs →
            </button>
          </div>
        </div>
      )}
    </div>
  );
}
