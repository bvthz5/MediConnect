import type { DoctorNotificationCategory, DoctorNotificationItem } from "@mediconnect/shared-types";
import { useTenantContext } from "@mediconnect/ui";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useRef, useState } from "react";
import { useNavigate } from "react-router-dom";
import { doctorApiClient } from "../lib/api";

type CategoryFilter = "All" | DoctorNotificationCategory;

const CATEGORIES: CategoryFilter[] = [
  "All",
  "Appointments",
  "Schedule",
  "Investigations",
  "Credentials",
  "Reminders",
];

function formatNotificationTime(raw: string): string {
  const parsed = new Date(raw);
  if (Number.isNaN(parsed.getTime())) return raw;
  return parsed.toLocaleString(undefined, {
    month: "short",
    day: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  });
}

function severityDotClass(severity: DoctorNotificationItem["severity"]): string {
  switch (severity) {
    case "success":
      return "bg-[#16866B]";
    case "warning":
      return "bg-[#C4862D]";
    case "danger":
      return "bg-[#C24C5A]";
    default:
      return "bg-[#1E40AF]";
  }
}

export function DoctorNotificationCenter() {
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const { selectedHospitalId } = useTenantContext();
  const [open, setOpen] = useState(false);
  const [category, setCategory] = useState<CategoryFilter>("All");
  const [optimisticReadIds, setOptimisticReadIds] = useState<Set<string>>(() => new Set());
  const containerRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    setOptimisticReadIds(new Set());
  }, [selectedHospitalId]);

  useEffect(() => {
    if (!open) return;
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") setOpen(false);
    };
    const onMouseDown = (event: MouseEvent) => {
      if (containerRef.current && !containerRef.current.contains(event.target as Node)) {
        setOpen(false);
      }
    };
    window.addEventListener("keydown", onKeyDown);
    window.addEventListener("mousedown", onMouseDown);
    return () => {
      window.removeEventListener("keydown", onKeyDown);
      window.removeEventListener("mousedown", onMouseDown);
    };
  }, [open]);

  const notificationsQuery = useQuery({
    queryKey: ["doctor-notifications", selectedHospitalId],
    queryFn: () => doctorApiClient.listDoctorNotifications({ limit: 30 }),
    enabled: selectedHospitalId !== null,
    retry: false,
  });

  const markReadMutation = useMutation({
    mutationFn: (notificationId: string) =>
      doctorApiClient.markDoctorNotificationRead(notificationId),
    onSuccess: () => {
      void queryClient.invalidateQueries({
        queryKey: ["doctor-notifications", selectedHospitalId],
      });
    },
  });

  const markAllReadMutation = useMutation({
    mutationFn: (ids: string[]) => doctorApiClient.markAllDoctorNotificationsRead(ids),
    onSuccess: () => {
      void queryClient.invalidateQueries({
        queryKey: ["doctor-notifications", selectedHospitalId],
      });
    },
  });

  const allItems = notificationsQuery.data?.items ?? [];
  const isItemRead = (item: DoctorNotificationItem): boolean =>
    Boolean(item.is_read) || optimisticReadIds.has(item.notification_id);
  const unreadCount = allItems.filter((item) => !isItemRead(item)).length;
  const visibleItems =
    category === "All" ? allItems : allItems.filter((item) => item.category === category);

  const markAsRead = (notificationId: string) => {
    setOptimisticReadIds((prev) => {
      if (prev.has(notificationId)) return prev;
      const next = new Set(prev);
      next.add(notificationId);
      return next;
    });
    if (typeof doctorApiClient.markDoctorNotificationRead === "function") {
      markReadMutation.mutate(notificationId);
    }
  };

  const markAllAsRead = () => {
    const ids = allItems.map((item) => item.notification_id);
    setOptimisticReadIds((prev) => {
      const next = new Set(prev);
      for (const id of ids) next.add(id);
      return next;
    });
    if (typeof doctorApiClient.markAllDoctorNotificationsRead === "function") {
      markAllReadMutation.mutate(ids);
    }
  };

  return (
    <div ref={containerRef} className="relative">
      <button
        type="button"
        aria-label="Notifications"
        aria-expanded={open}
        onClick={() => setOpen((prev) => !prev)}
        className="relative flex h-9 w-9 items-center justify-center rounded-lg border border-[#E5EAF0] bg-white text-[#14243A] transition-colors hover:bg-slate-50 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#0B6F70]"
      >
        <svg
          className="h-4 w-4"
          viewBox="0 0 24 24"
          fill="none"
          stroke="currentColor"
          strokeWidth="1.8"
          aria-hidden="true"
        >
          <path
            strokeLinecap="round"
            strokeLinejoin="round"
            d="M15 17h5l-1.4-1.4A2 2 0 0 1 18 14.2V11a6 6 0 1 0-12 0v3.2c0 .5-.2 1-.6 1.4L4 17h5m6 0a3 3 0 1 1-6 0"
          />
        </svg>
        {unreadCount > 0 && (
          <span
            aria-label={`${unreadCount} unread notifications`}
            className="absolute -right-1 -top-1 flex h-4 min-w-[16px] items-center justify-center rounded-full bg-[#C24C5A] px-1 text-[10px] font-bold text-white"
          >
            {unreadCount > 99 ? "99+" : unreadCount}
          </span>
        )}
      </button>

      {open && (
        <div
          role="dialog"
          aria-label="Doctor Notification Center"
          className="absolute right-0 z-50 mt-2 w-80 sm:w-96 rounded-2xl border border-[#E5EAF0] bg-white shadow-xl"
        >
          <div className="flex items-center justify-between border-b border-[#E5EAF0] px-4 py-3">
            <div>
              <h2 className="text-sm font-semibold text-[#14243A]">Notification Center</h2>
              <p className="text-[11px] text-[#66758A]">
                {unreadCount} unread of {allItems.length} updates
              </p>
            </div>
            {unreadCount > 0 && (
              <button
                type="button"
                onClick={markAllAsRead}
                className="text-xs font-semibold text-[#0B6F70] hover:underline"
              >
                Mark all read
              </button>
            )}
          </div>

          <div
            role="tablist"
            aria-label="Notification category filters"
            className="flex gap-1 overflow-x-auto border-b border-[#E5EAF0] px-3 py-2"
          >
            {CATEGORIES.map((cat) => (
              <button
                key={cat}
                type="button"
                role="tab"
                aria-selected={category === cat}
                onClick={() => setCategory(cat)}
                className={`shrink-0 rounded-md px-2.5 py-1 text-[11px] font-semibold transition-colors ${
                  category === cat
                    ? "bg-[#0B6F70] text-white"
                    : "text-[#475569] hover:bg-slate-100"
                }`}
              >
                {cat}
              </button>
            ))}
          </div>

          <div className="max-h-80 overflow-y-auto p-2">
            {selectedHospitalId === null ? (
              <p className="p-4 text-center text-xs text-[#66758A]">
                Select an active hospital to view notifications.
              </p>
            ) : notificationsQuery.isPending ? (
              <p className="p-4 text-center text-xs text-[#66758A]">Loading notifications...</p>
            ) : notificationsQuery.isError ? (
              <div className="p-4 text-center text-xs text-[#C24C5A]">
                <p>Unable to load notifications.</p>
                <button
                  type="button"
                  onClick={() => void notificationsQuery.refetch()}
                  className="mt-1 font-semibold underline"
                >
                  Retry
                </button>
              </div>
            ) : visibleItems.length === 0 ? (
              <p className="p-4 text-center text-xs text-[#66758A]">
                No notifications in this category.
              </p>
            ) : (
              <ul className="space-y-1.5">
                {visibleItems.map((item) => {
                  const isUnread = !isItemRead(item);
                  return (
                    <li
                      key={item.notification_id}
                      className={`rounded-xl border p-3 text-xs transition-colors ${
                        isUnread
                          ? "border-[#DBEAFE] bg-[#EFF6FF]/60"
                          : "border-[#E5EAF0] bg-white"
                      }`}
                    >
                      <div className="flex items-start justify-between gap-2">
                        <button
                          type="button"
                          onClick={() => {
                            markAsRead(item.notification_id);
                            setOpen(false);
                            navigate(item.target_route);
                          }}
                          className="min-w-0 flex-1 text-left"
                        >
                          <div className="flex items-center gap-1.5">
                            <span
                              className={`h-2 w-2 shrink-0 rounded-full ${severityDotClass(item.severity)}`}
                              aria-hidden="true"
                            />
                            <span className="truncate font-semibold text-[#14243A]">
                              {item.title}
                            </span>
                          </div>
                          <p className="mt-1 text-[#475569]">{item.message}</p>
                          <p className="mt-1 text-[10px] text-[#66758A]">
                            {formatNotificationTime(item.timestamp)}
                          </p>
                        </button>
                        {isUnread && (
                          <button
                            type="button"
                            onClick={() => markAsRead(item.notification_id)}
                            className="shrink-0 text-[10px] font-semibold text-[#0B6F70] hover:underline"
                          >
                            Mark read
                          </button>
                        )}
                      </div>
                    </li>
                  );
                })}
              </ul>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
