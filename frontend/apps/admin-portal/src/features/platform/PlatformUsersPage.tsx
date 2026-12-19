import { StatePanel, StatusBadge } from "@mediconnect/ui";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import {
  extractPlatformError,
  fetchPlatformUserDetail,
  fetchPlatformUsers,
  platformKeys,
  setPlatformUserActive,
} from "./platformApi";

export function PlatformUsersPage() {
  const queryClient = useQueryClient();
  const [search, setSearch] = useState("");
  const [role, setRole] = useState("");
  const [accountStatus, setAccountStatus] = useState("");
  const [identityProvider, setIdentityProvider] = useState("");
  const [sortBy, setSortBy] = useState("user_id");
  const [sortDir, setSortDir] = useState<"asc" | "desc">("asc");
  const [page, setPage] = useState(1);
  const [selectedUserId, setSelectedUserId] = useState<number | null>(null);
  const [banner, setBanner] = useState<{ kind: "success" | "error"; message: string } | null>(null);

  const params: Record<string, string> = {
    page: String(page),
    page_size: "15",
    sort_by: sortBy,
    sort_dir: sortDir,
  };
  if (search.trim()) params.search = search.trim();
  if (role) params.role = role;
  if (accountStatus) params.account_status = accountStatus;
  if (identityProvider) params.identity_provider = identityProvider;

  const query = useQuery({
    queryKey: platformKeys.users(params),
    queryFn: () => fetchPlatformUsers(params),
  });

  const detailQuery = useQuery({
    queryKey: platformKeys.userDetail(selectedUserId ?? 0),
    queryFn: () => fetchPlatformUserDetail(selectedUserId ?? 0),
    enabled: selectedUserId !== null,
  });

  const toggleMutation = useMutation({
    mutationFn: (input: { userId: number; active: boolean }) =>
      setPlatformUserActive(input.userId, input.active),
    onSuccess: async (updated) => {
      await queryClient.invalidateQueries({ queryKey: platformKeys.usersAll });
      if (selectedUserId === updated.user_id) {
        await queryClient.invalidateQueries({ queryKey: platformKeys.userDetail(updated.user_id) });
      }
      setBanner({
        kind: "success",
        message: `User "${updated.display_name}" is now ${updated.account_status}.`,
      });
    },
    onError: (err) => {
      setBanner({
        kind: "error",
        message: extractPlatformError(err, "Unable to update user status."),
      });
    },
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

      {banner && (
        <div
          role={banner.kind === "error" ? "alert" : "status"}
          className={`flex items-center justify-between rounded-lg border px-4 py-3 text-sm ${
            banner.kind === "error"
              ? "border-rose-200 bg-rose-50 text-rose-800"
              : "border-emerald-200 bg-emerald-50 text-emerald-800"
          }`}
        >
          <span>{banner.message}</span>
          <button type="button" onClick={() => setBanner(null)} className="text-xs underline">
            Dismiss
          </button>
        </div>
      )}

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
          className="min-w-[200px] flex-1 rounded-lg border border-slate-300 px-3 py-2 text-sm"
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
        <select
          aria-label="Filter users by status"
          value={accountStatus}
          onChange={(e) => {
            setAccountStatus(e.target.value);
            setPage(1);
          }}
          className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm"
        >
          <option value="">All statuses</option>
          <option value="Active">Active</option>
          <option value="Disabled">Disabled</option>
          <option value="Pending">Pending</option>
        </select>
        <select
          aria-label="Filter users by provider"
          value={identityProvider}
          onChange={(e) => {
            setIdentityProvider(e.target.value);
            setPage(1);
          }}
          className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm"
        >
          <option value="">All providers</option>
          <option value="EntraID">EntraID</option>
          <option value="EntraExternalID">EntraExternalID</option>
        </select>
        <select
          aria-label="Sort users by"
          value={sortBy}
          onChange={(e) => {
            setSortBy(e.target.value);
            setPage(1);
          }}
          className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm"
        >
          <option value="user_id">Sort: ID</option>
          <option value="display_name">Sort: Name</option>
          <option value="email">Sort: Email</option>
          <option value="created_at">Sort: Created</option>
        </select>
        <button
          type="button"
          onClick={() => setSortDir((d) => (d === "asc" ? "desc" : "asc"))}
          className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-xs font-medium text-slate-700 hover:bg-slate-50"
        >
          {sortDir === "asc" ? "↑ Asc" : "↓ Desc"}
        </button>
      </div>

      {query.isLoading ? (
        <StatePanel
          variant="loading"
          title="Loading users"
          description="Fetching user directory..."
        />
      ) : query.isError ? (
        <StatePanel
          variant="error"
          title="Unable to load users"
          description={extractPlatformError(query.error, "Failed to load users.")}
        />
      ) : !data || data.items.length === 0 ? (
        <StatePanel
          variant="empty"
          title="No users found"
          description="No matching user accounts."
        />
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
                  <th className="px-4 py-3 text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {data.items.map((u) => (
                  <tr key={u.user_id} className="hover:bg-slate-50/70">
                    <td className="px-4 py-3">
                      <p className="font-medium text-slate-900">{u.display_name}</p>
                      <p className="text-xs text-slate-500">{u.email || "—"}</p>
                    </td>
                    <td className="px-4 py-3 text-xs text-slate-600">
                      <p>{u.identity_provider}</p>
                      <p className="text-[11px] text-slate-400">
                        {u.identity_linked ? "Linked OID" : "Pending link"}
                      </p>
                    </td>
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
                    <td className="px-4 py-3 text-right">
                      <div className="inline-flex gap-2">
                        <button
                          type="button"
                          onClick={() => setSelectedUserId(u.user_id)}
                          className="rounded px-2 py-1 text-xs font-medium text-indigo-700 hover:bg-indigo-50"
                        >
                          Details
                        </button>
                        <button
                          type="button"
                          disabled={toggleMutation.isPending}
                          onClick={() =>
                            toggleMutation.mutate({ userId: u.user_id, active: !u.is_active })
                          }
                          className="rounded px-2 py-1 text-xs font-medium text-amber-700 hover:bg-amber-50 disabled:opacity-50"
                        >
                          {u.is_active ? "Disable" : "Activate"}
                        </button>
                      </div>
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

      {selectedUserId !== null && (
        <div
          role="dialog"
          aria-modal="true"
          className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/40 p-4"
        >
          <div className="max-h-[85vh] w-full max-w-xl overflow-y-auto rounded-xl bg-white p-6 shadow-xl">
            <div className="flex items-start justify-between">
              <div>
                <h3 className="text-lg font-semibold text-slate-900">
                  {detailQuery.data?.display_name ?? `User #${selectedUserId}`}
                </h3>
                <p className="text-xs text-slate-500">{detailQuery.data?.email}</p>
              </div>
              <button
                type="button"
                onClick={() => setSelectedUserId(null)}
                className="rounded px-2 py-1 text-xs font-medium text-slate-600 hover:bg-slate-100"
              >
                Close
              </button>
            </div>
            {detailQuery.isLoading ? (
              <p className="mt-4 text-sm text-slate-500">Loading user profile...</p>
            ) : detailQuery.isError ? (
              <p className="mt-4 text-sm text-rose-700">
                {extractPlatformError(detailQuery.error, "Unable to load user details.")}
              </p>
            ) : detailQuery.data ? (
              <div className="mt-4 space-y-4 text-sm">
                <div className="grid grid-cols-2 gap-3 rounded-lg bg-slate-50 p-3 text-xs">
                  <div>
                    <span className="text-slate-500">Provider:</span>{" "}
                    <span className="font-medium text-slate-900">
                      {detailQuery.data.identity_provider}
                    </span>
                  </div>
                  <div>
                    <span className="text-slate-500">Status:</span>{" "}
                    <span className="font-medium text-slate-900">
                      {detailQuery.data.account_status}
                    </span>
                  </div>
                </div>
                <div>
                  <h4 className="text-xs font-semibold uppercase text-slate-500">
                    Hospital Memberships ({detailQuery.data.memberships.length})
                  </h4>
                  {detailQuery.data.memberships.length === 0 ? (
                    <p className="mt-1 text-xs text-slate-500">No hospital memberships.</p>
                  ) : (
                    <ul className="mt-2 space-y-1.5 text-xs">
                      {detailQuery.data.memberships.map((m) => (
                        <li
                          key={m.membership_id}
                          className="flex items-center justify-between rounded border border-slate-200 px-3 py-2"
                        >
                          <span>
                            {m.hospital_name} ({m.hospital_code})
                          </span>
                          <span>{m.invitation_status}</span>
                        </li>
                      ))}
                    </ul>
                  )}
                </div>
                <div>
                  <h4 className="text-xs font-semibold uppercase text-slate-500">
                    Recent Activity ({detailQuery.data.audit_history.length})
                  </h4>
                  {detailQuery.data.audit_history.length === 0 ? (
                    <p className="mt-1 text-xs text-slate-500">No audit history.</p>
                  ) : (
                    <ul className="mt-2 space-y-1.5 text-xs">
                      {detailQuery.data.audit_history.slice(0, 6).map((ev) => (
                        <li key={ev.audit_event_id} className="rounded border border-slate-100 p-2">
                          <span className="font-medium text-slate-900">{ev.event_type}</span>:{" "}
                          <span className="text-slate-600">{ev.event_summary}</span>
                        </li>
                      ))}
                    </ul>
                  )}
                </div>
              </div>
            ) : null}
          </div>
        </div>
      )}
    </div>
  );
}
