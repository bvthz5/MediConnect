import type { PlatformHospitalAdminMembershipItem } from "@mediconnect/shared-types";
import { StatePanel, StatusBadge } from "@mediconnect/ui";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import {
  extractPlatformError,
  fetchPlatformHospitalAdmins,
  fetchPlatformHospitals,
  invitePlatformHospitalAdmin,
  linkPlatformHospitalAdminIdentity,
  platformKeys,
  resendPlatformHospitalAdminInvitation,
  revokePlatformHospitalAdmin,
  setPlatformHospitalAdminActive,
} from "./platformApi";

export function PlatformHospitalAdminsPage() {
  const queryClient = useQueryClient();
  const [search, setSearch] = useState("");
  const [invitationStatus, setInvitationStatus] = useState("");
  const [sortBy, setSortBy] = useState("hospital_name");
  const [sortDir, setSortDir] = useState<"asc" | "desc">("asc");
  const [page, setPage] = useState(1);

  const [inviteOpen, setInviteOpen] = useState(false);
  const [hospitalId, setHospitalId] = useState("");
  const [fullName, setFullName] = useState("");
  const [workEmail, setWorkEmail] = useState("");
  const [entraOid, setEntraOid] = useState("");

  const [linkingItem, setLinkingItem] = useState<PlatformHospitalAdminMembershipItem | null>(null);
  const [linkOidValue, setLinkOidValue] = useState("");

  const [banner, setBanner] = useState<{ kind: "success" | "error"; message: string } | null>(null);

  const params: Record<string, string> = {
    page: String(page),
    page_size: "15",
    sort_by: sortBy,
    sort_dir: sortDir,
  };
  if (search.trim()) params.search = search.trim();
  if (invitationStatus) params.invitation_status = invitationStatus;

  const membershipsQuery = useQuery({
    queryKey: platformKeys.hospitalAdmins(params),
    queryFn: () => fetchPlatformHospitalAdmins(params),
  });

  const hospitalsQuery = useQuery({
    queryKey: platformKeys.hospitals({ page: "1", page_size: "100" }),
    queryFn: () => fetchPlatformHospitals({ page: "1", page_size: "100" }),
    enabled: inviteOpen,
  });

  const inviteMutation = useMutation({
    mutationFn: () =>
      invitePlatformHospitalAdmin({
        hospital_id: Number(hospitalId),
        full_name: fullName.trim(),
        work_email: workEmail.trim(),
        external_subject_id: entraOid.trim() || null,
      }),
    onSuccess: async (res) => {
      await queryClient.invalidateQueries({ queryKey: platformKeys.hospitalAdminsAll });
      await queryClient.invalidateQueries({ queryKey: platformKeys.dashboardAll });
      setInviteOpen(false);
      setBanner({
        kind: "success",
        message: `${res.membership.display_name} (${res.invitation_status}) added for ${res.membership.hospital_name}. ${res.email_delivery_note}`,
      });
    },
  });

  const linkMutation = useMutation({
    mutationFn: (input: { membershipId: number; oid: string }) =>
      linkPlatformHospitalAdminIdentity(input.membershipId, {
        external_subject_id: input.oid.trim(),
      }),
    onSuccess: async (updated) => {
      await queryClient.invalidateQueries({ queryKey: platformKeys.hospitalAdminsAll });
      await queryClient.invalidateQueries({ queryKey: platformKeys.dashboardAll });
      setLinkingItem(null);
      setLinkOidValue("");
      setBanner({
        kind: "success",
        message: `Linked verified Entra identity and activated ${updated.email} for ${updated.hospital_name}.`,
      });
    },
  });

  const resendMutation = useMutation({
    mutationFn: (membershipId: number) => resendPlatformHospitalAdminInvitation(membershipId),
    onSuccess: (res) => {
      setBanner({
        kind: "success",
        message: `${res.membership.email}: ${res.email_delivery_note}`,
      });
    },
    onError: (err) => {
      setBanner({
        kind: "error",
        message: extractPlatformError(err, "Unable to resend invitation."),
      });
    },
  });

  const toggleMutation = useMutation({
    mutationFn: (input: { membershipId: number; nextActive: boolean }) =>
      setPlatformHospitalAdminActive(input.membershipId, input.nextActive),
    onSuccess: async (updated) => {
      await queryClient.invalidateQueries({ queryKey: platformKeys.hospitalAdminsAll });
      await queryClient.invalidateQueries({ queryKey: platformKeys.dashboardAll });
      setBanner({
        kind: "success",
        message: `Membership for ${updated.email} (${updated.hospital_code}) ${updated.is_active ? "activated" : "suspended/revoked"}.`,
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
          <h2 className="text-xl font-semibold text-slate-900">Hospital Administrators</h2>
          <p className="mt-1 text-sm text-slate-600">
            Invite, link Microsoft Entra ID identities, and manage HospitalAdmin memberships across
            hospitals.
          </p>
        </div>
        <button
          type="button"
          onClick={() => {
            inviteMutation.reset();
            setHospitalId("");
            setFullName("");
            setWorkEmail("");
            setEntraOid("");
            setInviteOpen(true);
          }}
          className="rounded-lg bg-indigo-700 px-4 py-2 text-sm font-medium text-white shadow-sm hover:bg-indigo-800"
        >
          Add Hospital Administrator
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
          <button type="button" onClick={() => setBanner(null)} className="ml-4 text-xs underline">
            Dismiss
          </button>
        </div>
      )}

      <div className="flex flex-wrap gap-3 rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
        <input
          type="search"
          aria-label="Search hospital admins"
          value={search}
          onChange={(e) => {
            setSearch(e.target.value);
            setPage(1);
          }}
          placeholder="Search by administrator email, name, or hospital..."
          className="min-w-[220px] flex-1 rounded-lg border border-slate-300 px-3 py-2 text-sm"
        />
        <select
          aria-label="Filter by onboarding status"
          value={invitationStatus}
          onChange={(e) => {
            setInvitationStatus(e.target.value);
            setPage(1);
          }}
          className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm"
        >
          <option value="">All statuses</option>
          <option value="Active">Active</option>
          <option value="PendingInvitation">Pending Invitation</option>
          <option value="Suspended">Suspended / Revoked</option>
        </select>
        <select
          aria-label="Sort hospital admins by"
          value={sortBy}
          onChange={(e) => {
            setSortBy(e.target.value);
            setPage(1);
          }}
          className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm"
        >
          <option value="hospital_name">Sort: Hospital</option>
          <option value="display_name">Sort: Admin Name</option>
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
          description="Add a Hospital Administrator to invite and bind them to a hospital."
        />
      ) : (
        <div className="overflow-hidden rounded-xl border border-slate-200 bg-white shadow-sm">
          <div className="overflow-x-auto">
            <table className="min-w-full divide-y divide-slate-200 text-left text-sm">
              <thead className="bg-slate-50 text-xs font-semibold uppercase text-slate-600">
                <tr>
                  <th className="px-4 py-3">Administrator</th>
                  <th className="px-4 py-3">Hospital</th>
                  <th className="px-4 py-3">Onboarding Status</th>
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
                      <StatusBadge
                        tone={
                          m.invitation_status === "Active"
                            ? "success"
                            : m.invitation_status === "PendingInvitation"
                              ? "warning"
                              : "neutral"
                        }
                      >
                        {m.invitation_status === "PendingInvitation"
                          ? "Pending Invitation"
                          : m.invitation_status}
                      </StatusBadge>
                    </td>
                    <td className="px-4 py-3 text-right">
                      <div className="inline-flex flex-wrap justify-end gap-2">
                        {!m.identity_linked && (
                          <>
                            <button
                              type="button"
                              onClick={() => {
                                linkMutation.reset();
                                setLinkOidValue("");
                                setLinkingItem(m);
                              }}
                              className="rounded px-2 py-1 text-xs font-medium text-indigo-700 hover:bg-indigo-50"
                            >
                              Link Entra ID
                            </button>
                            <button
                              type="button"
                              onClick={() => resendMutation.mutate(m.membership_id)}
                              className="rounded px-2 py-1 text-xs font-medium text-slate-700 hover:bg-slate-100"
                            >
                              Resend
                            </button>
                          </>
                        )}
                        {m.identity_linked && (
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
                            {m.is_active ? "Suspend" : "Activate"}
                          </button>
                        )}
                        {m.is_active && (
                          <button
                            type="button"
                            disabled={toggleMutation.isPending}
                            onClick={async () => {
                              try {
                                const revoked = await revokePlatformHospitalAdmin(m.membership_id);
                                await queryClient.invalidateQueries({
                                  queryKey: platformKeys.hospitalAdminsAll,
                                });
                                setBanner({
                                  kind: "success",
                                  message: `Revoked membership for ${revoked.email} at ${revoked.hospital_code}.`,
                                });
                              } catch (err) {
                                setBanner({
                                  kind: "error",
                                  message: extractPlatformError(
                                    err,
                                    "Unable to revoke membership.",
                                  ),
                                });
                              }
                            }}
                            className="rounded px-2 py-1 text-xs font-medium text-rose-700 hover:bg-rose-50"
                          >
                            Revoke
                          </button>
                        )}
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

      {inviteOpen && (
        <div
          role="dialog"
          aria-modal="true"
          className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/40 p-4"
        >
          <div className="w-full max-w-md rounded-xl bg-white p-6 shadow-xl">
            <h3 className="text-lg font-semibold text-slate-900">Add Hospital Administrator</h3>
            <p className="mt-1 text-xs text-slate-500">
              Creates a pending HospitalAdmin invitation or immediately activates when a verified
              Microsoft Entra Object ID is provided.
            </p>
            {inviteMutation.isError && (
              <div
                role="alert"
                className="mt-3 rounded-lg border border-rose-200 bg-rose-50 px-3 py-2 text-xs text-rose-800"
              >
                {extractPlatformError(inviteMutation.error, "Unable to invite administrator.")}
              </div>
            )}
            <form
              onSubmit={(e) => {
                e.preventDefault();
                inviteMutation.mutate();
              }}
              className="mt-4 space-y-4"
            >
              <div>
                <label htmlFor="invite_full_name" className="block text-sm font-medium text-slate-700">
                  Full Name
                </label>
                <input
                  id="invite_full_name"
                  required
                  minLength={2}
                  value={fullName}
                  onChange={(e) => setFullName(e.target.value)}
                  className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
                />
              </div>
              <div>
                <label htmlFor="invite_work_email" className="block text-sm font-medium text-slate-700">
                  Work Email
                </label>
                <input
                  id="invite_work_email"
                  type="email"
                  required
                  value={workEmail}
                  onChange={(e) => setWorkEmail(e.target.value)}
                  className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
                />
              </div>
              <div>
                <label htmlFor="invite_hospital" className="block text-sm font-medium text-slate-700">
                  Hospital
                </label>
                <select
                  id="invite_hospital"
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
                <label htmlFor="invite_entra_oid" className="block text-sm font-medium text-slate-700">
                  Microsoft Entra Object ID (optional)
                </label>
                <input
                  id="invite_entra_oid"
                  value={entraOid}
                  onChange={(e) => setEntraOid(e.target.value)}
                  placeholder="Leave blank to create Pending Invitation"
                  className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 font-mono text-xs"
                />
              </div>
              <div className="flex justify-end gap-2 pt-2">
                <button
                  type="button"
                  onClick={() => setInviteOpen(false)}
                  className="rounded-lg border border-slate-300 px-4 py-2 text-sm"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={inviteMutation.isPending}
                  className="rounded-lg bg-indigo-700 px-4 py-2 text-sm font-medium text-white"
                >
                  {inviteMutation.isPending ? "Saving..." : "Send Invitation"}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {linkingItem && (
        <div
          role="dialog"
          aria-modal="true"
          className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/40 p-4"
        >
          <div className="w-full max-w-md rounded-xl bg-white p-6 shadow-xl">
            <h3 className="text-lg font-semibold text-slate-900">Link Verified Entra Identity</h3>
            <p className="mt-1 text-xs text-slate-600">
              Bind immutable Microsoft Entra Object ID (`oid`) for{" "}
              <span className="font-medium text-slate-900">{linkingItem.email}</span> before
              enabling access to {linkingItem.hospital_name}.
            </p>
            {linkMutation.isError && (
              <div
                role="alert"
                className="mt-3 rounded-lg border border-rose-200 bg-rose-50 px-3 py-2 text-xs text-rose-800"
              >
                {extractPlatformError(linkMutation.error, "Unable to link Entra identity.")}
              </div>
            )}
            <form
              onSubmit={(e) => {
                e.preventDefault();
                linkMutation.mutate({ membershipId: linkingItem.membership_id, oid: linkOidValue });
              }}
              className="mt-4 space-y-4"
            >
              <div>
                <label htmlFor="link_oid_input" className="block text-sm font-medium text-slate-700">
                  Entra Object ID (`oid`)
                </label>
                <input
                  id="link_oid_input"
                  required
                  minLength={6}
                  value={linkOidValue}
                  onChange={(e) => setLinkOidValue(e.target.value)}
                  className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 font-mono text-xs"
                />
              </div>
              <div className="flex justify-end gap-2">
                <button
                  type="button"
                  onClick={() => setLinkingItem(null)}
                  className="rounded-lg border border-slate-300 px-4 py-2 text-sm"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={linkMutation.isPending}
                  className="rounded-lg bg-indigo-700 px-4 py-2 text-sm font-medium text-white"
                >
                  {linkMutation.isPending ? "Linking..." : "Link & Activate"}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
}
