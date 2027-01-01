import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { usePatientAuth } from "../../auth/PatientAuthContext";
import { AnimatedPage, SkeletonLoader } from "../../components/Motion";
import { Alert, Button, EmptyState, ErrorState, PageHeader } from "../../components/ui/Primitives";
import { patientApiClient } from "../../lib/api";

export function PatientNotificationsPage() {
  const queryClient = useQueryClient();
  const { principal } = usePatientAuth();
  const queryKey = ["patient-notifications", principal?.user_id ?? "none"] as const;

  const notificationsQuery = useQuery({
    queryKey,
    queryFn: () => patientApiClient.getPatientNotifications(50),
    retry: false,
  });

  const markReadMutation = useMutation({
    mutationFn: (id: number) => patientApiClient.markPatientNotificationRead(id),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey });
      void queryClient.invalidateQueries({ queryKey: ["patient-dashboard"] });
    },
  });

  const markAllMutation = useMutation({
    mutationFn: () => patientApiClient.markAllPatientNotificationsRead(),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey });
      void queryClient.invalidateQueries({ queryKey: ["patient-dashboard"] });
    },
  });

  if (notificationsQuery.isPending) {
    return (
      <div className="space-y-3" aria-busy="true" aria-label="Loading notifications">
        {[1, 2, 3].map((n) => (
          <SkeletonLoader key={n} className="h-20 w-full" />
        ))}
      </div>
    );
  }

  if (notificationsQuery.isError) {
    return (
      <ErrorState
        title="Unable to load notifications"
        description={
          notificationsQuery.error instanceof Error
            ? notificationsQuery.error.message
            : "Please try again in a moment."
        }
        onRetry={() => void notificationsQuery.refetch()}
      />
    );
  }

  const data = notificationsQuery.data;

  return (
    <AnimatedPage className="space-y-6">
      <PageHeader
        eyebrow="Updates"
        title="Notifications"
        description={
          data.unread_count > 0
            ? `You have ${data.unread_count} unread notification${data.unread_count === 1 ? "" : "s"}.`
            : "You are all caught up."
        }
        action={
          data.unread_count > 0 ? (
            <Button
              variant="secondary"
              loading={markAllMutation.isPending}
              onClick={() => markAllMutation.mutate()}
            >
              Mark all as read
            </Button>
          ) : undefined
        }
      />

      {(markReadMutation.isError || markAllMutation.isError) && (
        <Alert tone="error">
          Unable to update notification status. Please try again.
        </Alert>
      )}

      {data.items.length === 0 ? (
        <EmptyState
          title="No notifications yet"
          description="Account updates and appointment reminders will appear here when available."
        />
      ) : (
        <ul className="space-y-3">
          {data.items.map((item) => (
            <li
              key={item.notification_id}
              className={`flex flex-col justify-between gap-3 rounded-2xl border p-5 sm:flex-row sm:items-center ${
                item.is_read
                  ? "border-[#E2E8EB] bg-white"
                  : "border-[#087F75]/35 bg-[#EAF7F5]/45"
              }`}
            >
              <div>
                <div className="flex flex-wrap items-center gap-2">
                  <span className="text-sm font-semibold text-[#12304A]">
                    {item.notification_type}
                  </span>
                  <span className="rounded-full bg-[#F5F8FA] px-2.5 py-0.5 text-[11px] font-medium text-[#526575]">
                    {item.channel}
                  </span>
                  {!item.is_read && (
                    <span className="rounded-full bg-[#087F75] px-2 py-0.5 text-[10px] font-semibold text-white">
                      Unread
                    </span>
                  )}
                </div>
                <p className="mt-1 text-xs text-[#5F7180]">
                  {new Date(item.created_at).toLocaleString()} &middot; {item.status}
                </p>
              </div>
              {!item.is_read && (
                <Button
                  variant="secondary"
                  disabled={markReadMutation.isPending}
                  onClick={() => markReadMutation.mutate(item.notification_id)}
                  className="min-h-[38px] px-3.5 py-1.5 text-xs"
                >
                  Mark as read
                </Button>
              )}
            </li>
          ))}
        </ul>
      )}
    </AnimatedPage>
  );
}
