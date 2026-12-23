import { ApiRequestError } from "@mediconnect/api-client";
import type {
  HospitalStaffMemberItem,
  HospitalStaffRole,
} from "@mediconnect/shared-types";
import { useTenantContext } from "@mediconnect/ui";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";
import { AdminIcon } from "../../components/AdminIcon";
import {
  CardGridSkeleton,
  ConfirmDialog,
  EmptyState,
  ErrorState,
  FilterBar,
  FormModal,
  formatDateTime,
  KpiCard,
  PageHeader,
  PaginationBar,
  SemanticBadge,
  TableSkeleton,
} from "../platform/components/PlatformPrimitives";
import { useToast } from "../platform/components/ToastProvider";
import {
  activateHospitalStaff,
  fetchHospitalStaff,
  hospitalKeys,
  inviteHospitalStaff,
  resendHospitalStaffInvitation,
  revokeHospitalStaff,
  suspendHospitalStaff,
} from "./hospitalApi";

const PAGE_SIZE = 15;

function errMsg(err: unknown, fallback: string): string {
  if (err instanceof ApiRequestError) return err.message;
  if (err instanceof Error && err.message) return err.message;
  return fallback;
}

function deliveryLabel(status: string): { text: string; tone: "success" | "info" | "warning" | "danger" | "neutral" } {
  switch (status) {
    case "membership_active":
      return { text: "Membership Active", tone: "success" };
    case "invitation_created":
      return { text: "Graph Invite Sent", tone: "info" };
    case "invitation_redeemed":
      return { text: "Redeemed", tone: "info" };
    case "delivery_failed":
      return { text: "Delivery Failed", tone: "danger" };
    case "not_configured":
      return { text: "Email Not Configured", tone: "warning" };
    default:
      return { text: status, tone: "neutral" };
  }
}

export function HospitalStaffAccessPage() {
  const queryClient = useQueryClient();
  const { selectedHospitalId, selectedHospital } = useTenantContext();
  const { pushToast } = useToast();

  const [search, setSearch] = useState("");
  const [roleFilter, setRoleFilter] = useState("");
  const [page, setPage] = useState(1);

  const [inviteOpen, setInviteOpen] = useState(false);
  const [fullName, setFullName] = useState("");
  const [email, setEmail] = useState("");
  const [roleName, setRoleName] = useState<HospitalStaffRole>("HospitalAdmin");
  const [formError, setFormError] = useState<string | null>(null);

  const [confirmAction, setConfirmAction] = useState<{
    member: HospitalStaffMemberItem;
    action: "activate" | "suspend" | "revoke";
  } | null>(null);

  const params: Record<string, string> = {
    page: String(page),
    page_size: String(PAGE_SIZE),
  };
  if (search.trim()) params.search = search.trim();
  if (roleFilter) params.role_name = roleFilter;

  const staffQuery = useQuery({
    queryKey: hospitalKeys.staff(selectedHospitalId, params),
    queryFn: () => fetchHospitalStaff(params),
    enabled: selectedHospitalId !== null,
  });

  const invalidate = async () => {
    await queryClient.invalidateQueries({ queryKey: ["hospital", selectedHospitalId] });
  };

  const inviteMutation = useMutation({
    mutationFn: inviteHospitalStaff,
    onSuccess: async (res) => {
      await invalidate();
      setInviteOpen(false);
      setFullName("");
      setEmail("");
      setRoleName("HospitalAdmin");
      pushToast({
        tone: res.email_delivery_status === "delivery_failed" ? "warning" : "success",
        title: `Invitation created for ${res.member.email}`,
        description: res.email_delivery_note,
      });
    },
    onError: (err) => setFormError(errMsg(err, "Unable to invite hospital staff.")),
  });

  const resendMutation = useMutation({
    mutationFn: resendHospitalStaffInvitation,
    retry: false,
    onSuccess: async (res) => {
      await invalidate();
      const failed = res.email_delivery_status === "delivery_failed";
      const notConfigured = res.email_delivery_status === "not_configured";
      pushToast({
        tone: failed ? "error" : notConfigured ? "warning" : "success",
        title: failed
          ? "Invitation submission failed"
          : notConfigured
            ? "Microsoft Graph not configured"
            : "Invitation resubmitted to Microsoft Entra",
        description: res.email_delivery_note,
      });
    },
    onError: async (err) => {
      await invalidate();
      const apiErr = err instanceof ApiRequestError ? err : null;
      const isTenantBlocked = apiErr?.errorCode === "tenant_invitations_blocked";
      const httpTag = apiErr?.graphHttpStatus ? ` (Graph HTTP ${apiErr.graphHttpStatus})` : "";
      pushToast({
        tone: "error",
        title: isTenantBlocked
          ? `Invitation blocked by Microsoft Entra${httpTag}`
          : `Invitation submission failed${httpTag}`,
        description: errMsg(err, "Unable to resend invitation."),
      });
    },
  });

  const actionMutation = useMutation({
    mutationFn: (vars: { membershipId: number; action: "activate" | "suspend" | "revoke" }) => {
      if (vars.action === "activate") return activateHospitalStaff(vars.membershipId);
      if (vars.action === "suspend") return suspendHospitalStaff(vars.membershipId);
      return revokeHospitalStaff(vars.membershipId);
    },
    onSuccess: async (updated, vars) => {
      await invalidate();
      setConfirmAction(null);
      pushToast({
        tone: "success",
        title:
          vars.action === "activate"
            ? "Access activated"
            : vars.action === "suspend"
              ? "Access suspended"
              : "Access revoked",
        description: `${updated.display_name} (${updated.role_name}) updated for this hospital.`,
      });
    },
    onError: (err) =>
      pushToast({
        tone: "error",
        title: "Action failed",
        description: errMsg(err, "Unable to update staff access."),
      }),
  });

  const handleInviteSubmit = (e: FormEvent) => {
    e.preventDefault();
    if (inviteMutation.isPending) return;
    setFormError(null);
    if (!fullName.trim() || !email.trim()) {
      setFormError("Full name and email address are required.");
      return;
    }
    inviteMutation.mutate({
      full_name: fullName.trim(),
      email: email.trim().toLowerCase(),
      role_name: roleName,
    });
  };

  const items = staffQuery.data?.items ?? [];
  const total = staffQuery.data?.total ?? 0;
  const activeCount = items.filter((m) => m.is_active).length;
  const pendingCount = items.filter(
    (m) => m.invitation_status === "PendingInvitation" || !m.identity_linked,
  ).length;
  const adminsCount = items.filter((m) => m.role_name === "HospitalAdmin").length;
  const hasFilters = Boolean(search || roleFilter);

  return (
    <div className="space-y-6">
      <PageHeader
        eyebrow="Access Control"
        title="Staff & Access"
        description={`Invite and manage HospitalAdmin and Doctor memberships scoped strictly to ${selectedHospital?.hospital_name ?? "this hospital"}.`}
        actions={
          <button
            type="button"
            onClick={() => {
              setFormError(null);
              setInviteOpen(true);
            }}
            className="inline-flex items-center gap-1.5 rounded-lg bg-[#0D7377] px-3.5 py-2 text-xs font-semibold text-white shadow-sm transition-colors hover:bg-[#0A5C60] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-teal-500"
          >
            <AdminIcon name="plus" className="h-4 w-4" />
            Invite Hospital Staff
          </button>
        }
      />

      <div className="flex items-start gap-3 rounded-lg border border-teal-200/80 bg-teal-50/50 px-4 py-3 text-xs text-teal-950">
        <AdminIcon name="shieldCheck" className="mt-0.5 h-4 w-4 shrink-0 text-teal-700" />
        <div>
          <span className="font-semibold">Hospital-Scoped RBAC Boundary: </span>
          Authentication is managed exclusively by Microsoft Entra ID with mandatory MFA. Hospital
          administrators can invite and manage <span className="font-semibold">HospitalAdmin</span>{" "}
          and <span className="font-semibold">Doctor</span> roles for this hospital only—platform{" "}
          <span className="font-semibold">SuperAdmin</span> privileges cannot be granted here.
        </div>
      </div>

      {staffQuery.isLoading ? (
        <CardGridSkeleton count={4} />
      ) : (
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
          <KpiCard
            label="Hospital Staff"
            value={total}
            subtext="All hospital memberships"
            icon="users"
            tone="teal"
          />
          <KpiCard
            label="Active Access"
            value={activeCount}
            subtext="Verified & active on page"
            icon="userCheck"
            tone="success"
          />
          <KpiCard
            label="Pending Invitations"
            value={pendingCount}
            subtext="Awaiting Entra redemption"
            icon="hourglass"
            tone={pendingCount > 0 ? "warning" : "neutral"}
          />
          <KpiCard
            label="Hospital Admins"
            value={adminsCount}
            subtext="Delegated admins on page"
            icon="key"
            tone="teal"
          />
        </div>
      )}

      <FilterBar
        searchValue={search}
        onSearchChange={(val) => {
          setSearch(val);
          setPage(1);
        }}
        searchPlaceholder="Search staff by name or email address..."
        searchLabel="Search hospital staff"
        hasActiveFilters={hasFilters}
        onReset={() => {
          setSearch("");
          setRoleFilter("");
          setPage(1);
        }}
      >
        <select
          id="staff-role-filter"
          name="staff_role_filter"
          aria-label="Filter by hospital role"
          value={roleFilter}
          onChange={(e) => {
            setRoleFilter(e.target.value);
            setPage(1);
          }}
          className="rounded-md border border-slate-200 bg-white px-2.5 py-1.5 text-xs text-slate-700 focus:border-teal-600 focus:outline-none"
        >
          <option value="">All hospital roles</option>
          <option value="HospitalAdmin">HospitalAdmin</option>
          <option value="Doctor">Doctor</option>
        </select>
      </FilterBar>

      {staffQuery.isLoading ? (
        <TableSkeleton rows={5} cols={6} />
      ) : staffQuery.isError ? (
        <ErrorState
          title="Unable to Load Hospital Staff"
          description={errMsg(staffQuery.error, "Failed to load hospital staff access list.")}
          onRetry={() => void staffQuery.refetch()}
        />
      ) : items.length === 0 ? (
        <EmptyState
          icon="userCheck"
          title={hasFilters ? "No matching staff members" : "No additional hospital staff invited"}
          description={
            hasFilters
              ? "Adjust your search or role filter to see staff records."
              : "Invite Hospital Administrators or Doctors via Microsoft Entra ID."
          }
        />
      ) : (
        <div className="overflow-hidden rounded-lg border border-slate-200/90 bg-white shadow-[0_1px_2px_rgba(15,23,42,0.04)]">
          <div className="overflow-x-auto">
            <table className="min-w-full divide-y divide-slate-200 text-left text-sm">
              <thead className="bg-slate-50/80 text-[11px] font-semibold uppercase tracking-wider text-slate-500">
                <tr>
                  <th className="px-4 py-3">Staff Member</th>
                  <th className="px-4 py-3">Hospital Role</th>
                  <th className="px-4 py-3">Invitation &amp; Delivery</th>
                  <th className="px-4 py-3">Access Status</th>
                  <th className="px-4 py-3">Created</th>
                  <th className="px-4 py-3 text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {items.map((member) => {
                  const deliv = deliveryLabel(member.delivery_status);
                  const canResend = !member.identity_linked && member.invitation_status !== "Revoked";
                  return (
                    <tr key={member.membership_id} className="hover:bg-teal-50/25">
                      <td className="px-4 py-3">
                        <p className="font-semibold text-slate-900">{member.display_name}</p>
                        <p className="text-xs text-slate-500">{member.email}</p>
                      </td>
                      <td className="px-4 py-3">
                        <SemanticBadge tone={member.role_name === "HospitalAdmin" ? "info" : "success"}>
                          {member.role_name}
                        </SemanticBadge>
                      </td>
                      <td className="px-4 py-3">
                        <div className="flex flex-col items-start gap-1">
                          <SemanticBadge tone={deliv.tone}>{deliv.text}</SemanticBadge>
                          <span className="text-[11px] text-slate-500">
                            {member.identity_linked
                              ? "Entra ID linked"
                              : member.send_count > 0
                                ? `Sent ${member.send_count}× · ${member.invitation_status}`
                                : member.invitation_status}
                          </span>
                        </div>
                      </td>
                      <td className="px-4 py-3">
                        <SemanticBadge tone={member.is_active ? "success" : "neutral"}>
                          {member.is_active ? "Active" : "Inactive"}
                        </SemanticBadge>
                      </td>
                      <td className="px-4 py-3 text-xs tabular-nums text-slate-500">
                        {formatDateTime(member.created_at)}
                      </td>
                      <td className="px-4 py-3 text-right">
                        <div className="inline-flex flex-wrap items-center justify-end gap-1.5">
                          {canResend && (
                            <button
                              type="button"
                              disabled={resendMutation.isPending}
                              onClick={() => resendMutation.mutate(member.membership_id)}
                              className="rounded-md border border-teal-200 bg-teal-50 px-2.5 py-1 text-xs font-medium text-teal-800 hover:bg-teal-100 disabled:opacity-50"
                            >
                              Resend
                            </button>
                          )}
                          {!member.is_active && member.identity_linked && (
                            <button
                              type="button"
                              onClick={() =>
                                setConfirmAction({ member, action: "activate" })
                              }
                              className="rounded-md border border-emerald-200 bg-emerald-50 px-2.5 py-1 text-xs font-medium text-emerald-800 hover:bg-emerald-100"
                            >
                              Activate
                            </button>
                          )}
                          {member.is_active && (
                            <button
                              type="button"
                              onClick={() =>
                                setConfirmAction({ member, action: "suspend" })
                              }
                              className="rounded-md border border-amber-200 bg-amber-50 px-2.5 py-1 text-xs font-medium text-amber-800 hover:bg-amber-100"
                            >
                              Suspend
                            </button>
                          )}
                          {member.invitation_status !== "Revoked" && (
                            <button
                              type="button"
                              onClick={() =>
                                setConfirmAction({ member, action: "revoke" })
                              }
                              className="rounded-md border border-rose-200 bg-rose-50 px-2.5 py-1 text-xs font-medium text-rose-800 hover:bg-rose-100"
                            >
                              Revoke
                            </button>
                          )}
                        </div>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
          <PaginationBar
            page={staffQuery.data?.page ?? 1}
            totalPages={staffQuery.data?.total_pages ?? 1}
            total={total}
            pageSize={PAGE_SIZE}
            onPageChange={setPage}
          />
        </div>
      )}

      {/* Invite Hospital Staff Modal */}
      <FormModal
        open={inviteOpen}
        title="Invite Hospital Staff"
        description={`Send a passwordless Microsoft Entra ID invitation scoped to ${selectedHospital?.hospital_name ?? "this hospital"}.`}
        errorMessage={formError}
        onClose={() => setInviteOpen(false)}
      >
        <form onSubmit={handleInviteSubmit} className="space-y-4">
          <div>
            <label htmlFor="staff-full-name" className="block text-xs font-medium text-slate-700">
              Full Name *
            </label>
            <input
              id="staff-full-name"
              name="full_name"
              autoComplete="name"
              type="text"
              required
              placeholder="e.g. Priya Menon"
              value={fullName}
              onChange={(e) => setFullName(e.target.value)}
              className="mt-1 w-full rounded-md border border-slate-300 px-3 py-2 text-sm focus:border-teal-600 focus:outline-none focus:ring-2 focus:ring-teal-500/20"
            />
          </div>

          <div>
            <label htmlFor="staff-email" className="block text-xs font-medium text-slate-700">
              Email Address *
            </label>
            <input
              id="staff-email"
              name="email"
              autoComplete="email"
              type="email"
              required
              placeholder="name@hospital.org or personal email"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              className="mt-1 w-full rounded-md border border-slate-300 px-3 py-2 text-sm focus:border-teal-600 focus:outline-none focus:ring-2 focus:ring-teal-500/20"
            />
          </div>

          <div>
            <label htmlFor="staff-role" className="block text-xs font-medium text-slate-700">
              Hospital Role *
            </label>
            <select
              id="staff-role"
              name="role_name"
              value={roleName}
              onChange={(e) => setRoleName(e.target.value as HospitalStaffRole)}
              className="mt-1 w-full rounded-md border border-slate-300 bg-white px-3 py-2 text-sm focus:border-teal-600 focus:outline-none"
            >
              <option value="HospitalAdmin">HospitalAdmin — Operations &amp; setup for this hospital</option>
              <option value="Doctor">Doctor — Clinical roster &amp; scheduling for this hospital</option>
            </select>
          </div>

          <div className="rounded-lg border border-slate-200 bg-slate-50 px-3.5 py-2.5 text-xs leading-relaxed text-slate-600">
            Authentication is handled by <span className="font-semibold text-slate-800">Microsoft Entra ID</span>.
            MediConnect never generates or emails passwords. Access activates only after the invitee
            redeems the invitation and verifies their immutable Entra Object ID.
          </div>

          <div className="flex justify-end gap-2 border-t border-slate-100 pt-4">
            <button
              type="button"
              onClick={() => setInviteOpen(false)}
              className="rounded-md border border-slate-300 bg-white px-3.5 py-2 text-xs font-semibold text-slate-700"
            >
              Cancel
            </button>
            <button
              type="submit"
              disabled={inviteMutation.isPending}
              className="rounded-md bg-[#0D7377] px-4 py-2 text-xs font-semibold text-white hover:bg-[#0A5C60] disabled:opacity-50"
            >
              {inviteMutation.isPending ? "Sending..." : "Send Invitation"}
            </button>
          </div>
        </form>
      </FormModal>

      {/* Confirm Access Action Dialog */}
      <ConfirmDialog
        open={confirmAction !== null}
        title={
          confirmAction?.action === "activate"
            ? `Activate ${confirmAction.member.display_name}?`
            : confirmAction?.action === "suspend"
              ? `Suspend ${confirmAction?.member.display_name ?? "staff"}?`
              : `Revoke access for ${confirmAction?.member.display_name ?? "staff"}?`
        }
        description={
          confirmAction?.action === "activate"
            ? "Restore active hospital membership for this verified Entra ID account."
            : confirmAction?.action === "suspend"
              ? "Immediately disable this user's hospital-level access while keeping their membership history."
              : "Permanently revoke this hospital membership and invalidate any pending invitation."
        }
        consequence={
          confirmAction?.action === "revoke"
            ? "The user will lose access to this hospital immediately and will require a new invitation to regain access."
            : undefined
        }
        confirmLabel={
          confirmAction?.action === "activate"
            ? "Activate"
            : confirmAction?.action === "suspend"
              ? "Suspend Access"
              : "Revoke Access"
        }
        tone={
          confirmAction?.action === "revoke"
            ? "danger"
            : confirmAction?.action === "suspend"
              ? "warning"
              : "primary"
        }
        pending={actionMutation.isPending}
        onCancel={() => setConfirmAction(null)}
        onConfirm={() => {
          if (confirmAction) {
            actionMutation.mutate({
              membershipId: confirmAction.member.membership_id,
              action: confirmAction.action,
            });
          }
        }}
      />
    </div>
  );
}
