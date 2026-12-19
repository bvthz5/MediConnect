import { StatePanel } from "@mediconnect/ui";
import { useQuery } from "@tanstack/react-query";
import { extractPlatformError, fetchPlatformRoles, platformKeys } from "./platformApi";

export function PlatformRolesPage() {
  const query = useQuery({
    queryKey: platformKeys.roles,
    queryFn: fetchPlatformRoles,
  });

  if (query.isLoading) {
    return (
      <StatePanel
        variant="loading"
        title="Loading Roles & Permissions"
        description="Fetching canonical RBAC roles and permission matrix..."
      />
    );
  }

  if (query.isError) {
    return (
      <StatePanel
        variant="error"
        title="Unable to load roles catalog"
        description={extractPlatformError(query.error, "Failed to load RBAC catalog.")}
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

  const data = query.data;
  if (!data) return null;

  return (
    <div className="space-y-6">
      <div className="rounded-xl border border-indigo-200 bg-indigo-50/70 p-4 text-xs text-indigo-950">
        MediConnect enforces 4 canonical roles (<code>SuperAdmin</code>, <code>HospitalAdmin</code>,{" "}
        <code>Doctor</code>, <code>Patient</code>). Self-assignment of <code>SuperAdmin</code> is
        blocked by policy.
      </div>

      <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
        {data.roles.map((role) => (
          <div key={role.role_id} className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
            <div className="flex items-start justify-between gap-3">
              <div>
                <h3 className="text-base font-semibold text-slate-900">{role.role_name}</h3>
                <p className="mt-1 text-xs text-slate-600">{role.description}</p>
              </div>
              <span className="rounded-full bg-indigo-50 px-2.5 py-1 text-xs font-semibold text-indigo-700">
                {role.user_count} active {role.user_count === 1 ? "user" : "users"}
              </span>
            </div>
            <div className="mt-4 flex flex-wrap gap-1.5">
              {role.permissions.map((perm) => (
                <span
                  key={perm}
                  className="rounded-md border border-slate-200 bg-slate-50 px-2 py-0.5 font-mono text-[11px] text-slate-700"
                >
                  {perm}
                </span>
              ))}
            </div>
          </div>
        ))}
      </div>

      <div className="rounded-xl border border-slate-200 bg-white shadow-sm">
        <div className="border-b border-slate-200 px-5 py-3">
          <h3 className="text-sm font-semibold text-slate-900">Recent Role & Membership Audit Events</h3>
        </div>
        {data.recent_role_events.length === 0 ? (
          <p className="p-5 text-sm text-slate-500">No recent role assignment events recorded.</p>
        ) : (
          <div className="divide-y divide-slate-100">
            {data.recent_role_events.map((ev) => (
              <div key={ev.audit_event_id} className="flex items-center justify-between gap-4 px-5 py-3 text-sm">
                <div>
                  <span className="font-medium text-slate-900">{ev.event_type}</span>
                  <p className="text-xs text-slate-600">{ev.event_summary}</p>
                </div>
                <span className="shrink-0 text-xs text-slate-400">
                  {new Date(ev.occurred_at).toLocaleString()}
                </span>
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}
