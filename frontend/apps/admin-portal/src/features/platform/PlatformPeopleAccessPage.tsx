import type {
  PlatformHospitalAdminMembershipItem,
  PlatformUserSummary,
  RoleName,
} from "@mediconnect/shared-types";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { useAdminAuth } from "../../auth/useAdminAuth";
import { AdminIcon } from "../../components/AdminIcon";
import {
  ConfirmDialog,
  DetailDrawer,
  EmptyState,
  ErrorState,
  FilterBar,
  formatDateTime,
  formatNumber,
  FormModal,
  PageHeader,
  PaginationBar,
  SegmentedTabs,
  SemanticBadge,
  SortableHeader,
  TableSkeleton,
} from "./components/PlatformPrimitives";
import { useToast } from "./components/ToastProvider";
import {
  assignPlatformUserRole,
  blockPlatformUser,
  extractPlatformError,
  fetchPlatformHospitalAdmins,
  fetchPlatformHospitals,
  fetchPlatformUserDetail,
  fetchPlatformUsers,
  invitePlatformHospitalAdmin,
  linkPlatformHospitalAdminIdentity,
  linkPlatformUserIdentity,
  platformKeys,
  resendPlatformHospitalAdminInvitation,
  revokePlatformHospitalAdmin,
  revokePlatformUserRole,
  setPlatformHospitalAdminActive,
  setPlatformUserActive,
  suspendPlatformUser,
} from "./platformApi";

type PeopleTab = "users" | "admins";
type UserLifecycleAction = "activate" | "deactivate" | "suspend" | "block";

const CANONICAL_ROLES: readonly RoleName[] = [
  "SuperAdmin",
  "HospitalAdmin",
  "Doctor",
  "Patient",
];

export function PlatformPeopleAccessPage() {
  const queryClient = useQueryClient();
  const { principal } = useAdminAuth();
  const { pushToast } = useToast();
  const [searchParams, setSearchParams] = useSearchParams();

  const initialTab: PeopleTab = searchParams.get("tab") === "admins" ? "admins" : "users";
  const [activeTab, setActiveTab] = useState<PeopleTab>(initialTab);

  // All Users filters
  const [userSearch, setUserSearch] = useState(searchParams.get("search") ?? "");
  const [roleFilter, setRoleFilter] = useState(searchParams.get("role") ?? "");
  const [statusFilter, setStatusFilter] = useState(searchParams.get("account_status") ?? "");
  const [providerFilter, setProviderFilter] = useState("");
  const [hospitalFilter, setHospitalFilter] = useState(searchParams.get("hospital_id") ?? "");
  const [linkedFilter, setLinkedFilter] = useState("");
  const [userSortBy, setUserSortBy] = useState("user_id");
  const [userSortDir, setUserSortDir] = useState<"asc" | "desc">("asc");
  const [userPage, setUserPage] = useState(1);

  // Hospital Admins filters
  const [adminSearch, setAdminSearch] = useState("");
  const [adminHospitalFilter, setAdminHospitalFilter] = useState("");
  const [invitationFilter, setInvitationFilter] = useState(
    searchParams.get("invitation_status") ?? "",
  );
  const [adminSortBy, setAdminSortBy] = useState("hospital_name");
  const [adminSortDir, setAdminSortDir] = useState<"asc" | "desc">("asc");
  const [adminPage, setAdminPage] = useState(1);

  // Selected user detail drawer
  const [selectedUserId, setSelectedUserId] = useState<number | null>(null);
  const [roleToAssign, setRoleToAssign] = useState<RoleName>("HospitalAdmin");

  // Invite HospitalAdmin modal
  const [inviteOpen, setInviteOpen] = useState(false);
  const [inviteHospitalId, setInviteHospitalId] = useState("");
  const [inviteName, setInviteName] = useState("");
  const [inviteEmail, setInviteEmail] = useState("");

  // Link Verified Entra Identity modal (works for user OR admin membership)
  const [linkTarget, setLinkTarget] = useState<
    | { kind: "membership"; item: PlatformHospitalAdminMembershipItem }
    | { kind: "user"; user: PlatformUserSummary }
    | null
  >(null);
  const [linkOidValue, setLinkOidValue] = useState("");

  // Confirmation dialogs
  const [userConfirm, setUserConfirm] = useState<{
    user: PlatformUserSummary;
    action: UserLifecycleAction;
  } | null>(null);
  const [adminConfirm, setAdminConfirm] = useState<{
    membership: PlatformHospitalAdminMembershipItem;
    action: "activate" | "deactivate" | "revoke";
  } | null>(null);
  const [roleRevokeConfirm, setRoleRevokeConfirm] = useState<{
    userId: number;
    displayName: string;
    role: RoleName;
  } | null>(null);

  const switchTab = (next: PeopleTab) => {
    setActiveTab(next);
    const updated = new URLSearchParams(searchParams);
    updated.set("tab", next);
    setSearchParams(updated, { replace: true });
  };

  // Fetch hospitals list for filter dropdowns & invite modal
  const hospitalsQuery = useQuery({
    queryKey: platformKeys.hospitals({ page: "1", page_size: "100", sort_by: "hospital_name", sort_dir: "asc" }),
    queryFn: () =>
      fetchPlatformHospitals({ page: "1", page_size: "100", sort_by: "hospital_name", sort_dir: "asc" }),
  });

  // Users query
  const userParams: Record<string, string> = {
    page: String(userPage),
    page_size: "15",
    sort_by: userSortBy,
    sort_dir: userSortDir,
  };
  if (userSearch.trim()) userParams.search = userSearch.trim();
  if (roleFilter) userParams.role = roleFilter;
  if (statusFilter) userParams.account_status = statusFilter;
  if (providerFilter) userParams.identity_provider = providerFilter;
  if (hospitalFilter) userParams.hospital_id = hospitalFilter;
  if (linkedFilter) userParams.identity_linked = linkedFilter;

  const usersQuery = useQuery({
    queryKey: platformKeys.users(userParams),
    queryFn: () => fetchPlatformUsers(userParams),
    enabled: activeTab === "users",
  });

  // Hospital Admins query
  const adminParams: Record<string, string> = {
    page: String(adminPage),
    page_size: "15",
    sort_by: adminSortBy,
    sort_dir: adminSortDir,
  };
  if (adminSearch.trim()) adminParams.search = adminSearch.trim();
  if (adminHospitalFilter) adminParams.hospital_id = adminHospitalFilter;
  if (invitationFilter) adminParams.invitation_status = invitationFilter;

  const adminsQuery = useQuery({
    queryKey: platformKeys.hospitalAdmins(adminParams),
    queryFn: () => fetchPlatformHospitalAdmins(adminParams),
    enabled: activeTab === "admins",
  });

  // User Detail Drawer query
  const detailQuery = useQuery({
    queryKey: platformKeys.userDetail(selectedUserId ?? 0),
    queryFn: () => fetchPlatformUserDetail(selectedUserId ?? 0),
    enabled: selectedUserId !== null,
  });

  const invalidatePeople = async (targetUserId?: number) => {
    await Promise.all([
      queryClient.invalidateQueries({ queryKey: platformKeys.usersAll }),
      queryClient.invalidateQueries({ queryKey: platformKeys.hospitalAdminsAll }),
      queryClient.invalidateQueries({ queryKey: platformKeys.dashboardAll }),
      queryClient.invalidateQueries({ queryKey: platformKeys.roles }),
      queryClient.invalidateQueries({ queryKey: platformKeys.notifications }),
      ...(targetUserId
        ? [queryClient.invalidateQueries({ queryKey: platformKeys.userDetail(targetUserId) })]
        : []),
    ]);
  };

  // Mutations
  const userLifecycleMutation = useMutation({
    mutationFn: ({
      userId,
      action,
      reason,
    }: {
      userId: number;
      action: UserLifecycleAction;
      reason?: string;
    }) => {
      if (action === "suspend") return suspendPlatformUser(userId, { reason });
      if (action === "block") return blockPlatformUser(userId, { reason });
      return setPlatformUserActive(userId, action === "activate");
    },
    onSuccess: async (updated) => {
      await invalidatePeople(updated.user_id);
      setUserConfirm(null);
      pushToast({
        tone: "success",
        title: "Account status updated",
        description: `${updated.display_name} is now ${updated.account_status}.`,
      });
    },
    onError: (err) => {
      pushToast({
        tone: "error",
        title: "Account update failed",
        description: extractPlatformError(err, "Unable to update account status."),
      });
    },
  });

  const inviteMutation = useMutation({
    mutationFn: () =>
      invitePlatformHospitalAdmin({
        hospital_id: Number(inviteHospitalId),
        full_name: inviteName.trim(),
        email: inviteEmail.trim(),
      }),
    onSuccess: async (res) => {
      await invalidatePeople();
      setInviteOpen(false);
      setInviteHospitalId("");
      setInviteName("");
      setInviteEmail("");
      pushToast({
        tone: res.email_delivery_status === "delivery_failed" ? "warning" : "success",
        title:
          res.email_delivery_status === "invitation_created"
            ? "HospitalAdmin invitation created"
            : "HospitalAdmin invitation recorded",
        description: `${res.membership.display_name} (${res.invitation_status}) for ${res.membership.hospital_name}. ${res.email_delivery_note}`,
      });
    },
  });

  const linkMutation = useMutation({
    mutationFn: async () => {
      if (!linkTarget) throw new Error("No identity selected.");
      if (linkTarget.kind === "membership") {
        return linkPlatformHospitalAdminIdentity(linkTarget.item.membership_id, {
          external_subject_id: linkOidValue.trim(),
        });
      }
      return linkPlatformUserIdentity(linkTarget.user.user_id, {
        external_subject_id: linkOidValue.trim(),
      });
    },
    onSuccess: async () => {
      const uid = linkTarget?.kind === "user" ? linkTarget.user.user_id : linkTarget?.item.user_id;
      await invalidatePeople(uid);
      setLinkTarget(null);
      setLinkOidValue("");
      pushToast({
        tone: "success",
        title: "Verified Entra identity linked",
        description: "Immutable Entra Object ID bound and account activated.",
      });
    },
  });

  const resendMutation = useMutation({
    mutationFn: (membershipId: number) => resendPlatformHospitalAdminInvitation(membershipId),
    onSuccess: (res) => {
      pushToast({
        tone: "info",
        title: "Invitation resend logged",
        description: `${res.membership.email}: ${res.email_delivery_note}`,
      });
    },
    onError: (err) => {
      pushToast({
        tone: "error",
        title: "Resend failed",
        description: extractPlatformError(err, "Unable to resend invitation."),
      });
    },
  });

  const adminMembershipMutation = useMutation({
    mutationFn: ({
      membershipId,
      action,
    }: {
      membershipId: number;
      action: "activate" | "deactivate" | "revoke";
    }) => {
      if (action === "revoke") return revokePlatformHospitalAdmin(membershipId);
      return setPlatformHospitalAdminActive(membershipId, action === "activate");
    },
    onSuccess: async (updated) => {
      await invalidatePeople(updated.user_id);
      setAdminConfirm(null);
      pushToast({
        tone: "success",
        title: "Membership updated",
        description: `${updated.display_name} (${updated.hospital_code}) is now ${updated.is_active ? "Active" : "Inactive/Revoked"}.`,
      });
    },
    onError: (err) => {
      pushToast({
        tone: "error",
        title: "Membership update failed",
        description: extractPlatformError(err, "Unable to update membership."),
      });
    },
  });

  const assignRoleMutation = useMutation({
    mutationFn: ({ userId, role }: { userId: number; role: RoleName }) =>
      assignPlatformUserRole(userId, { role_name: role }),
    onSuccess: async (updated) => {
      await invalidatePeople(updated.user_id);
      pushToast({
        tone: "success",
        title: "Role assigned",
        description: `Updated roles for ${updated.display_name}.`,
      });
    },
    onError: (err) => {
      pushToast({
        tone: "error",
        title: "Role assignment rejected",
        description: extractPlatformError(err, "Unable to assign role."),
      });
    },
  });

  const revokeRoleMutation = useMutation({
    mutationFn: ({ userId, role }: { userId: number; role: RoleName }) =>
      revokePlatformUserRole(userId, role),
    onSuccess: async (updated) => {
      await invalidatePeople(updated.user_id);
      setRoleRevokeConfirm(null);
      pushToast({
        tone: "success",
        title: "Role revoked",
        description: `Updated roles for ${updated.display_name}.`,
      });
    },
    onError: (err) => {
      pushToast({
        tone: "error",
        title: "Role revocation blocked",
        description: extractPlatformError(err, "Unable to revoke role."),
      });
    },
  });

  const toggleUserSort = (col: string) => {
    if (userSortBy === col) setUserSortDir((d) => (d === "asc" ? "desc" : "asc"));
    else {
      setUserSortBy(col);
      setUserSortDir("asc");
    }
    setUserPage(1);
  };

  const toggleAdminSort = (col: string) => {
    if (adminSortBy === col) setAdminSortDir((d) => (d === "asc" ? "desc" : "asc"));
    else {
      setAdminSortBy(col);
      setAdminSortDir("asc");
    }
    setAdminPage(1);
  };

  const hospitals = hospitalsQuery.data?.items ?? [];
  const hasUserFilters = Boolean(
    userSearch.trim() || roleFilter || statusFilter || providerFilter || hospitalFilter || linkedFilter,
  );
  const hasAdminFilters = Boolean(adminSearch.trim() || adminHospitalFilter || invitationFilter);

  const detail = detailQuery.data;
  const isSelfDetail = detail ? detail.user_id === principal?.user_id : false;

  return (
    <div className="space-y-5">
      <PageHeader
        eyebrow="Identity & Access Governance"
        title="People & Access"
        description="Manage platform user identities, immutable Microsoft Entra ID bindings, HospitalAdmin onboarding, and account lifecycle controls."
        actions={
          <>
            <button
              type="button"
              onClick={() =>
                void (activeTab === "users" ? usersQuery.refetch() : adminsQuery.refetch())
              }
              className="inline-flex items-center gap-1.5 rounded-md border border-slate-200 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50"
            >
              <AdminIcon name="refresh" className="h-3.5 w-3.5" />
              Refresh
            </button>
            <button
              type="button"
              onClick={() => {
                inviteMutation.reset();
                setInviteOpen(true);
              }}
              className="inline-flex items-center gap-1.5 rounded-md bg-indigo-700 px-3.5 py-1.5 text-xs font-semibold text-white shadow-xs hover:bg-indigo-800"
            >
              <AdminIcon name="plus" className="h-3.5 w-3.5" />
              Invite HospitalAdmin
            </button>
          </>
        }
      />

      <SegmentedTabs
        tabs={[
          {
            id: "users",
            label: "All Users & Identities",
            count: usersQuery.data?.total,
            icon: "users",
          },
          {
            id: "admins",
            label: "Hospital Administrators & Onboarding",
            count: adminsQuery.data?.total,
            icon: "userCheck",
          },
        ]}
        activeTab={activeTab}
        onChange={switchTab}
        ariaLabel="People and access views"
      />

      {/* TAB 1: ALL USERS & IDENTITIES */}
      {activeTab === "users" && (
        <div className="mc-tab-enter space-y-4">
          <FilterBar
            searchValue={userSearch}
            onSearchChange={(val) => {
              setUserSearch(val);
              setUserPage(1);
            }}
            searchLabel="Search users"
            searchPlaceholder="Search by name, email, Entra Object ID, role, or hospital..."
            hasActiveFilters={hasUserFilters}
            onReset={() => {
              setUserSearch("");
              setRoleFilter("");
              setStatusFilter("");
              setProviderFilter("");
              setHospitalFilter("");
              setLinkedFilter("");
              setUserPage(1);
            }}
          >
            <select
              aria-label="Filter users by role"
              value={roleFilter}
              onChange={(e) => {
                setRoleFilter(e.target.value);
                setUserPage(1);
              }}
              className="rounded-md border border-slate-200 bg-white px-2.5 py-1.5 text-xs font-medium text-slate-700"
            >
              <option value="">All roles</option>
              {CANONICAL_ROLES.map((r) => (
                <option key={r} value={r}>
                  {r}
                </option>
              ))}
            </select>
            <select
              aria-label="Filter users by account status"
              value={statusFilter}
              onChange={(e) => {
                setStatusFilter(e.target.value);
                setUserPage(1);
              }}
              className="rounded-md border border-slate-200 bg-white px-2.5 py-1.5 text-xs font-medium text-slate-700"
            >
              <option value="">All statuses</option>
              <option value="Active">Active</option>
              <option value="Pending">Pending</option>
              <option value="Disabled">Disabled</option>
            </select>
            <select
              aria-label="Filter users by hospital"
              value={hospitalFilter}
              onChange={(e) => {
                setHospitalFilter(e.target.value);
                setUserPage(1);
              }}
              className="rounded-md border border-slate-200 bg-white px-2.5 py-1.5 text-xs font-medium text-slate-700"
            >
              <option value="">All hospitals</option>
              {hospitals.map((h) => (
                <option key={h.hospital_id} value={String(h.hospital_id)}>
                  {h.hospital_name}
                </option>
              ))}
            </select>
            <select
              aria-label="Filter users by provider"
              value={providerFilter}
              onChange={(e) => {
                setProviderFilter(e.target.value);
                setUserPage(1);
              }}
              className="rounded-md border border-slate-200 bg-white px-2.5 py-1.5 text-xs font-medium text-slate-700"
            >
              <option value="">All providers</option>
              <option value="EntraID">EntraID (Workforce)</option>
              <option value="EntraExternalID">EntraExternalID (Patient)</option>
            </select>
            <select
              aria-label="Filter users by identity linkage"
              value={linkedFilter}
              onChange={(e) => {
                setLinkedFilter(e.target.value);
                setUserPage(1);
              }}
              className="rounded-md border border-slate-200 bg-white px-2.5 py-1.5 text-xs font-medium text-slate-700"
            >
              <option value="">All identity states</option>
              <option value="true">Linked OID</option>
              <option value="false">Pending Identity Link</option>
            </select>
          </FilterBar>

          {usersQuery.isLoading ? (
            <TableSkeleton rows={6} cols={6} />
          ) : usersQuery.isError ? (
            <ErrorState
              title="Unable to load user directory"
              description={extractPlatformError(usersQuery.error, "Failed to load platform users.")}
              onRetry={() => void usersQuery.refetch()}
            />
          ) : !usersQuery.data || usersQuery.data.items.length === 0 ? (
            <EmptyState
              icon="users"
              title="No matching user accounts"
              description="Adjust your search query or filters to inspect provisioned accounts."
            />
          ) : (
            <div className="overflow-hidden rounded-lg border border-slate-200/90 bg-white shadow-[0_1px_2px_rgba(15,23,42,0.04)]">
              <div className="overflow-x-auto">
                <table className="min-w-full divide-y divide-slate-200 text-left text-sm">
                  <thead className="bg-slate-50/90">
                    <tr>
                      <th className="px-4 py-3">
                        <SortableHeader
                          label="Person"
                          active={userSortBy === "display_name"}
                          direction={userSortDir}
                          onClick={() => toggleUserSort("display_name")}
                        />
                      </th>
                      <th className="px-4 py-3 text-[11px] font-semibold uppercase tracking-wider text-slate-500">
                        Identity Key (Immutable)
                      </th>
                      <th className="px-4 py-3 text-[11px] font-semibold uppercase tracking-wider text-slate-500">
                        Roles &amp; Scope
                      </th>
                      <th className="px-4 py-3">
                        <SortableHeader
                          label="Status"
                          active={userSortBy === "account_status"}
                          direction={userSortDir}
                          onClick={() => toggleUserSort("account_status")}
                        />
                      </th>
                      <th className="px-4 py-3">
                        <SortableHeader
                          label="Created"
                          active={userSortBy === "created_at"}
                          direction={userSortDir}
                          onClick={() => toggleUserSort("created_at")}
                        />
                      </th>
                      <th className="px-4 py-3 text-right text-[11px] font-semibold uppercase tracking-wider text-slate-500">
                        Actions
                      </th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {usersQuery.data.items.map((u) => {
                      const isSelf = u.user_id === principal?.user_id;
                      return (
                        <tr key={u.user_id} className="transition-colors hover:bg-slate-50/70">
                          <td className="px-4 py-3">
                            <div className="flex items-center gap-2">
                              <button
                                type="button"
                                onClick={() => setSelectedUserId(u.user_id)}
                                className="text-left font-semibold text-slate-900 hover:text-indigo-700 hover:underline"
                              >
                                {u.display_name}
                              </button>
                              {isSelf && (
                                <span className="rounded bg-slate-100 px-1.5 py-0.5 text-[10px] font-semibold text-slate-600">
                                  You
                                </span>
                              )}
                            </div>
                            <p className="mt-0.5 text-xs text-slate-500">{u.email || "—"}</p>
                          </td>
                          <td className="px-4 py-3">
                            <p className="text-xs font-medium text-slate-700">
                              {u.identity_provider}
                            </p>
                            {u.identity_linked ? (
                              <p
                                className="mt-0.5 max-w-[190px] truncate font-mono text-[11px] text-slate-500"
                                title={u.external_subject_id}
                              >
                                {u.external_subject_id || "Verified OID"}
                              </p>
                            ) : (
                              <SemanticBadge tone="warning" className="mt-0.5">
                                Pending Entra Link
                              </SemanticBadge>
                            )}
                          </td>
                          <td className="px-4 py-3">
                            <div className="flex flex-wrap gap-1">
                              {u.roles.length === 0 ? (
                                <span className="text-xs text-slate-400">No active role</span>
                              ) : (
                                u.roles.map((r) => (
                                  <SemanticBadge key={r} showDot={false}>
                                    {r}
                                  </SemanticBadge>
                                ))
                              )}
                            </div>
                            {(u.hospital_count ?? 0) > 0 && (
                              <p className="mt-1 text-[11px] text-slate-500">
                                {formatNumber(u.hospital_count)}{" "}
                                {u.hospital_count === 1 ? "hospital" : "hospitals"}
                              </p>
                            )}
                          </td>
                          <td className="px-4 py-3">
                            <SemanticBadge>{u.account_status}</SemanticBadge>
                          </td>
                          <td className="whitespace-nowrap px-4 py-3 text-xs tabular-nums text-slate-500">
                            {formatDateTime(u.created_at)}
                          </td>
                          <td className="whitespace-nowrap px-4 py-3 text-right">
                            <div className="inline-flex items-center gap-1">
                              <button
                                type="button"
                                onClick={() => setSelectedUserId(u.user_id)}
                                className="rounded-md px-2 py-1 text-xs font-semibold text-indigo-700 hover:bg-indigo-50"
                              >
                                Inspect
                              </button>
                              {!u.identity_linked && (
                                <button
                                  type="button"
                                  onClick={() => {
                                    linkMutation.reset();
                                    setLinkOidValue("");
                                    setLinkTarget({ kind: "user", user: u });
                                  }}
                                  className="rounded-md px-2 py-1 text-xs font-medium text-teal-700 hover:bg-teal-50"
                                >
                                  Link ID
                                </button>
                              )}
                              {!isSelf &&
                                (u.is_active ? (
                                  <>
                                    <button
                                      type="button"
                                      onClick={() =>
                                        setUserConfirm({ user: u, action: "suspend" })
                                      }
                                      className="rounded-md px-2 py-1 text-xs font-medium text-amber-700 hover:bg-amber-50"
                                    >
                                      Suspend
                                    </button>
                                    <button
                                      type="button"
                                      onClick={() =>
                                        setUserConfirm({ user: u, action: "block" })
                                      }
                                      className="rounded-md px-2 py-1 text-xs font-medium text-rose-700 hover:bg-rose-50"
                                    >
                                      Block
                                    </button>
                                  </>
                                ) : (
                                  <button
                                    type="button"
                                    disabled={!u.identity_linked}
                                    onClick={() =>
                                      setUserConfirm({ user: u, action: "activate" })
                                    }
                                    title={
                                      !u.identity_linked
                                        ? "Link a verified Entra Object ID before activating"
                                        : undefined
                                    }
                                    className="rounded-md px-2 py-1 text-xs font-semibold text-emerald-700 hover:bg-emerald-50 disabled:cursor-not-allowed disabled:opacity-40"
                                  >
                                    Activate
                                  </button>
                                ))}
                            </div>
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
              <PaginationBar
                page={usersQuery.data.page}
                totalPages={usersQuery.data.total_pages}
                total={usersQuery.data.total}
                pageSize={usersQuery.data.page_size}
                onPageChange={setUserPage}
              />
            </div>
          )}
        </div>
      )}

      {/* TAB 2: HOSPITAL ADMINISTRATORS & ONBOARDING */}
      {activeTab === "admins" && (
        <div className="mc-tab-enter space-y-4">
          <FilterBar
            searchValue={adminSearch}
            onSearchChange={(val) => {
              setAdminSearch(val);
              setAdminPage(1);
            }}
            searchLabel="Search hospital administrators"
            searchPlaceholder="Search by administrator name, email, or hospital..."
            hasActiveFilters={hasAdminFilters}
            onReset={() => {
              setAdminSearch("");
              setAdminHospitalFilter("");
              setInvitationFilter("");
              setAdminPage(1);
            }}
          >
            <select
              aria-label="Filter administrators by hospital"
              value={adminHospitalFilter}
              onChange={(e) => {
                setAdminHospitalFilter(e.target.value);
                setAdminPage(1);
              }}
              className="rounded-md border border-slate-200 bg-white px-2.5 py-1.5 text-xs font-medium text-slate-700"
            >
              <option value="">All hospitals</option>
              {hospitals.map((h) => (
                <option key={h.hospital_id} value={String(h.hospital_id)}>
                  {h.hospital_name}
                </option>
              ))}
            </select>
            <select
              aria-label="Filter by onboarding status"
              value={invitationFilter}
              onChange={(e) => {
                setInvitationFilter(e.target.value);
                setAdminPage(1);
              }}
              className="rounded-md border border-slate-200 bg-white px-2.5 py-1.5 text-xs font-medium text-slate-700"
            >
              <option value="">All onboarding states</option>
              <option value="Active">Active</option>
              <option value="PendingInvitation">Pending Invitation</option>
              <option value="Suspended">Suspended / Revoked</option>
            </select>
          </FilterBar>

          {adminsQuery.isLoading ? (
            <TableSkeleton rows={6} cols={5} />
          ) : adminsQuery.isError ? (
            <ErrorState
              title="Unable to load HospitalAdmin memberships"
              description={extractPlatformError(
                adminsQuery.error,
                "Failed to load administrator memberships.",
              )}
              onRetry={() => void adminsQuery.refetch()}
            />
          ) : !adminsQuery.data || adminsQuery.data.items.length === 0 ? (
            <EmptyState
              icon="userCheck"
              title="No HospitalAdmin memberships found"
              description="Invite a Hospital Administrator to assign hospital-scoped governance access."
              action={
                <button
                  type="button"
                  onClick={() => {
                    inviteMutation.reset();
                    setInviteOpen(true);
                  }}
                  className="inline-flex items-center gap-1.5 rounded-md bg-indigo-700 px-3.5 py-2 text-xs font-semibold text-white hover:bg-indigo-800"
                >
                  <AdminIcon name="plus" className="h-3.5 w-3.5" />
                  Invite HospitalAdmin
                </button>
              }
            />
          ) : (
            <div className="overflow-hidden rounded-lg border border-slate-200/90 bg-white shadow-[0_1px_2px_rgba(15,23,42,0.04)]">
              <div className="overflow-x-auto">
                <table className="min-w-full divide-y divide-slate-200 text-left text-sm">
                  <thead className="bg-slate-50/90">
                    <tr>
                      <th className="px-4 py-3">
                        <SortableHeader
                          label="Administrator"
                          active={adminSortBy === "display_name"}
                          direction={adminSortDir}
                          onClick={() => toggleAdminSort("display_name")}
                        />
                      </th>
                      <th className="px-4 py-3">
                        <SortableHeader
                          label="Hospital Scope"
                          active={adminSortBy === "hospital_name"}
                          direction={adminSortDir}
                          onClick={() => toggleAdminSort("hospital_name")}
                        />
                      </th>
                      <th className="px-4 py-3 text-[11px] font-semibold uppercase tracking-wider text-slate-500">
                        Identity Linkage
                      </th>
                      <th className="px-4 py-3 text-[11px] font-semibold uppercase tracking-wider text-slate-500">
                        Onboarding Status
                      </th>
                      <th className="px-4 py-3 text-right text-[11px] font-semibold uppercase tracking-wider text-slate-500">
                        Actions
                      </th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {adminsQuery.data.items.map((m) => (
                      <tr key={m.membership_id} className="transition-colors hover:bg-slate-50/70">
                        <td className="px-4 py-3">
                          <button
                            type="button"
                            onClick={() => setSelectedUserId(m.user_id)}
                            className="text-left font-semibold text-slate-900 hover:text-indigo-700 hover:underline"
                          >
                            {m.display_name}
                          </button>
                          <p className="mt-0.5 text-xs text-slate-500">{m.email}</p>
                        </td>
                        <td className="px-4 py-3">
                          <Link
                            to={`/platform/hospitals/${m.hospital_id}`}
                            className="font-medium text-slate-900 hover:text-indigo-700 hover:underline"
                          >
                            {m.hospital_name}
                          </Link>
                          <p className="font-mono text-[11px] text-slate-500">{m.hospital_code}</p>
                        </td>
                        <td className="px-4 py-3">
                          <SemanticBadge tone={m.identity_linked ? "success" : "warning"}>
                            {m.identity_linked ? "Entra OID Linked" : "Pending Link"}
                          </SemanticBadge>
                        </td>
                        <td className="px-4 py-3">
                          <div className="flex flex-wrap items-center gap-1.5">
                            <SemanticBadge>
                              {m.invitation_status === "PendingInvitation"
                                ? "Pending Invitation"
                                : m.invitation_status}
                            </SemanticBadge>
                            {m.delivery_status && (
                              <SemanticBadge
                                tone={
                                  m.delivery_status === "membership_active"
                                    ? "success"
                                    : m.delivery_status === "delivery_failed"
                                      ? "danger"
                                      : m.delivery_status === "not_configured"
                                        ? "neutral"
                                        : "info"
                                }
                              >
                                {m.delivery_status === "invitation_created"
                                  ? "Invitation Created (Graph)"
                                  : m.delivery_status === "membership_active"
                                    ? "Membership Active"
                                    : m.delivery_status === "delivery_failed"
                                      ? "Delivery Failed"
                                      : m.delivery_status === "invitation_redeemed"
                                        ? "Redeemed"
                                        : m.delivery_status === "account_provisioned"
                                          ? "Account Provisioned"
                                          : m.delivery_status === "graph_request_accepted"
                                            ? "Request Accepted"
                                            : "Not Configured"}
                              </SemanticBadge>
                            )}
                          </div>
                          {m.delivery_detail && (
                            <p className="mt-1 max-w-xs truncate text-[11px] text-slate-500" title={m.delivery_detail}>
                              {m.delivery_detail}
                            </p>
                          )}
                        </td>
                        <td className="whitespace-nowrap px-4 py-3 text-right">
                          <div className="inline-flex items-center gap-1">
                            {!m.identity_linked && (
                              <>
                                <button
                                  type="button"
                                  onClick={() => {
                                    linkMutation.reset();
                                    setLinkOidValue("");
                                    setLinkTarget({ kind: "membership", item: m });
                                  }}
                                  className="rounded-md px-2 py-1 text-xs font-semibold text-indigo-700 hover:bg-indigo-50"
                                >
                                  Link Entra ID
                                </button>
                                <button
                                  type="button"
                                  onClick={() => resendMutation.mutate(m.membership_id)}
                                  className="rounded-md px-2 py-1 text-xs font-medium text-slate-700 hover:bg-slate-100"
                                >
                                  Resend
                                </button>
                              </>
                            )}
                            {m.identity_linked && (
                              <button
                                type="button"
                                onClick={() =>
                                  setAdminConfirm({
                                    membership: m,
                                    action: m.is_active ? "deactivate" : "activate",
                                  })
                                }
                                className="rounded-md px-2 py-1 text-xs font-medium text-amber-700 hover:bg-amber-50"
                              >
                                {m.is_active ? "Suspend" : "Activate"}
                              </button>
                            )}
                            {(m.is_active || !m.identity_linked) && (
                              <button
                                type="button"
                                onClick={() =>
                                  setAdminConfirm({ membership: m, action: "revoke" })
                                }
                                className="rounded-md px-2 py-1 text-xs font-medium text-rose-700 hover:bg-rose-50"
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
              <PaginationBar
                page={adminsQuery.data.page}
                totalPages={adminsQuery.data.total_pages}
                total={adminsQuery.data.total}
                pageSize={adminsQuery.data.page_size}
                onPageChange={setAdminPage}
              />
            </div>
          )}
        </div>
      )}

      {/* User Profile & Identity Inspector Drawer */}
      <DetailDrawer
        open={selectedUserId !== null}
        title={detail?.display_name ?? `User #${selectedUserId}`}
        subtitle={detail?.email || undefined}
        badge={detail ? <SemanticBadge>{detail.account_status}</SemanticBadge> : undefined}
        onClose={() => setSelectedUserId(null)}
        width="xl"
      >
        {detailQuery.isLoading ? (
          <TableSkeleton rows={4} cols={2} />
        ) : detailQuery.isError ? (
          <ErrorState
            title="Unable to load user profile"
            description={extractPlatformError(detailQuery.error, "Failed to load user details.")}
            onRetry={() => void detailQuery.refetch()}
          />
        ) : detail ? (
          <div className="space-y-6">
            {/* Identity Linkage Card */}
            <section className="rounded-lg border border-slate-200 bg-slate-50/70 p-4">
              <div className="flex items-center justify-between gap-2">
                <h4 className="text-xs font-semibold uppercase tracking-wider text-slate-600">
                  Identity Provider Linkage
                </h4>
                <SemanticBadge tone={detail.identity_linked ? "success" : "warning"}>
                  {detail.identity_linked ? "Verified Immutable ID" : "Pending Identity Link"}
                </SemanticBadge>
              </div>
              <dl className="mt-3 grid grid-cols-1 gap-3 text-xs sm:grid-cols-2">
                <div>
                  <dt className="text-slate-500">Provider</dt>
                  <dd className="mt-0.5 font-semibold text-slate-900">
                    {detail.identity_provider}
                  </dd>
                </div>
                <div>
                  <dt className="text-slate-500">External Subject ID (oid / sub)</dt>
                  <dd className="mt-0.5 break-all font-mono text-[11px] text-slate-800">
                    {detail.external_subject_id || "—"}
                  </dd>
                </div>
                <div>
                  <dt className="text-slate-500">Account Created</dt>
                  <dd className="mt-0.5 tabular-nums text-slate-800">
                    {formatDateTime(detail.created_at)}
                  </dd>
                </div>
                <div>
                  <dt className="text-slate-500">Last Audited Activity</dt>
                  <dd className="mt-0.5 tabular-nums text-slate-800">
                    {detail.last_activity_at
                      ? formatDateTime(detail.last_activity_at)
                      : "No recorded activity"}
                  </dd>
                </div>
              </dl>
              {!detail.last_sign_in_supported && (
                <p className="mt-2.5 text-[11px] text-slate-500">
                  Note: Microsoft Entra interactive sign-in timestamps are not persisted in{" "}
                  <code className="rounded bg-slate-200/70 px-1">UserAccount</code>; activity above
                  reflects audited API actions.
                </p>
              )}
              <div className="mt-3 flex flex-wrap gap-2">
                {!detail.identity_linked && (
                  <button
                    type="button"
                    onClick={() => {
                      linkMutation.reset();
                      setLinkOidValue("");
                      setLinkTarget({ kind: "user", user: detail });
                    }}
                    className="inline-flex items-center gap-1 rounded-md bg-indigo-700 px-3 py-1.5 text-xs font-semibold text-white hover:bg-indigo-800"
                  >
                    <AdminIcon name="link" className="h-3.5 w-3.5" />
                    Link Verified Entra ID
                  </button>
                )}
                {!isSelfDetail &&
                  (detail.is_active ? (
                    <>
                      <button
                        type="button"
                        onClick={() => setUserConfirm({ user: detail, action: "suspend" })}
                        className="rounded-md border border-amber-300 bg-amber-50 px-3 py-1.5 text-xs font-semibold text-amber-800 hover:bg-amber-100"
                      >
                        Suspend Account
                      </button>
                      <button
                        type="button"
                        onClick={() => setUserConfirm({ user: detail, action: "block" })}
                        className="rounded-md bg-rose-700 px-3 py-1.5 text-xs font-semibold text-white hover:bg-rose-800"
                      >
                        Block Login &amp; Revoke Sessions
                      </button>
                    </>
                  ) : (
                    <button
                      type="button"
                      disabled={!detail.identity_linked}
                      onClick={() => setUserConfirm({ user: detail, action: "activate" })}
                      className="rounded-md bg-emerald-700 px-3 py-1.5 text-xs font-semibold text-white hover:bg-emerald-800 disabled:opacity-45"
                    >
                      Activate Account
                    </button>
                  ))}
              </div>
            </section>

            {/* Assigned Roles & Authorized Role Governance */}
            <section className="rounded-lg border border-slate-200 bg-white p-4">
              <h4 className="text-xs font-semibold uppercase tracking-wider text-slate-600">
                Assigned Canonical Roles
              </h4>
              <div className="mt-3 flex flex-wrap gap-2">
                {detail.roles.length === 0 ? (
                  <p className="text-xs text-slate-500">No active roles assigned.</p>
                ) : (
                  detail.roles.map((role) => (
                    <span
                      key={role}
                      className="inline-flex items-center gap-1.5 rounded-md border border-slate-200 bg-slate-50 px-2.5 py-1 text-xs font-semibold text-slate-800"
                    >
                      <span>{role}</span>
                      {!isSelfDetail && (
                        <button
                          type="button"
                          aria-label={`Revoke ${role} role`}
                          onClick={() =>
                            setRoleRevokeConfirm({
                              userId: detail.user_id,
                              displayName: detail.display_name,
                              role: role as RoleName,
                            })
                          }
                          className="rounded p-0.5 text-slate-400 hover:bg-rose-100 hover:text-rose-700"
                        >
                          <AdminIcon name="close" className="h-3 w-3" />
                        </button>
                      )}
                    </span>
                  ))
                )}
              </div>
              {isSelfDetail ? (
                <p className="mt-3 text-[11px] text-amber-800">
                  Self-modification protection: you cannot grant or revoke roles on your own account.
                </p>
              ) : (
                <div className="mt-3 flex flex-wrap items-center gap-2 border-t border-slate-100 pt-3">
                  <select
                    aria-label="Role to assign"
                    value={roleToAssign}
                    onChange={(e) => setRoleToAssign(e.target.value as RoleName)}
                    className="rounded-md border border-slate-200 bg-white px-2.5 py-1.5 text-xs font-medium text-slate-700"
                  >
                    {CANONICAL_ROLES.filter((r) => !detail.roles.includes(r)).map((r) => (
                      <option key={r} value={r}>
                        {r}
                      </option>
                    ))}
                  </select>
                  <button
                    type="button"
                    disabled={
                      assignRoleMutation.isPending ||
                      CANONICAL_ROLES.every((r) => detail.roles.includes(r))
                    }
                    onClick={() =>
                      assignRoleMutation.mutate({ userId: detail.user_id, role: roleToAssign })
                    }
                    className="rounded-md border border-indigo-200 bg-indigo-50 px-3 py-1.5 text-xs font-semibold text-indigo-800 hover:bg-indigo-100 disabled:opacity-45"
                  >
                    Assign Role
                  </button>
                </div>
              )}
            </section>

            {/* Hospital Memberships (All Roles) */}
            <section className="rounded-lg border border-slate-200 bg-white p-4">
              <h4 className="text-xs font-semibold uppercase tracking-wider text-slate-600">
                Hospital Memberships ({(detail.all_memberships ?? detail.memberships).length})
              </h4>
              {(detail.all_memberships ?? []).length === 0 && detail.memberships.length === 0 ? (
                <p className="mt-2 text-xs text-slate-500">No hospital memberships assigned.</p>
              ) : (
                <ul className="mt-3 space-y-2">
                  {(detail.all_memberships ?? []).map((m) => (
                    <li
                      key={m.membership_id}
                      className="flex items-center justify-between gap-3 rounded-md border border-slate-100 bg-slate-50/70 px-3 py-2 text-xs"
                    >
                      <div>
                        <Link
                          to={`/platform/hospitals/${m.hospital_id}`}
                          onClick={() => setSelectedUserId(null)}
                          className="font-semibold text-slate-900 hover:text-indigo-700 hover:underline"
                        >
                          {m.hospital_name}
                        </Link>
                        <p className="text-[11px] text-slate-500">
                          {m.hospital_code} · Role: {m.role_name}
                        </p>
                      </div>
                      <SemanticBadge>{m.is_active ? "Active" : "Inactive"}</SemanticBadge>
                    </li>
                  ))}
                </ul>
              )}
            </section>

            {/* Audit History */}
            <section className="rounded-lg border border-slate-200 bg-white p-4">
              <h4 className="text-xs font-semibold uppercase tracking-wider text-slate-600">
                Recent Audit History ({detail.audit_history.length})
              </h4>
              {detail.audit_history.length === 0 ? (
                <p className="mt-2 text-xs text-slate-500">No audit events recorded for this user.</p>
              ) : (
                <ul className="mt-3 divide-y divide-slate-100">
                  {detail.audit_history.slice(0, 10).map((ev) => (
                    <li key={ev.audit_event_id} className="py-2.5 text-xs">
                      <div className="flex items-center justify-between gap-2">
                        <span className="font-semibold text-slate-900">{ev.event_type}</span>
                        <span className="tabular-nums text-[11px] text-slate-400">
                          {formatDateTime(ev.occurred_at)}
                        </span>
                      </div>
                      <p className="mt-0.5 text-slate-600">{ev.event_summary}</p>
                    </li>
                  ))}
                </ul>
              )}
            </section>
          </div>
        ) : null}
      </DetailDrawer>

      {/* Invite HospitalAdmin Modal */}
      <FormModal
        open={inviteOpen}
        title="Invite Hospital Administrator"
        description="Sends a Microsoft Entra ID B2B invitation for HospitalAdmin access. Authentication is handled by Microsoft Entra ID."
        errorMessage={
          inviteMutation.isError
            ? extractPlatformError(inviteMutation.error, "Unable to invite administrator.")
            : null
        }
        onClose={() => setInviteOpen(false)}
      >
        <form
          onSubmit={(e) => {
            e.preventDefault();
            inviteMutation.mutate();
          }}
          className="space-y-4"
        >
          <div>
            <label htmlFor="people_inv_name" className="block text-xs font-semibold text-slate-700">
              Full Name <span className="text-rose-600">*</span>
            </label>
            <input
              id="people_inv_name"
              required
              minLength={2}
              value={inviteName}
              onChange={(e) => setInviteName(e.target.value)}
              className="mt-1 w-full rounded-md border border-slate-300 px-3 py-2 text-sm"
            />
          </div>
          <div>
            <label htmlFor="people_inv_email" className="block text-xs font-semibold text-slate-700">
              Email Address <span className="text-rose-600">*</span>
            </label>
            <input
              id="people_inv_email"
              type="email"
              required
              placeholder="name@hospital.org or personal@outlook.com"
              value={inviteEmail}
              onChange={(e) => setInviteEmail(e.target.value)}
              className="mt-1 w-full rounded-md border border-slate-300 px-3 py-2 text-sm"
            />
            <p className="mt-1 text-[11px] text-slate-500">
              Personal and official email addresses are supported according to Microsoft Entra tenant policy.
            </p>
          </div>
          <div>
            <label htmlFor="people_inv_hosp" className="block text-xs font-semibold text-slate-700">
              Hospital <span className="text-rose-600">*</span>
            </label>
            <select
              id="people_inv_hosp"
              required
              value={inviteHospitalId}
              onChange={(e) => setInviteHospitalId(e.target.value)}
              className="mt-1 w-full rounded-md border border-slate-300 bg-white px-3 py-2 text-sm"
            >
              <option value="">Select hospital...</option>
              {hospitals.map((h) => (
                <option key={h.hospital_id} value={h.hospital_id}>
                  {h.hospital_name} ({h.hospital_code})
                </option>
              ))}
            </select>
          </div>
          <div className="rounded-md border border-slate-200 bg-slate-50/80 p-3 text-xs text-slate-700">
            <div className="flex items-center justify-between gap-2">
              <span className="font-semibold text-slate-800">Assigned Role (Fixed)</span>
              <SemanticBadge tone="indigo">HospitalAdmin</SemanticBadge>
            </div>
            <p className="mt-1.5 text-[11px] leading-relaxed text-slate-600">
              Authentication is handled by Microsoft Entra ID. MediConnect never generates or emails
              passwords, and hospital access activates only after Entra identity verification.
            </p>
          </div>
          <div className="flex justify-end gap-2 border-t border-slate-100 pt-4">
            <button
              type="button"
              onClick={() => setInviteOpen(false)}
              className="rounded-md border border-slate-300 px-4 py-2 text-xs font-semibold text-slate-700"
            >
              Cancel
            </button>
            <button
              type="submit"
              disabled={inviteMutation.isPending}
              className="rounded-md bg-indigo-700 px-4 py-2 text-xs font-semibold text-white hover:bg-indigo-800 disabled:opacity-50"
            >
              {inviteMutation.isPending ? "Recording..." : "Send Invitation"}
            </button>
          </div>
        </form>
      </FormModal>

      {/* Link Verified Identity Modal */}
      <FormModal
        open={linkTarget !== null}
        title="Link Verified Entra Identity"
        description={
          linkTarget
            ? `Bind an immutable Microsoft Entra Object ID (oid) for ${
                linkTarget.kind === "membership"
                  ? `${linkTarget.item.display_name} (${linkTarget.item.email})`
                  : `${linkTarget.user.display_name} (${linkTarget.user.email})`
              }.`
            : undefined
        }
        errorMessage={
          linkMutation.isError
            ? extractPlatformError(linkMutation.error, "Unable to link Entra Object ID.")
            : null
        }
        onClose={() => setLinkTarget(null)}
      >
        <form
          onSubmit={(e) => {
            e.preventDefault();
            linkMutation.mutate();
          }}
          className="space-y-4"
        >
          <div>
            <label htmlFor="people_link_oid" className="block text-xs font-semibold text-slate-700">
              Immutable Entra Object ID (oid) <span className="text-rose-600">*</span>
            </label>
            <input
              id="people_link_oid"
              required
              minLength={6}
              value={linkOidValue}
              onChange={(e) => setLinkOidValue(e.target.value)}
              placeholder="xxxxxxxx-xxxx-xxxx-xxxx-xxxxxxxxxxxx"
              className="mt-1 w-full rounded-md border border-slate-300 px-3 py-2 font-mono text-xs"
            />
          </div>
          <div className="flex justify-end gap-2 border-t border-slate-100 pt-4">
            <button
              type="button"
              onClick={() => setLinkTarget(null)}
              className="rounded-md border border-slate-300 px-4 py-2 text-xs font-semibold text-slate-700"
            >
              Cancel
            </button>
            <button
              type="submit"
              disabled={linkMutation.isPending}
              className="rounded-md bg-indigo-700 px-4 py-2 text-xs font-semibold text-white hover:bg-indigo-800 disabled:opacity-50"
            >
              {linkMutation.isPending ? "Linking..." : "Link & Activate"}
            </button>
          </div>
        </form>
      </FormModal>

      {/* Account Lifecycle Confirm Dialog */}
      <ConfirmDialog
        open={userConfirm !== null}
        title={
          userConfirm?.action === "block"
            ? `Block Login for ${userConfirm.user.display_name}`
            : userConfirm?.action === "suspend"
              ? `Suspend ${userConfirm.user.display_name}`
              : userConfirm?.action === "activate"
                ? `Activate ${userConfirm.user.display_name}`
                : `Deactivate ${userConfirm?.user.display_name ?? ""}`
        }
        description={
          userConfirm
            ? `Confirm updating account status for ${userConfirm.user.display_name} (${userConfirm.user.email})?`
            : ""
        }
        consequence={
          userConfirm?.action === "block"
            ? "Disables the login account immediately and deactivates all active hospital memberships. Recorded as a security event."
            : userConfirm?.action === "suspend"
              ? "Disables sign-in access immediately while retaining existing membership configuration for later review."
              : "Restores Active login status for this verified identity."
        }
        tone={
          userConfirm?.action === "block"
            ? "danger"
            : userConfirm?.action === "suspend" || userConfirm?.action === "deactivate"
              ? "warning"
              : "primary"
        }
        confirmLabel={
          userConfirm?.action === "block"
            ? "Block Login"
            : userConfirm?.action === "suspend"
              ? "Suspend Account"
              : "Confirm"
        }
        reasonLabel={
          userConfirm && (userConfirm.action === "block" || userConfirm.action === "suspend")
            ? "Audit Reason (optional)"
            : undefined
        }
        pending={userLifecycleMutation.isPending}
        onCancel={() => setUserConfirm(null)}
        onConfirm={(reason) => {
          if (!userConfirm) return;
          userLifecycleMutation.mutate({
            userId: userConfirm.user.user_id,
            action: userConfirm.action,
            reason,
          });
        }}
      />

      {/* HospitalAdmin Membership Confirm Dialog */}
      <ConfirmDialog
        open={adminConfirm !== null}
        title={
          adminConfirm?.action === "revoke"
            ? "Revoke HospitalAdmin Membership"
            : adminConfirm?.action === "deactivate"
              ? "Suspend HospitalAdmin Membership"
              : "Activate HospitalAdmin Membership"
        }
        description={
          adminConfirm
            ? `${adminConfirm.membership.display_name} at ${adminConfirm.membership.hospital_name} (${adminConfirm.membership.hospital_code}).`
            : ""
        }
        consequence={
          adminConfirm?.action === "revoke"
            ? "Immediately terminates HospitalAdmin access to this hospital tenant and writes an immutable revocation audit event."
            : adminConfirm?.action === "deactivate"
              ? "Temporarily suspends hospital workspace access for this membership."
              : "Enables HospitalAdmin access for this verified Entra identity."
        }
        tone={
          adminConfirm?.action === "revoke"
            ? "danger"
            : adminConfirm?.action === "deactivate"
              ? "warning"
              : "primary"
        }
        confirmLabel={
          adminConfirm?.action === "revoke"
            ? "Revoke Membership"
            : adminConfirm?.action === "deactivate"
              ? "Suspend Membership"
              : "Activate Membership"
        }
        pending={adminMembershipMutation.isPending}
        onCancel={() => setAdminConfirm(null)}
        onConfirm={() => {
          if (!adminConfirm) return;
          adminMembershipMutation.mutate({
            membershipId: adminConfirm.membership.membership_id,
            action: adminConfirm.action,
          });
        }}
      />

      {/* Role Revocation Confirm Dialog */}
      <ConfirmDialog
        open={roleRevokeConfirm !== null}
        title={`Revoke ${roleRevokeConfirm?.role ?? ""} Role`}
        description={
          roleRevokeConfirm
            ? `Remove the ${roleRevokeConfirm.role} role from ${roleRevokeConfirm.displayName}?`
            : ""
        }
        consequence="Deactivates this role immediately and deactivates any hospital-scoped memberships tied to this role. The last active SuperAdmin cannot be removed."
        tone="danger"
        confirmLabel="Revoke Role"
        pending={revokeRoleMutation.isPending}
        onCancel={() => setRoleRevokeConfirm(null)}
        onConfirm={() => {
          if (!roleRevokeConfirm) return;
          revokeRoleMutation.mutate({
            userId: roleRevokeConfirm.userId,
            role: roleRevokeConfirm.role,
          });
        }}
      />
    </div>
  );
}
