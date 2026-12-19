import { StatePanel, StatusBadge } from "@mediconnect/ui";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import {
  assignPlatformHospitalAdmin,
  extractPlatformError,
  fetchPlatformHospitalAdmins,
  fetchPlatformHospitals,
  fetchPlatformUsers,
  platformKeys,
  setPlatformHospitalAdminActive,
} from "./platformApi";

export function PlatformHospitalAdminsPage() {
  const queryClient = useQueryClient();
  const [search, setSearch] = useState("");
  const [page, setPage] = useState(1);
  const [assignOpen, setAssignOpen] = useState(false);
  const [hospitalId, setHospitalId] = useState("");
  const [userId, setUserId] = useState("");
  const [banner, setBanner] = useState<{ kind: "success" | "error"; message: string } | null>(null);

  const params: Record<string, string> = { page: String(page), page_size: "15" };
  if (search.trim()) params.search = search.trim();

  const membershipsQuery = useQuery({
    queryKey: platformKeys.hospitalAdmins(params),
    queryFn: () => fetchPlatformHospitalAdmins(params),
  });

  const hospitalsQuery = useQuery({
    queryKey: platformKeys.hospitals({ page: "1", page_size: "100" }),
    queryFn: () => fetchPlatformHospitals({ page: "1", page_size: "100" }),
    enabled: assignOpen,
  });

  const usersQuery = useQuery({
    queryKey: platformKeys.users({ page: "1", page_size: "100" }),
    queryFn: () => fetchPlatformUsers({ page: "1", page_size: "100" }),
    enabled: assignOpen,
  });

  const assignMutation = useMutation({
    mutationFn: () =>
      assignPlatformHospitalAdmin({
        hospital_id: Number(hospitalId),
        user_id: Number(userId),
      }),
    onSuccess: async (created) => {
      await queryClient.invalidateQueries({ queryKey: platformKeys.hospitalAdminsAll });
      await queryClient.invalidateQueries({ queryKey: platformKeys.dashboard });
      setAssignOpen(false);
      setBanner({
        kind: "success",
        message: `Assigned ${created.display_name} as HospitalAdmin for ${created.hospital_name}.`,
      });
    },
  });

  const toggleMutation = useMutation({
    mutationFn: (input: { membershipId: number; nextActive: boolean }) =>
      setPlatformHospitalAdminActive(input.membershipId, input.nextActive),
    onSuccess: async (updated) => {
      await queryClient.invalidateQueries({ queryKey: platformKeys.hospitalAdminsAll });
      setBanner({
        kind: "success",
        message: `Membership for ${updated.email} (${updated.hospital_code}) ${updated.is_active ? "activated" : "deactivated"}.`,
      });
    },
    onError: (err) => {
      setBanner({
        kind: "error",
        message: extractPlatformError(err, "Unable to update membership."),
      });
    },
  });

  const data = membershipsQuery.data;

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h2 className="text-xl font-semibold text-slate-900">Hospital Admin Memberships</h2>
          <p className="mt-1 text-sm text-slate-600">
            Bind Microsoft Entra ID workforce accounts to authorized hospitals with the HospitalAdmin
            role.
          </p>
        </div>
        <button
          type="button"
          onClick={() => {
            assignMutation.reset();
            setHospitalId("");
            setUserId("");
            setAssignOpen(true);
          }}
          className="rounded-lg bg-indigo-700 px-4 py-2 text-sm font-medium text-white hover:bg-indigo-800"
        >
          Assign Hospital Admin
        </button>
      </div>

      {banner && (
        <div
          role={banner.kind === "error" ? "alert" : "status"}
          className={
            banner.kind === "error"
              ? "flex items-center justify-between rounded-lg border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-800"
              : "flex items-center justify-between rounded-lg border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm text-emerald-800"
          }
        >
          <span>{banner.message}</span>
          <button type="button" onClick={() => setBanner(null)} className="text-xs underline">
            Dismiss
          </button>
        </div>
      )}

      <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
        <input
          type="search"
          aria-label="Search hospital admin memberships"
          value={search}
          onChange={(e) => {
            setSearch(e.target.value);
            setPage(1);
          }}
          placeholder="Search by administrator email, name, or hospital..."
          className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
        />
      </div>

      {membershipsQuery.isLoading ? (
        <StatePanel
          variant="loading"
          title="Loading memberships"
          description="Fetching HospitalAdmin memberships..."
        />
      ) : membershipsQuery.isError ? (
        <StatePanel
          variant="error"
          title="Unable to load memberships"
          description={extractPlatformError(membershipsQuery.error, "Failed to load memberships.")}
        />
      ) : !data || data.items.length === 0 ? (
        <StatePanel
          variant="empty"
          title="No HospitalAdmin memberships"
          description="Assign a workforce user to a hospital to grant HospitalAdmin access."
        />
      ) : (
        <div className="overflow-hidden rounded-xl border border-slate-200 bg-white shadow-sm">
          <div className="overflow-x-auto">
            <table className="min-w-full divide-y divide-slate-200 text-left text-sm">
              <thead className="bg-slate-50 text-xs font-semibold uppercase text-slate-600">
                <tr>
                  <th className="px-4 py-3">Administrator</th>
                  <th className="px-4 py-3">Hospital</th>
                  <th className="px-4 py-3">Status</th>
                  <th className="px-4 py-3 text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {data.items.map((m) => (
                  <tr key={m.membership_id}>
                    <td className="px-4 py-3">
                      <p className="font-medium text-slate-900">{m.display_name}</p>
                      <p className="text-xs text-slate-500">{m.email}</p>
                    </td>
                    <td className="px-4 py-3">
                      <p className="font-medium text-slate-900">{m.hospital_name}</p>
                      <p className="font-mono text-xs text-slate-500">{m.hospital_code}</p>
                    </td>
                    <td className="px-4 py-3">
                      <StatusBadge tone={m.is_active ? "success" : "neutral"}>
                        {m.is_active ? "Active" : "Inactive"}
                      </StatusBadge>
                    </td>
                    <td className="px-4 py-3 text-right">
                      <button
                        type="button"
                        disabled={toggleMutation.isPending}
                        onClick={() =>
                          toggleMutation.mutate({
                            membershipId: m.membership_id,
                            nextActive: !m.is_active,
                          })
                        }
                        className="rounded px-2 py-1 text-xs font-medium text-amber-700 hover:bg-amber-50"
                      >
                        {m.is_active ? "Deactivate" : "Activate"}
                      </button>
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

      {assignOpen && (
        <div
          role="dialog"
          aria-modal="true"
          className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/40 p-4"
        >
          <div className="w-full max-w-md rounded-xl bg-white p-6 shadow-xl">
            <h3 className="text-lg font-semibold text-slate-900">Assign Hospital Admin</h3>
            {assignMutation.isError && (
              <div
                role="alert"
                className="mt-3 rounded-lg border border-rose-200 bg-rose-50 px-3 py-2 text-xs text-rose-800"
              >
                {extractPlatformError(assignMutation.error, "Unable to assign membership.")}
              </div>
            )}
            <form
              onSubmit={(e) => {
                e.preventDefault();
                assignMutation.mutate();
              }}
              className="mt-4 space-y-4"
            >
              <div>
                <label htmlFor="assign_hospital" className="block text-sm font-medium text-slate-700">
                  Hospital
                </label>
                <select
                  id="assign_hospital"
                  required
                  value={hospitalId}
                  onChange={(e) => setHospitalId(e.target.value)}
                  className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm"
                >
                  <option value="">Select hospital...</option>
                  {(hospitalsQuery.data?.items ?? []).map((h) => (
                    <option key={h.hospital_id} value={h.hospital_id}>
                      {h.hospital_name} ({h.hospital_code})
                    </option>
                  ))}
                </select>
              </div>
              <div>
                <label htmlFor="assign_user" className="block text-sm font-medium text-slate-700">
                  Workforce User
                </label>
                <select
                  id="assign_user"
                  required
                  value={userId}
                  onChange={(e) => setUserId(e.target.value)}
                  className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm"
                >
                  <option value="">Select user...</option>
                  {(usersQuery.data?.items ?? [])
                    .filter((u) => u.identity_provider === "MicrosoftEntraID")
                    .map((u) => (
                      <option key={u.user_id} value={u.user_id}>
                        {u.display_name} ({u.email})
                      </option>
                    ))}
                </select>
              </div>
              <div className="flex justify-end gap-2 pt-2">
                <button
                  type="button"
                  onClick={() => setAssignOpen(false)}
                  className="rounded-lg border border-slate-300 px-4 py-2 text-sm"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={assignMutation.isPending}
                  className="rounded-lg bg-indigo-700 px-4 py-2 text-sm font-medium text-white"
                >
                  {assignMutation.isPending ? "Assigning..." : "Assign"}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
}
