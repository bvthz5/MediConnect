import { StatePanel, StatusBadge } from "@mediconnect/ui";
import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { extractPlatformError, fetchPlatformUsers, platformKeys } from "./platformApi";

export function PlatformUsersPage() {
  const [search, setSearch] = useState("");
  const [role, setRole] = useState("");
  const [page, setPage] = useState(1);

  const params: Record<string, string> = { page: String(page), page_size: "15" };
  if (search.trim()) params.search = search.trim();
  if (role) params.role = role;

  const query = useQuery({
    queryKey: platformKeys.users(params),
    queryFn: () => fetchPlatformUsers(params),
  });

  const data = query.data;

  return (
    <div className="space-y-6">
      <div>
        <h2 className="text-xl font-semibold text-slate-900">Platform Users</h2>
        <p className="mt-1 text-sm text-slate-600">
          Directory of provisioned workforce and patient identities with canonical role assignments.
        </p>
      </div>

      <div className="flex flex-wrap gap-3 rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
        <input
          type="search"
          aria-label="Search users"
          value={search}
          onChange={(e) => {
            setSearch(e.target.value);
            setPage(1);
          }}
          placeholder="Search by email or display name..."
          className="min-w-[220px] flex-1 rounded-lg border border-slate-300 px-3 py-2 text-sm"
        />
        <select
          aria-label="Filter users by role"
          value={role}
          onChange={(e) => {
            setRole(e.target.value);
            setPage(1);
          }}
          className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm"
        >
          <option value="">All roles</option>
          <option value="SuperAdmin">SuperAdmin</option>
          <option value="HospitalAdmin">HospitalAdmin</option>
          <option value="Doctor">Doctor</option>
          <option value="Patient">Patient</option>
        </select>
      </div>

      {query.isLoading ? (
        <StatePanel variant="loading" title="Loading users" description="Fetching user directory..." />
      ) : query.isError ? (
        <StatePanel
          variant="error"
          title="Unable to load users"
          description={extractPlatformError(query.error, "Failed to load users.")}
        />
      ) : !data || data.items.length === 0 ? (
        <StatePanel variant="empty" title="No users found" description="No matching user accounts." />
      ) : (
        <div className="overflow-hidden rounded-xl border border-slate-200 bg-white shadow-sm">
          <div className="overflow-x-auto">
            <table className="min-w-full divide-y divide-slate-200 text-left text-sm">
              <thead className="bg-slate-50 text-xs font-semibold uppercase text-slate-600">
                <tr>
                  <th className="px-4 py-3">User</th>
                  <th className="px-4 py-3">Provider</th>
                  <th className="px-4 py-3">Roles</th>
                  <th className="px-4 py-3">Status</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {data.items.map((u) => (
                  <tr key={u.user_id}>
                    <td className="px-4 py-3">
                      <p className="font-medium text-slate-900">{u.display_name}</p>
                      <p className="text-xs text-slate-500">{u.email || "—"}</p>
                    </td>
                    <td className="px-4 py-3 text-xs text-slate-600">{u.identity_provider}</td>
                    <td className="px-4 py-3">
                      <div className="flex flex-wrap gap-1">
                        {u.roles.map((r) => (
                          <StatusBadge key={r} tone="info">
                            {r}
                          </StatusBadge>
                        ))}
                      </div>
                    </td>
                    <td className="px-4 py-3">
                      <StatusBadge tone={u.is_active ? "success" : "neutral"}>
                        {u.account_status}
                      </StatusBadge>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <div className="flex items-center justify-between border-t border-slate-200 bg-slate-50 px-4 py-3 text-xs text-slate-600">
            <span>
              Page {data.page} of {data.total_pages} ({data.total} total)
            </span>
            <div className="flex gap-2">
              <button
                type="button"
                disabled={data.page <= 1}
                onClick={() => setPage((p) => Math.max(1, p - 1))}
                className="rounded border border-slate-300 bg-white px-2.5 py-1 disabled:opacity-50"
              >
                Previous
              </button>
              <button
                type="button"
                disabled={data.page >= data.total_pages}
                onClick={() => setPage((p) => p + 1)}
                className="rounded border border-slate-300 bg-white px-2.5 py-1 disabled:opacity-50"
              >
                Next
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
